# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Stock Ledger and Stock Dashboard (api.stock_ledger, api.stock_dashboard), as the personas who
open them: the Store Keeper reads the ledger with the balance after each move and sees dashboard
figures that equal the lists they open; an Estimator is refused both."""

import frappe
from frappe.permissions import add_permission

from buildsuite_core.api import stock_dashboard, stock_ledger
from buildsuite_core.report_access import ROUTE_TO_REPORT
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

STORE = "Store Keeper"
ESTIMATOR = "Estimator"
SLE = "Stock Ledger Entry"


class TestStockReports(_PersonaBase):
	def setUp(self):
		# Runs after the rollback below (cleanups are LIFO), so no permission rule cached from this
		# test outlives it.
		self.addCleanup(frappe.clear_cache, doctype=SLE)
		super().setUp()
		# The Store Keeper reads the ledger (permissions/setup.py); give a site that has not run the
		# matrix yet the rule, for this test only.
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": SLE, "role": "BuildSuite Store Keeper", "read": 1}
		):
			add_permission(SLE, "BuildSuite Store Keeper", 0, "read")
			frappe.clear_cache(doctype=SLE)
		self.store = self._make_user(STORE)
		self.estimator = self._make_user(ESTIMATOR)
		self.warehouses = frappe.get_all(
			"Warehouse", filters={"company": self.company, "is_group": 0}, pluck="name", limit=2
		)
		if len(self.warehouses) < 2:
			self.skipTest("this site's company needs two warehouses")
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"SL-{self._n}",
				"item_name": f"Ledger cement {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		self.project = self._make_project(company=self.company)
		wh = self.warehouses[0]
		self.receipt = self._entry("Material Receipt", [{"t_warehouse": wh, "qty": 5, "basic_rate": 10}])
		self.receipt.submit()
		self.issue = self._entry("Material Issue", [{"s_warehouse": wh, "qty": 2}])
		self.issue.submit()
		self.draft_transfer = self._entry(
			"Material Transfer", [{"s_warehouse": wh, "t_warehouse": self.warehouses[1], "qty": 1}]
		)

	def _entry(self, purpose, lines):
		return frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": purpose,
				"purpose": purpose,
				"company": self.company,
				"project": self.project.name,
				"items": [
					{"item_code": self.item.name, "uom": "Nos", "conversion_factor": 1, **ln} for ln in lines
				],
			}
		).insert(ignore_permissions=True)

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	# --- ledger -----------------------------------------------------------------------------------
	def test_the_store_keeper_reads_each_move_with_the_balance_after_it(self):
		self._as(self.store)
		res = stock_ledger.get_ledger(item=self.item.name, warehouse=self.warehouses[0])
		self.assertEqual(res["total"], 2)
		issue, receipt = res["rows"]  # newest first
		self.assertEqual((issue["out_qty"], issue["balance"]), (2, 3))
		self.assertEqual((receipt["in_qty"], receipt["balance"]), (5, 5))
		self.assertEqual(issue["to"], f"/stock/material-issue/{self.issue.name}")
		self.assertEqual(receipt["to"], f"/stock/stock-entries/{self.receipt.name}")
		# One item in one place: the In / Out totals are shown.
		self.assertEqual(res["totals"], {"in_qty": 5, "out_qty": 2})
		# The purpose filter keeps only that kind of movement.
		only = stock_ledger.get_ledger(item=self.item.name, purpose="Material Receipt")
		self.assertEqual([r["voucher_no"] for r in only["rows"]], [self.receipt.name])

	def test_the_ledger_is_paged_on_the_server(self):
		self._as(self.store)
		res = stock_ledger.get_ledger(item=self.item.name, page_length=1)
		self.assertEqual((res["total"], len(res["rows"])), (2, 1))
		older = stock_ledger.get_ledger(item=self.item.name, page_length=1, start=1)
		self.assertEqual(older["rows"][0]["voucher_no"], self.receipt.name)

	def test_an_estimator_is_refused_the_ledger(self):
		self._as(self.estimator)
		with self.assertRaises(frappe.PermissionError):
			stock_ledger.get_ledger()

	# --- dashboard --------------------------------------------------------------------------------
	def test_each_dashboard_figure_is_the_count_of_the_list_it_opens(self):
		self._as(self.store)
		res = stock_dashboard.get_dashboard()
		for key, filters in res["filters"].items():
			with self.subTest(key=key):
				listed = len(
					frappe.get_list("Stock Entry", filters=filters, pluck="name", limit_page_length=0)
				)
				self.assertEqual(res[key], listed)
		self.assertGreaterEqual(res["draft_transfers"], 1)
		self.assertGreaterEqual(res["entries_this_week"], 2)
		recent = {r["name"]: r for r in res["recent"]}
		self.assertEqual(recent[self.draft_transfer.name]["status"], "Draft")
		self.assertEqual(recent[self.issue.name]["to"], f"/stock/material-issue/{self.issue.name}")

	def test_an_estimator_is_refused_the_dashboard(self):
		if stock_dashboard.ROUTE not in ROUTE_TO_REPORT:
			self.skipTest("the Stock Dashboard report anchor is not defined yet")
		self._as(self.estimator)
		with self.assertRaises(frappe.PermissionError):
			stock_dashboard.get_dashboard()
