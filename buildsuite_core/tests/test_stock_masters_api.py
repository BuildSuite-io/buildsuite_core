# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Stock workspace's masters (api.stock_masters): warehouses and item groups, as the personas
who keep them and one who may only pick them."""

import frappe

from buildsuite_core.api import stock_masters
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

STORE_KEEPER = "Store Keeper"
FOREMAN = "Foreman / Supervisor"


class TestStockMasters(_PersonaBase):
	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _group(self, parent=None, is_group=0):
		parent = parent or frappe.db.get_value("Item Group", {"parent_item_group": ["in", ["", None]]})
		return frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": f"SM Group {self._n} {frappe.generate_hash(length=4)}",
				"parent_item_group": parent,
				"is_group": is_group,
			}
		).insert(ignore_permissions=True)

	def _item(self, group):
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"SM-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Stock master test item",
				"item_group": group,
				"stock_uom": "Nos",
			}
		).insert(ignore_permissions=True)

	# --- warehouses -------------------------------------------------------------------------------
	def test_a_company_warehouse_is_listed_renamed_and_deleted(self):
		made = stock_masters.create_warehouse(f"SM Yard {self._n}", self.company)
		self.assertFalse(frappe.db.get_value("Warehouse", made["name"], "project"))
		self.assertEqual(stock_masters.get_items_in_stock([made["name"]]), {made["name"]: 0})
		stock_masters.rename_warehouse(made["name"], f"SM Central {self._n}")
		self.assertEqual(
			frappe.db.get_value("Warehouse", made["name"], "warehouse_name"), f"SM Central {self._n}"
		)
		stock_masters.delete_warehouse(made["name"])
		self.assertFalse(frappe.db.exists("Warehouse", made["name"]))

	def test_items_in_stock_counts_what_the_warehouse_holds(self):
		made = stock_masters.create_warehouse(f"SM Held {self._n}", self.company)
		item = self._item(frappe.db.get_value("Item Group", {"is_group": 0}))
		frappe.get_doc(
			{"doctype": "Bin", "item_code": item.name, "warehouse": made["name"], "actual_qty": 5}
		).insert(ignore_permissions=True)
		self.assertEqual(stock_masters.get_items_in_stock([made["name"]]), {made["name"]: 1})

	def test_a_duplicate_name_is_refused(self):
		stock_masters.create_warehouse(f"SM Dup {self._n}", self.company)
		with self.assertRaises(frappe.ValidationError):
			stock_masters.create_warehouse(f"SM Dup {self._n}", self.company)

	def test_a_site_store_cannot_be_deleted_here(self):
		project = self._make_project(company=self.company)
		store = frappe.db.get_value("Warehouse", {"project": project.name, "is_group": 0})
		if not store:
			self.skipTest("this site makes no site store with a project")
		with self.assertRaises(frappe.ValidationError):
			stock_masters.delete_warehouse(store)

	def test_the_store_keeper_keeps_warehouses(self):
		self._as(self._make_user(STORE_KEEPER))
		made = stock_masters.create_warehouse(f"SM SK {self._n}", self.company)
		self.assertIn(made["name"], stock_masters.get_items_in_stock(frappe.as_json([made["name"]])))

	def test_the_foreman_may_not_read_warehouse_stock_or_add_one(self):
		self._as(self._make_user(FOREMAN))
		with self.assertRaises(frappe.PermissionError):
			stock_masters.get_items_in_stock(["Stores - X"])
		with self.assertRaises(frappe.PermissionError):
			stock_masters.create_warehouse(f"SM FM {self._n}", self.company)

	# --- item groups ------------------------------------------------------------------------------
	def test_the_tree_counts_the_items_in_each_group(self):
		parent = self._group(is_group=1)
		child = self._group(parent=parent.name)
		self._item(child.name)
		rows = {g.name: g for g in stock_masters.get_item_groups()}
		self.assertEqual(rows[child.name]["items"], 1)
		self.assertEqual(rows[parent.name]["items"], 0)
		self.assertTrue(rows[child.name].lft > rows[parent.name].lft)

	def test_a_rename_takes_the_items_with_it(self):
		group = self._group()
		item = self._item(group.name)
		new = f"SM Renamed {self._n}"
		res = stock_masters.update_item_group(group.name, new, group.parent_item_group, 0)
		self.assertEqual(res["name"], new)
		self.assertEqual(frappe.db.get_value("Item", item.name, "item_group"), new)

	def test_a_standard_group_is_never_changed(self):
		root = frappe.db.get_value("Item Group", {"parent_item_group": ["in", ["", None]]})
		with self.assertRaises(frappe.ValidationError):
			stock_masters.update_item_group(root, "Something else", "", 1)
		with self.assertRaises(frappe.ValidationError):
			stock_masters.delete_item_group(root)

	def test_a_group_that_holds_items_is_not_deleted(self):
		group = self._group()
		self._item(group.name)
		with self.assertRaises(frappe.ValidationError):
			stock_masters.delete_item_group(group.name)

	def test_a_group_with_groups_under_it_stays_a_parent(self):
		parent = self._group(is_group=1)
		self._group(parent=parent.name)
		with self.assertRaises(frappe.ValidationError):
			stock_masters.update_item_group(parent.name, parent.name, parent.parent_item_group, 0)

	def test_the_foreman_may_not_open_the_tree_or_add_a_group(self):
		self._as(self._make_user(FOREMAN))
		with self.assertRaises(frappe.PermissionError):
			stock_masters.get_item_groups()
		with self.assertRaises(frappe.PermissionError):
			stock_masters.create_item_group("SM nope", "All Item Groups", 0)
