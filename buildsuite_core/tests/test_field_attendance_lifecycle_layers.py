# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workforce tile, the muster (Field Attendance), in layers: who may open a sheet, what cancelling
and amending it do, and who may cancel one.

The draft save, the roster and the register postings are in test_field_attendance.py and
test_field_attendance_boq_actuals.py. These tests cover the lifecycle and the persona rights."""

import frappe

from buildsuite_core.api import field_attendance as api
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.tests.base import BuildSuiteTestCase

FIELD_ATTENDANCE = "Field Attendance"


class _SheetBase(BuildSuiteTestCase):
	"""One project, one labour worker, and the persona helpers. Built here rather than imported from
	test_field_attendance.py, because importing a test class re-runs its tests."""

	def setUp(self):
		super().setUp()
		self.trade = f"Trade {self._n}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": self.trade}).insert(ignore_permissions=True)
		self.project = self._make_project().name
		self.company = frappe.db.get_value("Project", self.project, "company")
		self.worker_a = (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"Muster {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_trade": self.trade,
					"custom_wage": 900,
					"custom_wage_for_overtime": 50,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _save(self, workers=None):
		return api.save_field_attendance(
			project=self.project,
			date=frappe.utils.add_days(frappe.utils.today(), -1),
			status="Present",
			employee_list=frappe.as_json(
				[{"employee": w, "status": "Present"} for w in (workers or [self.worker_a])]
			),
		)

	def _sheet(self, submit=False):
		name = self._save([self.worker_a])["name"]
		if submit:
			frappe.get_doc(FIELD_ATTENDANCE, name).submit()
		return name

	def _user(self, role):
		email = f"uat-fa-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


class TestSheetLifecycle(_SheetBase):
	def test_only_a_cancelled_sheet_can_be_amended(self):
		name = self._sheet()
		self.assertRaises(frappe.ValidationError, api.amend_field_attendance, name)

	def test_an_amendment_is_a_linked_draft_and_an_amended_sheet_is_amended_once(self):
		name = self._sheet(submit=True)
		api.cancel_field_attendance(name)
		self.assertEqual(frappe.db.get_value(FIELD_ATTENDANCE, name, "docstatus"), 2)

		fixed = api.amend_field_attendance(name)
		self.assertEqual(frappe.db.get_value(FIELD_ATTENDANCE, fixed["name"], "docstatus"), 0)
		self.assertEqual(frappe.db.get_value(FIELD_ATTENDANCE, fixed["name"], "amended_from"), name)
		self.assertRaises(frappe.ValidationError, api.amend_field_attendance, name)

	def test_the_detail_shows_the_worker_row_as_saved(self):
		name = self._sheet()
		detail = api.get_field_attendance(name)
		self.assertEqual([r["employee"] for r in detail["employee_list"]], [self.worker_a])


class TestSheetAccess(_SheetBase):
	def test_an_estimator_cannot_open_a_sheet(self):
		estimator = self._user("BuildSuite Estimator")
		name = self._sheet()
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.get_field_attendance, name)

	def test_a_director_reads_a_sheet_but_cannot_cancel_it(self):
		# The Director reads the muster only: Frappe refuses the cancel for them.
		director = self._user("BuildSuite Director")
		name = self._sheet(submit=True)
		self.assertEqual(self._as(director, api.get_field_attendance, name)["name"], name)
		self.assertRaises(frappe.PermissionError, self._as, director, api.cancel_field_attendance, name)
		self.assertEqual(frappe.db.get_value(FIELD_ATTENDANCE, name, "docstatus"), 1)
