# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""On a site without buildsuite_hr, every labour rate is the Employee's Wage / Wage For Overtime.

buildsuite_hr, when installed, prices Salaried employees itself (its labour_costing hooks). These
tests pin what Core does on its own, so that a change in either app cannot alter a Core-only site:
the Field Attendance rows, both registers and the Timesheet rows all read the two Employee fields,
whatever the employee's wage type, and never look for a salary.
"""

from unittest.mock import patch

import frappe
from frappe.utils import flt

from buildsuite_core.buildsuite_core.doctype.field_attendance import field_attendance
from buildsuite_core.buildsuite_core.doctype.labour_attendance_register import labour_attendance_register
from buildsuite_core.buildsuite_core.doctype.overtime_attendance_register import overtime_attendance_register
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils import timesheet

WAGE, OT_WAGE = 120.0, 25.0


def _without_hr():
	apps = [a for a in frappe.get_installed_apps() if a != "buildsuite_hr"]
	return patch("frappe.get_installed_apps", return_value=apps)


class TestLabourRatesCoreOnly(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		emp = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": f"Core Rate {self._n}",
				"gender": frappe.db.get_value("Gender", {}, "name") or "Male",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
				"company": self.company,
				"status": "Active",
				"custom_wage": WAGE,
				"custom_wage_for_overtime": OT_WAGE,
			}
		)
		emp.insert(ignore_permissions=True)
		self.employee = emp.name
		# Even an employee marked Salaried (a field buildsuite_hr adds) with no salary at all is
		# priced from the two wage fields: Core never reads a salary without buildsuite_hr.
		if frappe.db.has_column("Employee", "custom_labour_wage_type"):
			frappe.db.set_value("Employee", self.employee, "custom_labour_wage_type", "Salaried")

	def test_field_attendance_rows(self):
		emp = frappe.get_all(
			"Employee",
			filters={"name": self.employee},
			fields=["name", "employee_name", "custom_wage", "custom_wage_for_overtime"],
		)[0]
		with _without_hr():
			self.assertEqual(field_attendance.get_employee_rates(emp, "2026-02-18", {}, 8), (WAGE, OT_WAGE))

	def test_labour_register(self):
		with _without_hr():
			self.assertEqual(labour_attendance_register.get_employee_rates(self.employee, "2026-02-18"), WAGE)

	def test_overtime_register(self):
		with _without_hr():
			rate = overtime_attendance_register.get_employee_rates(
				self.employee, "2026-02-18", company=self.company
			)
		self.assertEqual(rate, OT_WAGE)

	def test_timesheet_rows(self):
		regular, overtime = timesheet.hourly_rates(self.employee, 8)
		self.assertEqual(regular, round(WAGE / 8, 2))
		self.assertEqual(flt(overtime), OT_WAGE)
