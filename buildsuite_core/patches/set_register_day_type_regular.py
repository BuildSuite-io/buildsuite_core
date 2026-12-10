"""Existing Labour Attendance Register and Field Attendance rows are Regular days: Off Day is new."""

import frappe


def execute():
	for doctype in ("Labour Attendance Register", "Field Attendance"):
		if frappe.db.has_column(doctype, "day_type"):
			table = frappe.qb.DocType(doctype)
			(
				frappe.qb.update(table)
				.set(table.day_type, "Regular")
				.where(table.day_type.isnull() | (table.day_type == ""))
				.run()
			)
