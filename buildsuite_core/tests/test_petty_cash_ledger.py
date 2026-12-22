# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Employee petty-cash ledger — Expense Entry spend + the balance / transaction
endpoints in utils.petty_cash, and the reconciliation that tags the holder
Employee on a Petty Cash Request disbursement so issued float and later spend
share one ledger."""

import frappe
from frappe.utils import flt

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils import petty_cash as pc


class TestPettyCashLedger(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.petty = pc.resolve_petty_cash_account(self.company)
		self.user = self._make_user()
		self.employee = self._make_employee(self.user)

	# --- fixtures --------------------------------------------------------
	def _make_user(self):
		return (
			frappe.get_doc(
				{
					"doctype": "User",
					"email": f"pc-{self._n}@example.com",
					"first_name": "PC Holder",
					"send_welcome_email": 0,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _make_employee(self, user_id):
		try:
			return (
				frappe.get_doc(
					{
						"doctype": "Employee",
						"first_name": f"PC Holder {self._n}",
						"employee_name": f"PC Holder {self._n}",
						"company": self.company,
						"status": "Active",
						"date_of_joining": "2020-01-01",
						"date_of_birth": "1990-01-01",
						"gender": frappe.db.get_value("Gender", {}, "name") or "Male",
						"user_id": user_id,
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		except Exception as e:  # HR not configured on the site — skip the suite cleanly
			self.skipTest(f"cannot create Employee: {e}")

	def _account(self, name, root_type, account_type, parent):
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		return _ensure_account(self.company, name, root_type, account_type, parent)

	def _bank(self):
		return self._account("Cash", "Asset", "Cash", "Current Assets")

	def _expense_account(self):
		return self._account("Site Expenses", "Expense", "Expense Account", "Expenses")

	def _disburse(self, amount):
		req = frappe.get_doc(
			{
				"doctype": "Petty Cash Request",
				"project": self.project,
				"request_date": "2026-07-20",
				"amount": amount,
				"purpose": "Float",
				"requested_by": self.user,
			}
		).insert(ignore_permissions=True)
		req.disburse(self._bank())
		return req

	def _expense_entry(self, amount, submit=False, paid_from="Petty Cash", cost_code_label=None):
		# PF-04: Petty Cash → Cr the holder's float (holder stamped); Company → Cr a
		# Bank/Cash account, no holder.
		if paid_from == "Company":
			account = self._bank()
			employee = None
		else:
			account = self.petty
			employee = self.employee
		line = {
			"employee": employee,
			"payment_account": account,
			"expense_account": self._expense_account(),
			"project": self.project,
			"amount": amount,
			"description": "Diesel",
		}
		if cost_code_label:
			line.update(
				{"cost_code_type": "Group", "cost_code_group": "G1", "cost_code_label": cost_code_label}
			)
		doc = frappe.get_doc(
			{
				"doctype": "Expense Entry",
				"date": "2026-07-21",
				"company": self.company,
				"project": self.project,
				"employee": employee,
				"payment_account": account,
				"paid_from": paid_from,
				"expense_entry_table": [line],
			}
		).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	# --- tests -----------------------------------------------------------
	def test_disburse_tags_employee_on_ledger(self):
		self._disburse(10000)
		# Issued float debits the employee's Petty Cash → shows as approved balance.
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 10000)

	def test_pending_vs_approved_balance(self):
		self._disburse(10000)
		# A draft Expense Entry is "pending approval" and not yet in the GL balance.
		self._expense_entry(3000, submit=False)
		self.assertEqual(flt(pc.get_pending_approval_balance(self.employee)), 3000)
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 10000)
		# include-review nets drafts out: 10000 posted - 3000 pending.
		self.assertEqual(flt(pc.get_total_balance_include_review(self.employee)), 7000)

	def test_submitted_expense_reduces_approved_balance(self):
		self._disburse(10000)
		ee = self._expense_entry(3000, submit=True)
		self.assertTrue(ee.journal_entry)
		# Submitting posts Cr Petty Cash → approved balance drops, nothing pending.
		self.assertEqual(flt(pc.get_pending_approval_balance(self.employee)), 0)
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 7000)

	def test_transaction_list_running_balance(self):
		self._disburse(10000)
		self._expense_entry(3000, submit=True)
		rows = pc.get_transaction_list(self.employee)
		self.assertEqual(len(rows), 2)
		# Newest first; the latest row's running balance is the net position.
		self.assertEqual(flt(rows[0]["balance"]), 7000)

	def test_reconciled_holder_balances(self):
		self._disburse(10000)
		self._expense_entry(3000, submit=True)
		rows = pc.reconciled_holder_balances(self.company)
		mine = [r for r in rows if r["employee"] == self.employee]
		self.assertEqual(len(mine), 1)
		self.assertEqual(flt(mine[0]["disbursed"]), 10000)
		self.assertEqual(flt(mine[0]["spent"]), 3000)
		self.assertEqual(flt(mine[0]["balance"]), 7000)

	def test_misspelled_alias_matches(self):
		self._disburse(5000)
		self.assertEqual(
			flt(pc.get_total_balance_inculde_review(self.employee)),
			flt(pc.get_total_balance_include_review(self.employee)),
		)

	def test_cost_code_stored(self):
		ee = self._expense_entry(1000, cost_code_label="G1 · Substructure")
		line = ee.expense_entry_table[0]
		self.assertEqual(line.cost_code_label, "G1 · Substructure")
		self.assertEqual(line.cost_code_type, "Group")

	def test_cross_company_account_rejected(self):
		# Single-company guard: an account from another company can't ride on the entry
		# (would otherwise fail at JE posting as a cryptic multi-currency error).
		other = next(
			(
				c
				for c in ("_Test Company 4", "_Test Company 6", "_Test Company 3")
				if frappe.db.exists("Company", c) and c != self.company
			),
			None,
		)
		if not other:
			self.skipTest("no second company to test cross-company rejection")
		doc = frappe.get_doc(
			{
				"doctype": "Expense Entry",
				"date": "2026-07-21",
				"company": other,  # accounts below belong to self.company, not `other`
				"project": self.project,
				"paid_from": "Company",
				"expense_entry_table": [
					{
						"payment_account": self._bank(),
						"expense_account": self._expense_account(),
						"project": self.project,
						"amount": 100,
						"description": "Cross-company",
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, doc.insert, ignore_permissions=True)

	def test_holder_required_for_petty_cash(self):
		# PF-04: petty-cash spend must name the holder whose float it draws down.
		doc = frappe.get_doc(
			{
				"doctype": "Expense Entry",
				"date": "2026-07-21",
				"company": self.company,
				"project": self.project,
				"employee": None,
				"payment_account": self.petty,
				"paid_from": "Petty Cash",
				"expense_entry_table": [
					{
						"payment_account": self.petty,
						"expense_account": self._expense_account(),
						"project": self.project,
						"amount": 500,
						"description": "No holder",
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, doc.insert, ignore_permissions=True)

	def test_company_paid_expense_carries_no_holder(self):
		self._disburse(10000)
		# Company-paid spend Crs a Bank/Cash account, not the holder's float, so the
		# petty balance is untouched and the credit leg carries no employee.
		ee = self._expense_entry(2000, submit=True, paid_from="Company")
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 10000)
		mine = next(r for r in pc.reconciled_holder_balances(self.company) if r["employee"] == self.employee)
		self.assertEqual(flt(mine["spent"]), 0)
		# The submitted expense forced the holder off entirely (Company mode).
		self.assertFalse(ee.employee)

	def test_statement_combines_disbursement_and_expense(self):
		from buildsuite_core.api.petty_cash import statement

		self._disburse(10000)
		self._expense_entry(3000, submit=True, paid_from="Petty Cash")
		rows = statement(self.employee)
		# One disbursement (money in) + one petty-cash expense (money out).
		kinds = sorted(r["kind"] for r in rows)
		self.assertEqual(kinds, ["Disbursement", "Expense"])
		disb = next(r for r in rows if r["kind"] == "Disbursement")
		exp = next(r for r in rows if r["kind"] == "Expense")
		self.assertEqual(flt(disb["in"]), 10000)
		self.assertEqual(flt(exp["out"]), 3000)
		self.assertEqual(exp["status"], "Submitted")
		# A Company-paid expense never appears on the holder's petty-cash statement.
		self._expense_entry(500, submit=True, paid_from="Company")
		refs = [r["ref"] for r in statement(self.employee)]
		self.assertEqual(len(refs), 2)

	def test_own_pocket_pushes_petty_balance_negative(self):
		# PF-04: with no float disbursed, petty-cash spend simply drives the holder's
		# balance negative — the amount owed back to them ("owed to holder").
		self._expense_entry(2000, submit=True, paid_from="Petty Cash")
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), -2000)
		mine = next(r for r in pc.reconciled_holder_balances(self.company) if r["employee"] == self.employee)
		self.assertEqual(flt(mine["balance"]), -2000)
		# A later disbursement settles the negative balance.
		self._disburse(5000)
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 3000)

	def test_transaction_list_filters_by_type_project_and_date(self):
		self._disburse(10000)  # Received row, dated 2026-07-20 (via request_date)
		self._expense_entry(3000, submit=True)  # Paid row, dated 2026-07-21

		received_only = pc.get_transaction_list(self.employee, transaction_type="Received")
		self.assertEqual(len(received_only), 1)
		self.assertTrue(all(r["received"] > 0 for r in received_only))

		paid_only = pc.get_transaction_list(self.employee, transaction_type="Paid")
		self.assertEqual(len(paid_only), 1)
		self.assertTrue(all(r["paid"] > 0 for r in paid_only))

		# Date-range filter narrows to just the expense day.
		ranged = pc.get_transaction_list(self.employee, from_date="2026-07-21", to_date="2026-07-21")
		self.assertEqual(len(ranged), 1)
		self.assertTrue(ranged[0]["paid"] > 0)

		# Both rows share self.project in this fixture, so filtering by it keeps both.
		by_project = pc.get_transaction_list(self.employee, project=self.project)
		self.assertEqual(len(by_project), 2)

	# --- amount paid can differ from the amount requested ---------------
	def _request(self, amount):
		return frappe.get_doc(
			{
				"doctype": "Petty Cash Request",
				"project": self.project,
				"request_date": "2026-07-20",
				"amount": amount,
				"purpose": "Float",
				"requested_by": self.user,
			}
		).insert(ignore_permissions=True)

	def test_partial_payment_posts_amount_paid_with_reason(self):
		req = self._request(15000)
		req.disburse(self._bank(), paid_amount=1500, amount_change_reason="Only 1,500 in the cash box")
		req.reload()
		self.assertEqual(req.status, "Disbursed")
		self.assertEqual(flt(req.amount), 15000)  # the request keeps what was asked for
		self.assertEqual(flt(req.paid_amount), 1500)
		self.assertEqual(req.amount_change_reason, "Only 1,500 in the cash box")
		# The Journal Entry moves what was actually paid, not what was requested.
		je = frappe.get_doc("Journal Entry", req.journal_entry)
		self.assertEqual(flt(je.accounts[0].debit_in_account_currency), 1500)
		self.assertEqual(flt(je.accounts[1].credit_in_account_currency), 1500)
		# So the holder's balance moves by 1,500.
		self.assertEqual(flt(pc.get_balance_amount_approved(self.employee)), 1500)

	def test_different_amount_without_reason_is_refused(self):
		req = self._request(15000)
		with self.assertRaises(frappe.ValidationError):
			req.disburse(self._bank(), paid_amount=1500)
		req.reload()
		self.assertEqual(req.status, "Requested")  # nothing was posted

	def test_same_amount_needs_no_reason(self):
		req = self._request(4000)
		req.disburse(self._bank(), paid_amount=4000)
		req.reload()
		self.assertEqual(req.status, "Disbursed")
		self.assertFalse(req.amount_change_reason)  # reason is only kept when the amount changed

	def test_reversal_clears_amount_paid(self):
		req = self._request(15000)
		req.disburse(self._bank(), paid_amount=12000, amount_change_reason="Short cash")
		req.reload()
		req.cancel_disbursement()
		req.reload()
		self.assertEqual(req.status, "Requested")
		self.assertFalse(req.paid_amount)
		self.assertFalse(req.amount_change_reason)

	def test_statement_shows_the_amount_paid_not_the_amount_requested(self):
		from buildsuite_core.api.petty_cash import holder_balances, statement

		req = self._request(15000)
		req.disburse(self._bank(), paid_amount=1500, amount_change_reason="Only 1,500 in the cash box")
		row = next(r for r in statement(self.employee) if r["ref"] == req.name)
		self.assertEqual(flt(row["in"]), 1500)
		# The statement agrees with the ledger-based balance.
		mine = next(r for r in holder_balances() if r["employee"] == self.employee)
		self.assertEqual(flt(mine["disbursed"]), 1500)

	def test_statement_falls_back_to_the_amount_for_an_older_disbursement(self):
		from buildsuite_core.api.petty_cash import statement

		req = self._request(4000)
		req.disburse(self._bank())
		# A request disbursed before Amount Paid existed has 0 there (the column's default).
		frappe.db.set_value("Petty Cash Request", req.name, "paid_amount", 0)
		row = next(r for r in statement(self.employee) if r["ref"] == req.name)
		self.assertEqual(flt(row["in"]), 4000)


class TestPettyCashGroupAccount(BuildSuiteTestCase):
	"""A Petty Cash set up as a group (holders beneath it) must resolve to a postable ledger:
	Journal Entries reject group accounts ("Please select a single account")."""

	def _account(self, name, parent, is_group):
		acc = frappe.new_doc("Account")
		acc.update(
			{
				"account_name": name,
				"company": self.company,
				"parent_account": parent,
				"is_group": is_group,
				"root_type": "Asset",
				"account_type": "" if is_group else "Cash",
			}
		)
		acc.insert(ignore_permissions=True)
		return acc.name

	def test_group_resolves_to_its_ledger_child(self):
		parent = frappe.db.get_value(
			"Account", {"account_name": "Cash In Hand", "company": self.company, "is_group": 1}, "name"
		) or frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 1, "root_type": "Asset"}, "name"
		)
		group = self._account(f"Test Petty {self._n}", parent, 1)
		leaf = self._account(f"Test Petty Float {self._n}", group, 0)
		self.assertEqual(pc._ledger_under(group), leaf)
		self.assertEqual(pc._ledger_under(leaf), leaf)

		frappe.db.set_single_value("BuildSuite Core Settings", "default_petty_cash_account", group)
		self.assertEqual(pc.get_petty_cash_account(self.company), leaf)

	def _default_company_group(self):
		return frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 1, "root_type": "Asset"}, "name"
		)

	def test_validate_rejects_group_and_non_cash(self):
		with self.assertRaises(frappe.ValidationError):
			pc.validate_petty_cash_account(self._default_company_group(), self.company)
		expense = frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 0, "root_type": "Expense"}, "name"
		)
		with self.assertRaises(frappe.ValidationError):
			pc.validate_petty_cash_account(expense, self.company)
		pc.validate_petty_cash_account(pc.resolve_petty_cash_account(self.company), self.company)

	def test_settings_form_rejects_a_group_default(self):
		settings = frappe.get_single("BuildSuite Core Settings")
		settings.default_petty_cash_account = self._default_company_group()
		with self.assertRaises(frappe.ValidationError):
			settings.save()

	def test_seed_replaces_a_stored_group_with_the_ledger(self):
		from buildsuite_core.utils.project import default_company

		if self.company != default_company():
			self.skipTest("setting is scoped to the default company")
		frappe.db.set_single_value(
			"BuildSuite Core Settings", "default_petty_cash_account", self._default_company_group()
		)
		seeded = pc.seed_default_petty_cash_account(self.company)
		self.assertTrue(seeded)
		self.assertFalse(frappe.db.get_value("Account", seeded, "is_group"))
		self.assertEqual(
			frappe.db.get_single_value("BuildSuite Core Settings", "default_petty_cash_account"), seeded
		)

	def test_ensure_account_never_returns_a_group(self):
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		parent = frappe.db.get_value(
			"Account", {"account_name": "Cash In Hand", "company": self.company, "is_group": 1}, "name"
		) or frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 1, "root_type": "Asset"}, "name"
		)
		name = f"Test Pool {self._n}"
		group = self._account(name, parent, 1)  # a chart that ships this name as a group
		got = _ensure_account(self.company, name, "Asset", "Cash", "Current Assets")
		self.assertNotEqual(got, group)
		self.assertFalse(frappe.db.get_value("Account", got, "is_group"))
		self.assertEqual(frappe.db.get_value("Account", got, "parent_account"), group)
		# idempotent
		self.assertEqual(_ensure_account(self.company, name, "Asset", "Cash", "Current Assets"), got)

	def test_disburse_rejects_a_group_pay_from(self):
		doc = frappe.new_doc("Petty Cash Request")
		doc.status = "Requested"
		doc.company = self.company
		with self.assertRaises(frappe.ValidationError):
			doc.disburse(self._default_company_group())
