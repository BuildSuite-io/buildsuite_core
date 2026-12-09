# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Read endpoints for the Field app's Attendance and Subcontractors screens (/field).

The phone screens save through the same endpoints as the full app (api.field_attendance and
api.subcontractor_manpower), so every rule stays in one place. What is here is only what a phone
needs in one call: a project's recent sheets with their counts, the roster, the crews and the
last sheet; a search over the workers; and the day's subcontractors with who is already recorded.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from buildsuite_core.buildsuite_core.doctype.field_attendance.field_attendance import (
	_labour_filters,
	get_assigned_employees,
)

FIELD_ATTENDANCE = "Field Attendance"
SHEET_ROW = "Field Attendance Employee"

# How many past sheets the list shows, and how many workers a search returns. A phone list, so
# both are bounded.
SHEETS_SHOWN = 30
WORKERS_SHOWN = 40
CREWS_SHOWN = 100


def _require(doctype, ptype):
	if not frappe.has_permission(doctype, ptype):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _trade_field():
	"""Employee's trade is a BuildSuite custom field; a site without it still lists workers."""
	return "custom_trade" if frappe.get_meta("Employee").has_field("custom_trade") else None


def _workers(filters, limit=None, order_by="employee_name asc"):
	"""Employees as {employee, employee_name, trade}, read with the user's own permissions."""
	trade = _trade_field()
	fields = ["name", "employee_name"] + ([trade] if trade else [])
	rows = frappe.get_list("Employee", filters=filters, fields=fields, order_by=order_by, limit=limit)
	return [
		{
			"employee": r.name,
			"employee_name": r.employee_name or r.name,
			"trade": (r.get(trade) if trade else "") or "",
		}
		for r in rows
	]


def _sheet_rows(names):
	"""The worker rows of the given sheets, by sheet. The sheets were read with get_list, so the
	rows are only ever those of sheets the user may read."""
	if not names:
		return {}
	out = {}
	for r in frappe.get_all(
		SHEET_ROW,
		filters={"parent": ["in", names], "parenttype": FIELD_ATTENDANCE},
		fields=["parent", "employee", "employee_name", "status", "overtime_hours"],
		order_by="idx asc",
	):
		out.setdefault(r.parent, []).append(r)
	return out


def _counts(rows):
	present = sum(1 for r in rows if r.status in ("Present", "Half Day"))
	absent = sum(1 for r in rows if r.status == "Absent")
	return {
		"workers": len(rows),
		"present": present,
		"absent": absent,
		"overtime_hours": flt(sum(flt(r.overtime_hours) for r in rows), 2),
	}


def _crew_names(names):
	names = [n for n in set(names) if n]
	if not names:
		return {}
	return dict(
		frappe.get_all("Crew", filters={"name": ["in", names]}, fields=["name", "crew_name"], as_list=True)
	)


def _crews():
	"""The crews the user may read, each with its members, for "Load a crew"."""
	if not frappe.has_permission("Crew", "read"):
		return []
	crews = frappe.get_list(
		"Crew",
		fields=["name", "crew_name", "trade"],
		order_by="crew_name asc",
		limit=CREWS_SHOWN,
	)
	if not crews:
		return []
	members = {}
	for m in frappe.get_all(
		"Crew Member",
		filters={"parent": ["in", [c.name for c in crews]], "parenttype": "Crew"},
		fields=["parent", "field_employee", "employee_name"],
		order_by="idx asc",
	):
		if m.field_employee:
			members.setdefault(m.parent, []).append(
				{"employee": m.field_employee, "employee_name": m.employee_name or m.field_employee}
			)
	return [
		{
			"name": c.name,
			"crew_name": c.crew_name or c.name,
			"trade": c.trade or "",
			"members": members.get(c.name, []),
		}
		for c in crews
	]


@frappe.whitelist()
def get_attendance_context(project: str) -> dict:
	"""Everything the phone's Attendance screen shows for one project: its latest sheets with their
	counts, the project roster, the crews and the last sheet before today (for "Same as last day")."""
	_require(FIELD_ATTENDANCE, "read")
	if not project:
		frappe.throw(_("Project is required."))
	frappe.get_doc("Project", project).check_permission("read")

	today = getdate(nowdate())
	sheets = frappe.get_list(
		FIELD_ATTENDANCE,
		filters={"project": project},
		fields=["name", "date", "docstatus", "crew"],
		order_by="date desc, creation desc",
		limit=SHEETS_SHOWN,
	)
	rows = _sheet_rows([s.name for s in sheets])
	crew_names = _crew_names([s.crew for s in sheets])

	can_create = frappe.has_permission(FIELD_ATTENDANCE, "create")
	roster, crews, last = [], [], None
	if can_create:
		ids = get_assigned_employees(project)
		roster = _workers({"name": ["in", ids]}) if ids else []
		crews = _crews()
		# The latest sheet before today that is not cancelled: what "Same as last day" copies.
		prev = next(
			(s for s in sheets if s.docstatus < 2 and getdate(s.date) < today),
			None,
		)
		if prev:
			last = {
				"name": prev.name,
				"date": str(prev.date),
				"crew": prev.crew or "",
				"employees": [
					{"employee": r.employee, "employee_name": r.employee_name or r.employee}
					for r in rows.get(prev.name, [])
				],
			}

	return {
		"today": str(today),
		"project_name": frappe.db.get_value("Project", project, "project_name") or project,
		"sheets": [
			{
				"name": s.name,
				"date": str(s.date),
				"docstatus": cint(s.docstatus),
				"crew": s.crew or "",
				"crew_name": crew_names.get(s.crew) or s.crew or "",
				**_counts(rows.get(s.name, [])),
			}
			for s in sheets
		],
		"roster": roster,
		"crews": crews,
		"last_sheet": last,
	}


@frappe.whitelist()
def search_workers(project: str, txt: str | None = None) -> list[dict]:
	"""Active labour workers for "Add a worker", the project's roster first, at most WORKERS_SHOWN.
	Searched on the server so a phone never loads every worker."""
	_require(FIELD_ATTENDANCE, "create")
	filters = {"status": "Active", **_labour_filters()}
	trade = _trade_field()
	fields = ["name", "employee_name"] + ([trade] if trade else [])
	or_filters = None
	t = (txt or "").strip()
	if t:
		like = f"%{t}%"
		or_filters = {f: ["like", like] for f in fields}
	on_roster = set(get_assigned_employees(project)) if project else set()

	def page(extra, limit):
		return frappe.get_list(
			"Employee",
			filters={**filters, **extra},
			or_filters=or_filters,
			fields=fields,
			order_by="employee_name asc",
			limit=limit,
		)

	# The roster first, then everyone else, so a short page still shows the project's own people.
	found = page({"name": ["in", list(on_roster)]}, WORKERS_SHOWN) if on_roster else []
	if len(found) < WORKERS_SHOWN:
		others = {"name": ["not in", list(on_roster)]} if on_roster else {}
		found += page(others, WORKERS_SHOWN - len(found))
	return [
		{
			"employee": r.name,
			"employee_name": r.employee_name or r.name,
			"trade": (r.get(trade) if trade else "") or "",
			"on_roster": r.name in on_roster,
		}
		for r in found
	]


@frappe.whitelist()
def get_subcontractor_day(project: str) -> dict:
	"""The phone's Subcontractors screen for one project and today: each subcontractor with a
	submitted work order here (the same set the project home's tile counts), whether today's
	headcount is already submitted, the work orders with their lines, and the trade suggestions.

	Work orders are read like the full app's form_context: the site team file headcounts but may
	not read work orders themselves."""
	from buildsuite_core.api.subcontractor_manpower import _wo_lines, manpower_trade_suggestions
	from buildsuite_core.utils.subcon_manpower import ENTRY, WORK_ORDER, billing_basis

	_require(ENTRY, "create")
	if not project:
		frappe.throw(_("Project is required."))
	frappe.get_doc("Project", project).check_permission("read")

	today = nowdate()
	wos = frappe.get_all(
		WORK_ORDER,
		filters={"project": project, "docstatus": 1},
		fields=["name", "project", "subcontractor", "subcontractor_name", "billing_basis"],
		order_by="date desc",
	)
	subs = list(dict.fromkeys(w.subcontractor for w in wos if w.subcontractor))
	trades = (
		dict(
			frappe.get_all(
				"Supplier", filters={"name": ["in", subs]}, fields=["name", "custom_trade"], as_list=True
			)
		)
		if subs and frappe.get_meta("Supplier").has_field("custom_trade")
		else {}
	)
	for w in wos:
		w["billing_basis"] = billing_basis(w)
		w["lines"] = _wo_lines(w.name)
		w["subcontractor_trade"] = trades.get(w.subcontractor) or ""

	# The same "done" as the tile: a submitted entry for the subcontractor on this project today.
	done = {}
	for e in frappe.get_all(
		ENTRY,
		filters={"project": project, "date": today, "docstatus": 1, "subcontractor": ["in", subs or [""]]},
		fields=["subcontractor", "total_headcount"],
	):
		done[e.subcontractor] = done.get(e.subcontractor, 0) + cint(e.total_headcount)

	names = {w.subcontractor: w.subcontractor_name or w.subcontractor for w in wos}
	return {
		"today": today,
		"project_name": frappe.db.get_value("Project", project, "project_name") or project,
		"subcontractors": [
			{
				"subcontractor": s,
				"subcontractor_name": names.get(s) or s,
				"trade": trades.get(s) or "",
				"done": s in done,
				"headcount": done.get(s, 0),
			}
			for s in subs
		],
		"work_orders": wos,
		"trades": manpower_trade_suggestions(),
	}
