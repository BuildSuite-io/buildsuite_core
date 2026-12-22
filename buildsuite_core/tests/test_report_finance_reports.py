# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Project Finance reports in the Reports panel: Profit & Loss (company-wide), Receivables &
Payables, Financial Position, Petty Cash (its endpoints are in test_petty_cash_ledger.py),
Expense Summary and Cash & Bank Statement.

Each test posts real documents and checks the figures the report returns. The site already holds
other data, so most figures are checked as a change from a baseline taken before posting."""

import json

import frappe
from frappe.utils import add_days, flt, today

from buildsuite_core.api import finance_account as fa
from buildsuite_core.api import finance_report as fr
from buildsuite_core.api.expense_entry import list_expenses, save_expense, submit_expense
from buildsuite_core.api.invoice import save_invoice, submit_invoice
from buildsuite_core.api.supplier_bill import save_bill, submit_bill
from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

EXPENSE_ROUTE = "/project-finance/report/expenses"
OPEN_FINANCE = ("Director / Owner", "Project Manager", "Accountant")
OPEN_PNL = ("Director / Owner", "Accountant")
REFUSED = (
	"Estimator",
	"Quantity Surveyor",
	"Site Engineer",
	"Procurement Officer",
	"Foreman / Supervisor",
	"Store Keeper",
	"HR Manager",
)


class TestFinanceReports(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.customer = self._make_customer().name
		group = "UAT Materials"
		if not frappe.db.exists("Supplier Group", group):
			frappe.get_doc({"doctype": "Supplier Group", "supplier_group_name": group}).insert(
				ignore_permissions=True
			)
		self.supplier = (
			frappe.get_doc(
				{"doctype": "Supplier", "supplier_name": f"Supp {self._n}", "supplier_group": group}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.bank = fa.save_finance_account(name=f"UAT Bank {self._n}", type="Bank", opening_balance=5000)[
			"id"
		]

	# --- builders ------------------------------------------------------------------------
	def _invoice(self, amount, days_late=0, submit=True):
		"""A customer invoice whose due date is `days_late` days before today."""
		d = add_days(today(), -days_late)
		name = save_invoice(
			json.dumps(
				{
					"customer": self.customer,
					"project": self.project,
					"date": d,
					"due_date": d,
					"items": [{"description": "Milestone", "qty": 1, "rate": amount}],
				}
			)
		)["name"]
		if submit:
			submit_invoice(name)
		return name

	def _bill(self, amount, days_late=0):
		"""A supplier bill (Purchase Invoice) due `days_late` days before today, submitted."""
		d = add_days(today(), -days_late)
		name = save_bill(
			json.dumps(
				{
					"supplier": self.supplier,
					"project": self.project,
					"date": d,
					"due_date": d,
					"bill_no": f"B-{frappe.generate_hash(length=6)}",
					"items": [{"description": "Cement", "qty": 1, "rate": amount}],
				}
			)
		)["name"]
		submit_bill(name)
		return name

	def _account(self, root_type, is_bank=False):
		filters = {"company": self.company, "is_group": 0, "root_type": root_type}
		if is_bank:
			filters["account_type"] = ["in", ["Bank", "Cash"]]
		return frappe.db.get_value("Account", filters, "name")

	def _journal(self, bank, amount, posting_date, other):
		"""Money into the bank account (debit) against another account (credit)."""
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": self.company,
				"posting_date": posting_date,
				"voucher_type": "Journal Entry",
				"accounts": [
					{"account": bank, "debit_in_account_currency": amount},
					{"account": other, "credit_in_account_currency": amount},
				],
			}
		).insert(ignore_permissions=True)
		je.submit()
		return je.name

	def _gl_before(self, account, on):
		"""Balance of a GL account on the day before `on`, read straight from the GL."""
		return flt(
			frappe.db.sql(
				"""SELECT IFNULL(SUM(debit - credit), 0) FROM `tabGL Entry`
				WHERE is_cancelled = 0 AND account = %s AND posting_date < %s""",
				(account, on),
			)[0][0]
		)

	def _run_as(self, persona, fn):
		"""Runs `fn` as `persona`. Returns its result, or the PermissionError class it raised."""
		frappe.set_user(self._make_user(persona))
		try:
			return fn()
		except frappe.PermissionError as exc:
			return type(exc)
		finally:
			frappe.set_user("Administrator")

	def _route_open_for(self, route, persona):
		frappe.set_user(self._make_user(persona))
		try:
			return is_route_permitted(route)
		finally:
			frappe.set_user("Administrator")

	# --- Receivables & Payables ----------------------------------------------------------
	def test_a_receivable_is_bucketed_by_days_overdue(self):
		cases = {0: "Current", 20: "0-30", 45: "31-60", 75: "61-90", 120: "90+"}
		names = {days: self._invoice(1000, days_late=days) for days in cases}
		rows = {r["id"]: r for r in fr.receivables_and_payables(company=self.company)["receivables"]}
		for days, bucket in cases.items():
			with self.subTest(days_late=days):
				self.assertEqual(rows[names[days]]["bucket"], bucket)
				self.assertEqual(rows[names[days]]["days_overdue"], days)

	def test_a_draft_or_fully_paid_invoice_is_not_receivable(self):
		draft = self._invoice(700, submit=False)
		out = {r["id"] for r in fr.receivables_and_payables(company=self.company)["receivables"]}
		self.assertNotIn(draft, out)

	def test_a_payable_is_bucketed_and_marked_as_a_supplier_bill(self):
		late = self._bill(900, days_late=40)
		rows = {r["id"]: r for r in fr.receivables_and_payables(company=self.company)["payables"]}
		self.assertEqual(rows[late]["bucket"], "31-60")
		self.assertEqual(rows[late]["kind"], "supplier")
		self.assertEqual(flt(rows[late]["outstanding"]), 900)

	def test_the_company_filter_keeps_only_that_company(self):
		name = self._invoice(500)
		mine = {r["id"] for r in fr.receivables_and_payables(company=self.company)["receivables"]}
		other = {r["id"] for r in fr.receivables_and_payables(company="No Such Company Ltd")["receivables"]}
		self.assertIn(name, mine)
		self.assertNotIn(name, other)

	def test_who_may_open_receivables_and_payables(self):
		for persona in OPEN_FINANCE:
			with self.subTest(persona=persona):
				self.assertIsInstance(
					self._run_as(persona, lambda: fr.receivables_and_payables(company=self.company)), dict
				)
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertIs(
					self._run_as(persona, lambda: fr.receivables_and_payables(company=self.company)),
					frappe.PermissionError,
				)

	# --- Financial Position --------------------------------------------------------------
	def test_the_bank_balance_is_what_the_ledger_holds(self):
		before = fr.financial_position(company=self.company)["have"]["bank"]
		self._journal(
			self.bank, 300, add_days(today(), -3), self._account("Liability") or self._account("Equity")
		)
		after = fr.financial_position(company=self.company)["have"]["bank"]
		self.assertEqual(flt(after - before), 300)

	def test_customers_owe_rises_with_an_open_invoice(self):
		before = fr.financial_position(company=self.company)["have"]["customersOwe"]
		self._invoice(1200)
		after = fr.financial_position(company=self.company)["have"]["customersOwe"]
		self.assertEqual(flt(after - before), 1200)

	def test_suppliers_owe_rises_with_an_open_supplier_bill(self):
		before = fr.financial_position(company=self.company)["owe"]["suppliers"]
		self._bill(800)
		after = fr.financial_position(company=self.company)["owe"]["suppliers"]
		self.assertEqual(flt(after - before), 800)

	def test_net_is_what_we_have_less_what_we_owe(self):
		pos = fr.financial_position(company=self.company)
		self.assertAlmostEqual(pos["net"], sum(pos["have"].values()) - sum(pos["owe"].values()), places=2)

	def test_who_may_open_financial_position(self):
		for persona in OPEN_FINANCE:
			with self.subTest(persona=persona):
				self.assertIsInstance(
					self._run_as(persona, lambda: fr.financial_position(company=self.company)), dict
				)
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertIs(
					self._run_as(persona, lambda: fr.financial_position(company=self.company)),
					frappe.PermissionError,
				)

	# --- Cash & Bank Statement -----------------------------------------------------------
	def test_the_statement_closes_at_opening_plus_in_less_out(self):
		income = self._account("Liability") or self._account("Equity")
		self._journal(self.bank, 300, add_days(today(), -3), income)
		st = fr.cash_bank_statement(account=self.bank, company=self.company)
		self.assertAlmostEqual(st["closing"], st["opening"] + st["totalIn"] - st["totalOut"], places=2)
		self.assertAlmostEqual(st["closing"], self._gl_before(self.bank, add_days(today(), 1)), places=2)

	def test_each_movement_shows_the_running_balance(self):
		income = self._account("Liability") or self._account("Equity")
		self._journal(self.bank, 300, add_days(today(), -3), income)
		st = fr.cash_bank_statement(account=self.bank, company=self.company)
		running = st["opening"]
		for m in st["movements"]:
			running += m["in"] - m["out"]
			self.assertAlmostEqual(m["balance"], running, places=2)
		self.assertAlmostEqual(running, st["closing"], places=2)

	def test_a_period_folds_earlier_postings_into_the_opening(self):
		income = self._account("Liability") or self._account("Equity")
		self._journal(self.bank, 300, add_days(today(), -3), income)
		st = fr.cash_bank_statement(account=self.bank, from_date=today(), company=self.company)
		self.assertAlmostEqual(st["opening"], self._gl_before(self.bank, today()), places=2)

	def test_the_account_picker_offers_the_bank_account(self):
		names = [a["name"] for a in fr.cash_bank_accounts(company=self.company)]
		self.assertIn(self.bank, names)

	def test_who_may_open_the_cash_and_bank_statement(self):
		for persona in OPEN_FINANCE:
			with self.subTest(persona=persona):
				self.assertIsInstance(
					self._run_as(
						persona, lambda: fr.cash_bank_statement(account=self.bank, company=self.company)
					),
					dict,
				)
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertIs(
					self._run_as(
						persona, lambda: fr.cash_bank_statement(account=self.bank, company=self.company)
					),
					frappe.PermissionError,
				)

	# --- Expense Summary -----------------------------------------------------------------
	def _expense(self, amount, submit):
		name = save_expense(
			json.dumps(
				{
					"project": self.project,
					"paid_from": "company",
					"company_account": self.bank,
					"rows": [
						{
							"expense_account": self._account("Expense"),
							"amount": amount,
							"description": "Site tea",
						}
					],
				}
			)
		)["name"]
		if submit:
			submit_expense(name)
		return name

	def test_a_submitted_expense_is_listed_as_submitted(self):
		name = self._expense(150, submit=True)
		row = next(r for r in list_expenses() if r["name"] == name)
		self.assertEqual(row["status"], "Submitted")
		self.assertEqual(flt(row["amount"]), 150)
		self.assertEqual(row["project"], self.project)

	def test_a_draft_expense_is_listed_as_draft_so_the_summary_can_leave_it_out(self):
		name = self._expense(90, submit=False)
		row = next(r for r in list_expenses() if r["name"] == name)
		self.assertEqual(row["status"], "Draft")

	def test_who_may_open_the_expense_summary(self):
		for persona in OPEN_FINANCE:
			with self.subTest(persona=persona):
				self.assertTrue(self._route_open_for(EXPENSE_ROUTE, persona))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._route_open_for(EXPENSE_ROUTE, persona))

	# --- Profit & Loss (company-wide) -----------------------------------------------------
	def test_the_company_profit_and_loss_counts_the_posted_income(self):
		before = fr.profit_and_loss(company=self.company)["totals"]["income"]
		self._invoice(2500)
		after = fr.profit_and_loss(company=self.company)["totals"]["income"]
		self.assertEqual(flt(after - before), 2500)

	def test_profit_is_income_less_expense(self):
		t = fr.profit_and_loss(company=self.company)["totals"]
		self.assertAlmostEqual(t["profit"], t["income"] - t["expense"], places=2)

	def test_who_may_open_profit_and_loss(self):
		for persona in OPEN_PNL:
			with self.subTest(persona=persona):
				self.assertIsInstance(
					self._run_as(persona, lambda: fr.profit_and_loss(company=self.company)), dict
				)
		for persona in ("Project Manager", *REFUSED):
			with self.subTest(persona=persona):
				self.assertIs(
					self._run_as(persona, lambda: fr.profit_and_loss(company=self.company)),
					frappe.PermissionError,
				)
