# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Financial Position, the two lines the other tests leave out: retention we hold on subcontractor
bills (owed) and advances. An advance is a payment with nothing allocated against it yet: money paid
to a supplier ahead is an asset we have, money received from a customer ahead is a liability we owe."""

import frappe
from frappe.utils import flt, today

from buildsuite_core.api import finance_report as fr
from buildsuite_core.tests import test_report_subcontractor_position as sp
from buildsuite_core.tests.test_project_scope import _ScopeBase


class TestFinancialPositionRetentionAndAdvances(_ScopeBase):
	_sub = sp.TestSubcontractorPosition._sub
	_direct_bill = sp.TestSubcontractorPosition._direct_bill

	def setUp(self):
		super().setUp()
		self.project = self.mine
		self.bank = frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 0, "account_type": "Bank"}, "name"
		)
		self.supplier = self._sub("Advance").name  # any supplier record will do for a supplier advance
		self.customer = self._make_customer().name

	def _position(self):
		return fr.financial_position(company=self.company)

	def _advance(self, party_type, party, payment_type, amount):
		"""An unallocated advance payment, submitted."""
		company_accounts = {
			"Supplier": frappe.get_cached_value("Company", self.company, "default_payable_account"),
			"Customer": frappe.get_cached_value("Company", self.company, "default_receivable_account"),
		}
		party_account = company_accounts[party_type]
		pe = frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"payment_type": payment_type,
				"party_type": party_type,
				"party": party,
				"company": self.company,
				"posting_date": today(),
				"paid_from": party_account if payment_type == "Receive" else self.bank,
				"paid_to": self.bank if payment_type == "Receive" else party_account,
				"paid_amount": amount,
				"received_amount": amount,
				"reference_no": f"ADV-{frappe.generate_hash(length=5)}",
				"reference_date": today(),
			}
		).insert(ignore_permissions=True)
		pe.submit()
		return pe

	# --- retention -----------------------------------------------------------------------
	def test_retention_we_hold_on_a_submitted_bill_is_owed(self):
		before = self._position()["owe"]["retention"]
		bill = self._direct_bill(self._sub("Tiler"), self.project, 1000)  # 10 percent retention
		bill.submit()
		bill.reload()
		after = self._position()["owe"]["retention"]
		self.assertAlmostEqual(flt(after - before), flt(bill.retention_amount), places=2)
		self.assertAlmostEqual(flt(after - before), 100, places=2)

	def test_a_draft_bill_adds_no_retention(self):
		before = self._position()["owe"]["retention"]
		self._direct_bill(self._sub("Painter"), self.project, 1000)  # saved, not submitted
		self.assertAlmostEqual(flt(self._position()["owe"]["retention"] - before), 0, places=2)

	# --- advances ------------------------------------------------------------------------
	def test_an_unallocated_payment_to_a_supplier_is_an_asset_we_have(self):
		before = self._position()["have"]["advancesPaid"]
		self._advance("Supplier", self.supplier, "Pay", 600)
		after = self._position()["have"]["advancesPaid"]
		self.assertAlmostEqual(flt(after - before), 600, places=2)

	def test_an_unallocated_receipt_from_a_customer_is_a_liability_we_owe(self):
		before = self._position()["owe"]["advancesReceived"]
		self._advance("Customer", self.customer, "Receive", 400)
		after = self._position()["owe"]["advancesReceived"]
		self.assertAlmostEqual(flt(after - before), 400, places=2)

	def test_who_may_open_financial_position_with_advances(self):
		for persona in ("Director / Owner", "Project Manager", "Accountant"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					self.assertIn("net", fr.financial_position(company=self.company))
				finally:
					frappe.set_user("Administrator")
		for persona in ("Quantity Surveyor", "Site Engineer"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					with self.assertRaises(frappe.PermissionError):
						fr.financial_position(company=self.company)
				finally:
					frappe.set_user("Administrator")
