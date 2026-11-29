# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Team-scoped workflow approvals: a transition row ticked "Project team only (BuildSuite)" can be
taken only by a holder of its role on the document's project team, enforced by Frappe itself (the
row's condition), so Desk and the SPA agree. A document with no project, or a project with no team,
is not restricted. The notifications follow the same rule."""

import frappe
from frappe.model.workflow import get_transitions, is_transition_condition_satisfied
from frappe.utils import add_days, nowdate

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.team_workflow_approvals import FLAG, TEAM_CONDITION, workflow_validate
from buildsuite_core.utils.team_workflow_notifications import _next_roles, recipients

WORKFLOW = "Material Request Approval"
PM_ROLE = "BuildSuite PM"


class TestTeamScopedApprovals(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.get_value("Workflow", {"name": WORKFLOW, "is_active": 1}):
			self.skipTest("no active Material Request Approval workflow on this site")
		self.wf = frappe.get_doc("Workflow", WORKFLOW)
		self.approve = next(
			t
			for t in self.wf.transitions
			if t.allowed == PM_ROLE and t.state == "Pending Approval" and t.action == "Approve"
		)
		if not self.approve.get(FLAG):
			self.skipTest("this site's Approve row for the PM is not team-scoped")
		self.project = self._project()
		self.on_team = self._pm("on-team", team=self.project)
		self.off_team = self._pm("off-team")  # sees every project, but is not on this team

	def _project(self):
		return frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"TSA {frappe.generate_hash(length=6)}",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

	def _pm(self, tag, team=None):
		email = f"tsa-{tag}-{self._n}-{frappe.generate_hash(length=5)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": tag, "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(PM_ROLE)
		if team:
			team.append("custom_team_members", {"user": email})
			team.save(ignore_permissions=True)
		return email

	def _mr(self, project):
		due = add_days(nowdate(), 7)
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"TSA-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Team approval item",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
			}
		).insert(ignore_permissions=True)
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": self.company,
				"project": project,
				"schedule_date": due,
				"items": [
					{
						"item_code": item.name,
						"qty": 1,
						"schedule_date": due,
						"warehouse": frappe.db.get_value(
							"Warehouse", {"is_group": 0, "company": self.company}, "name"
						),
						"project": project,
					}
				],
			}
		).insert(ignore_permissions=True)
		mr.db_set("workflow_state", "Pending Approval")
		return mr

	def _may_approve(self, user, mr):
		frappe.set_user(user)
		try:
			return bool(is_transition_condition_satisfied(self.approve, mr))
		finally:
			frappe.set_user("Administrator")

	# --- the rule ---------------------------------------------------------------------------------
	def test_only_a_pm_on_the_project_team_may_approve(self):
		mr = self._mr(self.project.name)
		self.assertTrue(self._may_approve(self.on_team, mr))
		self.assertFalse(self._may_approve(self.off_team, mr))

	def test_a_document_with_no_project_is_not_team_scoped(self):
		# A Material Request always has one (mandatory here); other document types may not.
		doc = frappe.get_doc({"doctype": "Material Request", "items": [{"project": None}]})
		self.assertTrue(self._may_approve(self.on_team, doc))
		self.assertTrue(self._may_approve(self.off_team, doc))

	def test_the_project_on_a_line_counts_too(self):
		doc = frappe.get_doc({"doctype": "Material Request", "items": [{}, {"project": self.project.name}]})
		self.assertTrue(self._may_approve(self.on_team, doc))
		self.assertFalse(self._may_approve(self.off_team, doc))

	def test_a_project_with_no_team_is_not_team_scoped(self):
		bare = self._project()
		bare.set("custom_team_members", [])
		bare.save(ignore_permissions=True)
		mr = self._mr(bare.name)
		self.assertTrue(self._may_approve(self.off_team, mr))

	def test_frappe_offers_approve_only_to_the_team(self):
		"""The same lookup Desk's buttons and the SPA use (get_transitions)."""
		mr = self._mr(self.project.name)
		frappe.set_user(self.on_team)
		self.addCleanup(frappe.set_user, "Administrator")
		actions = {t["action"] for t in get_transitions(mr) if t["allowed"] == PM_ROLE}
		self.assertIn("Approve", actions)
		self.assertIn("Reject", actions)

	def test_frappe_refuses_an_approval_from_a_pm_off_the_team(self):
		"""apply_workflow (Desk's button, the SPA's action, the REST API) checks the condition too."""
		from frappe.model.workflow import apply_workflow

		mr = self._mr(self.project.name)
		frappe.set_user(self.off_team)
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertTrue(frappe.has_permission("Material Request", "read", doc=mr.name))  # can see it
		with self.assertRaises(frappe.model.workflow.WorkflowTransitionError):  # but not approve it
			apply_workflow(frappe.get_doc("Material Request", mr.name), "Approve")
		self.assertEqual(
			frappe.db.get_value("Material Request", mr.name, "workflow_state"), "Pending Approval"
		)

	# --- the setting --------------------------------------------------------------------------------
	def test_saving_the_workflow_writes_and_clears_the_condition(self):
		row = frappe._dict({FLAG: 1, "condition": ""})
		doc = frappe._dict(transitions=[row])
		workflow_validate(doc)
		self.assertEqual(row.condition, TEAM_CONDITION)
		row[FLAG] = 0
		workflow_validate(doc)
		self.assertEqual(row.condition, "")
		own = frappe._dict({FLAG: 0, "condition": "doc.grand_total < 1000"})
		workflow_validate(frappe._dict(transitions=[own]))
		self.assertEqual(own.condition, "doc.grand_total < 1000")  # an admin's own condition stays

	# --- notifications --------------------------------------------------------------------------------
	def test_the_pm_role_is_notified_whoever_moved_the_request(self):
		"""Frappe evaluates conditions as the mover; a team-only row is kept regardless."""
		mr = self._mr(self.project.name)
		frappe.set_user(self.off_team)  # the mover is not on the team
		self.addCleanup(frappe.set_user, "Administrator")
		roles, team_only = _next_roles(mr, WORKFLOW, "Pending Approval")
		self.assertIn(PM_ROLE, roles)
		self.assertIn(PM_ROLE, team_only)

	def test_only_the_team_s_pms_are_notified(self):
		mr = self._mr(self.project.name)
		told = recipients(mr, {PM_ROLE}, {PM_ROLE})
		self.assertIn(self.on_team, told)
		self.assertNotIn(self.off_team, told)
