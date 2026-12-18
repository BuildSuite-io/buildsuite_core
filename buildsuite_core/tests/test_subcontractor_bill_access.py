# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Subcontractor Bill page's read endpoints check the reader's permission before they return
anything: someone who may not open a bill does not get its payments either, and someone who may
not pick a tax template does not get its rows."""

import frappe

from buildsuite_core.permissions.setup import grant_subcontractor_bill_money_permissions

# Import the module, not the class: a TestCase class in this module's namespace would run again here.
from buildsuite_core.tests import test_subcontractor_bill
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestSubcontractorBillAccess(BuildSuiteTestCase):
	_subcontractor = test_subcontractor_bill.TestSubcontractorBill._subcontractor
	_direct_bill = test_subcontractor_bill.TestSubcontractorBill._direct_bill

	def setUp(self):
		# Registered first so it runs last, after the rollback: the grant below changes the cached meta.
		self.addCleanup(frappe.clear_cache)
		super().setUp()
		# A bill's payments are its money, permission level 1: the level-1 rules (install / patch).
		grant_subcontractor_bill_money_permissions()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _persona_user(self, persona, prefix):
		email = f"{prefix}-sbill-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": prefix.upper(),
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		return email

	def _paid_bill(self):
		from buildsuite_core.api.subcontractor_bill import record_payment
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		bill.submit()
		record_payment(bill.name, amount=20000, date="2026-07-21", mode_of_payment="Cash", paid_from=cash)
		return bill.name

	def test_list_payments_refuses_a_user_who_cannot_read_the_bill(self):
		from buildsuite_core.api.subcontractor_bill import list_payments

		bill = self._paid_bill()
		# The Estimator has no Subcontractor Bill access at all.
		frappe.set_user(self._persona_user("Estimator", "est"))
		with self.assertRaises(frappe.PermissionError):
			list_payments(bill)

	def test_list_payments_lists_them_for_a_bill_reader(self):
		from buildsuite_core.api.subcontractor_bill import list_payments

		bill = self._paid_bill()
		frappe.set_user(self._persona_user("Accountant", "acc"))
		payments = list_payments(bill)
		self.assertEqual(len(payments), 1)
		self.assertAlmostEqual(payments[0]["amount"], 20000, places=2)

	def _tax_template(self):
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		account = _ensure_account(self.company, "Input Tax SBill", "Liability", "Tax", "Duties and Taxes")
		return (
			frappe.get_doc(
				{
					"doctype": "Purchase Taxes and Charges Template",
					"title": f"SBill Tax {frappe.generate_hash(length=6)}",
					"company": self.company,
					"taxes": [
						{
							"charge_type": "On Net Total",
							"account_head": account,
							"description": "VAT",
							"rate": 5,
						}
					],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def test_tax_template_rows_refuse_a_user_who_cannot_pick_the_template(self):
		from buildsuite_core.api.subcontractor_bill import get_tax_template_rows

		template = self._tax_template()
		# The HR Manager has no access to tax templates.
		frappe.set_user(self._persona_user("HR Manager", "hr"))
		with self.assertRaises(frappe.PermissionError):
			get_tax_template_rows(template)

	def test_tax_template_rows_for_a_billing_picker_role(self):
		from buildsuite_core.api.subcontractor_bill import get_tax_template_rows

		template = self._tax_template()
		# The Project Manager may pick a template (select, not read) and gets its rows.
		frappe.set_user(self._persona_user("Project Manager", "pm"))
		rows = get_tax_template_rows(template)
		self.assertEqual([(r["charge_type"], r["rate"]) for r in rows], [("On Net Total", 5)])

	def test_the_bill_list_is_read_as_the_user(self):
		"""list_bills used to read every bill whatever the caller's access: the Estimator (no
		Subcontractor Bill access) got every bill's amounts."""
		from buildsuite_core.api.subcontractor_bill import list_bills

		bill = self._direct_bill(self._subcontractor())
		frappe.set_user(self._persona_user("Estimator", "est"))
		with self.assertRaises(frappe.PermissionError):
			list_bills(self.project)
		frappe.set_user(self._persona_user("Accountant", "acc"))
		self.assertIn(bill.name, {b["name"] for b in list_bills(self.project)})

	def test_subcontract_actual_by_cost_code_reads_only_what_the_user_may(self):
		"""subcontract_actual_by_cost_code had no check: anyone signed in got a project's billed
		amounts. Now a user who may not read bills gets nothing."""
		from buildsuite_core.api.subcontract import subcontract_actual_by_cost_code

		bill = self._direct_bill(self._subcontractor())
		bill.lines[0].cost_code_group = "G1"
		bill.save(ignore_permissions=True)
		bill.submit()
		self.assertAlmostEqual(subcontract_actual_by_cost_code(self.project).get("G1"), 100000, places=2)
		frappe.set_user(self._persona_user("Estimator", "est"))
		try:
			out = subcontract_actual_by_cost_code(self.project)
		except frappe.PermissionError:
			out = {}  # no read on the project either
		self.assertEqual(out, {})
