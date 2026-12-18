# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Subcontractor Bill page's read endpoints check the reader's permission before they return
anything: someone who may not open a bill does not get its payments either."""

import frappe

# Import the module, not the class: a TestCase class in this module's namespace would run again here.
from buildsuite_core.tests import test_subcontractor_bill
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestSubcontractorBillAccess(BuildSuiteTestCase):
	_subcontractor = test_subcontractor_bill.TestSubcontractorBill._subcontractor
	_direct_bill = test_subcontractor_bill.TestSubcontractorBill._direct_bill

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _persona_user(self, persona, prefix):
		email = f"{prefix}-sbill-{frappe.generate_hash(length=6)}@example.com"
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

	def _paid_bill(self):
		from buildsuite_core.api.subcontractor_bill import record_payment
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		bill.submit()
		record_payment(bill.name, amount=20000, date="2026-07-21", mode_of_payment="Cash", paid_from=cash)
		return bill.name

	def test_list_payments_refuses_a_user_who_cannot_read_the_bill(self):
		from buildsuite_core.api.subcontractor_bill import list_payments

		bill = self._paid_bill()
		# The Estimator has no Subcontractor Bill access at all.
		frappe.set_user(self._persona_user("Estimator", "est"))
		with self.assertRaises(frappe.PermissionError):
			list_payments(bill)

	def test_list_payments_lists_them_for_a_bill_reader(self):
		from buildsuite_core.api.subcontractor_bill import list_payments

		bill = self._paid_bill()
		frappe.set_user(self._persona_user("Accountant", "acc"))
		payments = list_payments(bill)
		self.assertEqual(len(payments), 1)
		self.assertAlmostEqual(payments[0]["amount"], 20000, places=2)
