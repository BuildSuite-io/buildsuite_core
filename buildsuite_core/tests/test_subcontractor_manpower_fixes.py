# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor manpower and bill totals, as the site and the office see them:

- one subcontractor can record each of its work orders on the same day and shift, but not two
  entries on the same work order and shift;
- the field app counts work orders (one entry each per day), not subcontractors;
- a draft bill is not billed; Paid is measured from the invoice's rounded total and never goes
  negative."""

from unittest import mock

import frappe
from frappe.utils import nowdate

from buildsuite_core.api import subcontractor_bill as bill_api
from buildsuite_core.api import subcontractor_manpower as manpower_api
from buildsuite_core.api.field import _subcontractors_to_record
from buildsuite_core.api.field_attendance_app import get_subcontractor_day
from buildsuite_core.tests.test_subcontractor_manpower_layers import _ManpowerBase


class TestManpowerPerWorkOrder(_ManpowerBase):
	def test_one_subcontractor_records_two_work_orders_on_the_same_day(self):
		wo_a = self._work_order(self.sub)
		wo_b = self._work_order(self.sub)
		today = nowdate()
		first = self._entry(wo_a, today, self._masons(wo_a, 4))
		second = self._entry(wo_b, today, self._masons(wo_b, 3))
		self.assertEqual((first.docstatus, second.docstatus), (1, 1))

	def test_a_second_entry_on_the_same_work_order_and_shift_is_refused(self):
		wo = self._work_order(self.sub)
		today = nowdate()
		self._entry(wo, today, self._masons(wo, 4))
		dup = self._entry(wo, today, self._masons(wo, 2), submit=False)
		with self.assertRaises(frappe.ValidationError):
			dup.submit()

	def test_the_other_shift_on_the_same_work_order_is_allowed(self):
		wo = self._work_order(self.sub)
		today = nowdate()
		self._entry(wo, today, self._masons(wo, 4), shift="Day")
		night = self._entry(wo, today, self._masons(wo, 2), shift="Night")
		self.assertEqual(night.docstatus, 1)

	def test_the_tile_and_the_day_count_work_orders_not_subcontractors(self):
		wo_a = self._work_order(self.sub)
		self._work_order(self.sub)
		today = nowdate()
		self._entry(wo_a, today, self._masons(wo_a, 4))

		tile = _subcontractors_to_record(self.project, today)
		self.assertEqual((tile["total"], tile["left"]), (2, 1))

		day = get_subcontractor_day(self.project)
		self.assertEqual((day["count"], day["recorded"]), (2, 1))
		row = next(r for r in day["rows"] if r["subcontractor"] == self.sub.name)
		self.assertFalse(row["done"])
		done_flags = sorted(w["done"] for w in row["work_orders"])
		self.assertEqual(done_flags, [False, True])

	def test_a_subcontractor_is_done_once_every_work_order_is_recorded(self):
		wo_a = self._work_order(self.sub)
		wo_b = self._work_order(self.sub)
		today = nowdate()
		self._entry(wo_a, today, self._masons(wo_a, 4))
		self._entry(wo_b, today, self._masons(wo_b, 3))
		day = get_subcontractor_day(self.project)
		row = next(r for r in day["rows"] if r["subcontractor"] == self.sub.name)
		self.assertTrue(row["done"])
		self.assertEqual(row["headcount"], 7)


class TestBillTotalsAreMeasuredFromTheInvoice(_ManpowerBase):
	def test_invoiced_total_is_the_rounded_total_when_the_invoice_rounds(self):
		# A bill of 4,987.50 invoiced as 4,988: ERPNext measures outstanding from 4,988.
		pi = frappe._dict(grand_total=4987.5, rounded_total=4988)
		self.assertEqual(bill_api._invoiced_total(pi), 4988)

	def test_invoiced_total_falls_back_to_the_grand_total(self):
		pi = frappe._dict(grand_total=4987.5, rounded_total=0)
		self.assertEqual(bill_api._invoiced_total(pi), 4987.5)

	def test_paid_is_zero_not_negative_before_any_payment(self):
		doc = frappe._dict(purchase_invoice="ACC-PINV-TEST")
		pi = {"grand_total": 4987.5, "rounded_total": 4988, "outstanding_amount": 4988, "status": "Unpaid"}
		with (
			mock.patch.object(frappe.db, "exists", return_value=True),
			mock.patch.object(frappe.db, "get_value", return_value=frappe._dict(pi)),
		):
			summary = bill_api._payment_summary(doc)
		self.assertEqual(summary["paid"], 0)
		self.assertEqual(summary["outstanding"], 4988)
		self.assertEqual(summary["status"], "Unpaid")

	def test_paid_after_a_part_payment_is_the_rounded_total_less_outstanding(self):
		doc = frappe._dict(purchase_invoice="ACC-PINV-TEST")
		pi = {
			"grand_total": 4987.5,
			"rounded_total": 4988,
			"outstanding_amount": 2988,
			"status": "Partly Paid",
		}
		with (
			mock.patch.object(frappe.db, "exists", return_value=True),
			mock.patch.object(frappe.db, "get_value", return_value=frappe._dict(pi)),
		):
			summary = bill_api._payment_summary(doc)
		self.assertEqual(summary["paid"], 2000)
		self.assertEqual(summary["status"], "Partly Paid")

	def test_billed_by_work_order_leaves_out_a_draft_bill(self):
		wo = self._work_order(self.sub)
		draft = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"work_order": wo.name,
				"date": nowdate(),
				"gross": 4000,
				"docstatus": 0,
			}
		)
		draft.flags.ignore_validate = True
		draft.insert(ignore_permissions=True, ignore_mandatory=True)
		frappe.db.set_value("Subcontractor Bill", draft.name, "gross", 4000)

		counted = manpower_api.labour_count(project=self.project)
		row = next(r for r in counted["rows"] if r["subcontractor"] == self.sub.name)
		self.assertEqual(row["billed"], 0)
		self.assertEqual(row["in_draft"], 4000)
