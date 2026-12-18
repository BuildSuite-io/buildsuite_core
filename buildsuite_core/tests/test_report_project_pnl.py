# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project P&L, the Project Finance report: income and expenses for one project from the posted
ledger, the profit that follows, the drill-down to the documents behind each line, and the date
window. test_project_actual_expense.py already covers the zero case, that a posted bill shows up,
that other projects are left out, and who may open the report. This file covers the rest."""

import json

import frappe
from frappe.utils import flt

from buildsuite_core.api.finance_report import profit_and_loss
from buildsuite_core.api.invoice import save_invoice, submit_invoice
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestProjectPnl(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.customer = self._make_customer().name

	# --- builders ------------------------------------------------------------------------
	def _invoice(self, amount, posting="2026-07-20", submit=True):
		name = save_invoice(
			json.dumps(
				{
					"customer": self.customer,
					"project": self.project,
					"date": posting,
					"due_date": "2026-08-20",
					"items": [{"description": "Milestone", "qty": 1, "rate": amount}],
				}
			)
		)["name"]
		if submit:
			submit_invoice(name)
		return name

	def _bill(self, amount, posting="2026-07-20"):
		sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"PnL Sub {frappe.generate_hash(length=6)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": posting,
				"retention_percent": 0,
				"lines": [{"scope": "Site clearance", "this_period_amount": amount}],
			}
		).insert(ignore_permissions=True)
		bill.submit()
		return bill.reload()

	def _pnl(self, **filters):
		return profit_and_loss(project=self.project, company=self.company, **filters)

	# --- the figures ---------------------------------------------------------------------
	def test_income_is_the_posted_invoice(self):
		invoice = self._invoice(100000)
		pnl = self._pnl()
		self.assertAlmostEqual(flt(pnl["totals"]["income"]), 100000, places=2)
		self.assertEqual([d["sub"].split(" · ")[0] for i in pnl["income"] for d in i["docs"]], [invoice])

	def test_profit_is_income_less_expense_and_expense_is_direct_plus_indirect(self):
		self._invoice(100000)
		bill = self._bill(40000)
		pnl = self._pnl()
		totals = pnl["totals"]
		self.assertAlmostEqual(flt(totals["expense"]), flt(totals["direct"] + totals["indirect"]), places=2)
		self.assertAlmostEqual(flt(totals["profit"]), flt(totals["income"] - totals["expense"]), places=2)
		self.assertAlmostEqual(flt(totals["expense"]), flt(bill.gross), places=2)
		self.assertAlmostEqual(flt(totals["profit"]), 60000, places=2)

	def test_each_line_lists_the_document_behind_it(self):
		self._bill(40000)
		pnl = self._pnl()
		expense_lines = pnl["directExpenses"] + pnl["indirectExpenses"]
		self.assertTrue(expense_lines)
		voucher_types = {d["sub"].split(" · ")[0] for line in expense_lines for d in line["docs"]}
		self.assertTrue(voucher_types, "expense lines should point at a voucher")
		# The line amounts add up to the documents' amounts.
		doc_total = sum(d["amount"] for line in expense_lines for d in line["docs"])
		self.assertAlmostEqual(flt(doc_total), flt(pnl["totals"]["expense"]), places=2)

	def test_a_cancelled_invoice_drops_out_of_income(self):
		invoice = self._invoice(100000)
		frappe.get_doc("Sales Invoice", invoice).cancel()
		self.assertAlmostEqual(flt(self._pnl()["totals"]["income"]), 0, places=2)

	def test_the_date_window_keeps_only_postings_inside_it(self):
		self._invoice(100000, posting="2026-07-20")
		inside = self._pnl(from_date="2026-07-01", to_date="2026-07-31")
		outside = self._pnl(from_date="2026-08-01", to_date="2026-08-31")
		self.assertAlmostEqual(flt(inside["totals"]["income"]), 100000, places=2)
		self.assertAlmostEqual(flt(outside["totals"]["income"]), 0, places=2)

	def test_a_draft_invoice_is_not_income(self):
		self._invoice(100000, submit=False)
		self.assertAlmostEqual(flt(self._pnl()["totals"]["income"]), 0, places=2)
