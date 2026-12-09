# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's "My material requests" (api.field_material), as the personas who use it:

- a site engineer sees the requests they raised on the project (through the desktop's
  save_material_request), each with its first item and line count, and not someone else's;
- a request sent back carries the reason it was sent back;
- someone who may not read material requests is refused."""

import frappe

from buildsuite_core.api.field_material import list_my_material_requests
from buildsuite_core.api.procurement_docs import save_material_request
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.send_back import PREFIX


class TestFieldMaterialRequests(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._make_project(company=self.company).name
		self.cement = self._item("Cement")
		self.sand = self._item("Sand")

	def _item(self, label):
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"UAT-{label}-{self._n}",
					"item_name": f"UAT {label} {self._n}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _raise(self, items):
		return save_material_request(
			project=self.project,
			schedule_date=frappe.utils.add_days(frappe.utils.nowdate(), 7),
			items=frappe.as_json([{"item_code": code, "qty": 5} for code in items]),
		)

	def test_site_engineer_sees_own_requests_only(self):
		other = self._raise([self.sand])  # raised by Administrator
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		mine = self._raise([self.cement, self.sand])

		rows = list_my_material_requests(self.project)

		self.assertEqual([r["name"] for r in rows], [mine["name"]])
		row = rows[0]
		self.assertEqual(row["first_item"], f"UAT Cement {self._n}")
		self.assertEqual(row["item_count"], 2)
		self.assertEqual(row["docstatus"], 0)
		self.assertNotIn(other["name"], [r["name"] for r in rows])

	def test_sent_back_request_carries_its_reason(self):
		if not frappe.get_meta("Material Request").has_field("workflow_state"):
			self.skipTest("No workflow governs Material Request on this site.")
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		mr = self._raise([self.cement])
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Material Request", mr["name"])
		doc.add_comment("Comment", f"{PREFIX} Wrong grade of cement")
		frappe.db.set_value("Material Request", mr["name"], "workflow_state", "Rejected")

		frappe.set_user(engineer)
		row = list_my_material_requests(self.project)[0]

		self.assertEqual(row["workflow_state"], "Rejected")
		self.assertEqual(row["rejection_reason"], "Wrong grade of cement")

	def test_project_is_required(self):
		frappe.set_user(self._make_user("Site Engineer"))
		with self.assertRaises(frappe.ValidationError):
			list_my_material_requests("")

	def test_estimator_is_refused(self):
		frappe.set_user(self._make_user("Estimator"))
		with self.assertRaises(frappe.PermissionError):
			list_my_material_requests(self.project)
