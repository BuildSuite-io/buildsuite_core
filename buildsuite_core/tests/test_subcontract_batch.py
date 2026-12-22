# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Work Order billed-per-line (the SOV's Billed / % Complete columns) and the rule that a
Measurement Book can't go back to Draft once a submitted bill has billed it."""

import frappe
from frappe.utils import flt

from buildsuite_core.api.subcontract import get_wo_billed_by_line, revert_measurement_book
from buildsuite_core.permissions.setup import grant_subcontractor_bill_money_permissions
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestSubcontractBatch(BuildSuiteTestCase):
	def setUp(self):
		# Registered first so it runs last, after the rollback: the grant below changes the cached meta.
		self.addCleanup(frappe.clear_cache)
		super().setUp()
		# A bill's amounts are permission level 1: the level-1 rules (install / patch), in this test.
		grant_subcontractor_bill_money_permissions()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.addCleanup(frappe.set_user, "Administrator")

	# --- builders --------------------------------------------------------
	def _subcontractor(self):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)

	def _work_order(self):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": self._subcontractor().name,
				"project": self.project,
				"company": self.company,
				"date": "2026-07-01",
				"retention_percent": 5,
				"lines": [
					{"scope": "Tiling", "uom": "Nos", "qty": 100, "rate": 85},
					{"scope": "Grouting", "uom": "Nos", "qty": 50, "rate": 10},
				],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo.reload()

	def _certified_mb(self, wo, qtys):
		"""A certified MB measuring `qtys` (one per WO line, None to skip a line)."""
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": self.project,
				"date": "2026-07-05",
				"entries": [
					{"description": "work", "work_order_line": line.name, "quantity": q, "is_deduction": 0}
					for line, q in zip(wo.lines, qtys, strict=False)
					if q
				],
			}
		).insert(ignore_permissions=True)
		mb.db_set("status", "Certified")
		return mb

	def _bill(self, wo, submit=True):
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		bill.fetch_lines()
		bill.insert(ignore_permissions=True)
		if submit:
			bill.submit()
		return bill

	def _user(self, *roles):
		return (
			frappe.get_doc(
				{
					"doctype": "User",
					"email": f"sc-batch-{frappe.generate_hash(length=6)}@example.com",
					"first_name": "SC",
					"send_welcome_email": 0,
					"roles": [{"role": r} for r in roles],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	# --- ISS-387: billed per SOV line ------------------------------------
	def test_billed_per_line_counts_submitted_bills_only(self):
		wo = self._work_order()
		tiling, grouting = wo.lines[0].name, wo.lines[1].name
		self._certified_mb(wo, [40, 10])
		self._bill(wo)  # submitted: 40 x 85 + 10 x 10
		self._certified_mb(wo, [20, None])
		cancelled = self._bill(wo)  # 20 x 85, then cancelled
		cancelled.cancel()
		self._bill(wo, submit=False)  # a draft re-claims the 20: not billed yet

		billed = get_wo_billed_by_line(wo.name)
		self.assertEqual(flt(billed.get(tiling)), 40 * 85)
		self.assertEqual(flt(billed.get(grouting)), 10 * 10)

	def test_billed_per_line_follows_the_callers_rights(self):
		wo = self._work_order()
		self._certified_mb(wo, [40, None])
		self._bill(wo)

		# QS reads both the work order and its bills
		frappe.set_user(self._user("BuildSuite QS"))
		self.assertEqual(flt(get_wo_billed_by_line(wo.name).get(wo.lines[0].name)), 40 * 85)

		# The Estimator reads work orders but no bills: nothing billed shown, no error
		frappe.set_user(self._user("BuildSuite Estimator"))
		self.assertEqual(get_wo_billed_by_line(wo.name), {})

		# No Subcontract role at all: refused
		frappe.set_user(self._user("BuildSuite Foreman"))
		with self.assertRaises(frappe.PermissionError):
			get_wo_billed_by_line(wo.name)

	# --- ISS-461: revert a billed MB --------------------------------------
	def test_revert_refused_once_billed(self):
		wo = self._work_order()
		mb = self._certified_mb(wo, [40, None])
		bill = self._bill(wo)
		with self.assertRaises(frappe.ValidationError) as ctx:
			revert_measurement_book(mb.name)
		self.assertIn(bill.name, str(ctx.exception))
		self.assertEqual(frappe.db.get_value("Measurement Book", mb.name, "status"), "Certified")

	def test_revert_allowed_when_not_billed(self):
		wo = self._work_order()
		mb = self._certified_mb(wo, [40, None])
		self._bill(wo, submit=False)  # a draft has billed nothing yet
		self.assertEqual(revert_measurement_book(mb.name)["status"], "Draft")

	def test_revert_allowed_once_the_bill_is_cancelled(self):
		wo = self._work_order()
		mb = self._certified_mb(wo, [40, None])
		self._bill(wo).cancel()
		self.assertEqual(revert_measurement_book(mb.name)["status"], "Draft")

	def test_revert_allowed_for_a_measurement_no_bill_reached(self):
		"""Billed 40 of the 40 the first MB measured; a later MB's 30 is still unbilled."""
		wo = self._work_order()
		self._certified_mb(wo, [40, None])
		self._bill(wo)
		later = self._certified_mb(wo, [30, None])
		self.assertEqual(revert_measurement_book(later.name)["status"], "Draft")

	def test_revert_refused_for_a_manpower_bill_raised_from_it(self):
		"""A man-day bill names the MB it was raised from (source_measurement_book)."""
		wo = self._work_order()
		mb = self._certified_mb(wo, [None, 5])
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": wo.subcontractor,
				"project": self.project,
				"company": self.company,
				"date": "2026-07-20",
				"retention_percent": 0,
				"source_measurement_book": mb.name,
				"lines": [{"scope": "Man-days", "this_period_amount": 5000}],
			}
		).insert(ignore_permissions=True)
		bill.submit()
		with self.assertRaises(frappe.ValidationError) as ctx:
			revert_measurement_book(mb.name)
		self.assertIn(bill.name, str(ctx.exception))
