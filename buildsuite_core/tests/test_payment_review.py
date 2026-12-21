# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Payment review (utils.payment_review, api.finance_payment): one approval flow for every payment,
set by switching on the "Payment Approval" Workflow. Off: payments post at once. On: every payment,
advances included, waits In Review until a role the workflow names submits or rejects it."""

import frappe
from frappe.utils import flt

from buildsuite_core.tests import test_finance_payment as _finance
from buildsuite_core.tests.base import BuildSuiteTestCase

PE = "Payment Entry"
WORKFLOW = "Payment Approval"
DIRECTOR = "BuildSuite Director"
ACCOUNTANT = "BuildSuite Accountant"
PM = "BuildSuite PM"


def _set_flow(active):
	frappe.db.set_value("Workflow", WORKFLOW, "is_active", 1 if active else 0)
	frappe.cache.hdel("workflow", PE)
	frappe.clear_document_cache("Workflow", WORKFLOW)


class TestPaymentReview(BuildSuiteTestCase):
	# The register's own fixtures (imported through the module, so its tests are not collected here).
	_customer = _finance.TestFinancePayment._customer
	_supplier = _finance.TestFinancePayment._supplier
	_cash = _finance.TestFinancePayment._cash
	_submitted_invoice = _finance.TestFinancePayment._submitted_invoice

	def setUp(self):
		super().setUp()
		if not frappe.db.exists("Workflow", WORKFLOW):
			from buildsuite_core.seed_workflows import create_workflow, definition

			create_workflow(definition(WORKFLOW))
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.cash = self._cash()
		_set_flow(True)

	def tearDown(self):
		frappe.set_user("Administrator")
		_set_flow(False)
		super().tearDown()

	def _user(self, *roles):
		email = f"uat-payrev-{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(*roles)
		return email

	def _receipt(self, invoice, amount):
		from buildsuite_core.api.invoice import record_receipt

		return record_receipt(
			invoice, amount=amount, date="2026-07-25", mode_of_payment="Cash", deposit_to=self.cash
		)

	def _outstanding(self, invoice):
		return flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount"))

	def _review(self, names, action, reason=None, user=None):
		from buildsuite_core.api.finance_payment import review_payments

		if user:
			frappe.set_user(user)
		try:
			return review_payments(names, action, reason)
		finally:
			frappe.set_user("Administrator")

	# --- flow off ----------------------------------------------------------------
	def test_with_no_flow_a_payment_is_posted_at_once(self):
		from buildsuite_core.api.finance_payment import list_review

		_set_flow(False)
		invoice = self._submitted_invoice(self._customer(), rate=40000)
		res = self._receipt(invoice, 40000)
		self.assertFalse(res["in_review"])
		self.assertEqual(frappe.db.get_value(PE, res["payment_entry"], "docstatus"), 1)
		self.assertAlmostEqual(self._outstanding(invoice), 0, places=2)
		self.assertFalse(list_review(company=self.company)["active"])

	# --- flow on -------------------------------------------------------------------
	def test_with_the_flow_a_payment_waits_in_review_and_balances_do_not_move(self):
		from buildsuite_core.api.finance_payment import list_payments, list_review

		invoice = self._submitted_invoice(self._customer(), rate=40000)
		res = self._receipt(invoice, 40000)
		self.assertTrue(res["in_review"])
		self.assertIn(DIRECTOR, res["approvers"])
		name = res["payment_entry"]
		self.assertEqual(frappe.db.get_value(PE, name, ["docstatus", "workflow_state"]), (0, "In Review"))
		self.assertAlmostEqual(self._outstanding(invoice), 40000, places=2)
		self.assertNotIn(name, {p["name"] for p in list_payments(company=self.company)})

		review = list_review(company=self.company)
		self.assertTrue(review["active"])
		row = next(r for r in review["rows"] if r["name"] == name)
		self.assertEqual(row["status"], "In Review")
		self.assertEqual(row["type"], "Invoice receipt")
		self.assertEqual(row["ref"], invoice)

	def test_an_advance_waits_in_review_too(self):
		from buildsuite_core.api.supplier_bill import record_advance

		res = record_advance(
			self._supplier(), amount=20000, date="2026-07-20", pay_from=self.cash, mode_of_payment="Cash"
		)
		self.assertTrue(res["in_review"])
		self.assertEqual(frappe.db.get_value(PE, res["payment_entry"], "docstatus"), 0)

	def test_the_approver_submits_it_without_payment_entry_rights(self):
		"""The Director only reads payments, yet the workflow's Submit step is theirs."""
		from buildsuite_core.api.finance_payment import get_payment

		director = self._user(DIRECTOR)
		self.assertFalse(frappe.has_permission(PE, "submit", user=director))
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]

		res = self._review([name], "submit", user=director)
		self.assertEqual(res, {"done": [name], "failed": []})
		self.assertEqual(frappe.db.get_value(PE, name, ["docstatus", "workflow_state"]), (1, "Submitted"))
		self.assertAlmostEqual(self._outstanding(invoice), 0, places=2)
		history = [h["action"] for h in get_payment(name)["history"]]
		self.assertEqual(history, ["Raised", "Submitted"])

	def test_who_is_not_named_on_the_step_cannot_submit(self):
		accountant = self._user(ACCOUNTANT)
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]

		res = self._review([name], "submit", user=accountant)
		self.assertEqual(res["done"], [])
		self.assertEqual(res["failed"][0]["name"], name)
		self.assertEqual(frappe.db.get_value(PE, name, "docstatus"), 0)

	def test_a_plain_submit_cannot_skip_the_review(self):
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(PE, name).submit()
		self.assertEqual(frappe.db.get_value(PE, name, "docstatus"), 0)

	def test_the_approver_follows_the_workflow(self):
		"""Name the PM on the steps instead of the Director, and the PM submits."""
		rows = frappe.get_all(
			"Workflow Transition", filters={"parent": WORKFLOW, "allowed": DIRECTOR}, pluck="name"
		)
		for row in rows:
			frappe.db.set_value("Workflow Transition", row, "allowed", PM)
		frappe.clear_document_cache("Workflow", WORKFLOW)
		pm, director = self._user(PM), self._user(DIRECTOR)
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]

		self.assertEqual(self._review([name], "submit", user=director)["done"], [])
		self.assertEqual(self._review([name], "submit", user=pm)["done"], [name])

	def test_reject_needs_a_reason_and_moves_nothing(self):
		from buildsuite_core.api.finance_payment import get_payment, list_review

		director = self._user(DIRECTOR)
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]

		with self.assertRaises(frappe.ValidationError):
			self._review([name], "reject", reason="  ", user=director)
		res = self._review([name], "reject", reason="Wrong account", user=director)
		self.assertEqual(res["done"], [name])
		self.assertEqual(frappe.db.get_value(PE, name, ["docstatus", "workflow_state"]), (0, "Rejected"))
		self.assertAlmostEqual(self._outstanding(invoice), 30000, places=2)

		row = next(r for r in list_review(company=self.company)["rows"] if r["name"] == name)
		self.assertEqual((row["status"], row["reject_reason"]), ("Rejected", "Wrong account"))
		history = get_payment(name)["history"]
		self.assertEqual(history[-1]["action"], "Rejected")
		self.assertEqual(history[-1]["comment"], "Wrong account")

	def test_several_at_once_and_one_refusal_does_not_stop_the_rest(self):
		director = self._user(DIRECTOR)
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		first = self._receipt(invoice, 10000)["payment_entry"]
		second = self._receipt(invoice, 10000)["payment_entry"]
		self._review([second], "reject", reason="Duplicate", user=director)

		res = self._review([first, second], "submit", user=director)
		self.assertEqual(res["done"], [first])
		self.assertEqual([f["name"] for f in res["failed"]], [second])
		self.assertEqual(frappe.db.get_value(PE, first, "docstatus"), 1)
		self.assertAlmostEqual(self._outstanding(invoice), 20000, places=2)

	def test_money_in_review_is_held_back_from_the_invoice(self):
		invoice = self._submitted_invoice(self._customer(), rate=30000)
		self._receipt(invoice, 20000)
		with self.assertRaises(frappe.ValidationError):
			self._receipt(invoice, 15000)
		self.assertTrue(self._receipt(invoice, 10000)["in_review"])

	def test_the_raiser_withdraws_it(self):
		from buildsuite_core.api.finance_payment import withdraw_payment

		invoice = self._submitted_invoice(self._customer(), rate=30000)
		name = self._receipt(invoice, 30000)["payment_entry"]
		other = self._user(ACCOUNTANT)
		frappe.set_user(other)
		try:
			with self.assertRaises(frappe.PermissionError):
				withdraw_payment(name)
		finally:
			frappe.set_user("Administrator")
		withdraw_payment(name)
		self.assertFalse(frappe.db.exists(PE, name))
