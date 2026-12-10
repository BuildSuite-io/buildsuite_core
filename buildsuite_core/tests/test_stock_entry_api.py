# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""api.stock_entry: the Stock workspace's Material Transfer and Material Receipt form, and the one
list of every movement, as the personas who use them."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import stock_entry as api
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.stock_entry import get_warehouse_from_project


class TestStockEntryApi(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._make_project(company=self.company)
		self.store = get_warehouse_from_project(self.project.name)
		if not self.store:
			self.skipTest("projects get no store on this site")
		self.other = frappe.db.get_value(
			"Warehouse",
			{"is_group": 0, "company": self.company, "name": ["!=", self.store], "disabled": 0},
			"name",
		)
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"SE-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Stock entry cement",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"valuation_rate": 50,
			}
		).insert(ignore_permissions=True)
		self.keeper = self._make_user("Store Keeper")
		self.site = self._make_user("Site Engineer")

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _on_hand(self, warehouse):
		return (
			frappe.db.get_value("Bin", {"item_code": self.item.name, "warehouse": warehouse}, "actual_qty")
			or 0
		)

	def _receive(self, qty=10):
		res = api.save_stock_entry(
			purpose="Material Receipt",
			to_warehouse=self.store,
			items=frappe.as_json([{"item_code": self.item.name, "qty": qty}]),
			remarks="Opening count",
		)
		return api.submit_stock_entry(res["name"])

	def test_the_store_keeper_receives_opening_stock_into_a_project_store(self):
		self._as(self.keeper)
		res = api.save_stock_entry(
			purpose="Material Receipt",
			to_warehouse=self.store,
			items=frappe.as_json([{"item_code": self.item.name, "qty": 10}]),
		)
		self.assertEqual(res["docstatus"], 0)
		self.assertEqual(self._on_hand(self.store), 0)  # a draft moves nothing
		# The company and project follow the warehouse.
		self.assertEqual(res["company"], self.company)
		self.assertEqual(res["project"], self.project.name)
		self.assertEqual(res["to_place"]["project"], self.project.name)
		api.submit_stock_entry(res["name"])
		self.assertEqual(self._on_hand(self.store), 10)

	def test_a_transfer_moves_stock_and_cancelling_reverses_it(self):
		if not self.other:
			self.skipTest("no second warehouse in the company")
		self._as(self.keeper)
		self._receive(10)
		# What the form offers to move: what is on hand at the source.
		stock = {r["item_code"]: r["available"] for r in api.get_warehouse_stock(self.store)}
		self.assertEqual(stock.get(self.item.name), 10)
		res = api.save_stock_entry(
			purpose="Material Transfer",
			from_warehouse=self.store,
			to_warehouse=self.other,
			items=frappe.as_json([{"item_code": self.item.name, "qty": 4}]),
		)
		before = self._on_hand(self.other)
		api.submit_stock_entry(res["name"])
		self.assertEqual(self._on_hand(self.store), 6)
		self.assertEqual(self._on_hand(self.other), before + 4)
		api.cancel_stock_entry(res["name"])
		self.assertEqual(self._on_hand(self.store), 10)
		copy = api.amend_stock_entry(res["name"])
		self.assertEqual(copy["amended_from"], res["name"])
		self.assertEqual(copy["docstatus"], 0)

	def test_the_form_refuses_what_cannot_move(self):
		self._as(self.keeper)
		items = frappe.as_json([{"item_code": self.item.name, "qty": 1}])
		with self.assertRaises(frappe.ValidationError):  # consumption has its own form
			api.save_stock_entry(purpose="Material Issue", to_warehouse=self.store, items=items)
		with self.assertRaises(frappe.ValidationError):
			api.save_stock_entry(
				purpose="Material Transfer", from_warehouse=self.store, to_warehouse=self.store, items=items
			)
		with self.assertRaises(frappe.ValidationError):
			api.save_stock_entry(
				purpose="Material Receipt",
				to_warehouse=self.store,
				items=items,
				posting_date=add_days(nowdate(), 2),
			)

	def test_the_site_engineer_may_not_record_a_receipt(self):
		self._as(self.site)
		with self.assertRaises(frappe.PermissionError):
			api.save_stock_entry(
				purpose="Material Receipt",
				to_warehouse=self.store,
				items=frappe.as_json([{"item_code": self.item.name, "qty": 1}]),
			)

	def test_the_list_leaves_out_what_a_role_may_not_read(self):
		self._as(self.keeper)
		receipt = self._receive(3)["name"]
		listed = {
			r["name"] for r in api.list_stock_entries(project=self.project.name, page_length=50)["rows"]
		}
		self.assertIn(receipt, listed)
		only = api.list_stock_entries(purpose="Material Receipt", search=self.item.name)["rows"]
		self.assertEqual([r["name"] for r in only], [receipt])
		self.assertEqual(only[0]["items"][0]["qty"], 3)
		# The Site Engineer reads issues and transfers, not receipts.
		frappe.set_user(self.site)
		listed = {
			r["name"] for r in api.list_stock_entries(project=self.project.name, page_length=50)["rows"]
		}
		self.assertNotIn(receipt, listed)
		with self.assertRaises(frappe.PermissionError):
			api.get_stock_entry(receipt)

	def test_warehouse_options_name_each_site_stores_project(self):
		self._as(self.keeper)
		rows = {r["name"]: r for r in api.warehouse_options()}
		self.assertIn(self.store, rows)
		self.assertEqual(rows[self.store]["project"], self.project.name)
		self.assertEqual(rows[self.store]["project_name"], self.project.project_name)
