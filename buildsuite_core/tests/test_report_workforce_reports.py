# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The four workforce reports: Labour Attendance Register, Overtime Attendance Register, Site
Attendance Summary and Labour Cost Summary.

The two registers are written when a Field Attendance sheet is submitted, so these tests post real
sheets and check the rows and totals the pages read. Site Attendance Summary has no server endpoint:
its page adds the two registers up in the browser, so the tests check the register figures it adds.
test_labour_cost_summary.py already covers the Labour Cost Summary numbers; here we check who may open
each of the four screens."""

import frappe
from frappe.utils import flt, today

from buildsuite_core.api import labour_cost_summary
from buildsuite_core.api.field_attendance import register_total, save_field_attendance
from buildsuite_core.report_access import ROUTE_TO_REPORT, is_route_permitted
from buildsuite_core.tests import test_field_attendance as fa_tests
from buildsuite_core.tests import test_machinery_boq_actuals as boq_tests
from buildsuite_core.tests.test_project_scope import _ScopeBase

# Cost code on each row, as the BOQ suite does; a sheet row without one fails to submit when absent.
ITEM = {"cost_code_type": "Item", "cost_code_group": "A", "cost_code_item": "A.01"}

LABOUR = "Labour Attendance Register"
OVERTIME = "Overtime Attendance Register"
SITE_SUMMARY = "Site Attendance Summary"
LABOUR_COST = "Labour Cost Summary"
ROUTES = {
	LABOUR: "/labour-attendance",
	OVERTIME: "/overtime-attendance",
	SITE_SUMMARY: "/workforce/attendance-summary",
	LABOUR_COST: "/workforce/labour-cost-summary",
}
OPEN_TO = ("Director / Owner", "Project Manager", "Accountant", "HR Manager")
REFUSED = ("Site Engineer", "Foreman / Supervisor", "Store Keeper", "Estimator")


class TestWorkforceReports(_ScopeBase):
	# Worker fixture from the Field Attendance suite; it only needs self.company and self.trade.
	_worker = fa_tests.TestFieldAttendance._worker
	_estimate = boq_tests.TestMachineryBoqActuals._estimate

	def setUp(self):
		super().setUp()
		self.trade = f"Trade {frappe.generate_hash(length=4)}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": self.trade}).insert(ignore_permissions=True)
		self.today = today()
		self.worker_a = self._worker(900)  # full day pays 900
		self.worker_b = self._worker(1100)  # half day pays 550

	# --- builders and readers ------------------------------------------------------------
	def _sheet(self, project, rows, submit=True):
		res = save_field_attendance(
			project=project,
			date=self.today,
			status="Present",
			employee_list=frappe.as_json(rows),
		)
		sheet = frappe.get_doc("Field Attendance", res["name"])
		if submit:
			sheet.submit()
		return sheet

	def _rows(self, doctype, sheet):
		return frappe.get_all(doctype, filters={"field_attendance": sheet.name}, fields=["*"])

	def _labour_total(self, project):
		# The page sends docstatus < 2 with every total, so cancelled rows are left out.
		filters = frappe.as_json([["project", "=", project], ["docstatus", "<", 2]])
		return flt(register_total(LABOUR, "daily_wage_calculated", filters))

	def _overtime_total(self, project, field):
		filters = frappe.as_json([["project", "=", project], ["docstatus", "<", 2]])
		return flt(register_total(OVERTIME, field, filters))

	def _route_open_for(self, report, persona):
		"""Whether `persona` may open the report's route. Runs as that user, then restores Administrator."""
		frappe.set_user(self._user(persona))
		try:
			return is_route_permitted(ROUTES[report])
		finally:
			frappe.set_user("Administrator")

	def _assert_route_access(self, report):
		anchor = ROUTE_TO_REPORT.get(ROUTES[report])
		if not anchor or not frappe.db.exists("Report", anchor):
			# is_route_permitted returns True when the anchor is missing, so the test cannot tell
			# allowed from refused. Skip rather than pass for the wrong reason.
			self.skipTest(f"Anchor Report for {report!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._route_open_for(report, persona))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._route_open_for(report, persona))

	# --- Labour Attendance Register ------------------------------------------------------
	def test_a_full_day_writes_one_labour_row_at_the_worker_wage(self):
		sheet = self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present"}])
		rows = self._rows(LABOUR, sheet)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["employee"], self.worker_a)
		self.assertEqual(rows[0]["project"], self.mine)
		self.assertEqual(flt(rows[0]["daily_wage_calculated"]), 900)

	def test_a_half_day_is_paid_half_the_wage(self):
		sheet = self._sheet(self.mine, [{"employee": self.worker_b, "status": "Half Day"}])
		self.assertEqual(flt(self._rows(LABOUR, sheet)[0]["daily_wage_calculated"]), 550)

	def test_an_absent_worker_has_a_labour_row_with_no_wage(self):
		# The register records the absence: a row with no hours and no wage
		# (test_attendance_full_day.test_absent_has_no_hours_and_no_wage).
		self._estimate(self.mine)  # gives the ITEM cost code a home on this project
		sheet = self._sheet(self.mine, [{"employee": self.worker_a, "status": "Absent", **ITEM}])
		rows = self._rows(LABOUR, sheet)
		self.assertEqual(len(rows), 1)
		self.assertEqual(flt(rows[0].daily_wage_calculated), 0)
		self.assertEqual(self._labour_total(self.mine), 0)

	def test_a_draft_sheet_writes_no_labour_rows(self):
		sheet = self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present"}], submit=False)
		self.assertEqual(self._rows(LABOUR, sheet), [])

	def test_the_labour_total_is_per_project(self):
		self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present"}])
		self._sheet(self.theirs, [{"employee": self.worker_b, "status": "Present"}])
		self.assertEqual(self._labour_total(self.mine), 900)
		self.assertEqual(self._labour_total(self.theirs), 1100)

	def test_a_cancelled_sheet_takes_its_wages_off_the_total(self):
		before = self._labour_total(self.mine)
		sheet = self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present"}])
		self.assertEqual(self._labour_total(self.mine), before + 900)
		sheet.reload()
		sheet.cancel()
		self.assertEqual(self._labour_total(self.mine), before)

	def test_the_total_refuses_a_field_the_register_does_not_sum(self):
		with self.assertRaises(frappe.ValidationError):
			register_total(LABOUR, "employee_name", None)

	def test_who_may_open_the_labour_register(self):
		self._assert_route_access(LABOUR)

	# --- Overtime Attendance Register ----------------------------------------------------
	def test_overtime_hours_are_priced_at_the_overtime_rate(self):
		sheet = self._sheet(
			self.mine, [{"employee": self.worker_a, "status": "Present", "overtime_hours": 2}]
		)
		rows = self._rows(OVERTIME, sheet)
		self.assertEqual(len(rows), 1)
		row = rows[0]
		self.assertEqual(flt(row["overtime_hours"]), 2)
		self.assertEqual(row["project"], self.mine)
		# The fixture sets the overtime rate to 50 an hour, so 2 hours are 100.
		self.assertEqual(
			flt(row["overtime_wage_calculated"]), flt(row["overtime_hours"]) * flt(row["overtime_rate"])
		)
		self.assertEqual(flt(row["overtime_wage_calculated"]), 100)

	def test_a_sheet_without_overtime_writes_no_overtime_row(self):
		sheet = self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present"}])
		self.assertEqual(self._rows(OVERTIME, sheet), [])

	def test_overtime_totals_add_the_hours_and_the_money_per_project(self):
		self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present", "overtime_hours": 3}])
		self.assertEqual(self._overtime_total(self.mine, "overtime_hours"), 3)
		self.assertEqual(self._overtime_total(self.mine, "overtime_wage_calculated"), 150)
		self.assertEqual(self._overtime_total(self.theirs, "overtime_hours"), 0)

	def test_a_draft_sheet_adds_no_overtime_to_the_total(self):
		self._sheet(
			self.mine, [{"employee": self.worker_a, "status": "Present", "overtime_hours": 2}], submit=False
		)
		self.assertEqual(self._overtime_total(self.mine, "overtime_hours"), 0)

	def test_who_may_open_the_overtime_register(self):
		self._assert_route_access(OVERTIME)

	# --- Site Attendance Summary (the page adds the two registers up in the browser) -----
	def test_each_site_summary_carries_only_its_own_figures(self):
		self._sheet(self.mine, [{"employee": self.worker_a, "status": "Present", "overtime_hours": 2}])
		self._sheet(self.theirs, [{"employee": self.worker_b, "status": "Present"}])
		# Labour 900 plus overtime 100 on the first site; labour 1100 and no overtime on the second.
		self.assertEqual(
			self._labour_total(self.mine) + self._overtime_total(self.mine, "overtime_wage_calculated"), 1000
		)
		self.assertEqual(
			self._labour_total(self.theirs) + self._overtime_total(self.theirs, "overtime_wage_calculated"),
			1100,
		)

	def test_a_draft_sheet_is_in_neither_register_on_the_summary(self):
		self._sheet(
			self.mine, [{"employee": self.worker_a, "status": "Present", "overtime_hours": 2}], submit=False
		)
		self.assertEqual(self._labour_total(self.mine), 0)
		self.assertEqual(self._overtime_total(self.mine, "overtime_wage_calculated"), 0)

	def test_who_may_open_the_site_attendance_summary(self):
		self._assert_route_access(SITE_SUMMARY)

	# --- Labour Cost Summary: who may read it (the numbers are in test_labour_cost_summary.py)
	def test_who_may_read_the_labour_cost_summary(self):
		anchor = ROUTE_TO_REPORT.get(ROUTES[LABOUR_COST])
		if not anchor or not frappe.db.exists("Report", anchor):
			self.skipTest("Anchor Report for Labour Cost Summary is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					self.assertIn("totals", labour_cost_summary.get_summary())
				finally:
					frappe.set_user("Administrator")
		for persona in REFUSED:
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					with self.assertRaises(frappe.PermissionError):
						labour_cost_summary.get_summary()
				finally:
					frappe.set_user("Administrator")
