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
from buildsuite_core.utils.field_paging import (
	PAGE_LENGTH,
	count,
	get_page,
	like_or_filters,
	page_args,
	page_of,
)

FIELD_ATTENDANCE = "Field Attendance"
SHEET_ROW = "Field Attendance Employee"

# "Load a crew" lists the crews whole; a site has a handful, this only guards a runaway list.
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


def _require_project(project):
	if not project:
		frappe.throw(_("Project is required."))
	frappe.get_doc("Project", project).check_permission("read")


@frappe.whitelist()
def get_attendance_context(project: str) -> dict:
	"""What the phone's attendance form starts from: the project roster, the crews and the last
	sheet before today (for "Same as last day"). The sheets themselves are list_attendance_sheets.
	The roster and a crew are bounded by the project and the crew, so they come whole."""
	_require(FIELD_ATTENDANCE, "read")
	_require_project(project)

	today = getdate(nowdate())
	roster, crews, last = [], [], None
	if frappe.has_permission(FIELD_ATTENDANCE, "create"):
		ids = get_assigned_employees(project)
		roster = _workers({"name": ["in", ids]}) if ids else []
		crews = _crews()
		# The latest sheet before today that is not cancelled: what "Same as last day" copies.
		prev = frappe.get_list(
			FIELD_ATTENDANCE,
			filters={"project": project, "date": ["<", today], "docstatus": ["<", 2]},
			fields=["name", "date", "crew"],
			order_by="date desc, creation desc",
			limit=1,
		)
		if prev:
			prev = prev[0]
			last = {
				"name": prev.name,
				"date": str(prev.date),
				"crew": prev.crew or "",
				"employees": [
					{"employee": r.employee, "employee_name": r.employee_name or r.employee}
					for r in _sheet_rows([prev.name]).get(prev.name, [])
				],
			}

	return {
		"today": str(today),
		"project_name": frappe.db.get_value("Project", project, "project_name") or project,
		"roster": roster,
		"crews": crews,
		"last_sheet": last,
	}


@frappe.whitelist()
def list_attendance_sheets(project: str, start: int = 0, page_length: int = PAGE_LENGTH) -> dict:
	"""One page of the project's attendance sheets, newest first, with each sheet's present, absent
	and overtime counts and its crew's name (worked out for the page's rows only)."""
	_require(FIELD_ATTENDANCE, "read")
	_require_project(project)
	page = get_page(
		FIELD_ATTENDANCE,
		fields=["name", "date", "docstatus", "crew"],
		filters={"project": project},
		order_by="date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	sheets = page["rows"]
	rows = _sheet_rows([s.name for s in sheets])
	crew_names = _crew_names([s.crew for s in sheets])
	page["rows"] = [
		{
			"name": s.name,
			"date": str(s.date),
			"docstatus": cint(s.docstatus),
			"crew": s.crew or "",
			"crew_name": crew_names.get(s.crew) or s.crew or "",
			**_counts(rows.get(s.name, [])),
		}
		for s in sheets
	]
	return page


@frappe.whitelist()
def search_workers(
	project: str,
	search: str | None = None,
	exclude: str | None = None,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
) -> dict:
	"""Active labour workers for "Add a worker", a page at a time, searched on the server: the
	project's roster first, then everyone else, each by name. `exclude` (a JSON list) leaves out
	the workers already on the sheet, so the total is what can still be added."""
	_require(FIELD_ATTENDANCE, "create")
	start, page_length = page_args(start, page_length)
	trade = _trade_field()
	fields = ["name", "employee_name"] + ([trade] if trade else [])
	or_filters = like_or_filters(fields, search)
	skip = [e for e in (frappe.parse_json(exclude) or []) if isinstance(e, str)] if exclude else []
	base = {"status": "Active", **_labour_filters()}
	on_roster = set(get_assigned_employees(project)) if project else set()
	roster_ids = list(on_roster - set(skip))

	def filters(on):
		f = dict(base)
		if on:
			f["name"] = ["in", roster_ids]
		elif on_roster or skip:
			f["name"] = ["not in", list(on_roster | set(skip))]
		return f

	def read(on, offset, limit):
		return frappe.get_list(
			"Employee",
			filters=filters(on),
			or_filters=or_filters,
			fields=fields,
			order_by="employee_name asc, name asc",
			limit_start=offset,
			limit=limit,
		)

	# Two ordered runs, the roster then the rest; a page may straddle them.
	n_roster = count("Employee", filters(True), or_filters) if roster_ids else 0
	n_rest = count("Employee", filters(False), or_filters)
	want = page_length + 1  # one more than the page tells whether there is another
	found = []
	if start < n_roster:
		found += read(True, start, want)
	if len(found) < want:
		found += read(False, max(start - n_roster, 0), want - len(found))
	return {
		"rows": [
			{
				"employee": r.name,
				"employee_name": r.employee_name or r.name,
				"trade": (r.get(trade) if trade else "") or "",
				"on_roster": r.name in on_roster,
			}
			for r in found[:page_length]
		],
		"has_more": len(found) > page_length,
		"total": n_roster + n_rest,
	}


@frappe.whitelist()
def get_subcontractor_day(
	project: str,
	subcontractor: str | None = None,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
) -> dict:
	"""The phone's Subcontractors screen for one project and today, a page at a time: each
	subcontractor with a submitted work order here (the same set the project home's tile counts),
	whether today's headcount is already submitted, and its work orders with their lines; plus the
	trade suggestions. `recorded` and `count` cover ALL of them, for "X of Y recorded".
	`subcontractor` narrows the page to that one (the form opened from a link).

	Work orders are read like the full app's form_context: the site team file headcounts but may
	not read work orders themselves. The set is bounded by the project's work orders, so it is
	worked out whole and paged in Python; lines are read only for the page's rows."""
	from buildsuite_core.api.subcontractor_manpower import _wo_lines, manpower_trade_suggestions
	from buildsuite_core.utils.subcon_manpower import ENTRY, WORK_ORDER, billing_basis

	_require(ENTRY, "create")
	_require_project(project)

	today = nowdate()
	wos = frappe.get_all(
		WORK_ORDER,
		filters={"project": project, "docstatus": 1},
		fields=["name", "project", "subcontractor", "subcontractor_name", "billing_basis"],
		order_by="date desc",
	)
	subs = list(dict.fromkeys(w.subcontractor for w in wos if w.subcontractor))
	names = {w.subcontractor: w.subcontractor_name or w.subcontractor for w in wos}

	# The same "done" as the tile: a submitted entry for the subcontractor on this project today.
	done = {}
	for e in frappe.get_all(
		ENTRY,
		filters={"project": project, "date": today, "docstatus": 1, "subcontractor": ["in", subs or [""]]},
		fields=["subcontractor", "total_headcount"],
	):
		done[e.subcontractor] = done.get(e.subcontractor, 0) + cint(e.total_headcount)

	listed = [s for s in subs if s == subcontractor] if subcontractor else subs
	listed.sort(key=lambda s: (names.get(s) or s).lower())
	page = page_of(listed, start, page_length)
	on_page = page["rows"]

	trades = (
		dict(
			frappe.get_all(
				"Supplier", filters={"name": ["in", on_page]}, fields=["name", "custom_trade"], as_list=True
			)
		)
		if on_page and frappe.get_meta("Supplier").has_field("custom_trade")
		else {}
	)
	by_sub = {}
	for w in wos:
		if w.subcontractor not in on_page:
			continue
		w["billing_basis"] = billing_basis(w)
		w["lines"] = _wo_lines(w.name)
		w["subcontractor_trade"] = trades.get(w.subcontractor) or ""
		by_sub.setdefault(w.subcontractor, []).append(w)

	page["rows"] = [
		{
			"subcontractor": s,
			"subcontractor_name": names.get(s) or s,
			"trade": trades.get(s) or "",
			"done": s in done,
			"headcount": done.get(s, 0),
			"work_orders": by_sub.get(s, []),
		}
		for s in on_page
	]
	page.update(
		{
			"today": today,
			"project_name": frappe.db.get_value("Project", project, "project_name") or project,
			"count": len(subs),
			"recorded": sum(1 for s in subs if s in done),
			"trades": manpower_trade_suggestions(),
		}
	)
	return page
