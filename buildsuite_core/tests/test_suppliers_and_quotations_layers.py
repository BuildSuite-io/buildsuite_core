# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Procurement workspace, Suppliers and Supplier Quotations tiles, in layers: the rules for a supplier
record, the quotation's submit and cancel rules, and who may add, change or remove them.

Purchase orders raised from a quotation and the RFQ itself are covered in test_rfq.py and
test_procurement.py; these tests cover the rest of the two tiles."""

import json

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import rfq as rfq_api
from buildsuite_core.api import suppliers as sup_api
from buildsuite_core.api.procurement_docs import save_purchase_order
from buildsuite_core.tests.base import BuildSuiteTestCase

SQ = "Supplier Quotation"


class _Base(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-SQ-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "UAT Quote Item",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)

	def _supplier(self, label="Sup"):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"{label} {self._n} {frappe.generate_hash(length=5)}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)

	def _quotation(self, rate=100, submit=False):
		supplier = self._supplier("Quoter")
		out = rfq_api.save_supplier_quotation(
			supplier=supplier.name,
			project=self.project,
			transaction_date=nowdate(),
			valid_till=add_days(nowdate(), 30),
			items=json.dumps([{"item_code": self.item.name, "qty": 5, "rate": rate}]),
		)
		if submit:
			frappe.get_doc(SQ, out["name"]).submit()
		return out["name"]

	def _user(self, role):
		email = f"uat-sq-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Suppliers: the rules for a supplier record --------------------------------------------------


class TestSupplierRules(_Base):
	def test_a_supplier_needs_a_name(self):
		self.assertRaises(frappe.ValidationError, sup_api.create_supplier, supplier_name="   ")

	def test_an_unknown_supplier_type_falls_back_to_company(self):
		out = sup_api.create_supplier(supplier_name=f"Type Test {self._n}", supplier_type="Nonsense")
		self.assertEqual(frappe.db.get_value("Supplier", out["name"], "supplier_type"), "Company")

	def test_two_suppliers_cannot_share_a_name(self):
		name = f"Twin Supplier {self._n}"
		sup_api.create_supplier(supplier_name=name)
		self.assertRaises(frappe.ValidationError, sup_api.create_supplier, supplier_name=name)

	def test_the_gstin_is_trimmed_and_a_blank_one_is_stored_empty(self):
		with_tax = sup_api.create_supplier(supplier_name=f"Tax {self._n}", gstin="  29ABCDE1234F1Z5 ")
		blank = sup_api.create_supplier(supplier_name=f"NoTax {self._n}", gstin="   ")
		self.assertEqual(frappe.db.get_value("Supplier", with_tax["name"], "tax_id"), "29ABCDE1234F1Z5")
		self.assertFalse(frappe.db.get_value("Supplier", blank["name"], "tax_id"))

	def test_a_rename_to_an_existing_name_is_refused(self):
		a = sup_api.create_supplier(supplier_name=f"Rename A {self._n}")
		b = sup_api.create_supplier(supplier_name=f"Rename B {self._n}")
		self.assertRaises(
			frappe.ValidationError, sup_api.update_supplier, name=b["name"], new_name=a["supplier_name"]
		)

	def test_a_subcontractor_is_not_edited_here(self):
		sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub Here {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)
		self.assertRaises(frappe.ValidationError, sup_api.update_supplier, name=sub.name, gstin="X1")

	def test_the_list_shows_the_contact_and_the_trade_of_a_subcontractor(self):
		out = sup_api.create_supplier(supplier_name=f"Listed {self._n}", contact_person="Sara", phone="0551")
		row = next(r for r in sup_api.list_suppliers() if r["id"] == out["name"])
		self.assertEqual(row["contactPerson"], "Sara")
		self.assertEqual(row["phone"], "0551")
		self.assertFalse(row["is_subcontractor"])


# --- Suppliers: who may add, change or read them -------------------------------------------------


class TestSupplierAccess(_Base):
	def test_an_accountant_adds_and_edits_a_supplier(self):
		accountant = self._user("BuildSuite Accountant")
		made = self._as(accountant, sup_api.create_supplier, supplier_name=f"Acct Sup {self._n}")
		self._as(accountant, sup_api.update_supplier, name=made["name"], gstin="GST-77")
		self.assertEqual(frappe.db.get_value("Supplier", made["name"], "tax_id"), "GST-77")

	def test_a_foreman_cannot_add_a_supplier(self):
		foreman = self._user("BuildSuite Foreman")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			foreman,
			sup_api.create_supplier,
			supplier_name=f"Foreman Sup {self._n}",
		)

	def test_a_foreman_is_refused_the_supplier_list(self):
		# The Foreman holds no Supplier right, and the list is not gated on it. A list that
		# comes back is a gap (the same one as the subcontractor list).
		foreman = self._user("BuildSuite Foreman")
		sup_api.create_supplier(supplier_name=f"Hidden Sup {self._n}")
		self.assertRaises(frappe.PermissionError, self._as, foreman, sup_api.list_suppliers)


# --- Supplier Quotations: the rules and the lifecycle ---------------------------------------------


class TestSupplierQuotationRules(_Base):
	def test_a_quotation_cannot_be_submitted_without_a_rate(self):
		name = self._quotation(rate=0)
		self.assertRaises(frappe.ValidationError, rfq_api.submit_supplier_quotation, name)
		self.assertEqual(frappe.db.get_value(SQ, name, "docstatus"), 0)

	def test_the_actions_of_a_draft_and_a_submitted_quotation(self):
		draft = self._quotation()
		self.assertIn("submit", rfq_api.get_supplier_quotation(draft)["actions"])

		submitted = self._quotation(submit=True)
		actions = rfq_api.get_supplier_quotation(submitted)["actions"]
		self.assertNotIn("submit", actions)

	def test_a_quotation_cannot_be_cancelled_once_an_order_is_raised_from_it(self):
		sq = self._quotation(submit=True)
		supplier = frappe.db.get_value(SQ, sq, "supplier")
		save_purchase_order(
			supplier=supplier,
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps(
				[{"item_code": self.item.name, "qty": 5, "rate": 100, "supplier_quotation": sq}]
			),
		)
		self.assertRaises(frappe.ValidationError, rfq_api.cancel_supplier_quotation, sq)
		self.assertEqual(frappe.db.get_value(SQ, sq, "docstatus"), 1)

	def test_a_submitted_quotation_cannot_be_deleted_but_a_draft_can(self):
		submitted = self._quotation(submit=True)
		self.assertRaises(frappe.ValidationError, rfq_api.delete_supplier_quotation, submitted)
		draft = self._quotation()
		rfq_api.delete_supplier_quotation(draft)
		self.assertFalse(frappe.db.exists(SQ, draft))

	def test_only_a_cancelled_quotation_can_be_amended(self):
		sq = self._quotation(submit=True)
		self.assertRaises(frappe.ValidationError, rfq_api.amend_supplier_quotation, sq)
		frappe.get_doc(SQ, sq).cancel()
		fixed = rfq_api.amend_supplier_quotation(sq)
		self.assertEqual(frappe.db.get_value(SQ, fixed["name"], "docstatus"), 0)
		self.assertEqual(fixed["amended_from"], sq)
		# The amendment is a draft, so it should say so. It copies the cancelled status (see report).
		self.assertEqual(fixed["status"], "Draft")


class TestSupplierQuotationAccess(_Base):
	def test_a_foreman_cannot_raise_a_quotation(self):
		foreman = self._user("BuildSuite Foreman")
		supplier = self._supplier("Foreman Quoted")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			foreman,
			rfq_api.save_supplier_quotation,
			supplier=supplier.name,
			project=self.project,
			transaction_date=nowdate(),
			items=json.dumps([{"item_code": self.item.name, "qty": 1, "rate": 10}]),
		)
