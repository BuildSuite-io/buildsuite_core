# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field deliveries (api.field_deliveries), as the personas who use them:

- the project's open purchase orders are the ones the project home's Deliveries tile counts (an
  order on hold, a draft and another project's order are left out), earliest expected first;
- the site team (who record receipts but do not read purchase orders on the desk) see and confirm
  their project's deliveries: the receipt is built like the desk's and is theirs, and once posted
  the order leaves the list; someone off the project's team, or who may not record receipts, is
  refused;
- something that arrived without a purchase order becomes a draft Purchase Receipt on the project,
  for the office; a persona who may only read receipts is refused;
- the pickers for that form search suppliers and items with the person's own access."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.field import get_project
from buildsuite_core.api.field_deliveries import (
	capture_unmatched_delivery,
	confirm_delivery,
	count_open_deliveries,
	get_deliveries,
	get_delivery,
	search_delivery_masters,
)
from buildsuite_core.api.procurement_docs import submit_purchase_receipt
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class _DeliveryData(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Field Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-FIELD-{self._n}",
				"item_name": f"UAT Field Cement {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		self.project = self._make_project(company=self.company)

	def _make_project(self, status="Ongoing", parent=None, company=None):
		# Each project of a test needs its own name.
		self._n = frappe.generate_hash(length=6)
		return super()._make_project(status=status, parent=parent, company=company)

	def _po(self, project=None, days=7, submit=True, qty=10):
		due = add_days(nowdate(), days)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project or self.project.name,
				"schedule_date": due,
				"items": [
					{
						"item_code": self.item.name,
						"qty": qty,
						"rate": 100,
						"schedule_date": due,
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def _pm(self):
		pm = self._make_user("Project Manager")
		frappe.db.set_value("Project", self.project.name, "project_manager", pm)
		return pm

	def _on_team(self, persona):
		user = self._make_user(persona)
		doc = frappe.get_doc("Project", self.project.name)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)
		return user


class TestFieldDeliveries(_DeliveryData):
	def test_open_orders_match_the_project_tile(self):
		later = self._po(days=9)
		sooner = self._po(days=2)
		held = self._po()
		held.update_status("On Hold")
		self._po(submit=False)  # a draft is not on its way
		self._po(project=self._make_project(company=self.company).name)  # another project's
		pm = self._pm()

		frappe.set_user(pm)
		out = get_deliveries(self.project.name)
		names = [o["name"] for o in out["rows"]]
		self.assertEqual(names, [sooner.name, later.name])
		self.assertEqual(len(names), get_project(self.project.name)["tiles"]["deliveries"])
		self.assertEqual(len(names), count_open_deliveries(self.project.name))
		first = out["rows"][0]
		self.assertEqual(first["item_count"], 1)
		self.assertEqual(first["first_item"], self.item.item_name)
		self.assertEqual(first["per_received"], 0)

	def test_the_open_orders_come_a_page_at_a_time(self):
		"""Pages do not overlap, has_more and total are right, and an order with no expected date
		comes after every dated one, across the page boundary."""
		dated = [self._po(days=d) for d in (3, 1, 2)]
		undated = self._po(days=9)
		frappe.db.set_value("Purchase Order", undated.name, "schedule_date", None)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)

		seen = []
		for start in range(4):
			page = get_deliveries(self.project.name, start=start, page_length=1)
			self.assertEqual(page["total"], 4)
			self.assertEqual(page["has_more"], start < 3)
			self.assertEqual(len(page["rows"]), 1)
			seen += [o["name"] for o in page["rows"]]
		self.assertEqual(seen, [dated[1].name, dated[2].name, dated[0].name, undated.name])
		self.assertEqual(count_open_deliveries(self.project.name), 4)
		page = get_deliveries(self.project.name, start=2, page_length=20)
		self.assertEqual([o["name"] for o in page["rows"]], seen[2:])
		self.assertFalse(page["has_more"])

	def test_a_capped_typeahead_says_there_is_more(self):
		frappe.set_user(self._make_user("Foreman / Supervisor"))
		tag = frappe.generate_hash(length=8)
		for i in range(11):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"UAT-TA-{tag}-{i:02d}",
					"item_name": f"Typeahead {tag} {i:02d}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
				}
			).insert(ignore_permissions=True)
		hits = search_delivery_masters("Item", tag)
		self.assertEqual(len(hits["rows"]), 10)
		self.assertTrue(hits["has_more"])
		# Typing more narrows to the one past the cap.
		hits = search_delivery_masters("Item", f"{tag} 10")
		self.assertEqual([r["value"] for r in hits["rows"]], [f"UAT-TA-{tag}-10"])
		self.assertFalse(hits["has_more"])

	def test_the_site_team_sees_their_projects_open_orders(self):
		sooner, later = self._po(days=2), self._po(days=9)
		self._po(submit=False)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		self.assertFalse(frappe.has_permission("Purchase Order", "read"))
		names = [o["name"] for o in get_deliveries(self.project.name)["rows"]]
		self.assertEqual(names, [sooner.name, later.name])
		self.assertEqual(count_open_deliveries(self.project.name), 2)

	def test_the_site_team_confirms_a_delivery_as_themselves(self):
		po = self._po(qty=4)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		order = get_delivery(po.name)
		self.assertFalse(order["blocked"])
		self.assertNotIn("grand_total", order)
		line = order["items"][0]
		self.assertEqual((line["qty"], line["received_qty"], line["remaining"]), (4, 0, 4))

		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 3, "purchase_order_item": line["name"]}]
			),
		)
		self.assertEqual(frappe.session.user, engineer)  # the elevation was left
		doc = frappe.get_doc("Purchase Receipt", pr["name"])
		self.assertEqual(doc.owner, engineer)
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(doc.project, self.project.name)
		self.assertEqual(doc.items[0].purchase_order, po.name)
		self.assertEqual(doc.items[0].qty, 3)
		# A draft does not count as delivered; once posted, the rest is still to come.
		self.assertIn(po.name, [o["name"] for o in get_deliveries(self.project.name)["rows"]])
		submit_purchase_receipt(pr["name"])
		self.assertEqual(get_delivery(po.name)["items"][0]["remaining"], 1)

		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 1, "purchase_order_item": line["name"]}]
			),
		)
		submit_purchase_receipt(pr["name"])
		self.assertNotIn(po.name, [o["name"] for o in get_deliveries(self.project.name)["rows"]])

	def test_a_site_engineer_off_the_team_is_refused(self):
		po = self._po()
		frappe.set_user(self._make_user("Site Engineer"))
		self.assertIsNone(count_open_deliveries(self.project.name))
		with self.assertRaises(frappe.PermissionError):
			get_deliveries(self.project.name)
		with self.assertRaises(frappe.PermissionError):
			get_delivery(po.name)
		with self.assertRaises(frappe.PermissionError):
			confirm_delivery(po.name, frappe.as_json([{"item_code": self.item.name, "received_qty": 1}]))

	def test_someone_who_may_not_record_receipts_is_refused(self):
		po = self._po()
		frappe.set_user(self._on_team("Estimator"))
		self.assertFalse(frappe.has_permission("Purchase Receipt", "create"))
		self.assertIsNone(count_open_deliveries(self.project.name))
		with self.assertRaises(frappe.PermissionError):
			get_delivery(po.name)
		with self.assertRaises(frappe.PermissionError):
			confirm_delivery(po.name, frappe.as_json([{"item_code": self.item.name, "received_qty": 1}]))

	def test_unmatched_delivery_is_a_draft_receipt_on_the_project(self):
		pm = self._pm()
		frappe.set_user(pm)
		out = capture_unmatched_delivery(
			self.project.name,
			self.supplier.name,
			frappe.as_json(
				[{"item_code": self.item.name, "qty": 3}, {"item_code": self.item.name, "qty": 0}]
			),
		)
		pr = frappe.get_doc("Purchase Receipt", out["name"])
		self.assertEqual(pr.docstatus, 0)
		self.assertEqual(pr.supplier, self.supplier.name)
		self.assertEqual(pr.project, self.project.name)
		self.assertEqual(pr.company, self.project.company or self.company)
		self.assertEqual(len(pr.items), 1)
		self.assertEqual(pr.items[0].qty, 3)
		self.assertFalse(pr.items[0].purchase_order)
		self.assertEqual(pr.owner, pm)

	def test_unmatched_delivery_needs_a_supplier_and_an_item(self):
		frappe.set_user(self._pm())
		with self.assertRaises(frappe.ValidationError):
			capture_unmatched_delivery(
				self.project.name, "", frappe.as_json([{"item_code": self.item.name, "qty": 1}])
			)
		with self.assertRaises(frappe.ValidationError):
			capture_unmatched_delivery(self.project.name, self.supplier.name, "[]")

	def test_a_reader_of_receipts_may_not_capture_one(self):
		director = self._make_user("Director / Owner")
		frappe.set_user(director)
		with self.assertRaises(frappe.PermissionError):
			capture_unmatched_delivery(
				self.project.name,
				self.supplier.name,
				frappe.as_json([{"item_code": self.item.name, "qty": 1}]),
			)

	def test_pickers_search_suppliers_and_items(self):
		frappe.set_user(self._make_user("Foreman / Supervisor"))
		items = search_delivery_masters("Item", f"Field Cement {self.item.name[-6:]}")
		self.assertIn(self.item.name, [r["value"] for r in items["rows"]])
		self.assertFalse(items["has_more"])
		suppliers = search_delivery_masters("Supplier", self.supplier.supplier_name)
		self.assertIn(self.supplier.name, [r["value"] for r in suppliers["rows"]])
		with self.assertRaises(frappe.PermissionError):
			search_delivery_masters("User", "a")
