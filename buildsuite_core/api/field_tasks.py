# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): the person's tasks on the phone (prototype S231/S493).

	get_project_tasks   a project's My tasks: tasks assigned to me there, open ones first
	get_my_tasks_today  My tasks today across my projects, overdue first; the same set the
	                    home card counts (api.field._tasks_today)
	get_task            one task for the Update progress screen, with whether I may file
	                    progress on it

Filing progress itself goes through Frappe's insert of a Task Progress Entry, as the full app
does, so the entry's rules (cumulative, no going back, no entry on a completed task, blocked
by an open predecessor) stay in its controller.

Tasks are read as the person (frappe.get_list). Each row carries its work package's name and
order so the phone can group tasks under their package.
"""

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from buildsuite_core.api.field import _my_projects
from buildsuite_core.api.my_work import _my_task_filters

TASK_FIELDS = [
	"name",
	"subject",
	"project",
	"task_status",
	"progress",
	"exp_start_date",
	"exp_end_date",
	"work_package",
]
# A person's tasks on one project or across their projects: generous, but never unbounded.
TASK_LIMIT = 500


def _assigned_to(user):
	"""Tasks assigned to the user, open or completed (the open-only filter is _my_task_filters)."""
	filters = dict(_my_task_filters(user))
	filters.pop("task_status")
	return filters


def _work_packages(rows):
	"""{work package: (name, order)} for the packages the rows belong to. The name is the title of
	a link on a task the person can read, as Frappe shows link titles; the order follows the
	package code, then its name, which is how the project lists its packages."""
	names = sorted({r.work_package for r in rows if r.get("work_package")})
	if not names:
		return {}
	wps = frappe.get_all(
		"Work Package",
		filters={"name": ["in", names]},
		fields=["name", "work_package_name", "code"],
	)
	wps.sort(key=lambda w: ((w.code or "").lower(), (w.work_package_name or w.name).lower()))
	return {w.name: (w.work_package_name or w.name, i) for i, w in enumerate(wps)}


def _project_names(rows):
	names = sorted({r.project for r in rows if r.get("project")})
	if not names:
		return {}
	return {
		p.name: p.project_name or p.name
		for p in frappe.get_list("Project", filters={"name": ["in", names]}, fields=["name", "project_name"])
	}


def _date(value):
	return str(getdate(value)) if value else None


def _row(t, wps, project_names, today=None):
	wp_name, wp_order = wps.get(t.work_package) or (None, None)
	out = {
		"name": t.name,
		"subject": t.subject or t.name,
		"project": t.project,
		"project_name": project_names.get(t.project) or t.project,
		"task_status": t.task_status,
		"progress": flt(t.progress),
		"exp_start_date": _date(t.exp_start_date),
		"exp_end_date": _date(t.exp_end_date),
		"work_package": t.work_package,
		"work_package_name": wp_name,
		"work_package_order": wp_order,
	}
	if today is not None:
		end = getdate(t.exp_end_date) if t.exp_end_date else None
		out["overdue"] = bool(end and end < today)
		out["due_today"] = bool(end and end == today)
	return out


def _require_user():
	if frappe.session.user == "Guest":
		raise frappe.PermissionError


@frappe.whitelist()
def get_project_tasks(project: str) -> list[dict]:
	"""My tasks on one project: open ones first, then by due date (no date last)."""
	_require_user()
	frappe.get_doc("Project", project).check_permission("read")
	if not frappe.has_permission("Task", "read"):
		return []
	rows = frappe.get_list(
		"Task",
		filters={**_assigned_to(frappe.session.user), "project": project},
		fields=TASK_FIELDS,
		limit=TASK_LIMIT,
	)
	rows.sort(
		key=lambda t: (
			t.task_status == "Completed",
			str(getdate(t.exp_end_date)) if t.exp_end_date else "9999",
		)
	)
	wps, names = _work_packages(rows), _project_names(rows)
	return [_row(t, wps, names) for t in rows]


@frappe.whitelist()
def get_my_tasks_today() -> list[dict]:
	"""My tasks today: assigned to me on my active projects, not completed, and started (or with
	no start date). The same filter as the home card's count (api.field._tasks_today); dates are
	compared as "before tomorrow" because a task's dates may be datetimes. Overdue first, then by
	due date."""
	_require_user()
	user = frappe.session.user
	today = getdate(nowdate())
	projects = _my_projects(user)
	if not projects or not frappe.has_permission("Task", "read"):
		return []
	rows = frappe.get_list(
		"Task",
		filters={**_my_task_filters(user), "project": ["in", [p.name for p in projects]]},
		or_filters=[["exp_start_date", "<", add_days(today, 1)], ["exp_start_date", "is", "not set"]],
		fields=TASK_FIELDS,
		limit=TASK_LIMIT,
	)
	wps = _work_packages(rows)
	names = {p.name: p.project_name or p.name for p in projects}
	out = [_row(t, wps, names, today) for t in rows]
	out.sort(key=lambda t: (not t["overdue"], t["exp_end_date"] or "9999"))
	return out


@frappe.whitelist()
def get_task(task: str) -> dict:
	"""One task for the Update progress screen: what it is, where it stands, and whether the
	person may file a progress entry (the entry's own rules still decide on save)."""
	_require_user()
	doc = frappe.get_doc("Task", task)
	doc.check_permission("read")
	completed = doc.task_status == "Completed" or flt(doc.progress) >= 100
	return {
		"name": doc.name,
		"subject": doc.subject or doc.name,
		"project": doc.project,
		"project_name": (
			frappe.db.get_value("Project", doc.project, "project_name") or doc.project
			if doc.project
			else None
		),
		"task_status": doc.task_status,
		"progress": flt(doc.progress),
		"completed": completed,
		"can_file": bool(frappe.has_permission("Task Progress Entry", "create")) and not completed,
	}
