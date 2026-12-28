# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workforce tile, timesheets, in layers: who may submit and who may cancel one.

The costing, the rates and the register figures are in test_timesheet_costing.py and
test_timesheet_registers.py. These tests cover the submit and cancel rights per persona."""

import frappe

from buildsuite_core.api import timesheet as api
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.tests.base import BuildSuiteTestCase

TIMESHEET = "Timesheet"


class _TimesheetBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		trade = f"Trade {self._n}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": trade}).insert(ignore_permissions=True)
		self.project = self._make_project().name
		self.company = frappe.db.get_value("Project", self.project, "company")
		frappe.db.set_value("Project", self.project, "full_day_hours", 9)
		self.worker = (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"Ts {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_trade": trade,
					"custom_wage": 750,
					"custom_wage_for_overtime": 50,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.day = frappe.utils.add_days(frappe.utils.today(), -1)

	def _timesheet(self, submit=False):
		ts = api.save_timesheet(
			employee=self.worker,
			date=self.day,
			time_logs=frappe.as_json([{"project": self.project, "hours": 6}]),
		)
		if submit:
			api.submit_timesheet(ts["name"])
		return ts["name"]

	def _user(self, role):
		email = f"uat-ts-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestTimesheetSubmitAndCancel(_TimesheetBase):
	def test_a_site_engineer_submits_and_cancels_a_timesheet(self):
		engineer = self._user("BuildSuite Site Engineer")
		# ERPNext 16.6x: the person submitting must be able to select the row's project.
		project = frappe.get_doc("Project", self.project)
		project.append("custom_team_members", {"user": engineer})
		project.save(ignore_permissions=True)
		name = self._timesheet()
		self._as(engineer, api.submit_timesheet, name)
		self.assertEqual(frappe.db.get_value(TIMESHEET, name, "docstatus"), 1)
		self._as(engineer, api.cancel_timesheet, name)
		self.assertEqual(frappe.db.get_value(TIMESHEET, name, "docstatus"), 2)

	def test_a_director_reads_a_timesheet_but_cannot_submit_it(self):
		director = self._user("BuildSuite Director")
		name = self._timesheet()
		self.assertRaises(frappe.PermissionError, self._as, director, api.submit_timesheet, name)
		self.assertEqual(frappe.db.get_value(TIMESHEET, name, "docstatus"), 0)

	def test_an_accountant_cannot_cancel_a_submitted_timesheet(self):
		accountant = self._user("BuildSuite Accountant")
		name = self._timesheet(submit=True)
		self.assertRaises(frappe.PermissionError, self._as, accountant, api.cancel_timesheet, name)
		self.assertEqual(frappe.db.get_value(TIMESHEET, name, "docstatus"), 1)
