# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A Purchase Order's Taxes and Charges: a new order starts with the company's default Purchase
Taxes and Charges Template, the form's rows replace them, and an empty list clears them."""

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api.procurement_docs import po_tax_defaults, save_purchase_order
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestPoTaxes(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		project = self._make_project()
		self.project = project.name
		self.company = frappe.db.get_value("Project", self.project, "company")
		self.supplier = (
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": f"Tax Supplier {self._n}",
					"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
					"supplier_type": "Company",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.item = (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"TAX-ITEM-{self._n}-{frappe.generate_hash(length=4)}",
					"item_name": "Tax Item",
					"item_group": frappe.db.get_value("Item Group", {}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.vat = self._tax_account("PO Test VAT")
		self.levy = self._tax_account("PO Test Levy")
		self.template = self._template(f"PO Test 10% {self._n}", self.vat, 10, is_default=1)

	def _tax_account(self, name):
		parent = frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 1, "root_type": "Liability"}, "name"
		)
		abbr = frappe.get_cached_value("Company", self.company, "abbr")
		existing = frappe.db.exists("Account", f"{name} - {abbr}")
		if existing:
			return existing
		return (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": name,
					"company": self.company,
					"parent_account": parent,
					"account_type": "Tax",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _template(self, title, account, rate, is_default=0):
		return (
			frappe.get_doc(
				{
					"doctype": "Purchase Taxes and Charges Template",
					"title": title,
					"company": self.company,
					"is_default": is_default,
					"taxes": [
						{
							"charge_type": "On Net Total",
							"account_head": account,
							"description": "VAT",
							"rate": rate,
						}
					],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _save(self, **kw):
		return save_purchase_order(
			supplier=self.supplier,
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json([{"item_code": self.item, "qty": 2, "rate": 100}]),
			**kw,
		)

	def test_a_new_order_starts_with_the_company_default_template(self):
		po = self._save()
		self.assertEqual(po["taxes_and_charges"], self.template)
		self.assertEqual([t["account_head"] for t in po["taxes"]], [self.vat])
		self.assertEqual(flt(po["total_taxes_and_charges"]), 20)
		self.assertEqual(flt(po["grand_total"]), 220)

		defaults = po_tax_defaults(self.project)
		# The form scopes its template and tax account pickers to this: the project's company.
		self.assertEqual(defaults["company"], self.company)
		self.assertEqual(defaults["taxes_and_charges"], self.template)
		self.assertEqual(defaults["taxes"][0]["rate"], 10)

	def test_the_form_rows_replace_the_taxes_and_an_empty_list_clears_them(self):
		po = self._save()
		rows = [
			{"charge_type": "On Net Total", "account_head": self.vat, "rate": 5},
			{"charge_type": "Actual", "account_head": self.levy, "tax_amount": 7},
			{"charge_type": "On Net Total", "account_head": "", "rate": 50},  # no account: skipped
		]
		po = self._save(name=po["name"], taxes_and_charges="", taxes=frappe.as_json(rows))
		self.assertFalse(po["taxes_and_charges"])
		self.assertEqual([t["account_head"] for t in po["taxes"]], [self.vat, self.levy])
		self.assertEqual(flt(po["total_taxes_and_charges"]), 17)

		# Saving without taxes keeps them; an empty list clears them.
		po = self._save(name=po["name"])
		self.assertEqual(flt(po["total_taxes_and_charges"]), 17)
		po = self._save(name=po["name"], taxes="[]")
		self.assertEqual(po["taxes"], [])
		self.assertEqual(flt(po["grand_total"]), 200)

	def test_a_template_of_another_company_is_refused(self):
		other = frappe.db.get_value(
			"Purchase Taxes and Charges Template", {"company": ["!=", self.company]}, "name"
		)
		if not other:
			self.skipTest("no template of another company on this site")
		with self.assertRaises(frappe.ValidationError):
			self._save(taxes_and_charges=other, taxes="[]")
		with self.assertRaises(frappe.ValidationError):
			po_tax_defaults(self.project, other)
