# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project page: Actual vs Planned reads the project's expense from the posted ledger
(api/finance_report.project_actual_expense), so a posted Subcontractor Bill shows as actual
even with no Approved BOQ or cost code, and reconciles with the Project Finance P&L."""

import frappe
from frappe.utils import flt

from buildsuite_core.api.finance_report import profit_and_loss, project_actual_expense
from buildsuite_core.api.project_dashboard import get_project_dashboard
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestProjectActualExpense(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name

	def _submitted_subcontractor_bill(self, amount=100000):
		sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub {frappe.generate_hash(length=6)}",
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
				"date": "2026-07-20",
				"retention_percent": 10,
				"lines": [{"scope": "Site clearance", "this_period_amount": amount}],
			}
		)
		bill.insert(ignore_permissions=True)
		bill.submit()
		return bill

	def test_no_postings_is_zero(self):
		self.assertEqual(project_actual_expense(self.project)["actual"], 0)

	def test_posted_subcontractor_bill_counts_and_matches_pnl(self):
		self._submitted_subcontractor_bill(100000)
		actual = project_actual_expense(self.project)["actual"]
		self.assertGreater(actual, 0)
		self.assertAlmostEqual(
			flt(actual), flt(profit_and_loss(project=self.project)["totals"]["expense"]), places=2
		)

	def test_other_projects_are_excluded(self):
		self._submitted_subcontractor_bill(100000)
		self._n = frappe.generate_hash(length=6)  # the builder derives the project id from _n
		other = self._make_project(company=self.company).name
		self.assertEqual(project_actual_expense(other)["actual"], 0)

	def test_dashboard_total_actual_is_the_ledger_total(self):
		self._submitted_subcontractor_bill(100000)
		cost = get_project_dashboard(self.project)["cost"]
		self.assertAlmostEqual(
			flt(cost["total_actual"]), flt(project_actual_expense(self.project)["actual"]), places=2
		)
		self.assertGreater(cost["total_actual"], 0)


class TestProjectFinanceReportAccess(BuildSuiteTestCase):
	"""The Project Finance report endpoints check who may open the report, server-side, as the
	profit and loss does (report_access.is_route_permitted). The receivables and the financial
	position also feed the Finance Overview, which is the Director's, the Accountant's and the
	admins' only (client decision, 2026-12-16): a role that merely reads invoices does not get them.
	The PM opens both reports for their own projects only (2026-12-18, test_access_decisions)."""

	_ANCHORS = (
		"BuildSuite Receivables and Payables",
		"BuildSuite Financial Position",
		"BuildSuite Cash and Bank Statement",
	)

	def setUp(self):
		super().setUp()
		missing = [r for r in self._ANCHORS if not frappe.db.exists("Report", r)]
		if missing:
			self.skipTest(f"report anchors not seeded: {missing}")

	def _user(self, role, tag):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"pf-{tag}-{self._n}@example.com",
				"first_name": tag,
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return user.name

	def _outcomes(self, user):
		from buildsuite_core.api import finance_report as api

		calls = {
			"receivables_and_payables": api.receivables_and_payables,
			"financial_position": api.financial_position,
			"cash_bank_accounts": api.cash_bank_accounts,
			"cash_bank_statement": api.cash_bank_statement,
		}
		out = {}
		frappe.set_user(user)
		try:
			for name, call in calls.items():
				try:
					call()
					out[name] = True
				except frappe.PermissionError:
					out[name] = False
		finally:
			frappe.set_user("Administrator")
		return out

	def test_a_role_with_no_finance_access_is_refused(self):
		engineer = self._user("BuildSuite Site Engineer", "se")
		self.assertEqual(set(self._outcomes(engineer).values()), {False})

	def test_the_report_roles_open_them(self):
		accountant = self._user("BuildSuite Accountant", "acc")
		self.assertEqual(set(self._outcomes(accountant).values()), {True})

	def test_an_invoice_reader_gets_no_company_wide_figures(self):
		# The QS reads Sales Invoices, but neither holds these reports nor sees the Finance Overview.
		qs = self._user("BuildSuite QS", "qs")
		self.assertTrue(frappe.has_permission("Sales Invoice", "read", user=qs))
		self.assertEqual(set(self._outcomes(qs).values()), {False})

	def test_the_director_sees_the_overview_figures(self):
		director = self._user("BuildSuite Director", "dir")
		outcomes = self._outcomes(director)
		self.assertTrue(outcomes["receivables_and_payables"])
		self.assertTrue(outcomes["financial_position"])
