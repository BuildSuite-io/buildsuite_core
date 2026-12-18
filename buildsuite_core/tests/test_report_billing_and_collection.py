# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Billing and Collection, the Site Execution report: one row per submitted client invoice on a
project (raised, due, days overdue, invoiced, received, outstanding), the four summary cards,
the filters, the project scope and who may open it. Invoices and receipts are made through the
same APIs the Project Finance screens use, so the numbers come from real documents."""

import json

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api.invoice import record_receipt, save_invoice, submit_invoice
from buildsuite_core.buildsuite_core.report.billing_and_collection import billing_and_collection as report
from buildsuite_core.tests.test_project_scope import _ScopeBase
from buildsuite_core.utils.subcontract_billing import _ensure_account

REPORT = "Billing and Collection"
OPEN_TO = ("Director / Owner", "Project Manager", "Accountant", "BuildSuite Administrator")
REFUSED = ("Quantity Surveyor", "Site Engineer", "Procurement Officer", "Estimator")
COLUMNS = (
	"Invoice",
	"Customer",
	"Raised",
	"Due",
	"Overdue (days)",
	"Invoiced",
	"Received",
	"Outstanding",
	"Retention",
)


class TestBillingAndCollection(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()
		self.customer = self._make_customer().name
		self.other_customer = self._make_customer().name
		self.cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")

	# --- helpers -------------------------------------------------------------------------
	def _invoice(self, project, amount, posting=None, due=None, customer=None, submit=True):
		posting = posting or self.today
		name = save_invoice(
			json.dumps(
				{
					"customer": customer or self.customer,
					"project": project,
					"date": posting,
					"due_date": due or add_days(posting, 30),
					"items": [{"description": "Milestone", "qty": 1, "rate": amount}],
				}
			)
		)["name"]
		if submit:
			submit_invoice(name)
		return name

	def _receive(self, invoice, amount):
		return record_receipt(
			invoice, amount=amount, date=self.today, mode_of_payment="Cash", deposit_to=self.cash
		)

	def _run(self, filters):
		columns, data, _, _, summary = report.execute(dict(filters))
		self.assertEqual(tuple(c["label"] for c in columns), COLUMNS)
		return data, {s["label"]: s["value"] for s in summary}

	def _row(self, data, invoice):
		return next(r for r in data if r["invoice"] == invoice)

	def _can_open(self, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", REPORT).is_permitted())
		finally:
			frappe.set_user("Administrator")

	# --- the rows ------------------------------------------------------------------------
	def test_without_a_project_there_are_no_rows_and_no_summary(self):
		columns, data, _, _, summary = report.execute({})
		self.assertEqual(data, [])
		self.assertEqual(summary, [])
		self.assertEqual(tuple(c["label"] for c in columns), COLUMNS)

	def test_each_submitted_invoice_is_one_row_with_its_amounts(self):
		big = self._invoice(self.mine, 100000)
		small = self._invoice(self.mine, 50000)
		data, cards = self._run({"project": self.mine})
		self.assertEqual({r["invoice"] for r in data}, {big, small})
		row = self._row(data, big)
		self.assertEqual(flt(row["invoiced"]), 100000)
		self.assertEqual(flt(row["received"]), 0)
		self.assertEqual(flt(row["outstanding"]), 100000)
		self.assertEqual(row["overdue_days"], 0)
		self.assertEqual(row["customer"], self.customer)
		self.assertEqual(str(row["due_date"]), str(add_days(self.today, 30)))
		self.assertEqual(flt(self._row(data, small)["invoiced"]), 50000)
		self.assertEqual(flt(cards["Invoiced"]), 150000)
		self.assertEqual(flt(cards["Received"]), 0)
		self.assertEqual(flt(cards["Overdue"]), 0)

	def test_newest_invoice_first(self):
		older = self._invoice(self.mine, 10000, posting=add_days(self.today, -20))
		newer = self._invoice(self.mine, 20000, posting=add_days(self.today, -2))
		data, _ = self._run({"project": self.mine})
		self.assertEqual([r["invoice"] for r in data], [newer, older])

	def test_a_receipt_moves_money_from_outstanding_to_received(self):
		invoice = self._invoice(self.mine, 100000)
		self._receive(invoice, 40000)
		data, cards = self._run({"project": self.mine})
		row = self._row(data, invoice)
		self.assertEqual(flt(row["received"]), 40000)
		self.assertEqual(flt(row["outstanding"]), 60000)
		self.assertEqual(flt(cards["Received"]), 40000)

	def test_retention_is_shown_as_a_dash_on_every_row(self):
		self._invoice(self.mine, 100000)
		data, cards = self._run({"project": self.mine})
		self.assertTrue(data)
		self.assertTrue(all(r["retention"] == "—" for r in data))
		self.assertEqual(cards["Retention held"], "—")

	def test_drafts_and_other_projects_are_left_out(self):
		draft = self._invoice(self.mine, 70000, submit=False)
		theirs = self._invoice(self.theirs, 30000)
		data, cards = self._run({"project": self.mine})
		invoices = {r["invoice"] for r in data}
		self.assertNotIn(draft, invoices)
		self.assertNotIn(theirs, invoices)
		self.assertEqual(flt(cards["Invoiced"]), 0)

	# --- overdue -------------------------------------------------------------------------
	def test_an_unpaid_invoice_past_its_due_date_is_overdue_by_the_days_late(self):
		invoice = self._invoice(
			self.mine, 80000, posting=add_days(self.today, -40), due=add_days(self.today, -10)
		)
		data, cards = self._run({"project": self.mine})
		self.assertEqual(self._row(data, invoice)["overdue_days"], 10)
		self.assertEqual(flt(cards["Overdue"]), 80000)

	def test_a_paid_invoice_past_its_due_date_is_not_overdue(self):
		invoice = self._invoice(
			self.mine, 20000, posting=add_days(self.today, -40), due=add_days(self.today, -10)
		)
		self._receive(invoice, 20000)
		data, cards = self._run({"project": self.mine})
		self.assertEqual(self._row(data, invoice)["overdue_days"], 0)
		self.assertEqual(flt(cards["Overdue"]), 0)

	def test_only_the_unpaid_part_of_an_overdue_invoice_counts_as_overdue(self):
		invoice = self._invoice(
			self.mine, 50000, posting=add_days(self.today, -20), due=add_days(self.today, -5)
		)
		self._receive(invoice, 20000)
		data, cards = self._run({"project": self.mine})
		self.assertEqual(self._row(data, invoice)["overdue_days"], 5)
		self.assertEqual(flt(cards["Overdue"]), 30000)

	def test_an_invoice_not_yet_due_is_not_overdue(self):
		invoice = self._invoice(self.mine, 60000, due=add_days(self.today, 10))
		data, cards = self._run({"project": self.mine})
		self.assertEqual(self._row(data, invoice)["overdue_days"], 0)
		self.assertEqual(flt(cards["Overdue"]), 0)

	# --- filters -------------------------------------------------------------------------
	def test_the_customer_filter_narrows_to_one_customer(self):
		mine = self._invoice(self.mine, 10000)
		theirs = self._invoice(self.mine, 20000, customer=self.other_customer)
		data, _ = self._run({"project": self.mine, "customer": self.customer})
		invoices = {r["invoice"] for r in data}
		self.assertIn(mine, invoices)
		self.assertNotIn(theirs, invoices)

	def test_the_invoice_filter_shows_just_that_invoice(self):
		wanted = self._invoice(self.mine, 10000)
		self._invoice(self.mine, 20000)
		data, _ = self._run({"project": self.mine, "invoice": wanted})
		self.assertEqual([r["invoice"] for r in data], [wanted])

	def test_the_date_range_applies_to_the_posting_date(self):
		early = self._invoice(self.mine, 10000, posting=add_days(self.today, -30))
		late = self._invoice(self.mine, 20000, posting=add_days(self.today, -5))
		data, _ = self._run(
			{"project": self.mine, "from_date": add_days(self.today, -10), "to_date": self.today}
		)
		invoices = {r["invoice"] for r in data}
		self.assertIn(late, invoices)
		self.assertNotIn(early, invoices)

	def test_overdue_only_keeps_invoices_that_are_late_and_unpaid(self):
		late = self._invoice(
			self.mine, 10000, posting=add_days(self.today, -30), due=add_days(self.today, -5)
		)
		on_time = self._invoice(self.mine, 20000)
		data, _ = self._run({"project": self.mine, "overdue_only": 1})
		self.assertEqual([r["invoice"] for r in data], [late])
		self.assertNotIn(on_time, [r["invoice"] for r in data])

	# --- who may open it ----------------------------------------------------------------
	def test_the_report_is_open_to_the_roles_its_tile_names(self):
		if not frappe.db.exists("Report", REPORT):
			self.skipTest(f"Report {REPORT!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(self._user(persona)))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(self._user(persona)))
