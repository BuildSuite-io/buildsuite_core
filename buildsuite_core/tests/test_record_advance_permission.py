# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Recording an advance posts money: a submitted Payment Entry. Only a user who may create and
submit Payment Entries (Accountant and the admin tier) may do it; everyone else is refused by the
server, not just by the hidden "Record advance" button."""

import frappe

# Import the modules, not the classes: a TestCase class in this module's namespace would run again here.
from buildsuite_core.tests import test_invoice, test_supplier_bill
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestRecordAdvancePermission(BuildSuiteTestCase):
	_customer = test_invoice.TestInvoice._customer
	_deposit_account = test_invoice.TestInvoice._deposit_account
	_supplier = test_supplier_bill.TestSupplierBill._supplier
	_cash = test_supplier_bill.TestSupplierBill._cash

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _persona_user(self, persona, prefix):
		email = f"{prefix}-adv-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": prefix.upper(),
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		return email

	def _advances_for(self, party):
		return frappe.get_all(
			"Payment Entry", filters={"party": party, "custom_is_bs_advance": 1}, pluck="name"
		)

	def test_roles_without_payment_entry_create_are_refused(self):
		from buildsuite_core.api.invoice import record_advance as record_customer_advance
		from buildsuite_core.api.supplier_bill import record_advance as record_supplier_advance

		cust, cash_in = self._customer(), self._deposit_account()
		supp, cash_out = self._supplier(), self._cash()
		# PM reads Payment Entries but may not create them; Site Engineer has no access at all.
		for persona, prefix in (("Project Manager", "pm"), ("Site Engineer", "se")):
			user = self._persona_user(persona, prefix)
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError, msg=persona):
				record_customer_advance(cust, amount=1000, deposit_to=cash_in, mode_of_payment="Cash")
			with self.assertRaises(frappe.PermissionError, msg=persona):
				record_supplier_advance(supp, amount=1000, pay_from=cash_out, mode_of_payment="Cash")
			frappe.set_user("Administrator")

		self.assertEqual(self._advances_for(cust), [])
		self.assertEqual(self._advances_for(supp), [])

	def test_accountant_records_both_advances(self):
		from buildsuite_core.api.invoice import record_advance as record_customer_advance
		from buildsuite_core.api.supplier_bill import record_advance as record_supplier_advance

		cust, cash_in = self._customer(), self._deposit_account()
		supp, cash_out = self._supplier(), self._cash()
		frappe.set_user(self._persona_user("Accountant", "acc"))

		received = record_customer_advance(cust, amount=1500, deposit_to=cash_in, mode_of_payment="Cash")
		paid = record_supplier_advance(supp, amount=2500, pay_from=cash_out, mode_of_payment="Cash")

		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Payment Entry", received["payment_entry"], "docstatus"), 1)
		self.assertEqual(frappe.db.get_value("Payment Entry", paid["payment_entry"], "docstatus"), 1)
