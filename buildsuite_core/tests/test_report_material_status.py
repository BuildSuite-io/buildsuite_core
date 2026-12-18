# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Material Status, the Site Execution report: per item on one project, ordered (from submitted
purchase orders), received (from submitted purchase receipts), consumed (from submitted material
issues) and at site, with a delivery flag. The project's team sees its own project only, and
only the roles the tile names may open the report."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.buildsuite_core.report.material_status import material_status
from buildsuite_core.tests.test_project_scope import _ScopeBase

REPORT = "Material Status"
OPEN_TO = (
	"Director / Owner",
	"Project Manager",
	"Site Engineer",
	"Foreman / Supervisor",
	"BuildSuite Administrator",
)
REFUSED = ("Quantity Surveyor", "Store Keeper", "Procurement Officer", "Accountant")


class TestMaterialStatus(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()
		self.supplier = self._supplier("material")
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		self.item_a = self._item()  # 10 ordered, 4 received, 1 issued to site
		self.item_b = self._item()  # 5 ordered, nothing received, 2 days late
		self.item_c = self._item()  # 3 ordered, all received, 3 days late but delivered

	# --- builders ------------------------------------------------------------------------
	def _po(self, project, lines, schedule_in_days):
		schedule = add_days(self.today, schedule_in_days)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project,
				"transaction_date": add_days(self.today, -10),
				"schedule_date": schedule,
				"items": [
					{
						"item_code": code,
						"qty": qty,
						"rate": 100,
						"schedule_date": schedule,
						"warehouse": self.warehouse,
						"project": project,
					}
					for code, qty in lines
				],
			}
		).insert(ignore_permissions=True)
		po.submit()
		return po

	def _receive(self, po, qty):
		"""A receipt against a single-item order, for the given quantity (ERPNext's own helper
		copies the order, so the quantity is set afterwards)."""
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		pr = make_purchase_receipt(po.name)
		pr.project = po.project
		pr.items[0].qty = qty
		pr.insert(ignore_permissions=True)
		pr.submit()
		return pr

	def _issue(self, project, item_code, qty):
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Issue",
				"purpose": "Material Issue",
				"company": self.company,
				"project": project,
				"items": [{"item_code": item_code, "qty": qty, "s_warehouse": self.warehouse}],
			}
		).insert(ignore_permissions=True)
		se.submit()
		return se

	def _run(self, filters):
		columns, data = material_status.execute(dict(filters))
		self.assertEqual(
			tuple(c["label"] for c in columns),
			("Item", "UOM", "Ordered", "Received", "Consumed", "At Site", "Flag"),
		)
		return data

	def _row(self, data, item_code):
		return next(r for r in data if r["item_code"] == item_code)

	def _can_open(self, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", REPORT).is_permitted())
		finally:
			frappe.set_user("Administrator")

	# --- the figures ---------------------------------------------------------------------
	def test_without_a_project_there_are_no_rows(self):
		columns, data = material_status.execute({})
		self.assertEqual(data, [])
		self.assertEqual(len(columns), 7)

	def test_ordered_received_consumed_and_at_site_per_item(self):
		po_a = self._po(self.mine, [(self.item_a, 10)], schedule_in_days=7)
		self._receive(po_a, 4)
		self._issue(self.mine, self.item_a, 1)
		row = self._row(self._run({"project": self.mine}), self.item_a)
		self.assertEqual(row["uom"], "Nos")
		self.assertEqual(row["ordered"], 10)
		self.assertEqual(row["received"], 4)
		self.assertEqual(row["consumed"], 1)
		self.assertEqual(row["at_site"], 3)  # received minus consumed
		self.assertEqual(row["flag"], "6 pending")  # ordered minus received

	def test_a_late_order_that_is_not_delivered_is_flagged_overdue(self):
		self._po(self.mine, [(self.item_b, 5)], schedule_in_days=-2)
		row = self._row(self._run({"project": self.mine}), self.item_b)
		self.assertEqual(row["ordered"], 5)
		self.assertEqual(row["received"], 0)
		self.assertEqual(row["flag"], "Delivery overdue 2d")

	def test_a_late_order_that_is_fully_delivered_is_not_flagged(self):
		po_c = self._po(self.mine, [(self.item_c, 3)], schedule_in_days=-3)
		self._receive(po_c, 3)
		row = self._row(self._run({"project": self.mine}), self.item_c)
		self.assertEqual(row["received"], 3)
		self.assertEqual(row["flag"], "—")

	def test_a_late_part_delivery_is_flagged_overdue_not_pending(self):
		"""Overdue beats pending: a late item with stock still to come shows the overdue flag."""
		po_b = self._po(self.mine, [(self.item_b, 5)], schedule_in_days=-2)
		self._receive(po_b, 2)
		row = self._row(self._run({"project": self.mine}), self.item_b)
		self.assertEqual(row["received"], 2)
		self.assertEqual(row["flag"], "Delivery overdue 2d")

	def test_quantities_are_only_counted_on_this_project(self):
		self._po(self.mine, [(self.item_a, 10)], schedule_in_days=7)
		self._po(self.theirs, [(self.item_a, 100)], schedule_in_days=7)
		row = self._row(self._run({"project": self.mine}), self.item_a)
		self.assertEqual(row["ordered"], 10)

	def test_a_draft_purchase_order_is_not_counted(self):
		frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": self.mine,
				"transaction_date": add_days(self.today, -10),
				"schedule_date": add_days(self.today, 7),
				"items": [
					{
						"item_code": self.item_a,
						"qty": 9,
						"rate": 100,
						"schedule_date": add_days(self.today, 7),
						"warehouse": self.warehouse,
						"project": self.mine,
					}
				],
			}
		).insert(ignore_permissions=True)
		data = self._run({"project": self.mine})
		self.assertNotIn(self.item_a, [r["item_code"] for r in data])

	def test_the_late_only_filter_keeps_only_the_overdue_items(self):
		self._po(self.mine, [(self.item_a, 10)], schedule_in_days=7)
		self._po(self.mine, [(self.item_b, 5)], schedule_in_days=-2)
		data = self._run({"project": self.mine, "late_only": 1})
		self.assertEqual([r["item_code"] for r in data], [self.item_b])

	def test_the_not_fully_delivered_filter_drops_finished_items(self):
		self._po(self.mine, [(self.item_a, 10)], schedule_in_days=7)
		po_c = self._po(self.mine, [(self.item_c, 3)], schedule_in_days=-3)
		self._receive(po_c, 3)
		data = self._run({"project": self.mine, "not_fully_delivered": 1})
		codes = {r["item_code"] for r in data}
		self.assertIn(self.item_a, codes)
		self.assertNotIn(self.item_c, codes)

	def test_quantities_are_shown_whole_or_to_two_places(self):
		self.assertEqual(material_status._qty(1234), "1,234")
		self.assertEqual(material_status._qty(2.5), "2.50")
		self.assertEqual(material_status._qty(0), "0")

	# --- who may see it -----------------------------------------------------------------
	def test_a_team_member_sees_their_project(self):
		self._po(self.mine, [(self.item_a, 10)], schedule_in_days=7)
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		try:
			data = material_status.execute({"project": self.mine})[1]
		finally:
			frappe.set_user("Administrator")
		self.assertIn(self.item_a, [r["item_code"] for r in data])

	def test_a_site_engineer_off_the_team_is_refused_the_project(self):
		engineer = self._user("Site Engineer")
		frappe.set_user(engineer)
		try:
			with self.assertRaises(frappe.PermissionError):
				material_status.execute({"project": self.mine})
		finally:
			frappe.set_user("Administrator")

	def test_the_report_is_open_to_the_roles_its_tile_names(self):
		if not frappe.db.exists("Report", REPORT):
			self.skipTest(f"Report {REPORT!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(self._user(persona)))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(self._user(persona)))
