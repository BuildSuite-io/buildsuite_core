# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase

from buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning import (
	get_stage_access,
	get_stage_activity,
	reject_stage_planning,
	revise_stage_planning,
)
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.workflow import apply_workflow as bs_apply_workflow

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestStagePlanning(IntegrationTestCase):
	pass


class TestStagePlanning(BuildSuiteTestCase):
	"""Stage Planning approval workflow: own-scope submit, revise-clone of a
	rejected stage (SAW-006), approved-edit lock (SAW-011), and activity log
	(SAW-013)."""

	def _make_stage(self, project, task=None, state="Draft"):
		rows = [{"task": task, "planned_qty": 80, "qty_unit": "%"}] if task else []
		return frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"stage_name": f"ST {frappe.generate_hash(length=4)}",
				"project": project,
				"workflow_state": state,
				"stage_planning_tasks": rows,
			}
		).insert(ignore_permissions=True)

	def _approve(self, st):
		apply_workflow(st, "Submit for Approval")
		apply_workflow(st, "Approve")
		st.reload()

	def test_site_engineer_submits_own_stage_planning(self):
		"""PRM-010 — a Site Engineer can submit their OWN Draft stage. The
		own-scope write gate checks the PERSISTED state, not the in-memory one,
		so submit (which sets the next state before saving) doesn't self-lock."""
		se = f"se-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": se,
				"first_name": "SE",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": "Site Engineer",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

		p = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"WF {self._n}",
				"custom_project_id": f"WF-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
				"custom_team_members": [{"user": se}],
			}
		).insert(ignore_permissions=True)

		frappe.set_user(se)
		try:
			st = frappe.get_doc(
				{
					"doctype": "Stage Planning",
					"stage_name": f"WF {self._n}",
					"project": p.name,
					"workflow_state": "Draft",
				}
			).insert()
			apply_workflow(st, "Submit for Approval")
			st.reload()
			self.assertEqual(st.workflow_state, "Pending Approval")

			# Once submitted, the SE can no longer edit their own (now locked) stage.
			st.stage_name = "should not save"
			self.assertRaises(frappe.PermissionError, st.save)
		finally:
			frappe.set_user("Administrator")

	def test_revise_clones_rejected_stage(self):
		"""SAW-006 — revising a Rejected stage clones it into a fresh Draft and
		leaves the original Rejected stage untouched (audit record)."""
		p = self._make_project()
		t = self._make_task(p.name)
		st = self._make_stage(p.name, task=t.name)
		apply_workflow(st, "Submit for Approval")
		reject_stage_planning(st.name, "Scope unclear")
		st.reload()
		self.assertEqual(st.workflow_state, "Rejected")

		res = revise_stage_planning(st.name)
		clone = frappe.get_doc("Stage Planning", res["name"])
		self.assertNotEqual(clone.name, st.name)
		self.assertEqual(clone.workflow_state, "Draft")
		self.assertFalse(clone.reject_reason)
		self.assertEqual(len(clone.stage_planning_tasks), 1)
		self.assertEqual(clone.stage_planning_tasks[0].task, t.name)
		# Original stays Rejected.
		st.reload()
		self.assertEqual(st.workflow_state, "Rejected")

	def test_approved_stage_task_edit_throws(self):
		"""SAW-011 — an Approved stage's task list / planned qty is locked."""
		p = self._make_project()
		t = self._make_task(p.name)
		st = self._make_stage(p.name, task=t.name)
		self._approve(st)
		st.stage_planning_tasks[0].planned_qty = 50
		self.assertRaises(frappe.ValidationError, lambda: st.save(ignore_permissions=True))

	def test_rejected_and_cancelled_stage_tasks_are_locked(self):
		"""A Rejected or Cancelled stage is a final record: the transitions into
		those states go through, but its task list can't change afterwards."""
		p = self._make_project()
		t = self._make_task(p.name)
		t2 = self._make_task(p.name)

		rejected = self._make_stage(p.name, task=t.name)
		apply_workflow(rejected, "Submit for Approval")
		reject_stage_planning(rejected.name, "Scope is wrong")
		cancelled = self._make_stage(p.name, task=t.name)
		self._approve(cancelled)
		apply_workflow(cancelled, "Cancel")

		for name, state in ((rejected.name, "Rejected"), (cancelled.name, "Cancelled")):
			st = frappe.get_doc("Stage Planning", name)
			self.assertEqual(st.workflow_state, state)
			st.stage_planning_tasks[0].planned_qty = 50
			self.assertRaises(frappe.ValidationError, lambda: st.save(ignore_permissions=True))
			st = frappe.get_doc("Stage Planning", name)
			st.append("stage_planning_tasks", {"task": t2.name, "planned_qty": 10, "qty_unit": "%"})
			self.assertRaises(frappe.ValidationError, lambda: st.save(ignore_permissions=True))
			st = frappe.get_doc("Stage Planning", name)
			st.set("stage_planning_tasks", [])
			self.assertRaises(frappe.ValidationError, lambda: st.save(ignore_permissions=True))

		# The revise copy of the rejected stage is still made and is editable.
		copy = frappe.get_doc("Stage Planning", revise_stage_planning(rejected.name)["name"])
		copy.stage_planning_tasks[0].planned_qty = 50
		copy.save(ignore_permissions=True)  # must not raise

	def test_stage_access_follows_own_scope_for_the_site_team(self):
		"""The page's Edit / Delete / task controls follow get_stage_access: a Site Engineer
		with team-only visibility may change their own draft but not a teammate's."""
		from buildsuite_core.permissions.project import _is_scoped

		se = f"se-access-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": se,
				"first_name": "SE",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": "Site Engineer",
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		p = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"ACC {self._n}",
				"custom_project_id": f"ACC-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
				"custom_team_members": [{"user": se}],
			}
		).insert(ignore_permissions=True)
		theirs = self._make_stage(p.name)  # created by Administrator

		frappe.set_user(se)
		try:
			self.assertTrue(_is_scoped(se))
			own = frappe.get_doc(
				{
					"doctype": "Stage Planning",
					"stage_name": f"ACC {self._n}",
					"project": p.name,
					"workflow_state": "Draft",
				}
			).insert()
			self.assertEqual(get_stage_access(theirs.name), {"can_write": False, "can_delete": False})
			self.assertEqual(get_stage_access(own.name), {"can_write": True, "can_delete": True})
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(get_stage_access(theirs.name), {"can_write": True, "can_delete": True})

	def test_approved_to_draft_allows_task_change(self):
		"""SAW-011 — Revise (Approved -> Draft) reopens editing."""
		p = self._make_project()
		t = self._make_task(p.name)
		st = self._make_stage(p.name, task=t.name)
		self._approve(st)
		apply_workflow(st, "Revise")
		st.reload()
		self.assertEqual(st.workflow_state, "Draft")
		st.stage_planning_tasks[0].planned_qty = 50
		st.save(ignore_permissions=True)  # must not raise
		st.reload()
		self.assertEqual(st.stage_planning_tasks[0].planned_qty, 50)

	def test_stage_transition_logs_activity(self):
		"""SAW-013 — each workflow transition is recorded on the timeline."""
		p = self._make_project()
		st = self._make_stage(p.name)
		apply_workflow(st, "Submit for Approval")
		types = [a["type"] for a in get_stage_activity(st.name)]
		self.assertIn("created", types)
		self.assertIn("submitted", types)

	def test_approval_records_single_activity_entry(self):
		"""One approval = ONE timeline entry. Regression for the duplicate 'Workflow'
		comment that apply_workflow and the on_update hook both used to add."""
		p = self._make_project()
		st = self._make_stage(p.name)
		# Through the app's own transition (what the SPA calls). Frappe's native apply_workflow adds
		# a comment of its own for every state, which the stage's richer timeline label replaces.
		for action in ("Submit for Approval", "Approve"):
			bs_apply_workflow(frappe.as_json(frappe.get_doc("Stage Planning", st.name).as_dict()), action)
		types = [a["type"] for a in get_stage_activity(st.name)]
		self.assertEqual(types.count("approved"), 1)
		self.assertEqual(types.count("submitted"), 1)

	def test_activity_types_follow_the_start_of_each_entry(self):
		"""A word inside a reject reason or a clone's note must not decide the icon: "Rejected:
		not approved yet" is a rejection, "Revised from rejected stage X" a revision."""
		p = self._make_project()
		st = self._make_stage(p.name)
		apply_workflow(st, "Submit for Approval")
		reject_stage_planning(st.name, "not approved yet, scope to be revised")
		clone = revise_stage_planning(st.name)["name"]

		rejected = [a for a in get_stage_activity(st.name) if a["text"].startswith("Rejected")]
		self.assertTrue(rejected)
		self.assertEqual({a["type"] for a in rejected}, {"rejected"})
		note = [a for a in get_stage_activity(clone) if a["text"].startswith("Revised from")]
		self.assertEqual([a["type"] for a in note], ["revised"])

	def test_activity_shows_each_transition_once(self):
		"""Frappe's apply_workflow (what the page calls) adds the bare state name after the label
		the stage logs for the same transition; the Activity panel shows that transition once."""
		p = self._make_project()
		st = self._make_stage(p.name)
		for action in ("Submit for Approval", "Approve", "Revise", "Submit for Approval"):
			apply_workflow(frappe.get_doc("Stage Planning", st.name), action)
		reject_stage_planning(st.name, "Out of scope")
		types = [a["type"] for a in get_stage_activity(st.name)]
		self.assertEqual(types, ["created", "submitted", "approved", "revised", "submitted", "rejected"])

	def test_revise_accepts_post_only(self):
		"""revise_stage_planning inserts a clone: a GET would report success and save nothing
		(Frappe rolls back after a GET), so like every write it is POST-only."""
		self.assertEqual(
			list(frappe.allowed_http_methods_for_whitelisted_func[revise_stage_planning]), ["POST"]
		)

	def test_revise_copies_only_a_rejected_stage(self):
		"""The revise-copy is for a Rejected stage; a Draft, Pending or Approved one is refused."""
		p = self._make_project()
		st = self._make_stage(p.name)
		before = frappe.db.count("Stage Planning", {"project": p.name})
		with self.assertRaises(frappe.ValidationError):
			revise_stage_planning(st.name)
		apply_workflow(st, "Submit for Approval")
		with self.assertRaises(frappe.ValidationError):
			revise_stage_planning(st.name)
		apply_workflow(frappe.get_doc("Stage Planning", st.name), "Approve")
		with self.assertRaises(frappe.ValidationError):
			revise_stage_planning(st.name)
		self.assertEqual(frappe.db.count("Stage Planning", {"project": p.name}), before)

	def test_new_stage_starts_in_draft(self):
		# SAW-001 / STG-001
		p = self._make_project()
		st = frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"stage_name": f"D {self._n}",
				"project": p.name,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(st.workflow_state, "Draft")

	def test_reject_requires_comment(self):
		# SAW-004
		p = self._make_project()
		st = self._make_stage(p.name)
		apply_workflow(st, "Submit for Approval")
		with self.assertRaises(frappe.ValidationError):
			reject_stage_planning(st.name, "")

	def test_reject_sets_state_and_reason(self):
		# SAW-005
		p = self._make_project()
		st = self._make_stage(p.name)
		apply_workflow(st, "Submit for Approval")
		reject_stage_planning(st.name, "Out of scope")
		st.reload()
		self.assertEqual(st.workflow_state, "Rejected")
		self.assertEqual(st.reject_reason, "Out of scope")

	def test_reject_checks_permission_first(self):
		"""A user who cannot write the stage is refused before the reason is stored."""
		p = self._make_project()
		st = self._make_stage(p.name)
		apply_workflow(st, "Submit for Approval")
		est = f"est-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": est,
				"first_name": "EST",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": "Estimator",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(est)
		try:
			with self.assertRaises(frappe.PermissionError):
				reject_stage_planning(st.name, "Not mine to reject")
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_value("Stage Planning", st.name, "reject_reason"))
		self.assertEqual(frappe.db.get_value("Stage Planning", st.name, "workflow_state"), "Pending Approval")

	def test_site_engineer_cannot_approve(self):
		# SAW-010 — Approve/Reject are not available to a Site Engineer.
		from frappe.model.workflow import get_transitions

		se = f"se2-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": se,
				"first_name": "SE",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": "Site Engineer",
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		p = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"SE {self._n}",
				"custom_project_id": f"SE-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
				"custom_team_members": [{"user": se}],
			}
		).insert(ignore_permissions=True)

		frappe.set_user(se)
		try:
			st = frappe.get_doc(
				{
					"doctype": "Stage Planning",
					"stage_name": f"SE {self._n}",
					"project": p.name,
					"workflow_state": "Draft",
				}
			).insert()
			apply_workflow(st, "Submit for Approval")
			st.reload()
			actions = [t.action for t in get_transitions(st)]
			self.assertNotIn("Approve", actions)
			self.assertNotIn("Reject", actions)
		finally:
			frappe.set_user("Administrator")

	def test_template_instantiation_on_create(self):
		# HOK-003 — creating a project with the seed flag instantiates stages.
		if not frappe.db.exists("Project Template", {"project_category": "Commercial"}):
			self.skipTest("No Commercial template seeded on this site")
		p = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"SEED {self._n}",
				"custom_project_id": f"SEED-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
				"project_category": "Commercial",
				"custom_seed_default_stages": 1,
			}
		).insert(ignore_permissions=True)
		stages = frappe.get_all("Stage Planning", filters={"project": p.name})
		self.assertTrue(stages)
