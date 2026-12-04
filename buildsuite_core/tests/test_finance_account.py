# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Bank & Cash Accounts setting (S229) — the finance-account master CRUD."""

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import finance_account as fa
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestFinanceAccount(BuildSuiteTestCase):
	def test_create_list_delete(self):
		rec = fa.save_finance_account(name=f"UAT Cash {self._n}", type="Cash", opening_balance=0)
		self.assertEqual(rec["type"], "Cash")
		self.assertEqual(rec["current_balance"], 0)

		listed = fa.list_finance_accounts()
		self.assertIn(rec["id"], [a["id"] for a in listed])

		self.assertEqual(fa.delete_finance_account(rec["id"]), {"ok": True})
		self.assertNotIn(rec["id"], [a["id"] for a in fa.list_finance_accounts()])

	def test_a_new_petty_cash_account_becomes_the_petty_cash_float(self):
		rec = fa.save_finance_account(name=f"UAT Float {self._n}", type="Petty Cash")
		self.assertEqual(rec["type"], "Petty Cash")
		self.assertEqual(
			frappe.db.get_single_value("BuildSuite Core Settings", "default_petty_cash_account"),
			rec["id"],
		)
		listed = {a["id"]: a["type"] for a in fa.list_finance_accounts()}
		self.assertEqual(listed[rec["id"]], "Petty Cash")
		self.assertEqual(list(listed.values()).count("Petty Cash"), 1)

	def _gl_balance(self, account):
		return fa._ledger_balance(account, frappe.db.get_value("Account", account, "company"))

	def test_the_opening_balance_is_posted_to_the_ledger(self):
		rec = fa.save_finance_account(name=f"UAT Opening {self._n}", type="Bank", opening_balance=1000)
		entry = rec["opening_entry"]
		self.assertTrue(entry)
		self.assertTrue(rec["opening_posted"])
		je = frappe.get_doc("Journal Entry", entry)
		self.assertEqual((je.docstatus, je.voucher_type, je.is_opening), (1, "Opening Entry", "Yes"))
		self.assertEqual(str(je.posting_date), rec["opening_date"])
		offset = next(a for a in je.accounts if a.account != rec["id"])
		self.assertEqual(frappe.db.get_value("Account", offset.account, "account_type"), "Temporary")
		self.assertEqual(flt(offset.credit_in_account_currency), 1000)
		# The ledger holds the opening, and the page's balance is the ledger's (not opening + ledger).
		self.assertEqual(self._gl_balance(rec["id"]), 1000)
		self.assertEqual(rec["current_balance"], 1000)
		# Saved again unchanged: the same entry.
		again = fa.save_finance_account(
			name=rec["name"], type="Bank", opening_balance=1000, account=rec["id"]
		)
		self.assertEqual(again["opening_entry"], entry)
		self.assertRaises(frappe.ValidationError, fa.delete_finance_account, rec["id"])

	def test_changing_the_opening_replaces_its_entry(self):
		rec = fa.save_finance_account(name=f"UAT Change {self._n}", type="Cash", opening_balance=1000)
		first = rec["opening_entry"]
		day = add_days(rec["opening_date"], 1)
		rec = fa.save_finance_account(
			name=rec["name"], type="Cash", opening_balance=-250, account=rec["id"], opening_date=day
		)
		self.assertEqual(frappe.db.get_value("Journal Entry", first, "docstatus"), 2)
		self.assertNotEqual(rec["opening_entry"], first)
		self.assertEqual(rec["opening_date"], str(day))
		self.assertEqual(self._gl_balance(rec["id"]), -250)  # an overdrawn opening credits the account
		rec = fa.save_finance_account(name=rec["name"], type="Cash", opening_balance=0, account=rec["id"])
		self.assertIsNone(rec["opening_entry"])
		self.assertEqual(self._gl_balance(rec["id"]), 0)
		self.assertRaises(
			frappe.ValidationError,
			fa.save_finance_account,
			name=rec["name"],
			type="Cash",
			opening_balance=10,
			account=rec["id"],
			opening_date=add_days(nowdate(), 1),
		)

	def test_the_patch_posts_openings_entered_before(self):
		from buildsuite_core.patches import add_opening_balance_journal_entries as patch

		rec = fa.save_finance_account(name=f"UAT Legacy {self._n}", type="Cash", opening_balance=0)
		frappe.db.set_value("Account", rec["id"], "bs_opening_balance", 400)  # stored, not posted
		listed = {a["id"]: a for a in fa.list_finance_accounts()}[rec["id"]]
		self.assertFalse(listed["opening_posted"])
		self.assertEqual(listed["current_balance"], 400)  # still counted until posted

		patch.execute()
		patch.execute()  # idempotent
		listed = {a["id"]: a for a in fa.list_finance_accounts()}[rec["id"]]
		self.assertTrue(listed["opening_posted"])
		self.assertEqual(self._gl_balance(rec["id"]), 400)
		self.assertEqual(listed["current_balance"], 400)

	def test_account_no_persists_for_bank(self):
		rec = fa.save_finance_account(
			name=f"UAT Bank {self._n}", type="Bank", account_no="998877", opening_balance=0
		)
		try:
			self.assertEqual(rec["account_no"], "998877")
			self.assertEqual(rec["type"], "Bank")
		finally:
			fa.delete_finance_account(rec["id"])

	def test_non_finance_role_cannot_manage(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"fa-se-{self._n}@example.com",
				"first_name": "FA SE",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": "Site Engineer",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(user.name)
		try:
			self.assertRaises(
				frappe.PermissionError,
				fa.save_finance_account,
				name=f"Blocked {self._n}",
				type="Cash",
			)
		finally:
			frappe.set_user("Administrator")
