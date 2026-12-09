# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): what the phone app's home shows, in one call (prototype S493).

	To review       how many decisions wait on the person, by kind (the Review inbox's "mine")
	My tasks today  tasks assigned to them on their projects that are on today: started (or no
	                start date) and not completed; how many are overdue or due today
	My projects     the active projects (Ongoing or Delayed) they can see, as on the web (their
	                persona's Project visibility), and a short signal for the first one
	Money           their petty cash balance and expenses still awaiting verification

get_projects is the My projects list (each with its signal); get_project is one project's home:
its tiles' live counts (prototype SiteProjectHomeView).

Everything is read as the person (frappe.get_list): a record type they cannot read leaves its
part out instead of failing the page.

A task's dates are compared as "before tomorrow", not "on or before today": newer ERPNext keeps
them as datetimes, where a task due at midnight today is not "<=" today's date.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, fmt_money, getdate, nowdate

from buildsuite_core.api.my_work import _my_task_filters

ACTIVE_PROJECT = ("Ongoing", "Delayed")

# The Review inbox's kinds, as the home's summary names them ("3 material requests").
REVIEW_KINDS = {
	"mr": ("material request", "material requests"),
	"stage": ("stage plan", "stage plans"),
	"sco": ("scope change", "scope changes"),
	"boq": ("estimate", "estimates"),
	"mb": ("measurement", "measurements"),
	"expense": ("expense", "expenses"),
	"petty": ("petty cash request", "petty cash requests"),
}


def _can_read(doctype):
	return bool(frappe.db.exists("DocType", doctype)) and frappe.has_permission(doctype, "read")


def _count(doctype, filters):
	rows = frappe.get_list(doctype, filters=filters, fields=[{"COUNT": "name", "as": "n"}])
	return cint(rows[0].n) if rows else 0


def _plural(n, one, many):
	return f"{n} {_(one) if n == 1 else _(many)}"


def _me(user):
	row = frappe.db.get_value(
		"User", user, ["full_name", "first_name", "user_image", "persona"], as_dict=True
	)
	row = row or frappe._dict()
	return {
		"user": user,
		"full_name": row.full_name or user,
		"first_name": row.first_name or (row.full_name or user).split(" ")[0],
		"image": row.user_image,
		"persona": row.persona,
	}


def _review():
	from buildsuite_core.api.review import KINDS, _mine

	kinds = []
	for kind in KINDS:
		try:
			n = len(_mine(kind))
		except frappe.PermissionError:
			n = 0
		if n:
			one, many = REVIEW_KINDS.get(kind, (kind, kind))
			kinds.append({"kind": kind, "count": n, "label": _plural(n, one, many)})
	return {"count": sum(k["count"] for k in kinds), "kinds": kinds}


def _my_projects(user):
	"""The active projects (Ongoing or Delayed) the person can see: the same list the web shows them.
	Who sees which projects is the persona's Project visibility (permissions/project.py), applied by
	frappe.get_list: all projects, all until put on a team, or only their team's."""
	if not _can_read("Project"):
		return []
	return frappe.get_list(
		"Project",
		filters={"project_status": ["in", ACTIVE_PROJECT]},
		fields=["name", "project_name", "customer"],
		order_by="project_name asc",
		limit=0,
	)


def _tasks_today(user, projects, today):
	if not projects or not _can_read("Task"):
		return {"count": 0, "overdue": 0, "due_today": 0}
	tasks = frappe.get_list(
		"Task",
		filters={**_my_task_filters(user), "project": ["in", [p.name for p in projects]]},
		or_filters=[["exp_start_date", "<", add_days(today, 1)], ["exp_start_date", "is", "not set"]],
		fields=["name", "exp_end_date"],
	)
	overdue = sum(1 for t in tasks if t.exp_end_date and getdate(t.exp_end_date) < today)
	due = sum(1 for t in tasks if t.exp_end_date and getdate(t.exp_end_date) == today)
	return {"count": len(tasks), "overdue": overdue, "due_today": due}


OPEN_ORDER_FILTERS = {
	"docstatus": 1,
	"per_received": ["<", 100],
	"status": ["not in", ["On Hold", "Closed", "Completed", "Cancelled"]],
}


def _grouped_counts(doctype, filters, projects):
	"""{project: count} for the projects, in one query, read as the person."""
	if not projects or not _can_read(doctype):
		return {}
	rows = frappe.get_list(
		doctype,
		filters={**filters, "project": ["in", projects]},
		fields=["project", {"COUNT": "name", "as": "n"}],
		group_by="project",
	)
	return {r.project: cint(r.n) for r in rows}


def _project_signals(projects, user, today):
	"""A short live signal per project, e.g. "3 tasks due · 2 deliveries open" (at most two parts),
	worked out for every project in three queries rather than three per project."""
	names = [p.name if hasattr(p, "name") else p for p in projects]
	due = _grouped_counts(
		"Task", {**_my_task_filters(user), "exp_end_date": ["<", add_days(today, 1)]}, names
	)
	deliveries = _grouped_counts("Purchase Order", OPEN_ORDER_FILTERS, names)
	marked = (
		set(_grouped_counts("Field Attendance", {"date": today, "docstatus": ["<", 2]}, names))
		if _can_read("Field Attendance")
		else None
	)
	out = {}
	for name in names:
		parts = []
		if due.get(name):
			parts.append(_plural(due[name], "task due", "tasks due"))
		if deliveries.get(name):
			parts.append(_plural(deliveries[name], "delivery open", "deliveries open"))
		if marked is not None and name not in marked:
			parts.append(_("attendance pending"))
		out[name] = " · ".join(parts[:2])
	return out


def _project_signal(project, user, today):
	return _project_signals([project], user, today)[project]


def _open_deliveries(project):
	"""Open purchase orders awaiting delivery on the project, read as the person (as the web reads
	them); None when they may not read purchase orders."""
	if not _can_read("Purchase Order"):
		return None
	return _count("Purchase Order", {**OPEN_ORDER_FILTERS, "project": project})


def _money(user):
	"""The person's petty cash balance and expenses awaiting verification, or None for someone
	who reads neither."""
	from buildsuite_core.utils import petty_cash as pc
	from buildsuite_core.utils.project import default_company

	can_petty, can_expense = _can_read("Petty Cash Request"), _can_read("Expense Entry")
	if not (can_petty or can_expense):
		return None
	out = {"petty_cash": can_petty, "expenses": can_expense, "balance": None, "draft_expenses": 0}
	if can_petty:
		employee = pc.employee_for_user(user)
		balance = flt(pc.get_balance_amount_approved(employee)) if employee else 0
		company = default_company()
		currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
		out["balance"] = fmt_money(balance, currency=currency)
	if can_expense:
		out["draft_expenses"] = _count("Expense Entry", {"owner": user, "docstatus": 0})
	return out


@frappe.whitelist()
def get_home() -> dict:
	"""The Field app's home for the signed-in person."""
	user = frappe.session.user
	if user == "Guest":
		raise frappe.PermissionError
	today = getdate(nowdate())
	projects = _my_projects(user)
	return {
		"me": _me(user),
		"review": _review(),
		"tasks": _tasks_today(user, projects, today),
		"projects": {
			"count": len(projects),
			"only": projects[0].name if len(projects) == 1 else None,
			"signal": _project_signal(projects[0].name, user, today) if projects else "",
		},
		"money": _money(user),
	}


@frappe.whitelist()
def get_projects() -> list[dict]:
	"""My projects (the Field app's list): name, client and the live signal for each."""
	user = frappe.session.user
	if user == "Guest":
		raise frappe.PermissionError
	today = getdate(nowdate())
	projects = _my_projects(user)
	signals = _project_signals(projects, user, today)
	return [
		{
			"name": p.name,
			"project_name": p.project_name or p.name,
			"customer": p.customer,
			"signal": signals.get(p.name, ""),
		}
		for p in projects
	]


def _subcontractors_to_record(project, today):
	"""Subcontractors with a submitted work order on the project, and how many have no submitted
	headcount for today. None when the person may not record headcounts."""
	from buildsuite_core.utils.subcon_manpower import ENTRY, WORK_ORDER

	if not frappe.has_permission(ENTRY, "create"):
		return None
	subs = set(
		frappe.get_all(WORK_ORDER, filters={"project": project, "docstatus": 1}, pluck="subcontractor")
	)
	if not subs:
		return None
	done = set(
		frappe.get_all(
			ENTRY, filters={"project": project, "date": today, "docstatus": 1}, pluck="subcontractor"
		)
	)
	return {"total": len(subs), "left": len(subs - done)}


def _stock_items(project):
	try:
		from buildsuite_core.utils.stock_entry import get_warehouse_from_project
	except ImportError:
		return 0
	if not _can_read("Bin"):
		return 0
	warehouse = get_warehouse_from_project(project)
	return _count("Bin", {"warehouse": warehouse, "actual_qty": [">", 0]}) if warehouse else 0


def _documents(project):
	"""The project's files and the files on its tasks that the person may see: what the Documents
	screen lists (File permissions apply, as on the web)."""
	n = _count("File", {"attached_to_doctype": "Project", "attached_to_name": project, "is_folder": 0})
	tasks = frappe.get_list("Task", filters={"project": project}, pluck="name") if _can_read("Task") else []
	if tasks:
		n += _count(
			"File", {"attached_to_doctype": "Task", "attached_to_name": ["in", tasks], "is_folder": 0}
		)
	return n


@frappe.whitelist()
def get_project(project: str) -> dict:
	"""One project's home in the Field app: its name and each tile's live count."""
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	user = frappe.session.user
	today = getdate(nowdate())
	tiles = {}
	if _can_read("Task"):
		mine = {**_my_task_filters(user), "project": project}
		tiles["tasks"] = _count("Task", mine)
	if _can_read("Field Attendance"):
		tiles["attendance_done"] = bool(
			_count("Field Attendance", {"project": project, "date": today, "docstatus": ["<", 2]})
		)
	if _can_read("Material Request"):
		tiles["material_requests"] = _count("Material Request", {"project": project, "docstatus": 0})
	deliveries = _open_deliveries(project)
	if deliveries is not None:
		tiles["deliveries"] = deliveries
	tiles["stock_items"] = _stock_items(project)
	tiles["documents"] = _documents(project)
	tiles["subcontractors"] = _subcontractors_to_record(project, today)
	return {
		"name": doc.name,
		"project_name": doc.project_name or doc.name,
		"customer": doc.customer,
		"tiles": tiles,
	}
