# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock tile, material issue to site, in layers: what posting an issue does to the store, cancelling it
puts the stock back, a cancelled issue is amended into a linked draft, and who may do each step.

Saving, the consumption account and the date rules are in test_material_consumption_account.py and
test_field_consumption.py; these tests cover the stock movement and the cancel and amend steps."""

import json

import frappe
from frappe.utils import flt

from buildsuite_core.api.material_consumption import (
	amend_material_consumption,
	cancel_material_consumption,
	save_material_consumption,
	submit_material_consumption,
)
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.stock_entry import get_warehouse_from_project

STOCK_ENTRY = "Stock Entry"


class _IssueBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		if not frappe.get_cached_value("Company", self.company, "enable_perpetual_inventory"):
			self.skipTest("the company does not post stock to the ledger")
		self.project = self._make_project(company=self.company).name
		self.warehouse = get_warehouse_from_project(self.project)
		if not self.warehouse:
			self.skipTest("the test project has no store")
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"MCL-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": f"Site sand {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		# Opening stock: 10 in the project's store.
		frappe.get_doc(
			{
				"doctype": STOCK_ENTRY,
				"stock_entry_type": "Material Receipt",
				"purpose": "Material Receipt",
				"company": self.company,
				"project": self.project,
				"items": [
					{
						"item_code": self.item.name,
						"qty": 10,
						"basic_rate": 10,
						"t_warehouse": self.warehouse,
						"uom": "Nos",
						"conversion_factor": 1,
					}
				],
			}
		).insert(ignore_permissions=True).submit()

	def _issue(self, qty=2):
		"""A draft issue of `qty` from the project's store."""
		return save_material_consumption(
			project=self.project,
			items=json.dumps([{"item_code": self.item.name, "qty": qty}]),
		)["name"]

	def _in_store(self):
		return flt(
			frappe.db.get_value(
				"Bin", {"item_code": self.item.name, "warehouse": self.warehouse}, "actual_qty"
			)
		)

	def _user(self, role):
		email = f"uat-mcl-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestIssueStockMovement(_IssueBase):
	def test_a_draft_issue_does_not_touch_the_store(self):
		self._issue(qty=3)
		self.assertEqual(self._in_store(), 10)

	def test_posting_an_issue_takes_its_quantity_out_of_the_store(self):
		name = self._issue(qty=3)
		submit_material_consumption(name)
		self.assertEqual(self._in_store(), 7)

	def test_an_issue_of_more_than_the_store_holds_follows_the_negative_stock_setting(self):
		# Stock Settings decides this: refused when negative stock is off, and posted (leaving the
		# store below zero) when it is on. The test checks whichever the site has.
		name = self._issue(qty=11)
		if frappe.db.get_single_value("Stock Settings", "allow_negative_stock"):
			submit_material_consumption(name)
			self.assertEqual(self._in_store(), -1)
		else:
			# A refused post rolls back in a real request; a savepoint does the same here.
			frappe.db.savepoint("refused_issue")
			try:
				submit_material_consumption(name)
			except frappe.ValidationError:
				frappe.db.rollback(save_point="refused_issue")
			else:
				self.fail("an issue above the store's stock should be refused")
			self.assertEqual(self._in_store(), 10)

	def test_cancelling_a_posted_issue_puts_the_stock_back(self):
		name = self._issue(qty=4)
		submit_material_consumption(name)
		self.assertEqual(self._in_store(), 6)
		cancel_material_consumption(name)
		self.assertEqual(self._in_store(), 10)
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, name, "docstatus"), 2)


class TestIssueAmendment(_IssueBase):
	def test_only_a_cancelled_issue_can_be_amended(self):
		name = self._issue()
		self.assertRaises(frappe.ValidationError, amend_material_consumption, name)
		submit_material_consumption(name)
		self.assertRaises(frappe.ValidationError, amend_material_consumption, name)

	def test_an_amendment_is_a_linked_draft_and_the_store_is_untouched_until_posted(self):
		name = self._issue(qty=2)
		submit_material_consumption(name)
		cancel_material_consumption(name)
		self.assertEqual(self._in_store(), 10)

		fixed = amend_material_consumption(name)
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, fixed["name"], "docstatus"), 0)
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, fixed["name"], "amended_from"), name)
		self.assertEqual(self._in_store(), 10)  # a draft moves nothing

		submit_material_consumption(fixed["name"])
		self.assertEqual(self._in_store(), 8)
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, name, "docstatus"), 2)

	def test_an_issue_is_amended_only_once(self):
		name = self._issue()
		submit_material_consumption(name)
		cancel_material_consumption(name)
		amend_material_consumption(name)
		self.assertRaises(frappe.ValidationError, amend_material_consumption, name)


class TestIssueAccess(_IssueBase):
	def test_a_site_engineer_raises_an_issue_and_cancels_a_posted_one(self):
		# The mobile layer gives the Site Engineer the full Stock Entry lifecycle, cancel included.
		# Apply it here (it only raises rights), so the test does not depend on the site's state.
		from buildsuite_core.permissions.setup import setup_mobile_permissions

		setup_mobile_permissions()
		frappe.clear_cache(doctype=STOCK_ENTRY)
		self.addCleanup(frappe.clear_cache, doctype=STOCK_ENTRY)
		engineer = self._user("BuildSuite Site Engineer")
		name = self._as(
			engineer,
			save_material_consumption,
			project=self.project,
			items=json.dumps([{"item_code": self.item.name, "qty": 1}]),
		)["name"]
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, name, "docstatus"), 0)
		submit_material_consumption(name)  # posted by the admin, as the Foreman's issue would be
		self._as(engineer, cancel_material_consumption, name)
		self.assertEqual(frappe.db.get_value(STOCK_ENTRY, name, "docstatus"), 2)
