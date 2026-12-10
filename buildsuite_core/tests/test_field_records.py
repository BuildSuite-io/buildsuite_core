# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's record action bar (api.field_records), as the personas who use it:

- a site engineer's own draft material request: they may edit and delete it; the workflow, when
  active, offers its next step instead of Submit;
- delete removes a draft and refuses a submitted record;
- Submit and Cancel are the document's own: a role without the right is refused by Frappe;
- only the Field's record types are served."""

import frappe

from buildsuite_core.api.field_records import get_record_actions, run_record_action
from buildsuite_core.api.procurement_docs import save_material_request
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
		self.assertEqual(actions["can_delete"], bool(frappe.has_permission(MR, "delete")))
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
