# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A manpower entry's values are checked on every save, a draft included: a date after today, and
overtime with nobody on the row or more than 12 hours per person."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.tests.test_subcontractor_manpower_layers import _ManpowerBase


class TestEntryValuesAreCheckedOnSave(_ManpowerBase):
	def test_a_draft_cannot_be_dated_in_the_future(self):
		wo = self._work_order(self.sub)
		with self.assertRaises(frappe.ValidationError):
			self._entry(wo, add_days(nowdate(), 3), self._masons(wo, 2), submit=False)

	def test_overtime_over_twelve_hours_per_person_is_refused_on_save(self):
		wo = self._work_order(self.sub)
		with self.assertRaises(frappe.ValidationError):
			self._entry(wo, nowdate(), self._masons(wo, 2, ot=25), submit=False)

	def test_overtime_at_the_twelve_hour_limit_per_person_is_allowed(self):
		wo = self._work_order(self.sub)
		draft = self._entry(wo, nowdate(), self._masons(wo, 2, ot=24), submit=False)
		self.assertEqual(draft.docstatus, 0)

	def test_overtime_with_nobody_on_the_row_is_refused_on_save(self):
		wo = self._work_order(self.sub)
		rows = [{"trade": "Mason", "headcount": 0, "overtime_hours": 2, "billable": 0}]
		with self.assertRaises(frappe.ValidationError):
			self._entry(wo, nowdate(), rows, submit=False)


class TestWorkOrderAndShift(_ManpowerBase):
	"""The work order is optional on an entry (a billable row still needs one), and the shift is a
	Shift Type record."""

	def _no_order_entry(self, rows, shift="Day", submit=False):
		from buildsuite_core.utils.subcon_manpower import ENTRY

		doc = frappe.get_doc(
			{
				"doctype": ENTRY,
				"project": self.project,
				"subcontractor": self.sub.name,
				"date": nowdate(),
				"shift": shift,
				"rows": rows,
			}
		).insert()
		if submit:
			doc.submit()
		return doc.reload()

	def test_an_entry_without_a_work_order_can_be_submitted(self):
		rows = [{"trade": "Mason", "headcount": 3, "billable": 0}]
		entry = self._no_order_entry(rows, submit=True)
		self.assertEqual(entry.docstatus, 1)
		self.assertFalse(entry.work_order)

	def test_a_billable_row_still_needs_a_work_order(self):
		rows = [{"trade": "Mason", "headcount": 3, "billable": 1}]
		entry = self._no_order_entry(rows, submit=False)
		with self.assertRaises(frappe.ValidationError):
			entry.submit()

	def test_the_shift_must_be_a_shift_type_record(self):
		rows = [{"trade": "Mason", "headcount": 3, "billable": 0}]
		with self.assertRaises(frappe.ValidationError):
			self._no_order_entry(rows, shift="Morning")

	def test_the_shift_list_is_the_shift_type_records(self):
		from buildsuite_core.utils.subcon_manpower import shift_names

		frappe.get_doc(
			{"doctype": "Shift Type", "name": "Morning", "start_time": "06:00:00", "end_time": "12:00:00"}
		).insert(ignore_permissions=True)
		names = shift_names()
		self.assertIn("Morning", names)
		self.assertEqual(set(names) & {"Day", "Night"}, {"Day", "Night"})


class TestFormListsWithoutAWorkOrder(_ManpowerBase):
	def test_a_project_and_subcontractor_are_listed_with_no_work_order(self):
		from buildsuite_core.api.subcontractor_manpower import form_context

		ctx = form_context()
		self.assertIn(self.project, {p["value"] for p in ctx["projects"]})
		self.assertIn(self.sub.name, {s["value"] for s in ctx["subcontractors"]})
