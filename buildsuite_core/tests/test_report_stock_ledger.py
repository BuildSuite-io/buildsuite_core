# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock Ledger, the Stock workspace report: which movements it lists for each filter. The project
filter follows the project's own stores, the warehouse filter must sit inside the chosen project,
the item filter narrows to one item, and a cancelled movement is left out. test_stock_reports.py
already covers the running balance, the links, the In / Out totals, the purpose filter, paging,
and that an Estimator is refused. Who may open the report is covered by test_stock_permissions.py."""

import frappe

from buildsuite_core.api import stock_ledger
from buildsuite_core.tests.test_project_scope import _ScopeBase


class TestStockLedgerFilters(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.warehouses = frappe.get_all(
			"Warehouse", filters={"company": self.company, "is_group": 0}, pluck="name", limit=2
		)
		if len(self.warehouses) < 2:
			self.skipTest("this site's company needs two warehouses")
		self.item = self._stock_item()
		self.other_item = self._stock_item()
		# The first store belongs to the project "mine"; the second store is not tied to any project.
		frappe.db.set_value("Warehouse", self.warehouses[0], "project", self.mine)
		self.receipt = self._entry(self.mine, "Material Receipt", self.item, self.warehouses[0], qty=5)
		self.issue = self._entry(self.mine, "Material Issue", self.item, self.warehouses[0], qty=2)

	# --- builders ------------------------------------------------------------------------
	def _stock_item(self):
		code = f"UAT-SL-{frappe.generate_hash(length=8)}"
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": f"Ledger {code}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)

	def _entry(self, project, purpose, item, warehouse, qty):
		line = {"item_code": item.name, "uom": "Nos", "conversion_factor": 1, "qty": qty, "basic_rate": 10}
		if purpose == "Material Receipt":
			line["t_warehouse"] = warehouse
		else:
			line["s_warehouse"] = warehouse
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": purpose,
				"purpose": purpose,
				"company": self.company,
				"project": project,
				"items": [line],
			}
		).insert(ignore_permissions=True)
		se.submit()
		return se

	def _vouchers(self, **filters):
		return {r["voucher_no"] for r in stock_ledger.get_ledger(**filters)["rows"]}

	# --- the figures ---------------------------------------------------------------------
	def test_the_project_filter_keeps_the_movements_in_its_own_stores(self):
		found = self._vouchers(project=self.mine, item=self.item.name)
		self.assertEqual(found, {self.receipt.name, self.issue.name})

	def test_another_project_with_no_stores_sees_none_of_these_movements(self):
		self.assertEqual(self._vouchers(project=self.theirs, item=self.item.name), set())

	def test_a_warehouse_outside_the_project_gives_nothing(self):
		found = self._vouchers(project=self.mine, warehouse=self.warehouses[1], item=self.item.name)
		self.assertEqual(found, set())

	def test_the_warehouse_filter_narrows_to_that_store(self):
		found = self._vouchers(warehouse=self.warehouses[0], item=self.item.name)
		self.assertEqual(found, {self.receipt.name, self.issue.name})
		self.assertEqual(self._vouchers(warehouse=self.warehouses[1], item=self.item.name), set())

	def test_the_item_filter_keeps_only_that_item(self):
		self.assertEqual(self._vouchers(project=self.mine, item=self.other_item.name), set())

	def test_a_cancelled_movement_is_left_out(self):
		self.issue.cancel()
		found = self._vouchers(project=self.mine, item=self.item.name)
		self.assertEqual(found, {self.receipt.name})
