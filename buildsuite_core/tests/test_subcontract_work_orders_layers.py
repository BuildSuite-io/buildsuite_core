# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontract "Work Orders" tile, in layers: the figures on an order, the order's lifecycle and
the actions the screen shows, and who may raise, submit or amend one.

Submit, the cancel block and the rate visibility are already in test_work_order_submittable.py and
test_work_order_rates.py; these tests cover the rest of the tile."""

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import subcontract as api
from buildsuite_core.tests.base import BuildSuiteTestCase

WORK_ORDER = "Subcontractor Work Order"


class _WorkOrderBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"WO Sub {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)

	def _order(self, lines=None, submit=False, retention=5):
		lines = lines or [
			{
				"scope": "Plastering",
				"uom": "Nos",
				"qty": 100,
				"rate": 250,
				"cost_code_type": "Group",
				"cost_code_group": "G-PLASTER",
			},
			{
				"scope": "Painting",
				"uom": "Nos",
				"qty": 40,
				"rate": 500,
				"cost_code_type": "Group",
				"cost_code_group": "G-PAINT",
			},
		]
		wo = frappe.get_doc(
			{
				"doctype": WORK_ORDER,
				"subcontractor": self.sub.name,
				"project": self.project,
				"company": self.company,
				"date": add_days(nowdate(), -10),
				"billing_basis": "Measured Quantity",
				"retention_percent": retention,
				"lines": lines,
			}
		).insert(ignore_permissions=True)
		if submit:
			wo.submit()
		return wo.reload()

	def _user(self, role):
		email = f"uat-wo-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the figures on an order ---------------------------------------------------------


class TestWorkOrderFigures(_WorkOrderBase):
	def test_each_line_is_qty_times_rate_and_the_total_is_their_sum(self):
		wo = self._order()
		out = api.get_work_order(wo.name)

		amounts = {line["scope"]: flt(line["amount"]) for line in out["lines"]}
		self.assertEqual(amounts["Plastering"], 25000)  # 100 Sqm x 250
		self.assertEqual(amounts["Painting"], 20000)  # 40 Sqm x 500
		self.assertEqual(flt(out["total_value"]), 45000)
		self.assertEqual(flt(out["retention_percent"]), 5)

	def test_a_line_with_no_quantity_adds_nothing_to_the_total(self):
		wo = self._order(
			lines=[
				{"scope": "Plastering", "uom": "Nos", "qty": 100, "rate": 250},
				{"scope": "Spare", "uom": "Nos", "qty": 0, "rate": 999},
			]
		)
		self.assertEqual(flt(api.get_work_order(wo.name)["total_value"]), 25000)


# --- Layer 2: the lifecycle and the actions the screen shows ----------------------------------


class TestWorkOrderLifecycle(_WorkOrderBase):
	def test_the_actions_follow_the_status(self):
		draft = self._order()
		self.assertEqual(api.get_work_order(draft.name)["actions"], ["edit", "submit", "delete"])

		submitted = self._order(submit=True)
		self.assertEqual(
			api.get_work_order(submitted.name)["actions"],
			["record_measurement", "bill_progress", "cancel"],
		)

		api.cancel_work_order(submitted.name)
		self.assertEqual(api.get_work_order(submitted.name)["actions"], ["amend", "delete"])

	def test_only_a_cancelled_order_can_be_amended(self):
		draft = self._order()
		submitted = self._order(submit=True)
		self.assertRaises(frappe.ValidationError, api.amend_work_order, draft.name)
		self.assertRaises(frappe.ValidationError, api.amend_work_order, submitted.name)

	def test_a_submitted_order_cannot_be_changed_by_a_save(self):
		submitted = self._order(submit=True)
		payload_lines = [{"scope": "Plastering", "uom": "Nos", "qty": 1, "rate": 1}]
		self.assertRaises(
			frappe.ValidationError,
			api.save_work_order,
			name=submitted.name,
			subcontractor=self.sub.name,
			project=self.project,
			lines=frappe.as_json(payload_lines),
		)
		# Still the original total.
		self.assertEqual(flt(frappe.db.get_value(WORK_ORDER, submitted.name, "total_value")), 45000)

	def test_a_cancelled_order_can_be_amended_into_an_editable_draft(self):
		submitted = self._order(submit=True)
		api.cancel_work_order(submitted.name)
		fixed = api.amend_work_order(submitted.name)

		self.assertEqual(fixed["status"], "Draft")
		self.assertEqual(fixed["amended_from"], submitted.name)
		self.assertEqual(api.get_work_order(submitted.name)["status"], "Cancelled")
		self.assertEqual(flt(fixed["total_value"]), 45000)


# --- Layer 3: who may raise, submit and amend ----------------------------------------------------


class TestWorkOrderAccess(_WorkOrderBase):
	def test_an_estimator_reads_an_order_but_cannot_raise_one(self):
		estimator = self._user("BuildSuite Estimator")
		wo = self._order(submit=True)
		self.assertEqual(self._as(estimator, api.get_work_order, wo.name)["status"], "Submitted")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			estimator,
			api.save_work_order,
			subcontractor=self.sub.name,
			project=self.project,
			lines=frappe.as_json([{"scope": "Plastering", "uom": "Nos", "qty": 1, "rate": 1}]),
		)

	def test_an_accountant_reads_an_order_but_cannot_submit_it(self):
		accountant = self._user("BuildSuite Accountant")
		draft = self._order()
		self.assertRaises(frappe.PermissionError, self._as, accountant, api.submit_work_order, draft.name)

	def test_a_quantity_surveyor_raises_submits_and_cancels(self):
		qs = self._user("BuildSuite QS")
		created = self._as(
			qs,
			api.save_work_order,
			subcontractor=self.sub.name,
			project=self.project,
			date=add_days(nowdate(), -3),
			billing_basis="Measured Quantity",
			lines=frappe.as_json([{"scope": "Plastering", "uom": "Nos", "qty": 10, "rate": 100}]),
		)
		self.assertEqual(created["status"], "Draft")
		submitted = self._as(qs, api.submit_work_order, created["name"])
		self.assertEqual(submitted["status"], "Submitted")
		cancelled = self._as(qs, api.cancel_work_order, created["name"])
		self.assertEqual(cancelled["status"], "Cancelled")
