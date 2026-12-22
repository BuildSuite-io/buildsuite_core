# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontract "Subcontractor Bills" tile, in layers: who may open a bill, who may prepare one, and
who may submit or remove one.

The bill's figures, its Purchase Invoice, its payments, advances and the measurement-book rules are
already in test_subcontractor_bill.py and the register tests; these tests cover the access rules
the tile depends on."""

import frappe

from buildsuite_core.api import subcontractor_bill as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class _BillAccessBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Bill Sub {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)
		# A draft direct bill (no work order, no measurement book), made as Administrator.
		self.bill = (
			frappe.get_doc(
				{
					"doctype": "Subcontractor Bill",
					"is_direct": 1,
					"subcontractor": self.sub.name,
					"project": self.project,
					"company": self.company,
					"date": "2026-07-20",
					"retention_percent": 10,
					"lines": [{"scope": "Site clearance", "this_period_amount": 50000}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _user(self, role):
		email = f"uat-bill-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestBillAccess(_BillAccessBase):
	def test_an_estimator_has_no_bill_access(self):
		# The Estimator ruling: no Subcontractor Bill right at all, so the bill is not theirs to open.
		estimator = self._user("BuildSuite Estimator")
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.get_bill, self.bill)
		# The list is read with get_list, which refuses a role with no read at all.
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.list_bills)

	def test_a_site_engineer_reads_a_bill_but_cannot_submit_it(self):
		engineer = self._user("BuildSuite Site Engineer")
		self.assertEqual(self._as(engineer, api.get_bill, self.bill)["status"], "Draft")
		self.assertRaises(frappe.PermissionError, self._as, engineer, api.submit_bill, self.bill)

	def test_a_project_manager_prepares_a_bill_but_the_qs_submits_it(self):
		pm = self._user("BuildSuite PM")
		frappe.set_user(pm)
		try:
			doc = frappe.get_doc("Subcontractor Bill", self.bill)
			doc.retention_percent = 12  # the PM sets the retention on the draft
			doc.save()  # the PM prepares: edits the draft
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Subcontractor Bill", self.bill, "retention_percent"), 12)
		self.assertRaises(frappe.PermissionError, self._as, pm, api.submit_bill, self.bill)

	def test_a_director_oversees_bills_but_cannot_remove_one(self):
		director = self._user("BuildSuite Director")
		self.assertEqual(self._as(director, api.get_bill, self.bill)["name"], self.bill)
		self.assertRaises(frappe.PermissionError, self._as, director, api.delete_bill, self.bill)
		self.assertTrue(frappe.db.exists("Subcontractor Bill", self.bill))

	def test_an_accountant_can_remove_a_draft_bill(self):
		accountant = self._user("BuildSuite Accountant")
		self._as(accountant, api.delete_bill, self.bill)
		self.assertFalse(frappe.db.exists("Subcontractor Bill", self.bill))
