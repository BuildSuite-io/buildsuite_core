# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): the person's tasks on the phone (prototype S231/S493).

	get_project_tasks     a project's My tasks: tasks assigned to me there, by work package, then
	                      due date; paged and searched on the server (subject, work package)
	get_task              one task for the Update progress screen, with whether I may file
	                      progress on it, and its unit and total when it is measured in a quantity

Filing progress itself goes through Frappe's insert of a Task Progress Entry, as the full app
does, so the entry's rules (cumulative, no going back, no entry on a completed task, blocked
by an open predecessor) stay in its controller.

Tasks are read as the person (frappe.get_list). Each row carries its work package's name and
order so the phone can group tasks under their package. A work package's order is the order it
was created in (its name), the same order the server sorts tasks by, so a package's tasks
arrive together and the groups keep their place as more pages load.

A task's dates are compared as "before tomorrow", not "on or before today": newer ERPNext keeps
them as datetimes, where a task due at midnight today is not "<=" today's date.
"""

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from buildsuite_core.api.field import ACTIVE_PROJECT
from buildsuite_core.api.my_work import _my_task_filters
from buildsuite_core.utils.field_paging import count, page_args, page_of, search_term
from buildsuite_core.utils.progress_measure import entry_measure_fields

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
# My tasks today starts from the tasks assigned to me that are on today: a person's own list, so
# small, but never read without a bound.
TODAY_LIMIT = 1000


def _assigned_to(user):
	"""Tasks assigned to the user, open or completed (the open-only filter is _my_task_filters)."""
	filters = dict(_my_task_filters(user))
	filters.pop("task_status")
	return filters


def _work_packages(filters):
	"""{work package: (name, order)} for the packages matching `filters`. The name is the title of
	a link on a task the person can read, as Frappe shows link titles; the order is the package's
	name (creation order), as the tasks are sorted."""
	wps = frappe.get_all(
		"Work Package", filters=filters, fields=["name", "work_package_name"], order_by="name asc"
	)
	return {w.name: (w.work_package_name or w.name, i) for i, w in enumerate(wps)}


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


def _empty():
	return {"rows": [], "has_more": False, "total": 0}


@frappe.whitelist()
def get_project_tasks(project: str, start: int = 0, page_length: int = 20, search: str | None = None) -> dict:
	"""My tasks on one project, a page at a time: by work package, then due date. The search
	matches the task's subject or its work package's name. {rows, has_more, total}."""
	_require_user()
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	if not frappe.has_permission("Task", "read"):
		return _empty()
	start, page_length = page_args(start, page_length)
	filters = {**_assigned_to(frappe.session.user), "project": project}
	# The project's packages: bounded by the project, and needed to name and order the groups.
	wps = _work_packages({"project": project})
	or_filters = None
	term = search_term(search)
	if term:
		or_filters = [["subject", "like", f"%{term}%"]]
		matching = [n for n, (label, _order) in wps.items() if term.lower() in label.lower()]
		if matching:
			or_filters.append(["work_package", "in", matching])
	rows = frappe.get_list(
		"Task",
		filters=filters,
		or_filters=or_filters,
		fields=TASK_FIELDS,
		order_by="work_package asc, exp_end_date asc",
		limit_start=start,
		limit_page_length=page_length + 1,
	)
	names = {doc.name: doc.project_name or doc.name}
	return {
		"rows": [_row(t, wps, names) for t in rows[:page_length]],
		"has_more": len(rows) > page_length,
		"total": count("Task", filters, or_filters),
	}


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
		# A task measured in a quantity: its unit, total and the quantity done so far (all None on
		# a task in percent). File progress_qty, the total done so far, and the percentage follows.
		**entry_measure_fields(doc.name),
	}
