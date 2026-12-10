# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted save, roster and lifecycle for Field Attendance.

Draft -> Submit -> Cancel -> Amend. Submitting builds the Labour and Overtime
registers; cancelling reverses them. When a site configures a Frappe Workflow for
Field Attendance, submit and cancel refuse here and its transitions take over.

Row rates are not accepted; the doctype's validate() stamps them.
"""

import frappe
from frappe import _

from buildsuite_core.buildsuite_core.doctype.field_attendance.field_attendance import (
	get_assigned_employees,
	sheet_labour_cost,
	uncoded_wage,
)
from buildsuite_core.sdk.custom_fields import apply_custom_fields, custom_field_values
from buildsuite_core.utils.amend import amended_copy

FIELD_ATTENDANCE = "Field Attendance"

# The only columns read off each employee row — the client can't inject rates.
_COST_CODE_FIELDS = ("cost_code_type", "cost_code_group", "cost_code_item", "cost_code_label")
_ROW_FIELDS = ("employee", "status", "overtime_hours", "comments", *_COST_CODE_FIELDS)


def _parse_rows(payload) -> list:
	"""A JSON object parses to a truthy _dict and would iterate its keys."""
	rows = frappe.parse_json(payload) or []
	if not isinstance(rows, list):
		frappe.throw(_("Expected a list of rows."))
	return rows


def _serialize(doc) -> dict:
	return {
		**custom_field_values(doc),
		"name": doc.name,
		"project": doc.project,
		"project_name": doc.project_name,
		"date": str(doc.date) if doc.date else None,
		"status": doc.status,
		"task": doc.task,
		"task_subject": frappe.db.get_value("Task", doc.task, "subject") if doc.task else None,
		"crew": doc.crew,
		"crew_name": frappe.db.get_value("Crew", doc.crew, "crew_name") if doc.crew else None,
		"labour_cost": sheet_labour_cost(doc),
		# Wages on uncoded rows: their registers exist but they do not post to the BOQ Actual.
		"unposted_cost": uncoded_wage(doc),
		**{f: doc.get(f) or "" for f in _COST_CODE_FIELDS},
		"overtime_hours": doc.overtime_hours,
		"comments": doc.comments,
		"docstatus": doc.docstatus,
		"amended_from": doc.amended_from,
		# Who marked it and when: the record view says so.
		"owner": doc.owner,
		"owner_name": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"creation": str(doc.creation) if doc.creation else None,
		"modified": str(doc.modified) if doc.modified else None,
		"employee_list": [
			{
				"name": row.name,
				"employee": row.employee,
				"employee_name": row.employee_name,
				"status": row.status,
				"overtime_hours": row.overtime_hours,
				"comments": row.comments,
				"labour_rate": row.labour_rate,
				"overtime_rate": row.overtime_rate,
				**{f: row.get(f) or "" for f in _COST_CODE_FIELDS},
			}
			for row in doc.employee_list
		],
	}


@frappe.whitelist()
def get_field_attendance(name: str) -> dict:
	doc = frappe.get_doc(FIELD_ATTENDANCE, name)
	doc.check_permission("read")
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def save_field_attendance(
	name: str | None = None,
	project: str | None = None,
	date: str | None = None,
	status: str | None = None,
	task: str | None = None,
	crew: str | None = None,
	overtime_hours: float | None = None,
	comments: str | None = None,
	employee_list: str | None = None,
	cost_code_type: str | None = None,
	cost_code_group: str | None = None,
	cost_code_item: str | None = None,
	cost_code_label: str | None = None,
	custom_fields: str | None = None,
) -> dict:
	"""Create or update a draft attendance sheet (header + employee rows)."""
	rows = _parse_rows(employee_list)

	if not project:
		frappe.throw(_("Project is required."))
	if not date:
		frappe.throw(_("Date is required."))
	if not rows:
		frappe.throw(_("Add at least one employee."))
	if name:
		if not frappe.db.exists(FIELD_ATTENDANCE, name):
			# Otherwise a stale id creates a second sheet for the same day.
			frappe.throw(_("Attendance sheet {0} no longer exists.").format(name))
		doc = frappe.get_doc(FIELD_ATTENDANCE, name)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft attendance sheet can be edited."))
	else:
		doc = frappe.new_doc(FIELD_ATTENDANCE)
		doc.naming_series = "HR-FA-.YYYY.-"
		status = status or "Present"

	doc.project = project
	doc.date = date

	# Guarded: None means "not sent", so a partial update must not reset a saved
	# "Absent" header to Present or blank the hours and comments.
	if status is not None:
		doc.status = status
	if task is not None:
		doc.task = task
	if crew is not None:
		doc.crew = crew
	if overtime_hours is not None:
		doc.overtime_hours = overtime_hours
	if comments is not None:
		doc.comments = comments
	header_code = {
		"cost_code_type": cost_code_type,
		"cost_code_group": cost_code_group,
		"cost_code_item": cost_code_item,
		"cost_code_label": cost_code_label,
	}
	if any(v is not None for v in header_code.values()):
		for f, v in header_code.items():
			doc.set(f, v or "")

	doc.set("employee_list", [])
	for row in rows:
		row = row or {}
		if not row.get("employee"):
			continue
		doc.append("employee_list", {k: row.get(k) for k in _ROW_FIELDS})

	apply_custom_fields(doc, custom_fields)  # an installed app's Custom Fields (allow-listed)
	doc.save()
	return _serialize(doc)


@frappe.whitelist()
def get_roster(project: str) -> list[dict]:
	"""Workers allocated to this project, as [{employee, employee_name}]."""
	if not project:
		frappe.throw(_("Project is required."))

	# The helper returns bare ids — resolve names for the picker. get_list, not
	# get_all: the gate upstream only checks Field Attendance, so Employee's own
	# permissions and user permissions still have to apply here.
	ids = get_assigned_employees(project)
	if not ids:
		return []
	rows = frappe.get_list(
		"Employee",
		filters={"name": ["in", ids]},
		fields=["name", "employee_name"],
		order_by="employee_name asc",
	)
	return [{"employee": r.name, "employee_name": r.employee_name or r.name} for r in rows]


def _guard_workflow():
	"""An active workflow owns submit and cancel; stop these endpoints bypassing it."""
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(FIELD_ATTENDANCE):
		frappe.throw(_("Field Attendance is governed by a workflow — use a workflow action."))


@frappe.whitelist(methods=["POST"])
def submit_field_attendance(name: str) -> dict:
	"""Post the sheet. on_submit builds the Labour and Overtime registers — over
	25 rows that runs in the background, so they may appear a moment later."""
	_guard_workflow()
	doc = frappe.get_doc(FIELD_ATTENDANCE, name)
	doc.submit()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_field_attendance(name: str) -> dict:
	"""Reverse a posted sheet — its register entries are cancelled with it."""
	_guard_workflow()
	doc = frappe.get_doc(FIELD_ATTENDANCE, name)
	doc.cancel()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def amend_field_attendance(name: str) -> dict:
	"""A draft copy of a cancelled sheet; the original stays cancelled."""
	src = frappe.get_doc(FIELD_ATTENDANCE, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled sheet can be amended."))
	if frappe.db.exists(FIELD_ATTENDANCE, {"amended_from": name}):
		frappe.throw(_("This sheet is already amended."))

	amended = amended_copy(src)
	amended.insert()
	return _serialize(amended)


# Register subtitle totals — a permission-aware filtered SUM over a register column. The
# attendance-register list views need a total across the WHOLE filtered set (not just the
# page). Modern Frappe rejects string SQL functions in `fields` (e.g. "sum(x) as total"),
# so the sum is computed here over frappe.get_list (which applies the user's read
# permissions + query conditions). Doctype and field are allow-listed.
_REGISTER_SUM_FIELDS = {
	"Labour Attendance Register": {"daily_wage_calculated"},
	"Overtime Attendance Register": {"overtime_hours", "overtime_wage_calculated"},
}


@frappe.whitelist()
def register_total(doctype: str, field: str, filters: str | None = None, or_filters: str | None = None):
	"""SUM of `field` over `doctype` rows matching `filters` (a JSON list of Frappe filter
	tuples) and, when given, any of `or_filters` (the list's search box), respecting the caller's
	read permissions. UI subtitle helper only."""
	from frappe.utils import flt

	allowed = _REGISTER_SUM_FIELDS.get(doctype)
	if not allowed or field not in allowed:
		frappe.throw(_("Unsupported register total for {0}.{1}").format(doctype, field))

	parsed = frappe.parse_json(filters) if filters else []
	if not isinstance(parsed, list):
		parsed = []
	parsed_or = frappe.parse_json(or_filters) if or_filters else []
	if not isinstance(parsed_or, list):
		parsed_or = []
	rows = frappe.get_list(
		doctype, filters=parsed, or_filters=parsed_or or None, fields=[field], limit_page_length=0
	)
	return flt(sum(flt(r.get(field)) for r in rows))
