# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workforce tile, the Workforce Dashboard, in layers: what each figure counts, what a submitted
register adds to the man-days and the labour cost, and what a site role sees.

The dashboard's figures are read as changes from a baseline, since a site already holds workers and
registers. The two existing tests (test_workforce_dashboard.py) check that every figure is there."""

import frappe
from frappe.utils import add_days, today

from buildsuite_core.api import crew as crew_api
from buildsuite_core.api import field_attendance as attendance_api
from buildsuite_core.api import timesheet as timesheet_api
from buildsuite_core.api import workforce as api
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.tests.base import BuildSuiteTestCase


class _DashBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.trade = f"Trade {self._n}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": self.trade}).insert(ignore_permissions=True)
		self.project = self._make_project(company=self.company).name
		frappe.db.set_value("Project", self.project, "full_day_hours", 9)
		self.day = add_days(today(), -1)

	def _worker(self, status="Active", is_labour=1, wage=750, allocated_to=None):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"Dash {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": status,
					"relieving_date": today() if status == "Left" else None,
					"company": self.company,
					"is_labour": is_labour,
					"employment_type": ensure_labour_employment_type() if is_labour else None,
					"custom_trade": self.trade,
					"custom_wage": wage,
					"custom_wage_for_overtime": 50,
					"custom_project_assigned": [{"project": allocated_to}] if allocated_to else [],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _timesheet(self, worker, hours=6, submit=True):
		ts = timesheet_api.save_timesheet(
			employee=worker,
			date=self.day,
			time_logs=frappe.as_json([{"project": self.project, "hours": hours}]),
		)
		if submit:
			timesheet_api.submit_timesheet(ts["name"])
		return ts["name"]

	def _user(self, role):
		email = f"uat-wfd-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


class TestDashboardCounts(_DashBase):
	def test_only_active_labour_workers_are_counted(self):
		before = api.get_dashboard()["active_workers"]
		self._worker()
		self._worker(status="Left")
		self._worker(is_labour=0)
		self.assertEqual(api.get_dashboard()["active_workers"], before + 1)

	def test_a_saved_crew_is_counted(self):
		before = api.get_dashboard()["active_crews"]
		crew_api.save_crew(
			crew_name=f"Gang {self._n}",
			company=self.company,
			members=frappe.as_json([]),
		)
		self.assertEqual(api.get_dashboard()["active_crews"], before + 1)


class TestDashboardLabourFigures(_DashBase):
	def test_a_submitted_timesheet_adds_its_man_days_and_cost(self):
		before = api.get_dashboard()
		self._timesheet(self._worker(), hours=6)
		after = api.get_dashboard()
		# 6 hours on a 9-hour day is 0.67 of a man-day, at 750 a day: about 500 of labour.
		self.assertAlmostEqual(after["man_days"] - before["man_days"], 0.7, places=1)
		self.assertAlmostEqual(after["labour_cost"] - before["labour_cost"], 500, delta=1)

	def test_a_draft_timesheet_adds_nothing_to_the_figures(self):
		before = api.get_dashboard()
		self._timesheet(self._worker(), hours=6, submit=False)
		after = api.get_dashboard()
		self.assertEqual(after["labour_cost"], before["labour_cost"])
		self.assertEqual(after["man_days"], before["man_days"])

	def test_a_submitted_muster_is_listed_among_the_recent_attendance(self):
		worker = self._worker(allocated_to=self.project)
		sheet = attendance_api.save_field_attendance(
			project=self.project,
			date=self.day,
			status="Present",
			employee_list=frappe.as_json([{"employee": worker, "status": "Present"}]),
		)["name"]
		recent = [r["name"] for r in api.get_dashboard()["recent_attendance"]]
		self.assertIn(sheet, recent)


class TestDashboardScope(_DashBase):
	def test_a_site_engineer_off_the_project_team_sees_less_labour_cost_than_the_admin(self):
		worker = self._worker(allocated_to=self.project)
		self._timesheet(worker, hours=6)
		admin_cost = api.get_dashboard()["labour_cost"]
		engineer = self._user("BuildSuite Site Engineer")
		engineer_cost = self._as(engineer, api.get_dashboard)["labour_cost"]
		self.assertLess(engineer_cost, admin_cost)
