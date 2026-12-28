# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's record action bar (api.field_records), as the personas who use it:

- a site engineer's own draft material request: they may edit and delete it; the workflow, when
  active, offers its next step instead of Submit;
- the site engineer and the foreman send their own draft for approval (the workflow's Submit for
  Approval, project team only: someone off the team is not offered it), and delete only their own
  drafts;
- the director approves and rejects a request waiting for approval, through the bridge, but still
  may not edit or submit a draft, nor take the step outside the bridge;
- delete removes a draft and refuses a submitted record;
- Submit and Cancel are the document's own: a role without the right is refused by Frappe;
- only the Field's record types are served."""

import frappe

from buildsuite_core.api.field_records import get_record_actions, run_record_action
from buildsuite_core.api.procurement_docs import save_material_request
from buildsuite_core.permissions.procurement_status import workflow_step
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

MR = "Material Request"


class TestFieldRecordActions(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._make_project(company=self.company).name
		self.item = (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"FRA-{self._n}",
					"item_name": f"FRA {self._n}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _raise(self):
		return save_material_request(
			project=self.project,
			schedule_date=frappe.utils.add_days(frappe.utils.nowdate(), 7),
			items=frappe.as_json([{"item_code": self.item, "qty": 2}]),
		)["name"]

	def test_buttons_follow_the_matrix(self):
		"""A site engineer edits their own draft; delete and the approval step follow their rights."""
		frappe.set_user(self._make_user("Site Engineer"))
		name = self._raise()
		actions = get_record_actions(MR, name)
		self.assertEqual(actions["docstatus"], 0)
		self.assertTrue(actions["can_edit"])
		self.assertTrue(actions["can_delete"])  # their own draft ("Only If Creator" delete)
		if actions["workflow"]:
			self.assertFalse(actions["can_submit"])  # the workflow's own step instead

	def test_pm_sends_a_draft_on(self):
		frappe.set_user(self._make_user("Project Manager"))
		name = self._raise()
		actions = get_record_actions(MR, name)
		if actions["workflow"]:
			self.assertIn("Submit for Approval", [t["action"] for t in actions["transitions"]])
			after = run_record_action(MR, name, "Submit for Approval")
			self.assertEqual(after["state"], "Pending Approval")

	def test_delete_removes_a_draft(self):
		name = self._raise()
		self.assertTrue(get_record_actions(MR, name)["can_delete"])
		self.assertEqual(run_record_action(MR, name, "delete"), {"deleted": True})
		self.assertFalse(frappe.db.exists(MR, name))

	def test_workflow_step_replaces_submit(self):
		name = self._raise()  # Administrator
		actions = get_record_actions(MR, name)
		if not actions["workflow"]:
			self.assertTrue(actions["can_submit"])
			run_record_action(MR, name, "submit")
			self.assertEqual(frappe.db.get_value(MR, name, "docstatus"), 1)
			with self.assertRaises(frappe.ValidationError):
				run_record_action(MR, name, "delete")  # only a draft
			return
		self.assertFalse(actions["can_submit"])
		with self.assertRaises(frappe.ValidationError):
			run_record_action(MR, name, "submit")  # the workflow owns submit

	def test_only_field_record_types(self):
		with self.assertRaises(frappe.PermissionError):
			get_record_actions("User", "Administrator")

	# ---- the site team sends its requests on; the director decides -------------------------

	def _workflow(self):
		if not frappe.db.get_value("Workflow", {"document_type": MR, "is_active": 1}):
			self.skipTest("no active Material Request workflow on this site")

	def _join_team(self, user):
		project = frappe.get_doc("Project", self.project)
		project.append("custom_team_members", {"user": user})
		project.save(ignore_permissions=True)

	def _pending(self):
		frappe.set_user("Administrator")
		name = self._raise()
		frappe.db.set_value(MR, name, "workflow_state", "Pending Approval")
		return name

	def test_site_engineer_and_foreman_send_their_draft_for_approval(self):
		self._workflow()
		for persona in ("Site Engineer", "Foreman / Supervisor"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				self._join_team(user)
				frappe.set_user(user)
				name = self._raise()
				actions = get_record_actions(MR, name)
				self.assertIn("Submit for Approval", [t["action"] for t in actions["transitions"]])
				after = run_record_action(MR, name, "Submit for Approval")
				self.assertEqual(after["state"], "Pending Approval")

	def test_site_engineer_and_foreman_revise_a_request_sent_back(self):
		"""A rejected request goes back to its team's site engineer or foreman as a draft to fix."""
		self._workflow()
		for persona in ("Site Engineer", "Foreman / Supervisor"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				self._join_team(user)
				frappe.set_user(user)
				name = self._raise()
				run_record_action(MR, name, "Submit for Approval")
				frappe.set_user("Administrator")
				run_record_action(MR, name, "Reject", reason="Wrong grade")
				frappe.set_user(user)
				actions = get_record_actions(MR, name)
				self.assertIn("Revise", [t["action"] for t in actions["transitions"]])
				after = run_record_action(MR, name, "Revise")
				self.assertEqual((after["docstatus"], after["state"]), (0, "Draft"))

	def test_off_team_site_engineer_is_not_offered_submit_for_approval(self):
		self._workflow()
		self._join_team(self._make_user("Project Manager"))  # the project has a team
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		name = self._raise()
		actions = get_record_actions(MR, name)
		self.assertNotIn("Submit for Approval", [t["action"] for t in actions["transitions"]])
		with self.assertRaises(frappe.ValidationError):
			run_record_action(MR, name, "Submit for Approval")

	def test_site_team_deletes_only_their_own_draft(self):
		others = self._raise()  # Administrator's
		for persona in ("Site Engineer", "Foreman / Supervisor"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				self._join_team(user)  # the project's site team reads its requests (project scope)
				frappe.set_user(user)
				mine = self._raise()
				self.assertTrue(get_record_actions(MR, mine)["can_delete"])
				self.assertFalse(get_record_actions(MR, others)["can_delete"])
				with self.assertRaises(frappe.PermissionError):
					run_record_action(MR, others, "delete")
				self.assertEqual(run_record_action(MR, mine, "delete"), {"deleted": True})
		self.assertTrue(frappe.db.exists(MR, others))

	def test_director_approves_and_rejects_a_waiting_request(self):
		self._workflow()
		approve, reject = self._pending(), self._pending()
		frappe.set_user(self._make_user("Director / Owner"))
		actions = get_record_actions(MR, approve)
		self.assertEqual(
			{"Approve", "Reject"} & {t["action"] for t in actions["transitions"]}, {"Approve", "Reject"}
		)
		self.assertFalse(actions["can_edit"])
		after = run_record_action(MR, approve, "Approve")
		self.assertEqual((after["docstatus"], after["state"]), (1, "Approved"))
		after = run_record_action(MR, reject, "Reject", reason="Wrong grade")
		self.assertEqual((after["docstatus"], after["state"]), (0, "Rejected"))

	def test_director_still_may_not_edit_or_submit_a_draft(self):
		self._workflow()
		from frappe.model.workflow import apply_workflow

		draft = self._raise()
		pending = self._pending()
		frappe.set_user(self._make_user("Director / Owner"))
		for name in (draft, pending):
			doc = frappe.get_doc(MR, name)
			self.assertFalse(frappe.has_permission(MR, "write", doc=doc))
			self.assertFalse(frappe.has_permission(MR, "submit", doc=doc))
		# The step itself, taken outside the app's bridge, is refused like any edit.
		with self.assertRaises(frappe.PermissionError):
			apply_workflow(frappe.get_doc(MR, pending), "Approve")
		self.assertEqual(frappe.db.get_value(MR, pending, "docstatus"), 0)
		# Marked as a step the workflow does not give the Director, a draft stays closed.
		with workflow_step(MR, draft, "Submit for Approval"):
			doc = frappe.get_doc(MR, draft)
			doc.workflow_state = "Pending Approval"
			self.assertFalse(frappe.has_permission(MR, "write", doc=doc))

	def test_the_copy_before_the_step_passes_only_during_that_step(self):
		# Frappe 16.6x checks submit on the copy from before the save too; it still holds the old state.
		self._workflow()
		pending = self._pending()
		frappe.set_user(self._make_user("Director / Owner"))
		with workflow_step(MR, pending, "Approve"):
			before = frappe.get_doc(MR, pending)
			self.assertTrue(frappe.has_permission(MR, "submit", doc=before))
			before.workflow_state = "Draft"  # not where Approve leads
			self.assertFalse(frappe.has_permission(MR, "submit", doc=before))
		self.assertFalse(frappe.has_permission(MR, "submit", doc=frappe.get_doc(MR, pending)))
