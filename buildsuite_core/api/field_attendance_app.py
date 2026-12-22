# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Read endpoints for the Field app's Attendance and Subcontractors screens (/field).

The phone screens save through the same endpoints as the full app (api.field_attendance and
api.subcontractor_manpower), and submit, cancel and delete through api.field_records, so every
rule stays in one place. What is here is only what a phone needs in one call: a project's sheets
with their counts, the roster, the crews and the last sheet; a search over the workers; the day's
subcontractors with what is already recorded; and the project's manpower entries.
"""

import frappe
from frappe import _
from frappe.query_builder import DocType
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
	search_term,
)

FIELD_ATTENDANCE = "Field Attendance"
SHEET_ROW = "Field Attendance Employee"

# "Load a crew" lists the crews whole; a site has a handful, this only guards a runaway list.
CREWS_SHOWN = 100

# The status chips of the Field lists: chip value -> docstatus.
DOCSTATUS_OF = {"draft": 0, "submitted": 1, "cancelled": 2}


def _docstatus_filter(status):
	"""The docstatus a status chip stands for (None for All or an unknown chip)."""
	return DOCSTATUS_OF.get((status or "").strip().lower()) if isinstance(status, str) else None


def _user_names(users):
	users = [u for u in set(users) if u]
	if not users:
		return {}
	return dict(
		frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name"], as_list=True)
	)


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
	"""A sheet's workers by their actual status (a half day is not counted as present), as the
	phone's summary line reads them: "1 present · 1 half day · 2 absent"."""
	by = {
		s: sum(1 for r in rows if r.status == s) for s in ("Present", "Half Day", "Absent", "Overtime Only")
	}
	return {
		"workers": len(rows),
		"present": by["Present"],
		"half_day": by["Half Day"],
		"absent": by["Absent"],
		"overtime_only": by["Overtime Only"],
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
	"""The crews the user may read that have members, each with ALL its members, for "Load a
	crew". A crew with nobody in it loads nothing, so it is not offered."""
	if not frappe.has_permission("Crew", "read"):
		return []
	manned = frappe.get_all(
		"Crew Member",
		filters={"parenttype": "Crew", "parentfield": "members", "field_employee": ["is", "set"]},
		pluck="parent",
		distinct=True,
	)
	if not manned:
		return []
	crews = frappe.get_list(
		"Crew",
		filters={"name": ["in", manned]},
		fields=["name", "crew_name", "trade"],
		order_by="crew_name asc",
		limit=CREWS_SHOWN,
	)
	if not crews:
		return []
	members = {}
	# Every member row of the listed crews (get_all has no page limit).
	for m in frappe.get_all(
		"Crew Member",
		filters={"parent": ["in", [c.name for c in crews]], "parenttype": "Crew"},
		fields=["parent", "field_employee", "employee_name"],
		order_by="parent asc, idx asc",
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
			"members": members[c.name],
		}
		for c in crews
		if members.get(c.name)
	]


def _require_project(project):
	if not project:
		frappe.throw(_("Project is required."))
	frappe.get_doc("Project", project).check_permission("read")


@frappe.whitelist()
def get_attendance_context(project: str, date: str | None = None) -> dict:
	"""What the phone's attendance form starts from: the project roster, the crews and the last
	sheet before the sheet's date (today by default), which "Same as last day" copies only when
	asked. A new sheet always starts empty. The sheets themselves are list_attendance_sheets.
	The roster and a crew are bounded by the project and the crew, so they come whole."""
	_require(FIELD_ATTENDANCE, "read")
	_require_project(project)

	today = getdate(nowdate())
	day = getdate(date) if date else today
	roster, crews, last = [], [], None
	if frappe.has_permission(FIELD_ATTENDANCE, "create"):
		ids = get_assigned_employees(project)
		roster = _workers({"name": ["in", ids]}) if ids else []
		crews = _crews()
		# The latest sheet before that day that is not cancelled: what "Same as last day" copies.
		prev = frappe.get_list(
			FIELD_ATTENDANCE,
			filters={"project": project, "date": ["<", day], "docstatus": ["<", 2]},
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
		"date": str(day),
		"project_name": frappe.db.get_value("Project", project, "project_name") or project,
		"roster": roster,
		"crews": crews,
		"last_sheet": last,
	}


def _sheets_with_worker(project, search):
	"""The project's sheets with a worker whose name or code matches the search text."""
	term = search_term(search)
	if not term:
		return []
	fa, row = DocType(FIELD_ATTENDANCE), DocType(SHEET_ROW)
	pattern = f"%{term}%"
	return (
		frappe.qb.from_(row)
		.join(fa)
		.on(row.parent == fa.name)
		.select(row.parent)
		.distinct()
		.where(
			(fa.project == project)
			& (row.parenttype == FIELD_ATTENDANCE)
			& ((row.employee_name.like(pattern)) | (row.employee.like(pattern)))
		)
		.run(pluck=True)
	)


@frappe.whitelist()
def list_attendance_sheets(
	project: str,
	search: str | None = None,
	status: str | None = None,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
) -> dict:
	"""One page of the project's attendance sheets, newest first (by creation), with each sheet's
	counts by status and overtime, its crew's name and who marked it (worked out for the page's rows
	only). `search` matches the sheet id or a worker's name or code, `status` is a chip (draft,
	submitted, cancelled); both are applied here, so they cover the whole list."""
	_require(FIELD_ATTENDANCE, "read")
	_require_project(project)
	start, page_length = page_args(start, page_length)
	filters = {"project": project}
	docstatus = _docstatus_filter(status)
	if docstatus is not None:
		filters["docstatus"] = docstatus
	or_filters = like_or_filters(["name"], search)
	if or_filters:
		matches = _sheets_with_worker(project, search)
		if matches:
			or_filters.append(["name", "in", matches])
	found = frappe.get_list(
		FIELD_ATTENDANCE,
		filters=filters,
		or_filters=or_filters,
		fields=["name", "date", "docstatus", "crew", "owner", "creation"],
		order_by="creation desc, name desc",
		limit_start=start,
		limit_page_length=page_length + 1,
	)
	page = {
		"rows": found[:page_length],
		"has_more": len(found) > page_length,
		"total": count(FIELD_ATTENDANCE, filters, or_filters),
	}
	sheets = page["rows"]
	owners = _user_names([s.owner for s in sheets])
	rows = _sheet_rows([s.name for s in sheets])
	crew_names = _crew_names([s.crew for s in sheets])
	page["rows"] = [
		{
			"name": s.name,
			"date": str(s.date),
			"docstatus": cint(s.docstatus),
			"crew": s.crew or "",
			"crew_name": crew_names.get(s.crew) or s.crew or "",
			"owner_name": owners.get(s.owner) or s.owner,
			"creation": str(s.creation),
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
	whether today's headcount is already submitted, today's entries the person may open (drafts
	too), the shifts still free for another entry, and its work orders with their lines; plus the
	trade suggestions. `recorded` and `count` cover ALL of them, for "X of Y recorded".
	`subcontractor` narrows the page to that one (the form opened from a link).

	The entry's own rule is one SUBMITTED entry per subcontractor, project, day and shift
	(utils.subcon_manpower.duplicate_entry, checked on submit). A shift that already has an entry
	that is not cancelled is not offered again, so "Record another" never starts a draft that could
	not be submitted; the person opens that entry instead.

	Work orders are read as the person (frappe.get_list), like the full app's form_context: the site
	team read the work orders on their own projects. The set is bounded by the project's work
	orders, so it is worked out whole and paged in Python; lines are read only for the page's rows."""
	from buildsuite_core.api.subcontractor_manpower import manpower_trade_suggestions, wo_lines_for_user
	from buildsuite_core.permissions.work_order import can_read_rates
	from buildsuite_core.utils.subcon_manpower import ENTRY, WORK_ORDER, billing_basis, shift_names

	# Readers who may not record (the office) see the day read-only (can_record false).
	_require(ENTRY, "read")
	_require_project(project)
	# UI flag only; access is enforced by _require above and on save.
	# nosemgrep: unchecked-frappe-permission-call
	can_record = bool(frappe.has_permission(ENTRY, "create"))

	today = nowdate()
	wos = (
		frappe.get_list(
			WORK_ORDER,
			filters={"project": project, "docstatus": 1},
			fields=["name", "project", "subcontractor", "subcontractor_name", "billing_basis"],
			order_by="date desc",
			limit_page_length=0,
		)
		if frappe.has_permission(WORK_ORDER, "read")
		else []
	)
	subs = list(dict.fromkeys(w.subcontractor for w in wos if w.subcontractor))
	names = {w.subcontractor: w.subcontractor_name or w.subcontractor for w in wos}

	# The same "done" as the tile: a submitted entry for the work order today. A subcontractor is
	# done when every one of its work orders is.
	done_orders = set()
	headcount = {}
	for e in frappe.get_all(
		ENTRY,
		filters={"project": project, "date": today, "docstatus": 1, "subcontractor": ["in", subs or [""]]},
		fields=["subcontractor", "work_order", "total_headcount"],
	):
		done_orders.add(e.work_order)
		headcount[e.subcontractor] = headcount.get(e.subcontractor, 0) + cint(e.total_headcount)
	orders_of = {}
	for w in wos:
		orders_of.setdefault(w.subcontractor, []).append(w.name)
	done = {s for s, names_ in orders_of.items() if names_ and all(n in done_orders for n in names_)}

	# Which shifts are taken today is the rule's, whoever filed them; which entries are listed
	# is what the person may read.
	shifts = shift_names()
	taken = {}
	for e in frappe.get_all(
		ENTRY,
		filters={
			"project": project,
			"date": today,
			"docstatus": ["<", 2],
			"subcontractor": ["in", subs or [""]],
		},
		fields=["subcontractor", "shift"],
	):
		taken.setdefault(e.subcontractor, set()).add(e.shift or "Day")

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
	entries = {}
	if on_page:
		readable = frappe.get_list(
			ENTRY,
			filters={
				"project": project,
				"date": today,
				"docstatus": ["<", 2],
				"subcontractor": ["in", on_page],
			},
			fields=["name", "subcontractor", "shift", "docstatus", "total_headcount", "owner", "creation"],
			order_by="creation asc",
		)
		owners = _user_names([e.owner for e in readable])
		for e in readable:
			entries.setdefault(e.subcontractor, []).append(
				{
					"name": e.name,
					"shift": e.shift or "Day",
					"docstatus": cint(e.docstatus),
					"total_headcount": cint(e.total_headcount),
					"owner_name": owners.get(e.owner) or e.owner,
					"creation": str(e.creation),
				}
			)
	by_sub = {}
	rates_visible = can_read_rates()
	for w in wos:
		if w.subcontractor not in on_page:
			continue
		w["billing_basis"] = billing_basis(w)
		# The site team get the lines' quantities, not their rates (the `rate` key stays, null).
		w["lines"] = wo_lines_for_user(w.name, rates_visible)
		w["subcontractor_trade"] = trades.get(w.subcontractor) or ""
		w["done"] = w.name in done_orders
		by_sub.setdefault(w.subcontractor, []).append(w)

	page["rows"] = [
		{
			"subcontractor": s,
			"subcontractor_name": names.get(s) or s,
			"trade": trades.get(s) or "",
			"done": s in done,
			"headcount": headcount.get(s, 0),
			"entries": entries.get(s, []),
			"free_shifts": [sh for sh in shifts if sh not in taken.get(s, set())],
			"work_orders": by_sub.get(s, []),
		}
		for s in on_page
	]
	page.update(
		{
			"today": today,
			"project_name": frappe.db.get_value("Project", project, "project_name") or project,
			# Work orders, not subcontractors: each takes its own entry per day.
			"count": len(wos),
			"recorded": sum(1 for w in wos if w.name in done_orders),
			"can_record": can_record,
			"trades": manpower_trade_suggestions(),
		}
	)
	return page


@frappe.whitelist()
def list_manpower_entries(
	project: str,
	search: str | None = None,
	subcontractor: str | None = None,
	date: str | None = None,
	status: str | None = None,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
) -> dict:
	"""One page of the project's subcontractor manpower entries ("Recent entries"), newest day
	first, read as the person (frappe.get_list). `search` matches the entry id, the subcontractor
	or the work order; `subcontractor`, `date` and `status` (a chip: draft, submitted, cancelled)
	narrow it, all on the server. The first page also lists the subcontractors with an entry here,
	for the filter."""
	from buildsuite_core.utils.subcon_manpower import ENTRY

	_require(ENTRY, "read")
	_require_project(project)
	start, page_length = page_args(start, page_length)
	filters = {"project": project}
	if subcontractor:
		filters["subcontractor"] = subcontractor
	if date:
		filters["date"] = getdate(date)
	docstatus = _docstatus_filter(status)
	if docstatus is not None:
		filters["docstatus"] = docstatus
	page = get_page(
		ENTRY,
		fields=[
			"name",
			"date",
			"shift",
			"docstatus",
			"subcontractor",
			"subcontractor_name",
			"work_order",
			"total_headcount",
			"total_man_days",
			"owner",
			"creation",
		],
		filters=filters,
		search=search,
		search_fields=("name", "subcontractor_name", "work_order"),
		order_by="date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	owners = _user_names([r.owner for r in page["rows"]])
	page["rows"] = [
		{
			"name": r.name,
			"date": str(r.date),
			"shift": r.shift or "Day",
			"docstatus": cint(r.docstatus),
			"subcontractor": r.subcontractor,
			"subcontractor_name": r.subcontractor_name or r.subcontractor,
			"work_order": r.work_order,
			"total_headcount": cint(r.total_headcount),
			"total_man_days": flt(r.total_man_days),
			"owner_name": owners.get(r.owner) or r.owner,
			"creation": str(r.creation),
		}
		for r in page["rows"]
	]
	if not start:
		subs = frappe.get_list(
			ENTRY,
			filters={"project": project},
			fields=["subcontractor", "subcontractor_name"],
			group_by="subcontractor, subcontractor_name",
			order_by="subcontractor_name asc",
			limit_page_length=0,
		)
		page["subcontractors"] = [
			{"value": r.subcontractor, "label": r.subcontractor_name or r.subcontractor}
			for r in subs
			if r.subcontractor
		]
	return page
