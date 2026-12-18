# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Purchase rate vs estimate, the report on the project's Reports panel: for each item bought under
a Rate Master code, the rate paid on the latest submitted order against the Rate Master's current
QS rate, with the variance between them. test_procurement.py already covers the latest-line rule
and that the dashboard KPI agrees with the report. This file covers the figures on each row, the
lines the report cannot compare, the order of rows, and who may open it."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.procurement_report import rate_check, rate_check_rows
from buildsuite_core.tests.test_project_scope import _ScopeBase

REPORT = "BuildSuite Purchase Rate vs Estimate"
OPEN_TO = (
	"Director / Owner",
	"Project Manager",
	"Estimator",
	"Quantity Surveyor",
	"Procurement Officer",
	"Accountant",
	"BuildSuite Administrator",
)
REFUSED = ("Site Engineer", "Foreman / Supervisor", "Store Keeper")


class TestPurchaseRateVsEstimate(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.supplier = self._supplier("rates")
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")

	# --- builders ------------------------------------------------------------------------
	def _item(self, rate_master=None):
		code = f"UAT-RVE-{frappe.generate_hash(length=8)}"
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": f"Item {code}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"custom_rate_master": rate_master,
			}
		).insert(ignore_permissions=True)

	def _order(self, project, item, rate, submit=True, on=None):
		due = add_days(nowdate(), 7)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project,
				"transaction_date": on or nowdate(),
				"schedule_date": due,
				"items": [
					{
						"item_code": item.name,
						"qty": 1,
						"rate": rate,
						"schedule_date": due,
						"warehouse": self.warehouse,
						"project": project,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def _rows(self, project):
		return rate_check(project=project)["rows"]

	def _row(self, project, item):
		return next(r for r in self._rows(project) if r["item"] == item.item_name)

	def _can_open(self, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", REPORT).is_permitted())
		finally:
			frappe.set_user("Administrator")

	# --- the figures on each row ---------------------------------------------------------
	def test_a_row_compares_the_paid_rate_with_the_rate_master(self):
		master = self._make_rate_master(rate=100, uom="Nos")
		item = self._item(rate_master=master.name)
		po = self._order(self.mine, item, rate=120)
		row = self._row(self.mine, item)
		self.assertEqual(row["rate"], 120)
		self.assertEqual(row["estimate"], 100)
		self.assertAlmostEqual(row["variance"], 20.0)  # (120 - 100) / 100
		self.assertEqual(row["code"], master.rate_code)
		self.assertEqual(row["unit"], "Nos")
		self.assertEqual(row["supplier"], self.supplier.name)
		self.assertEqual(row["po"], po.name)
		self.assertEqual(row["order_date"], str(po.transaction_date))

	def test_a_rate_below_the_estimate_gives_a_negative_variance(self):
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		self._order(self.mine, item, rate=80)
		self.assertAlmostEqual(self._row(self.mine, item)["variance"], -20.0)

	def test_a_zero_estimate_gives_no_variance_to_compare(self):
		master = self._make_rate_master(rate=0)
		item = self._item(rate_master=master.name)
		self._order(self.mine, item, rate=50)
		row = self._row(self.mine, item)
		self.assertEqual(row["estimate"], 0)
		self.assertIsNone(row["variance"])

	def test_rows_are_ordered_by_the_biggest_overrun_first(self):
		master = self._make_rate_master(rate=100)
		over = self._item(rate_master=master.name)
		slightly = self._item(rate_master=master.name)
		under = self._item(rate_master=master.name)
		self._order(self.mine, slightly, rate=110)  # +10%
		self._order(self.mine, under, rate=80)  # -20%
		self._order(self.mine, over, rate=150)  # +50%
		order = [r["item"] for r in self._rows(self.mine)]
		self.assertLess(order.index(over.item_name), order.index(slightly.item_name))
		self.assertLess(order.index(slightly.item_name), order.index(under.item_name))

	# --- what is left out ----------------------------------------------------------------
	def test_a_line_without_a_rate_master_code_is_counted_not_listed(self):
		loose = self._item(rate_master=None)
		self._order(self.mine, loose, rate=99)
		result = rate_check(project=self.mine)
		self.assertNotIn(loose.item_name, [r["item"] for r in result["rows"]])
		self.assertGreaterEqual(result["unlinked"], 1)

	def test_a_draft_order_is_not_compared(self):
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		self._order(self.mine, item, rate=150, submit=False)
		self.assertNotIn(item.item_name, [r["item"] for r in self._rows(self.mine)])

	def test_a_cancelled_order_is_not_compared(self):
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		po = self._order(self.mine, item, rate=150)
		po.cancel()
		self.assertNotIn(item.item_name, [r["item"] for r in self._rows(self.mine)])

	def test_another_projects_orders_are_not_listed(self):
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		self._order(self.theirs, item, rate=150)
		self.assertNotIn(item.item_name, [r["item"] for r in self._rows(self.mine)])

	def test_the_company_filter_limits_to_that_companys_orders(self):
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		self._order(self.mine, item, rate=150)
		rows, _unlinked = rate_check_rows(projects=None, company="No Such Company")
		self.assertEqual(rows, [])

	# --- who may open it ----------------------------------------------------------------
	def test_the_report_is_open_to_the_roles_its_tile_names(self):
		if not frappe.db.exists("Report", REPORT):
			self.skipTest(f"Report {REPORT!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(self._user(persona)))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(self._user(persona)))

	def test_a_refused_role_gets_no_rows_from_the_endpoint(self):
		# Expected to FAIL until the endpoint checks the report's roles, not only the project scope.
		master = self._make_rate_master(rate=100)
		item = self._item(rate_master=master.name)
		self._order(self.mine, item, rate=150)
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		try:
			with self.assertRaises(frappe.PermissionError):
				rate_check(project=self.mine)
		finally:
			frappe.set_user("Administrator")
