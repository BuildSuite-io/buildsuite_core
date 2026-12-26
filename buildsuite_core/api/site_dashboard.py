# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""One project's dashboard (prototype S535, S536): its position, latest photos, what needs
attention, and the site diary by day and by month.

For the Director, the Project Manager and the admins (LEADERSHIP_ROLES), on a project they may read:
it carries purchase values. The rules are in utils/site_diary; this module reads the records, each
doctype only if the person may read it, and pages what can grow (the diary and the photos).

`part` narrows the figures to one sub-project of the project."""

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, get_first_day, get_last_day, getdate, nowdate

from buildsuite_core.api.progress_report import _IMAGE_EXT, _programme
from buildsuite_core.api.project_dashboard import _subprojects
from buildsuite_core.permissions.roles import LEADERSHIP_ROLES
from buildsuite_core.utils import site_diary
from buildsuite_core.utils.labour_cost import labour_cost_rows

HERO_PHOTOS = 5
MAX_PAGE = 60


def can_open_site_dashboard(user: str | None = None) -> bool:
	return bool(set(frappe.get_roles(user)) & LEADERSHIP_ROLES)


def _scope(project: str, part: str | None) -> tuple[str, list[str]]:
	"""(the project shown, it and its sub-projects), after the permission checks."""
	if not isinstance(project, str) or not frappe.db.exists("Project", project):
		frappe.throw(_("Project not found."))
	if not can_open_site_dashboard() or not frappe.has_permission("Project", "read", doc=project):
		frappe.throw(_("You are not permitted to open this project's dashboard."), frappe.PermissionError)
	if part and part != project:
		if part not in _subprojects(project):
			frappe.throw(_("{0} is not part of this project.").format(part))
		if not frappe.has_permission("Project", "read", doc=part):
			frappe.throw(_("You are not permitted to read this project."), frappe.PermissionError)
		project = part
	return project, [project, *_subprojects(project)]


def _list(doctype, filters, fields, **kwargs):
	"""The rows the person may read: none of a doctype their role does not read."""
	if not frappe.has_permission(doctype, "read"):
		return []
	return frappe.get_list(doctype, filters=filters, fields=fields, limit_page_length=0, **kwargs)


def _lines(doctype, parents, fields):
	"""Child rows of parents that were read with permissions, by parent."""
	out = {}
	if parents:
		for r in frappe.get_all(
			doctype, filters={"parent": ["in", parents]}, fields=["parent", *fields], order_by="idx"
		):
			out.setdefault(r.pop("parent"), []).append(r)
	return out


def _tasks(scope):
	rows = frappe.get_all(
		"Task",
		filters={"project": ["in", scope]},
		fields=["name", "subject", "project", "task_status", "progress", "exp_end_date as end_date"],
	)
	for t in rows:
		t.end_date = getdate(t.end_date) if t.end_date else None
	entries = (
		frappe.get_all(
			"Task Progress Entry",
			filters={"task": ["in", [t.name for t in rows]]},
			fields=[
				"name",
				"task",
				"entry_date",
				"creation",
				"cumulative_progress",
				"progress_qty",
				"progress_uom",
				"skilled",
				"unskilled",
				"narrative",
				"weather",
				"blocker",
				"blocker_detail",
				"owner",
			],
		)
		if rows
		else []
	)
	return rows, site_diary.entries_by_task(rows, entries)


def _photos(tasks, by_task, as_of):
	"""The photos filed with progress updates, newest first."""
	subject = {t.name: t.subject or t.name for t in tasks}
	entries = {e.name: e for rows in by_task.values() for e in rows if e.entry_date <= as_of}
	if not entries:
		return []
	files = frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Task Progress Entry",
			"attached_to_name": ["in", list(entries)],
			"is_folder": 0,
		},
		fields=["name", "file_name", "file_url", "attached_to_name", "creation", "owner"],
	)
	out = []
	for f in files:
		if not (f.file_url or "").lower().split("?")[0].endswith(_IMAGE_EXT):
			continue
		e = entries[f.attached_to_name]
		out.append(
			{
				"name": f.name,
				"file_name": f.file_name,
				"file_url": f.file_url,
				"creation": f.creation,
				"owner": f.owner,
				"entry": e.name,
				"task": e.task,
				"caption": subject[e.task],
				"taken_on": e.entry_date,
				"progress": flt(e.cumulative_progress),
			}
		)
	out.sort(key=lambda p: (p["taken_on"], str(p["creation"])), reverse=True)
	return out


def _stages(scope):
	rows = frappe.get_all(
		"Stage Planning",
		filters={"project": ["in", scope]},
		fields=[
			"name",
			"stage_name",
			"project",
			"planned_start",
			"planned_end",
			"task_count",
			"mean_progress",
		],
	)
	linked = _lines("Stage Planning Task", [s.name for s in rows], ["task"])
	for s in rows:
		s.stage_name = s.stage_name or s.name
		s.planned_start = getdate(s.planned_start) if s.planned_start else None
		s.planned_end = getdate(s.planned_end) if s.planned_end else None
		s.tasks = [r.task for r in linked.get(s.name, [])]
	return rows


def _purchases(scope):
	mine = {"project": ["in", scope], "docstatus": 1}
	receipts = _list("Purchase Receipt", mine, ["name", "posting_date as date", "supplier", "supplier_name"])
	lines = _lines(
		"Purchase Receipt Item",
		[r.name for r in receipts],
		["item_name", "item_code", "qty", "uom", "base_amount as amount"],
	)
	for r in receipts:
		r["items"] = lines.get(r.name, [])
	orders = _list(
		"Purchase Order",
		mine,
		["name", "transaction_date as date", "supplier", "supplier_name", "base_grand_total as amount"],
	)
	counts = _lines("Purchase Order Item", [o.name for o in orders], ["name"])
	for o in orders:
		o.item_count = len(counts.get(o.name, []))
	return receipts, orders


def _used(scope):
	issues = _list(
		"Stock Entry",
		{"project": ["in", scope], "docstatus": 1, "purpose": "Material Issue"},
		["name", "posting_date as date"],
	)
	lines = _lines("Stock Entry Detail", [s.name for s in issues], ["item_name", "item_code", "qty", "uom"])
	for s in issues:
		s["items"] = lines.get(s.name, [])
	machines = _list(
		"Machinery Usage",
		{"project": ["in", scope], "docstatus": 1},
		["name", "date", "machine", "machine.machinery_name", "quantity", "unit"],
	)
	return issues, machines


def _manpower(scope):
	entries = _list(
		"Subcontractor Manpower Entry", {"project": ["in", scope], "docstatus": 1}, ["name", "date"]
	)
	rows = _lines(
		"Subcontractor Manpower Entry Row",
		[e.name for e in entries],
		["trade", "headcount", "overtime_hours"],
	)
	return [frappe._dict(r, date=e.date) for e in entries for r in rows.get(e.name, [])]


def _trades(labour_rows):
	workers = list({r["employee"] for r in labour_rows if r["employee"]})
	if not workers or not frappe.get_meta("Employee").has_field("custom_trade"):
		return {}
	return dict(
		frappe.get_all(
			"Employee",
			filters={"name": ["in", workers]},
			fields=["name", "custom_trade"],
			as_list=True,
		)
	)


def _diary(scope, as_of):
	tasks, by_task = _tasks(scope)
	photos = _photos(tasks, by_task, as_of)
	photos_of = {}
	for p in photos:
		photos_of.setdefault(p["entry"], []).append(p)
	stages = _stages(scope)
	receipts, orders = _purchases(scope)
	issues, machines = _used(scope)
	labour = labour_cost_rows({"projects": scope})
	diary = site_diary.build_diary(
		tasks=tasks,
		by_task=by_task,
		as_of=as_of,
		photos_of=photos_of,
		deliveries=receipts,
		orders=orders,
		used=issues,
		machines=machines,
		labour_rows=labour,
		manpower=_manpower(scope),
		stages=stages,
		trade_of=_trades(labour),
	)
	return frappe._dict(tasks=tasks, by_task=by_task, photos=photos, stages=stages, diary=diary)


def _hero(photos):
	"""The newest photos, one of each task before a second of any."""
	first, rest, seen = [], [], set()
	for p in photos:
		(rest if p["task"] in seen else first).append(p)
		seen.add(p["task"])
	return sorted((first + rest)[:HERO_PHOTOS], key=lambda p: p["taken_on"], reverse=True)


def _last_week(diary, as_of):
	days = [d for d in diary if d.recorded and date_diff(as_of, d.date) < 7]
	counted = [d.labour["total"] for d in days if d.labour]
	return {
		"days": len(days),
		"updates": sum(len(d.moves) for d in days),
		"people": round(sum(counted) / len(counted)) if counted else None,
		"deliveries": sum(len(d.deliveries) for d in days),
		"issues": sum(len(d.used) for d in days),
	}


@frappe.whitelist()
def get_site_dashboard(project: str, part: str | None = None) -> dict:
	"""The Overview and Progress tabs."""
	shown, scope = _scope(project, part)
	as_of = getdate(nowdate())
	fields = [
		"name",
		"project_name",
		"project_status",
		"percent_complete",
		"expected_start_date",
		"expected_end_date",
	]
	root = frappe.db.get_value("Project", project, fields, as_dict=True)
	proj = root if shown == project else frappe.db.get_value("Project", shown, fields, as_dict=True)
	start = getdate(proj.expected_start_date) if proj.expected_start_date else None
	end = getdate(proj.expected_end_date) if proj.expected_end_date else None

	data = _diary(scope, as_of)
	history = site_diary.progress_history(data.tasks, data.by_task, start, as_of)
	first = min([d for d in (start, history[0]["date"] if history else None) if d], default=as_of)
	recorded = [d for d in data.diary if d.recorded]
	latest = next((m | {"date": d.date} for d in recorded for m in d.moves if m["narrative"]), None)
	return {
		"project": {
			"name": root.name,
			"project_name": root.project_name or root.name,
			"status": root.project_status or "New",
		},
		"parts": [
			p
			for p in frappe.get_list(
				"Project",
				filters={"parent_project": project},
				fields=["name", "project_name"],
				order_by="creation asc",
				limit_page_length=0,
			)
		],
		"part": shown if shown != project else "",
		"as_of": as_of,
		"start": start,
		"end": end,
		"status": proj.project_status or "New",
		"position": {
			**_programme(flt(proj.percent_complete), start, end, as_of),
			"has_plan": bool(start and end and end > start),
		},
		"task_count": len(data.tasks),
		"photos": _hero(data.photos),
		"photo_count": len(data.photos),
		"stages": [
			{
				"name": s.name,
				"stage_name": s.stage_name,
				"pct": round(flt(s.mean_progress)) if s.task_count else None,
				"planned_end": s.planned_end,
			}
			for s in sorted(data.stages, key=lambda s: (str(s.planned_start), str(s.planned_end)))
			if s.planned_start
			and s.planned_end
			and s.planned_start <= as_of <= s.planned_end
			and not (s.task_count and flt(s.mean_progress) >= 100)
		],
		"latest": latest,
		"last_record": recorded[0].date if recorded else None,
		"last_week": _last_week(data.diary, as_of),
		"attention": site_diary.attention_list(data.tasks, data.by_task, as_of),
		"history": history,
		"chart_start": first,
		"people": site_diary.people_by_week(data.diary, first),
	}


@frappe.whitelist()
def get_site_diary(
	project: str,
	part: str | None = None,
	kind: str | None = None,
	start: int = 0,
	page_length: int = 8,
) -> dict:
	"""A page of the site diary, newest day first, narrowed to one kind of record."""
	_shown, scope = _scope(project, part)
	kind = kind if kind in site_diary.DIARY_KINDS else ""
	days = [d for d in _diary(scope, getdate(nowdate())).diary if site_diary.day_has(d, kind)]
	start, page_length = max(0, cint(start)), min(max(1, cint(page_length)), MAX_PAGE)
	return {"days": days[start : start + page_length], "total": len(days)}


@frappe.whitelist()
def get_site_calendar(project: str, part: str | None = None, month: str | None = None) -> dict:
	"""Every day of one month (YYYY-MM) that has anything on it. Without a month, the month of the
	last site record. `first_month` is where the diary begins."""
	_shown, scope = _scope(project, part)
	today = getdate(nowdate())
	diary = _diary(scope, today).diary
	last = next((d.date for d in diary if d.recorded), diary[0].date if diary else today)
	try:
		first_day = get_first_day(getdate(f"{month}-01")) if month else get_first_day(last)
	except (ValueError, frappe.ValidationError):
		frappe.throw(_("Give the month as YYYY-MM."))
	last_day = get_last_day(first_day)
	return {
		"month": str(first_day)[:7],
		"first_month": str(diary[-1].date if diary else today)[:7],
		"last_month": str(today)[:7],
		"last_record": last,
		"days": [d for d in diary if first_day <= d.date <= last_day],
	}


@frappe.whitelist()
def get_site_photos(project: str, part: str | None = None, start: int = 0, page_length: int = 24) -> dict:
	"""A page of the site photos, newest first."""
	_shown, scope = _scope(project, part)
	photos = _photos(*_tasks(scope), getdate(nowdate()))
	start, page_length = max(0, cint(start)), min(max(1, cint(page_length)), MAX_PAGE)
	return {"photos": photos[start : start + page_length], "total": len(photos)}
