# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock tile, the Item master, in layers: what an item needs, and who may add, change or remove one.

The item's rate-master link is in test_item.py and the who-reads-what matrix in test_stock_permissions.py.
These tests cover the rules on an item and the add, edit and delete rights per persona."""

import frappe

from buildsuite_core.tests.base import BuildSuiteTestCase


class _ItemBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name")

	def _item_doc(self, label="Cement", **overrides):
		values = {
			"doctype": "Item",
			"item_code": f"UAT-IT-{self._n}-{frappe.generate_hash(length=5)}",
			"item_name": label,
			"item_group": self.item_group,
			"stock_uom": "Nos",
			"is_stock_item": 1,
		}
		values.update(overrides)
		return values

	def _user(self, role):
		email = f"uat-item-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


# --- Layer 1: what an item needs ----------------------------------------------------------------


class TestItemRules(_ItemBase):
	def test_an_item_needs_a_stock_unit(self):
		values = self._item_doc(stock_uom="")
		self.assertRaises(frappe.ValidationError, frappe.get_doc(values).insert)

	def test_an_item_code_is_unique(self):
		values = self._item_doc()
		frappe.get_doc(values).insert(ignore_permissions=True)
		self.assertRaises(frappe.DuplicateEntryError, frappe.get_doc(values).insert, ignore_permissions=True)


# --- Layer 2: who may add, change or remove an item ------------------------------------------------


class TestItemAccess(_ItemBase):
	def test_a_store_keeper_adds_and_edits_an_item_but_cannot_delete_it(self):
		keeper = self._user("BuildSuite Store Keeper")
		item = self._as(keeper, lambda: frappe.get_doc(self._item_doc("Sand")).insert().name)
		self.assertEqual(frappe.db.get_value("Item", item, "item_name"), "Sand")

		def _edit_and_delete():
			doc = frappe.get_doc("Item", item)
			doc.item_name = "Sand (washed)"
			doc.save()
			frappe.delete_doc("Item", item)

		self.assertRaises(frappe.PermissionError, self._as, keeper, _edit_and_delete)
		self.assertTrue(frappe.db.exists("Item", item))

	def test_a_site_engineer_reads_items_but_cannot_add_one(self):
		engineer = self._user("BuildSuite Site Engineer")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			engineer,
			lambda: frappe.get_doc(self._item_doc("Bricks")).insert(),
		)

	def test_a_foreman_cannot_add_an_item(self):
		foreman = self._user("BuildSuite Foreman")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			foreman,
			lambda: frappe.get_doc(self._item_doc("Paint")).insert(),
		)

	def test_a_procurement_officer_removes_an_unused_item(self):
		officer = self._user("BuildSuite Procurement Officer")
		item = frappe.get_doc(self._item_doc("Old Tile")).insert(ignore_permissions=True).name
		self._as(officer, frappe.delete_doc, "Item", item)
		self.assertFalse(frappe.db.exists("Item", item))
