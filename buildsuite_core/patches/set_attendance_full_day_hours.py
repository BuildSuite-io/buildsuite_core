# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Attendance records made before full-day hours existed were all made on an 8-hour day.

Field Attendance gets full_day_hours = 8. Labour Attendance Register gets full_day_hours = 8,
regular_hours = 8 / 4 / 0 by status and source = Attendance. Overtime Attendance Register gets
full_day_hours = 8 and source = Attendance. Direct updates: the rows may be submitted (and
cancelled), and nothing about them is recalculated. Idempotent - only rows still unset are touched.
"""

import frappe
from frappe.query_builder import Case

from buildsuite_core.utils.full_day import DEFAULT_FULL_DAY_HOURS


def execute():
	frappe.reload_doc("buildsuite_core", "doctype", "field_attendance")
	frappe.reload_doc("buildsuite_core", "doctype", "labour_attendance_register")
	frappe.reload_doc("buildsuite_core", "doctype", "overtime_attendance_register")

	day = DEFAULT_FULL_DAY_HOURS

	def unset(table):
		return table.full_day_hours.isnull() | (table.full_day_hours == 0)

	sheet = frappe.qb.DocType("Field Attendance")
	frappe.qb.update(sheet).set(sheet.full_day_hours, day).where(unset(sheet)).run()

	labour = frappe.qb.DocType("Labour Attendance Register")
	regular = (
		Case().when(labour.status == "Full Day", day).when(labour.status == "Half Day", day / 2).else_(0)
	)
	(
		frappe.qb.update(labour)
		.set(labour.full_day_hours, day)
		.set(labour.regular_hours, regular)
		.set(labour.source, "Attendance")
		.where(unset(labour))
		.run()
	)

	overtime = frappe.qb.DocType("Overtime Attendance Register")
	(
		frappe.qb.update(overtime)
		.set(overtime.full_day_hours, day)
		.set(overtime.source, "Attendance")
		.where(unset(overtime))
		.run()
	)
