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
	from buildsuite_core.api.review import _mine, kind_spec, review_kinds

	kinds = []
	for kind in review_kinds():
		try:
			n = len(_mine(kind))
		except frappe.PermissionError:
			n = 0
		if n:
			# An app's kind (SDK 1.15) is named with its own words.
			spec = kind_spec(kind)
			one, many = REVIEW_KINDS.get(kind) or (spec["one"], spec["label"])
			kinds.append({"kind": kind, "count": n, "label": _plural(n, one, many)})
	return {"count": sum(k["count"] for k in kinds), "kinds": kinds}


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
	"""Open purchase orders awaiting delivery on the project, by the Deliveries screen's own rule
	(api/field_deliveries.py), so the tile equals the list; None when the person may not see them."""
	from buildsuite_core.api.field_deliveries import count_open_deliveries

	return count_open_deliveries(project)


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
	from buildsuite_core.utils.field_paging import count

	today = getdate(nowdate())
	# Count the projects rather than load them: someone who sees every project (an admin) may see
	# thousands. The first two are enough to know whether there is only one, and for the signal.
	active = {"project_status": ["in", ACTIVE_PROJECT]}
	n_projects = count("Project", active) if _can_read("Project") else 0
	first = (
		frappe.get_list("Project", filters=active, pluck="name", order_by="project_name asc", limit=2)
		if n_projects
		else []
	)
	return {
		"me": _me(user),
		"review": _review(),
		"projects": {
			"count": n_projects,
			"only": first[0] if n_projects == 1 else None,
			"signal": _project_signal(first[0], user, today) if first else "",
		},
		"money": _money(user),
	}


@frappe.whitelist()
def get_projects(start: int = 0, page_length: int = 20, search: str | None = None) -> dict:
	"""My projects, a page at a time and searched on the server (name, ID or client), each with its
	live signal: {rows, has_more, total} (utils/field_paging)."""
	from buildsuite_core.utils.field_paging import get_page

	user = frappe.session.user
	if user == "Guest":
		raise frappe.PermissionError
	if not _can_read("Project"):
		return {"rows": [], "has_more": False, "total": 0}
	page = get_page(
		"Project",
		fields=["name", "project_name", "customer"],
		filters={"project_status": ["in", ACTIVE_PROJECT]},
		search=search,
		search_fields=("project_name", "name", "customer"),
		order_by="project_name asc",
		start=start,
		page_length=page_length,
	)
	signals = _project_signals(page["rows"], user, getdate(nowdate()))
	page["rows"] = [
		{
			"name": p.name,
			"project_name": p.project_name or p.name,
			"customer": p.customer,
			"signal": signals.get(p.name, ""),
		}
		for p in page["rows"]
	]
	return page


def _subcontractors_to_record(project, today):
	"""The work orders on the project that take a headcount, and how many have no submitted entry
	for today. One entry is due per work order and day (a crew can work two work orders on one
	day), so the count is by work order. None when the person may not read headcounts; someone who
	reads but may not record them (the office: director, accountant, procurement) gets a read-only
	tile (can_record false), the day and its entries without the record buttons."""
	from buildsuite_core.utils.subcon_manpower import ENTRY, WORK_ORDER

	if not _can_read(ENTRY):
		return None
	orders = set(frappe.get_all(WORK_ORDER, filters={"project": project, "docstatus": 1}, pluck="name"))
	if not orders:
		return None
	done = set(
		frappe.get_all(ENTRY, filters={"project": project, "date": today, "docstatus": 1}, pluck="work_order")
	)
	return {
		"total": len(orders),
		"left": len(orders - done),
		"can_record": bool(frappe.has_permission(ENTRY, "create")),
	}


def _consumption_drafts(project):
	"""Material consumption (Material Issue) entries on the project still in draft that the person
	may read: the Consumption list's Draft chip, so the tile's number is what the list shows. None
	when the person may not read stock entries (no tile)."""
	if not _can_read("Stock Entry"):
		return None
	return _count("Stock Entry", {"project": project, "purpose": "Material Issue", "docstatus": 0})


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
	"""One project's home in the Field app: its name and each tile's live count. A tile's key is
	present only when the person may read what it opens (the app hides the others): tasks (the
	project's open tasks, the team's, assigned to the person or not),
	attendance_done, material_requests (not approved yet, the list's "open" chip), deliveries,
	consumption (drafts, the list's Draft chip), documents, subcontractors (None: no tile)."""
	from buildsuite_core.api.field_material import count_open_material_requests

	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	today = getdate(nowdate())
	tiles = {}
	if _can_read("Task"):
		# The project's open tasks, assigned to the person or not, as its task list shows them.
		open_tasks = {"project": project, "is_template": 0, "task_status": ["!=", "Completed"]}
		tiles["tasks"] = _count("Task", open_tasks)
	if _can_read("Field Attendance"):
		tiles["attendance_done"] = bool(
			_count("Field Attendance", {"project": project, "date": today, "docstatus": ["<", 2]})
		)
	requests = count_open_material_requests(project)
	if requests is not None:
		tiles["material_requests"] = requests
	deliveries = _open_deliveries(project)
	if deliveries is not None:
		tiles["deliveries"] = deliveries
	consumption = _consumption_drafts(project)
	if consumption is not None:
		tiles["consumption"] = consumption
	tiles["documents"] = _documents(project)
	tiles["subcontractors"] = _subcontractors_to_record(project, today)
	return {
		"name": doc.name,
		"project_name": doc.project_name or doc.name,
		"customer": doc.customer,
		"tiles": tiles,
	}
