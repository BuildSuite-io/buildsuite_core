# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Insights line-dataset endpoint — contract + the parent-permission gate."""

import frappe

from buildsuite_core.api.insights import line_dataset
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestInsightsLineDataset(BuildSuiteTestCase):
	def test_unknown_dataset_returns_empty(self):
		self.assertEqual(line_dataset("not-a-dataset"), [])

	def test_known_datasets_return_lists(self):
		# Each known line dataset returns a list (rows or empty), never errors, and every row
		# carries the flat keys the engine reads.
		for name in ("receiptLines", "consumptionLines", "expenses", "attendance"):
			rows = line_dataset(name)
			self.assertIsInstance(rows, list, name)
			for r in rows:
				self.assertIn("_key", r)
				self.assertIn("date", r)

	def test_gate_blocks_without_parent_read(self):
		# A user with no read on the parent DocType gets an empty list, mirroring the Vue gate.
		# Website User has none of the BuildSuite roles, so every parent read is denied.
		guest = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"insights-nobody-{self._n}@example.com",
				"first_name": "Nobody",
				"send_welcome_email": 0,
				"roles": [],
			}
		).insert(ignore_permissions=True)
		frappe.set_user(guest.name)
		try:
			for name in ("receiptLines", "consumptionLines", "expenses", "attendance"):
				self.assertEqual(line_dataset(name), [], name)
		finally:
			frappe.set_user("Administrator")


class TestInsightsLineDatasetRecordScope(BuildSuiteTestCase):
	"""Lines come from the parents the caller may read, record by record (get_list), not from
	every parent of a DocType the caller can read at all."""

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name

	def _holder(self, tag):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"insights-{tag}-{self._n}@example.com",
				"first_name": tag,
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles("BuildSuite Store Keeper")  # raises and reads its OWN expenses (if_owner)
		try:
			employee = frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": f"{tag} {self._n}",
					"employee_name": f"{tag} {self._n}",
					"company": self.company,
					"status": "Active",
					"date_of_joining": "2020-01-01",
					"date_of_birth": "1990-01-01",
					"gender": frappe.db.get_value("Gender", {}, "name") or "Male",
					"user_id": user.name,
				}
			).insert(ignore_permissions=True)
		except Exception as e:  # HR not configured on the site
			self.skipTest(f"cannot create Employee: {e}")
		return user.name, employee.name

	def _expense_for(self, employee):
		import json

		from buildsuite_core.api.expense_entry import save_expense
		from buildsuite_core.utils.petty_cash import resolve_petty_cash_account
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		resolve_petty_cash_account(self.company)
		account = _ensure_account(self.company, "Site Expenses", "Expense", "Expense Account", "Expenses")
		name = save_expense(  # as Administrator, finance: raised for the holder
			json.dumps(
				{
					"project": self.project,
					"paid_from": "petty",
					"employee": employee,
					"rows": [{"expense_account": account, "amount": 100}],
				}
			)
		)["name"]
		return frappe.get_all("Expense Entry Table", filters={"parent": name}, pluck="name")

	def test_an_own_scope_reader_gets_only_their_own_expense_lines(self):
		mine_user, mine_emp = self._holder("mine")
		_theirs_user, theirs_emp = self._holder("theirs")
		mine = self._expense_for(mine_emp)
		theirs = self._expense_for(theirs_emp)

		frappe.set_user(mine_user)
		try:
			keys = {r["_key"] for r in line_dataset("expenses")}
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(set(mine) <= keys)
		self.assertFalse(set(theirs) & keys)

		# Finance (here Administrator) still reads every holder's lines.
		keys = {r["_key"] for r in line_dataset("expenses")}
		self.assertTrue(set(mine + theirs) <= keys)
