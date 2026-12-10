# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's "My material requests" (api.field_material), as the personas who use it:

- a site engineer sees the requests they raised on the project (through the desktop's
  save_material_request), each with its first item and line count, and not someone else's;
- a request sent back carries the reason it was sent back;
- the list searches (request id, item code or name), filters by status and sorts on the server;
- one request reads back with its lines and state, and a draft is edited in place;
- someone who may not read material requests is refused;
- both "my entries" lists page: two pages never overlap, and has_more / total are right (the
  consumption list through the desktop's list_material_consumption, scoped to the owner as the
  phone asks for it). Neither screen has a search box, so there is no search to test."""

import frappe

from buildsuite_core.api.field_material import get_my_material_request, list_my_material_requests
from buildsuite_core.api.material_consumption import list_material_consumption, save_material_consumption
from buildsuite_core.api.procurement_docs import save_material_request
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.send_back import PREFIX
from buildsuite_core.utils.stock_entry import get_warehouse_from_project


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

		rows = list_my_material_requests(self.project)["rows"]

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
		row = list_my_material_requests(self.project)["rows"][0]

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

	def test_my_requests_page_without_overlap(self):
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		made = {self._raise([self.cement])["name"] for _ in range(3)}

		first = list_my_material_requests(self.project, start=0, page_length=2)
		second = list_my_material_requests(self.project, start=2, page_length=2)

		self.assertEqual(len(first["rows"]), 2)
		self.assertTrue(first["has_more"])
		self.assertEqual(first["total"], 3)
		self.assertEqual(len(second["rows"]), 1)
		self.assertFalse(second["has_more"])
		names = [r["name"] for r in first["rows"] + second["rows"]]
		self.assertEqual(set(names), made)
		self.assertEqual(len(names), 3)

	def test_my_requests_search_filter_and_sort_on_the_server(self):
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		first = self._raise([self.cement])["name"]
		second = self._raise([self.sand])["name"]

		def names(**kw):
			return [r["name"] for r in list_my_material_requests(self.project, **kw)["rows"]]

		self.assertEqual(names(search=f"UAT Sand {self._n}"), [second])
		self.assertEqual(names(search=f"UAT-Cement-{self._n}"), [first])
		self.assertEqual(names(search=second), [second])
		self.assertEqual(names(search="no-such-thing-xyz"), [])
		self.assertEqual(names(sort="oldest"), [first, second])
		self.assertEqual(names(), [second, first])
		self.assertEqual(set(names(status_filter="draft")), {first, second})
		self.assertEqual(names(status_filter="approved"), [])
		self.assertEqual(names(status_filter="ordered"), [])
		if frappe.get_meta("Material Request").has_field("workflow_state"):
			frappe.db.set_value("Material Request", first, "workflow_state", "Pending Approval")
			self.assertEqual(names(status_filter="pending"), [first])
			self.assertEqual(names(status_filter="draft"), [second])
			self.assertEqual(names(status_filter="rejected"), [])
		total = list_my_material_requests(self.project, search=f"UAT Sand {self._n}")["total"]
		self.assertEqual(total, 1)

	def test_one_request_reads_back_and_a_draft_is_edited_in_place(self):
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		mr = self._raise([self.cement])
		doc = get_my_material_request(mr["name"])
		self.assertEqual(
			[(i["item_code"], i["qty"], i["uom"]) for i in doc["items"]], [(self.cement, 5, "Nos")]
		)
		self.assertEqual(doc["docstatus"], 0)
		self.assertIn("workflow_state", doc)

		saved = save_material_request(
			name=mr["name"],
			project=self.project,
			schedule_date=frappe.utils.add_days(frappe.utils.nowdate(), 9),
			items=frappe.as_json(
				[
					{"item_code": self.sand, "qty": 2, "description": "fine grade"},
					{"item_code": self.cement, "qty": 1},
				]
			),
		)
		self.assertEqual(saved["name"], mr["name"])
		doc = get_my_material_request(mr["name"])
		self.assertEqual(
			[(i["item_code"], i["qty"]) for i in doc["items"]], [(self.sand, 2), (self.cement, 1)]
		)
		self.assertEqual(doc["items"][0]["description"], "fine grade")
		self.assertEqual(len(list_my_material_requests(self.project)["rows"]), 1)

	def test_estimator_may_not_open_a_request(self):
		mr = self._raise([self.cement])
		frappe.set_user(self._make_user("Estimator"))
		with self.assertRaises(frappe.PermissionError):
			get_my_material_request(mr["name"])

	def test_my_consumption_pages_and_is_mine_only(self):
		if not get_warehouse_from_project(self.project):
			self.skipTest("the test project has no store")
		frappe.db.set_value("Item", self.cement, "valuation_rate", 10)  # a draft issue is valued at save

		def issue():
			return save_material_consumption(
				project=self.project, items=frappe.as_json([{"item_code": self.cement, "qty": 1}])
			)["name"]

		other = issue()  # Administrator's
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		made = {issue() for _ in range(3)}

		def page(start):
			return list_material_consumption(
				start=start,
				page_length=2,
				project=self.project,
				filters=frappe.as_json([["owner", "=", engineer]]),
			)

		first, second = page(0), page(2)
		self.assertEqual(first["total_count"], 3)
		self.assertEqual(len(first["rows"]), 2)
		self.assertEqual(len(second["rows"]), 1)
		names = [r.name for r in first["rows"] + second["rows"]]
		self.assertEqual(set(names), made)
		self.assertNotIn(other, names)
