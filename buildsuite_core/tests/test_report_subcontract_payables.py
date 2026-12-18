# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Receivables & Payables and Financial Position, for subcontractor bills: an open subcontractor bill
is a payable of kind "subcontractor" (not "supplier"), carries its retention on the row, and drops out
once it is paid in full. Financial Position counts it under subcontractors owed, not suppliers."""

import frappe
from frappe.utils import flt

from buildsuite_core.api import finance_report as fr
from buildsuite_core.tests import test_report_subcontractor_position as sp
from buildsuite_core.tests.test_project_scope import _ScopeBase


class TestSubcontractPayables(_ScopeBase):
	# Subcontractor and bill builders are borrowed from the Subcontractor Position suite. The module is
	# imported, not its class, so its tests are not run a second time here.
	_sub = sp.TestSubcontractorPosition._sub
	_direct_bill = sp.TestSubcontractorPosition._direct_bill
	_pay_in_full = sp.TestSubcontractorPosition._pay_in_full

	def setUp(self):
		super().setUp()
		self.project = self.mine

	def _payable(self, pi_name):
		rows = fr.receivables_and_payables(company=self.company)["payables"]
		return next((r for r in rows if r["id"] == pi_name), None)

	def _submitted(self, bill):
		bill.submit()
		return bill.reload()

	def test_an_open_subcontractor_bill_is_a_subcontractor_payable(self):
		bill = self._submitted(self._direct_bill(self._sub("Tiler"), self.project, 1000))
		row = self._payable(bill.purchase_invoice)
		self.assertIsNotNone(row, "an open subcontractor bill should be a payable")
		self.assertEqual(row["kind"], "subcontractor")
		pi_outstanding = frappe.db.get_value("Purchase Invoice", bill.purchase_invoice, "outstanding_amount")
		self.assertEqual(flt(row["outstanding"]), flt(pi_outstanding))

	def test_the_payable_row_carries_the_bills_retention(self):
		# Retention is 10 percent of the 1000 bill.
		bill = self._submitted(self._direct_bill(self._sub("Painter"), self.project, 1000))
		row = self._payable(bill.purchase_invoice)
		self.assertEqual(flt(row["retention"]), 100)
		self.assertEqual(flt(row["retention"]), flt(bill.retention_amount))

	def test_a_bill_paid_in_full_drops_out_of_payables(self):
		pi = self._pay_in_full(self._direct_bill(self._sub("Plumber"), self.project, 800))
		self.assertEqual(flt(pi.outstanding_amount), 0)
		self.assertIsNone(self._payable(pi.name))

	def test_financial_position_counts_it_as_owed_to_subcontractors_not_suppliers(self):
		before = fr.financial_position(company=self.company)["owe"]
		bill = self._submitted(self._direct_bill(self._sub("Mason"), self.project, 1500))
		outstanding = flt(
			frappe.db.get_value("Purchase Invoice", bill.purchase_invoice, "outstanding_amount")
		)
		after = fr.financial_position(company=self.company)["owe"]
		self.assertAlmostEqual(flt(after["subcontractors"] - before["subcontractors"]), outstanding, places=2)
		self.assertAlmostEqual(flt(after["suppliers"] - before["suppliers"]), 0, places=2)

	def test_who_may_see_subcontract_payables(self):
		bill = self._submitted(self._direct_bill(self._sub("Roofer"), self.project, 500))
		for persona in ("Director / Owner", "Project Manager", "Accountant"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					rows = fr.receivables_and_payables(company=self.company)["payables"]
					self.assertIn(bill.purchase_invoice, [r["id"] for r in rows])
				finally:
					frappe.set_user("Administrator")
		for persona in ("Quantity Surveyor", "Site Engineer"):
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					with self.assertRaises(frappe.PermissionError):
						fr.receivables_and_payables(company=self.company)
				finally:
					frappe.set_user("Administrator")
