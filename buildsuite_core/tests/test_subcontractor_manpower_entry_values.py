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
