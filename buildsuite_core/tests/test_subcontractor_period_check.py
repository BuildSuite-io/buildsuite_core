# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A subcontract period runs from its From date to its To date. A From date after the To date is
an empty period, so the labour count and the work order manpower refuse it instead of answering."""

import frappe

from buildsuite_core.api import subcontractor_manpower as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestSubcontractPeriodCheck(BuildSuiteTestCase):
	def test_labour_count_refuses_from_after_to(self):
		with self.assertRaises(frappe.ValidationError):
			api.labour_count(from_date="2026-07-02", to_date="2026-07-01")

	def test_work_order_manpower_refuses_from_after_to(self):
		with self.assertRaises(frappe.ValidationError):
			api.work_order_manpower("NOT-A-REAL-WO", from_date="2026-07-02", to_date="2026-07-01")

	def test_same_day_and_open_ended_periods_are_allowed(self):
		# A single day (From = To) and a period with no end are valid; the check lets them through.
		api._check_period("2026-07-01", "2026-07-01")
		api._check_period("2026-07-01", None)
		api._check_period(None, "2026-07-01")
