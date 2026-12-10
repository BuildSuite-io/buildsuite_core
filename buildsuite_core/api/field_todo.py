# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): the person's to-dos, on the home's To-do card and its screen.

The same set the desktop's My Work to-dos panel shows (api.todo.list_my_open_todos): Frappe ToDo
rows allocated to me that are not done, Open or In Progress. Read as the person
(frappe.get_list), so Frappe's ToDo permissions apply. Closing one is the desktop's own endpoint
(api.todo.set_todo_status), so nothing here changes a to-do.

	get_todo_summary  how many: overdue, due today, open (all of them)
	list_my_todos     a page of them, overdue first, then by due date, undated last; searched on
	                  the server; each with the record it is about and, when the Field app has a
	                  screen for that record, its Field route
"""

from urllib.parse import quote

import frappe
from frappe.utils import cint, getdate, nowdate, strip_html

from buildsuite_core.utils.field_paging import count, like_or_filters, page_args

TODO = "ToDo"
OPEN = ("Open", "In Progress")  # api.todo._OPEN: what "not done" means on the desktop
FIELDS = [
	"name",
	"description",
	"status",
	"priority",
	"date",
	"assigned_by",
	"reference_type",
	"reference_name",
]
SEARCH_FIELDS = ("description", "reference_name", "reference_type")

# A record the Field app opens, by the project it belongs to: reference_type -> the project flow.
_PROJECT_FLOWS = {
	"Material Request": "request-material",
	"Field Attendance": "attendance",
	"Subcontractor Manpower Entry": "subcontractors",
	"Stock Entry": "consumption",  # a Material Issue only (the Field's material consumption)
	"Task": "tasks",  # the task's Update progress screen
}
# The person's money screens, outside any project.
_MONEY_ROUTES = {
	"Petty Cash Request": "/money/petty-cash/{name}",
	"Expense Entry": "/money/expenses/{name}",
}


def _require_user():
	if frappe.session.user == "Guest":
		raise frappe.PermissionError


def _mine():
	return {"allocated_to": frappe.session.user, "status": ["in", OPEN]}


def field_route(ref_type, ref_name):
	"""The Field app's screen for the record a to-do is about, or None when it has none."""
	if not (ref_type and ref_name):
		return None
	if ref_type in _MONEY_ROUTES:
		return _MONEY_ROUTES[ref_type].format(name=quote(ref_name, safe=""))
	flow = _PROJECT_FLOWS.get(ref_type)
	if not flow:
		return None
	fields = ["project", "purpose"] if ref_type == "Stock Entry" else ["project"]
	row = frappe.db.get_value(ref_type, ref_name, fields, as_dict=True)
	if not row or not row.project:
		return None
	if ref_type == "Stock Entry" and row.purpose != "Material Issue":
		return None
	route = f"/p/{quote(row.project, safe='')}/{flow}/{quote(ref_name, safe='')}"
	# A task's Update progress screen goes back to the to-do list it was opened from.
	return f"{route}?from=todo" if ref_type == "Task" else route


@frappe.whitelist()
def get_todo_summary() -> dict:
	"""The home's To-do card: {count, overdue, due_today} of my open to-dos."""
	_require_user()
	today = nowdate()
	mine = _mine()
	# Frappe reads a missing date as the earliest one in "<": an undated to-do is not overdue.
	overdue = [[k, *v] if isinstance(v, list) else [k, "=", v] for k, v in mine.items()]
	overdue += [["date", "is", "set"], ["date", "<", today]]
	return {
		"count": count(TODO, mine),
		"overdue": count(TODO, overdue),
		"due_today": count(TODO, {**mine, "date": today}),
	}


def _rows(filters, or_filters, start, length, order_by):
	if length <= 0:
		return []
	return frappe.get_list(
		TODO,
		filters=filters,
		or_filters=or_filters,
		fields=FIELDS,
		order_by=order_by,
		limit_start=start,
		limit_page_length=length,
	)


@frappe.whitelist()
def list_my_todos(start: int = 0, page_length: int = 20, search: str | None = None) -> dict:
	"""My open to-dos, a page at a time ({rows, has_more, total}), searched by description or the
	record they are about. Overdue first, then by due date, then the ones with no date (newest
	first): read as two lists, the dated then the undated, so the order is stable across pages."""
	from buildsuite_core.api.todo import _ref_label

	_require_user()
	start, page_length = page_args(start, page_length)
	or_filters = like_or_filters(SEARCH_FIELDS, search)
	dated = {**_mine(), "date": ["is", "set"]}
	undated = {**_mine(), "date": ["is", "not set"]}
	n_dated = count(TODO, dated, or_filters)
	total = count(TODO, _mine(), or_filters)

	rows = _rows(dated, or_filters, start, min(page_length, n_dated - start), "date asc, creation asc")
	rows += _rows(undated, or_filters, max(start - n_dated, 0), page_length - len(rows), "creation desc")

	today = getdate(nowdate())
	users = list({r.assigned_by for r in rows if r.assigned_by})
	names = (
		dict(
			frappe.get_all(
				"User", filters={"name": ["in", users]}, fields=["name", "full_name"], as_list=True
			)
		)
		if users
		else {}
	)
	out = []
	for r in rows:
		due = getdate(r.date) if r.date else None
		out.append(
			{
				"name": r.name,
				"description": strip_html(r.description or "").strip(),
				"status": r.status,
				"priority": r.priority,
				"date": str(r.date) if r.date else None,
				"overdue": bool(due and due < today),
				"due_today": bool(due and due == today),
				"assigned_by": r.assigned_by,
				"assigned_by_name": (names.get(r.assigned_by) or r.assigned_by)
				if r.assigned_by and r.assigned_by != frappe.session.user
				else None,
				"reference_type": r.reference_type,
				"reference_name": r.reference_name,
				"reference_label": _ref_label(r.reference_type, r.reference_name),
				"field_route": field_route(r.reference_type, r.reference_name),
			}
		)
	return {"rows": out, "has_more": start + len(out) < total, "total": cint(total)}
