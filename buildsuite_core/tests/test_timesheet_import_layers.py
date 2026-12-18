# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workforce tile, timesheet import in layers: the downloadable workbook, reading and planning an upload,
creating the timesheets from a plan, and who may upload.

The upload request itself (frappe.request.files) isn't simulated here: the file is read and planned by
the same functions the endpoint calls, and the upload permission is checked on the endpoint."""

import io

import frappe
from frappe.utils import add_days, today
from openpyxl import Workbook, load_workbook

from buildsuite_core.api import timesheet as api
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.tests.base import BuildSuiteTestCase

HEADER = [
	"Date",
	"Employee code",
	"Employee name",
	"Project code",
	"Cost code",
	"Hours",
	"Overtime (Y/N)",
	"Description",
]


class _ImportBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.trade = f"Trade {self._n}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": self.trade}).insert(ignore_permissions=True)
		self.project = self._make_project().name
		self.company = frappe.db.get_value("Project", self.project, "company")
		frappe.db.set_value("Project", self.project, "full_day_hours", 9)
		self.day = add_days(today(), -1)
		self.worker = self._worker(allocated_to=self.project)

	def _worker(self, allocated_to=None):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"Imp {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_trade": self.trade,
					"custom_wage": 750,
					"custom_wage_for_overtime": 50,
					"custom_project_assigned": [{"project": allocated_to}] if allocated_to else [],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _row(self, worker=None, hours=4, date=None, project=None, overtime="N", emp_name=None):
		worker = worker or self.worker
		name = emp_name if emp_name is not None else frappe.db.get_value("Employee", worker, "employee_name")
		return [date or self.day, worker, name, project or self.project, "", hours, overtime, ""]

	def _user(self, role):
		email = f"uat-imp-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the downloadable workbook -------------------------------------------------------------


class TestTemplateWorkbook(_ImportBase):
	def _template(self, project=None):
		api.timesheet_template(project=project)
		return load_workbook(io.BytesIO(frappe.response["filecontent"]), read_only=True)

	def test_the_workbook_has_the_five_sheets_and_the_timesheet_header(self):
		wb = self._template(self.project)
		self.assertEqual(wb.sheetnames, ["Timesheet", "Employees", "Projects", "Cost codes", "How to fill"])
		header = [c for c in next(wb["Timesheet"].iter_rows(values_only=True))]
		self.assertEqual(header, HEADER)
		self.assertEqual(frappe.response["filename"], "timesheet-template.xlsx")

	def test_a_project_lists_only_the_workers_allocated_to_it(self):
		other = self._worker(allocated_to=None)
		wb = self._template(self.project)
		listed = [r[1] for r in wb["Timesheet"].iter_rows(min_row=2, values_only=True) if r[1]]
		self.assertIn(self.worker, listed)
		self.assertNotIn(other, listed)

	def test_a_filled_template_reads_back_as_a_planned_timesheet(self):
		self._template(self.project)
		out = Workbook()
		ws = out.active
		ws.title = "Timesheet"
		ws.append(HEADER)
		ws.append(self._row(hours=6))
		buf = io.BytesIO()
		out.save(buf)
		plan = api.plan_import(api._read_rows("upload.xlsx", buf.getvalue()))
		self.assertTrue(plan["header_found"])
		self.assertEqual(len(plan["groups"]), 1)
		self.assertEqual(plan["groups"][0]["hours"], 6)
		self.assertIsNone(plan["groups"][0]["problem"])


# --- Layer 2: reading and planning an upload -----------------------------------------------------------


class TestPlanningAnUpload(_ImportBase):
	def _plan(self, *rows):
		return api.plan_import([HEADER, *rows])

	def test_two_rows_for_one_worker_and_day_become_one_group(self):
		plan = self._plan(self._row(hours=4), self._row(hours=3))
		self.assertEqual(len(plan["groups"]), 1)
		self.assertEqual(len(plan["groups"][0]["rows"]), 2)
		self.assertEqual(plan["groups"][0]["hours"], 7)

	def test_an_unknown_employee_is_skipped_with_the_reason(self):
		plan = self._plan(self._row(worker="HR-EMP-NOPE", emp_name="Nobody Here"))
		self.assertEqual(plan["groups"], [])
		self.assertIn("is not in the employee list", plan["skipped"][0]["reason"])

	def test_a_date_that_cannot_be_read_is_skipped(self):
		plan = self._plan(self._row(date="not a date"))
		self.assertIn("could not be read", plan["skipped"][0]["reason"])

	def test_an_unknown_project_is_skipped(self):
		plan = self._plan(self._row(project="NO-SUCH-PROJECT"))
		self.assertIn("was not found", plan["skipped"][0]["reason"])

	def test_hours_must_be_above_zero_and_up_to_twenty_four(self):
		plan = self._plan(self._row(hours=0), self._row(hours=25))
		self.assertEqual(len(plan["skipped"]), 2)
		self.assertEqual(plan["groups"], [])

	def test_a_row_with_no_hours_is_counted_as_blank_not_skipped(self):
		plan = self._plan(self._row(hours=""))
		self.assertEqual(plan["blank"], 1)
		self.assertEqual(plan["skipped"], [])

	def test_a_yes_in_the_overtime_column_marks_the_row_as_overtime(self):
		plan = self._plan(self._row(overtime="Y"))
		self.assertEqual(plan["groups"][0]["rows"][0]["is_overtime"], 1)

	def test_a_file_without_the_header_is_not_read(self):
		plan = api.plan_import([["just", "some", "text"]])
		self.assertFalse(plan["header_found"])
		self.assertEqual(plan["groups"], [])

	def test_a_day_already_recorded_is_flagged_on_its_group(self):
		api.save_timesheet(
			employee=self.worker,
			date=self.day,
			time_logs=frappe.as_json([{"project": self.project, "hours": 5}]),
		)
		plan = self._plan(self._row(hours=4))
		self.assertIn("already has a timesheet", plan["groups"][0]["problem"])

	def test_a_csv_upload_is_read_the_same_way(self):
		csv_text = "\n".join([",".join(HEADER), ",".join(str(v) for v in self._row(hours=2)), ""]).encode(
			"utf-8"
		)
		plan = api.plan_import(api._read_rows("upload.csv", csv_text))
		self.assertEqual(plan["groups"][0]["hours"], 2)


# --- Layer 3: creating the timesheets from a plan -------------------------------------------------------


class TestCreatingFromAPlan(_ImportBase):
	def _groups(self, *rows):
		return api.plan_import([HEADER, *rows])["groups"]

	def test_each_group_becomes_one_draft_timesheet(self):
		groups = self._groups(self._row(hours=4), self._row(hours=3))
		out = api.create_timesheets(frappe.as_json(groups), submit=0)
		self.assertEqual(len(out["created"]), 1)
		self.assertEqual(out["failed"], [])
		self.assertEqual(frappe.db.get_value("Timesheet", out["created"][0], "docstatus"), 0)

	def test_submit_posts_the_timesheets_as_they_are_created(self):
		groups = self._groups(self._row(hours=4))
		out = api.create_timesheets(frappe.as_json(groups), submit=1)
		self.assertEqual(frappe.db.get_value("Timesheet", out["created"][0], "docstatus"), 1)

	def test_a_refused_group_is_listed_and_the_others_still_go_in(self):
		other = self._worker(allocated_to=self.project)
		api.save_timesheet(
			employee=self.worker,
			date=self.day,
			time_logs=frappe.as_json([{"project": self.project, "hours": 5}]),
		)
		groups = api.plan_import([HEADER, self._row(hours=4), self._row(worker=other, hours=4)])["groups"]
		out = api.create_timesheets(frappe.as_json(groups), submit=0)
		self.assertEqual(len(out["created"]), 1)
		self.assertEqual(len(out["failed"]), 1)
		self.assertEqual(out["failed"][0]["key"], f"{self.worker}|{self.day}")


# --- Layer 4: who may upload -----------------------------------------------------------------------------


class TestUploadAccess(_ImportBase):
	def test_a_director_who_only_reads_timesheets_cannot_upload_one(self):
		director = self._user("BuildSuite Director")
		self.assertRaises(frappe.PermissionError, self._as, director, api.preview_import)

	def test_a_director_creating_from_a_plan_gets_each_group_refused_and_none_created(self):
		# create_timesheets catches each refusal and lists it, so nothing is raised to the caller.
		groups = api.plan_import([HEADER, self._row(hours=4)])["groups"]
		director = self._user("BuildSuite Director")
		out = self._as(director, api.create_timesheets, frappe.as_json(groups), 0)
		self.assertEqual(out["created"], [])
		self.assertEqual(len(out["failed"]), 1)
		self.assertFalse(frappe.db.exists("Timesheet", {"employee": self.worker, "date": self.day}))
