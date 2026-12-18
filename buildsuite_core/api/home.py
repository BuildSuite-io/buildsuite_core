# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Home dashboard — the role-aware snapshot, call to action and alerts the Dashboard
(`/dashboard`, DashboardView) shows at its top, plus the overview fields below them.

One aggregate read. It resolves the logged-in user's role (their Persona) and returns that
role's four snapshot tiles, a primary CTA, and three alert cards — the same per-role content
as the prototype's HomeWorkspaceView — with their text in the user's language. The *project* rows go through get_list, so the permission
query conditions apply (a team-scoped user sees only their own projects; admins/PMs see the
whole company). Every aggregate metric, by contrast, is an elevated, exception-safe count/sum
(`_count`/`_sum`) gated by which tiles the role gets — NOT by the caller's doctype permissions.
Keep it that way: a permission-respecting get_list on a metric doctype hard-throws for any
persona lacking read on it and 500s the whole landing page (it did, for Task Progress Entry).
Single-company for now."""

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, getdate, nowdate

from buildsuite_core.api.finance_report import finance_scope
from buildsuite_core.permissions.roles import SYSTEM_MANAGER
from buildsuite_core.utils.persona import home_kind
from buildsuite_core.utils.project import default_company
from buildsuite_core.utils.task import assigned_to_filter

_ACTIVE = ("New", "Ongoing", "Delayed")
_BOQ_RANK = {"Approved": 2, "Submitted": 1}
_PROJECT_LIMIT = 12
_TASK_LIMIT = 6
_SCO_LIMIT = 8
# One definition of an OPEN task, shared by Home and the Tasks list it opens: a task the user can
# see, on a project (BuildSuite works with project tasks only), whose BuildSuite Task Status is not
# Completed, templates excluded. (ERPNext's own `status` is not used: it can disagree with the Task
# Status users set.)
_CLOSED_TASK_STATUS = ("Completed",)
_OPEN_TASK_FILTERS = {
	"task_status": ["not in", list(_CLOSED_TASK_STATUS)],
	"is_template": 0,
	"project": ["is", "set"],
}

# Roles that see the whole company (no team scoping) — mirrors permissions._is_scoped.
_ADMIN_ROLES = ("admin", "bsa")


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _count(doctype, filters):
	"""Company/project-scoped count that never raises (a missing doctype/field → 0)."""
	try:
		return frappe.db.count(doctype, filters)
	except Exception:
		return 0


def _sum(doctype, filters, field):
	"""Company/project-scoped SUM that never raises. Built with the query builder: modern
	Frappe rejects string SQL functions ("sum(x) as t") in list fields, which silently made
	every KPI here read 0. Stays elevated (no doctype-permission gating), like _count."""
	from frappe.query_builder.functions import Sum

	try:
		table = frappe.qb.DocType(doctype)
		rows = frappe.qb.get_query(doctype, filters=filters or {}, fields=[Sum(table[field]).as_("t")]).run(
			as_dict=True
		)
		return flt(rows[0].t) if rows and rows[0].t is not None else 0.0
	except Exception:
		return 0.0


def _current_boq(project_names):
	if not project_names:
		return {}
	rows = frappe.get_all(
		"BOQ",
		filters={"project": ["in", project_names]},
		fields=["project", "status", "planned_amount"],
		order_by="creation desc",
	)
	best = {}
	for b in rows:
		cur = best.get(b.project)
		if not cur or _BOQ_RANK.get(b.status, 0) > _BOQ_RANK.get(cur.status, 0):
			best[b.project] = b
	return {p: flt(b.planned_amount) for p, b in best.items()}


def _expected_pct(today, start, end):
	if not start or not end:
		return 0.0
	span = date_diff(end, start)
	if span <= 0:
		return 0.0
	return max(0.0, min(100.0, date_diff(today, start) / span * 100.0))


def _tone(expected, progress):
	if expected <= 0:
		return "success"
	variance = (expected - progress) / expected * 100.0
	if variance > 15:
		return "danger"
	if variance > 5:
		return "warning"
	return "success"


def _first_assignee(assign):
	if not assign:
		return None
	try:
		users = json.loads(assign)
		return users[0] if users else None
	except (ValueError, TypeError):
		return None


def _resolve_role(user):
	"""The user's BuildSuite role id (Persona.slug), e.g. 'qs'. Falls back to 'admin' for a
	System Manager / no persona so they get the org-wide snapshot."""
	persona = frappe.db.get_value("User", user, "persona") if user else None
	role = frappe.db.get_value("Persona", persona, "slug") if persona else None
	if role:
		return role
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or SYSTEM_MANAGER in roles:
		return "admin"
	return "site-engineer"


def _cash_and_bank(company):
	from erpnext.accounts.utils import get_balance_on

	total = 0.0
	for a in frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
		pluck="name",
	):
		try:
			total += flt(get_balance_on(account=a, company=company))
		except Exception:
			pass
	return total


# --------------------------------------------------------------------------- #
# snapshot / CTA / alerts — per role
# --------------------------------------------------------------------------- #
def _filtered(route, filters):
	"""A list route carrying a ?filters=<JSON> deep link — the SPA list (DocTypeListView) seeds its
	dynamic filters from it, so a Home tile opens the list already filtered to match its count."""
	return f"{route}?filters={quote(json.dumps(filters))}"


def _visible_count(doctype, filters):
	"""Count of the records the user can see (permission query conditions apply). 0 for a user who
	may not read the doctype, rather than an error that would break the whole landing page."""
	try:
		if not frappe.has_permission(doctype, "read"):
			return 0
		rows = frappe.get_list(doctype, filters=filters, fields=[{"COUNT": "name", "as": "n"}])
		return int(rows[0].n) if rows else 0
	except Exception:
		return 0


def _open_tasks_link(overdue_before=None):
	"""The Tasks list as the Open / Overdue tile counts it — carried as visible, removable filter chips."""
	filters = [
		["task_status", "not in", list(_CLOSED_TASK_STATUS)],
		["is_template", "=", 0],
		["project", "is", "set"],
	]
	if overdue_before:
		filters.append(["exp_end_date", "<", overdue_before])
	return _filtered("/tasks", filters)


def _tile(label, value, slug, tone="brand", fmt="int", to=None):
	# `to` makes a snapshot tile clickable — it opens the matching SPA list (with a filter query),
	# so the number and the list it drills into stay in step.
	return {"label": label, "value": value, "slug": slug, "tone": tone, "format": fmt, "to": to}


def _alert(key, title, value, sub, slug, to, active, tone="warning"):
	return {
		"key": key,
		"title": title,
		"value": value,
		"sub": sub,
		"slug": slug,
		"to": to,
		"tone": tone if active else "muted",
	}


_GREETINGS = {
	"admin": "Here is a snapshot of system activity today.",
	"bsa": "Here is a snapshot of system activity today.",
	"director": "Here is where your portfolio stands today.",
	"pm": "Here is what needs your attention across your projects.",
	"accountant": "Here is the money position and today's queues.",
	"estimator": "Here is a summary of your estimation work today.",
	"qs": "Here is a summary of your estimation and measurement work today.",
	"site-engineer": "Here is your work on site today.",
	"foreman": "Here is your crew and work on site today.",
	"procurement": "Here is the buying pipeline today.",
	"store-keeper": "Here is the store and deliveries today.",
	"hr-manager": "Here is the workforce position today.",
}

# A persona with no dashboard of its own (a custom one) gets the one of its home kind
# (Persona.home_kind); with no kind set it keeps the Site view, as before.
_KIND_VIEW = {"Owner": "director", "Office": "pm", "Site": "site-engineer"}


def _dashboard_view(role):
	"""Which persona's dashboard to show for the persona slug ``role``."""
	if role in _GREETINGS:
		return role
	return _KIND_VIEW.get(home_kind(role), "site-engineer")


def _cta(view):
	"""The primary call to action for the dashboard ``view``: title, sub, button label, route and
	icon slug. Built per call so its text is in the user's language."""
	ctas = {
		"admin": (
			_("Settings"),
			_("Manage workspaces, users, project types, and data."),
			_("Open Settings"),
			"/settings",
			"settings",
		),
		"bsa": (
			_("Settings"),
			_("Manage workspaces, users, project types, and data."),
			_("Open Settings"),
			"/settings",
			"settings",
		),
		"director": (
			_("Project Dashboard"),
			_("Portfolio health, risks, and high-value approvals."),
			_("Open"),
			"/project-dashboard",
			"chart-bar",
		),
		"pm": (
			_("Project Dashboard"),
			_("Portfolio health, risks, and high-value approvals."),
			_("Open"),
			"/project-dashboard",
			"chart-bar",
		),
		"accountant": (
			_("Project Finance"),
			_("Cash position, receivables, payables and the day's queues."),
			_("Open"),
			"/project-finance",
			"wallet",
		),
		"estimator": (
			_("BOQ Workbench"),
			_("Bill of quantities register, templates and revision compare."),
			_("Open"),
			"/boq",
			"estimation",
		),
		"qs": (
			_("Measurement Books"),
			_("Certify site measurements — certified MBs drive subcontractor bills."),
			_("Open"),
			"/measurement-books",
			"clipboard-list",
		),
		"site-engineer": (
			_("File progress entry"),
			_("Report today's progress, labour and any blockers."),
			_("Open"),
			"/progress-entries/new",
			"file-text",
		),
		"foreman": (
			_("Mark attendance"),
			_("Log the crew for today — wages and labour cost derive from it."),
			_("Open"),
			"/workforce",
			"users",
		),
		"procurement": (
			_("Procurement Dashboard"),
			_("Open requests, on-order value, receipts and rate variances."),
			_("Open"),
			"/procurement-dashboard",
			"chart-bar",
		),
		"store-keeper": (
			_("Procurement"),
			_("Confirm deliveries against their purchase orders."),
			_("Open"),
			"/procurement",
			"stock",
		),
		"hr-manager": (
			_("Workforce"),
			_("Man-days, labour cost and attendance across projects."),
			_("Open"),
			"/workforce",
			"workforce",
		),
	}
	title, sub, cta_label, to, slug = ctas[view]
	return {"title": title, "sub": sub, "cta": cta_label, "to": to, "slug": slug}


@frappe.whitelist()
def get_home_dashboard():
	user = frappe.session.user
	company = default_company()
	role = _resolve_role(user)
	view = _dashboard_view(role)
	today = getdate(nowdate())
	week_ago = str(add_days(today, -7))

	# --- scoped project set (permission query conditions apply via get_list) ---
	# Scope task / stage / SCO counts by the user's READABLE projects, NOT by default_company.
	# Those doctypes have no company field and their SPA lists aren't company-scoped, so a
	# company filter here made an admin's tile under-count vs the very list the tile drills into
	# (e.g. tasks/stages living under a sibling company were dropped). get_list still applies the
	# permission query conditions, so a team-scoped user is still limited to their own projects.
	project_ids = frappe.get_list("Project", pluck="name", limit_page_length=0) or ["__none__"]
	proj_in = {"project": ["in", project_ids]}

	roots = frappe.get_list(
		"Project",
		filters={"company": company, "parent_project": ["in", ["", None]]},
		fields=[
			"name",
			"project_name",
			"customer",
			"status",
			"project_status",
			"percent_complete",
			"expected_start_date",
			"expected_end_date",
			"estimated_costing",
			"project_manager",
		],
		order_by="modified desc",
		limit_page_length=0,
	)
	boq = _current_boq([p.name for p in roots])
	customers = {p.customer for p in roots if p.customer}
	cust_names = (
		dict(
			frappe.get_all(
				"Customer",
				filters={"name": ["in", list(customers)]},
				fields=["name", "customer_name"],
				as_list=True,
			)
		)
		if customers
		else {}
	)

	projects, order_book, active_ct, at_risk = [], 0.0, 0, 0
	for p in roots:
		if not (p.project_status in _ACTIVE and p.status != "Cancelled"):
			continue
		active_ct += 1
		planned = boq.get(p.name, flt(p.estimated_costing))
		order_book += flt(planned)
		progress = flt(p.percent_complete)
		expected = _expected_pct(today, p.expected_start_date, p.expected_end_date)
		if _tone(expected, progress) == "danger":
			at_risk += 1
		if len(projects) < _PROJECT_LIMIT:
			projects.append(
				{
					"id": p.name,
					"name": p.project_name or p.name,
					"client": cust_names.get(p.customer, p.customer) or "",
					"status": p.project_status or "New",
					"progress": round(progress, 1),
					"budget": flt(planned),
					"pm": p.project_manager or "",
					"tone": _tone(expected, progress),
				}
			)

	# --- common counts (scoped) ---
	open_tasks = _visible_count("Task", _OPEN_TASK_FILTERS)
	overdue_tasks = _visible_count("Task", {**_OPEN_TASK_FILTERS, "exp_end_date": ["<", str(today)]})
	progress_today = _count("Task Progress Entry", {"entry_date": str(today)})
	# Count the team — enabled users carrying a BuildSuite persona (what Settings > Users lists) —
	# not every enabled Frappe user (which pulled in integration/system accounts).
	users = _count("User", {"enabled": 1, "persona": ["is", "set"]})
	stage_pending = _count("Stage Planning", {**proj_in, "workflow_state": "Pending Approval"})
	pending_scos_ct = _count("Scope Change Order", {**proj_in, "status": "Pending Approval"})

	scos = frappe.get_all(
		"Scope Change Order",
		filters={**proj_in, "status": "Pending Approval"},
		fields=["name", "title", "impact"],
		order_by="modified desc",
		limit=_SCO_LIMIT,
	)
	working = frappe.get_all(
		"Task",
		filters={**proj_in, "status": "Working"},
		fields=["name", "subject", "progress", "_assign", "owner"],
		order_by="modified desc",
		limit=_TASK_LIMIT,
	)
	tasks_in_progress = [
		{
			"id": t.name,
			"name": t.subject or t.name,
			"progress": flt(t.progress),
			"assignee": _first_assignee(t._assign) or t.owner,
		}
		for t in working
	]

	# --- my-task metrics (field roles) ---
	def _my(extra=None):
		f = {**_OPEN_TASK_FILTERS, "_assign": assigned_to_filter(user)}
		if extra:
			f.update(extra)
		return _visible_count("Task", f)

	my_open = _my()
	my_overdue = _my({"exp_end_date": ["<", str(today)]})
	my_due_week = _my({"exp_end_date": ["between", [str(today), str(add_days(today, 7))]]})
	my_progress_today = _count("Task Progress Entry", {"entry_date": str(today), "owner": user})

	# --- lazily-computed heavier metrics (only used by some roles) ---
	def boqs():
		return _count("BOQ", {**proj_in, "status": "Draft"}), _count("BOQ", {**proj_in, "status": "Approved"})

	# The money figures are read elevated (_sum / _count), so they follow the Finance Overview's
	# rule (api/finance_report.finance_scope), not doctype read: the company-wide money for the
	# Director, the Accountant and the admins, the PM's own projects for a PM, and nothing for
	# anyone else (a QS, Estimator, Procurement Officer or Store Keeper reads invoices, not the
	# company's totals). A persona that gets another one's dashboard through its home kind never
	# sees figures its own roles would hide.
	money_scope = finance_scope(user)

	def finance():
		recv = pay = overdue_recv = 0
		if money_scope is not None and not money_scope:
			return recv, pay, overdue_recv
		base = {"company": company, "docstatus": 1}
		if money_scope is not None:
			base["project"] = ["in", money_scope]
		recv = _sum("Sales Invoice", base, "outstanding_amount")
		overdue_recv = _count(
			"Sales Invoice",
			{**base, "outstanding_amount": [">", 0], "due_date": ["<", str(today)]},
		)
		pay = _sum("Purchase Invoice", base, "outstanding_amount")
		return recv, pay, overdue_recv

	def procurement():
		on_order = on_order_ct = overdue_del = mrs_pending = received_week = 0
		if frappe.has_permission("Purchase Order", "read"):
			open_po = {
				**proj_in,
				"docstatus": 1,
				"status": ["not in", ["Closed", "Cancelled"]],
				"per_received": ["<", 100],
			}
			on_order = _sum("Purchase Order", open_po, "grand_total")
			on_order_ct = _count("Purchase Order", open_po)
			overdue_del = _count(
				"Purchase Order",
				{**proj_in, "docstatus": 1, "per_received": ["<", 100], "schedule_date": ["<", str(today)]},
			)
		if frappe.has_permission("Material Request", "read"):
			mrs_pending = _count("Material Request", {**proj_in, "docstatus": 0})
		if frappe.has_permission("Purchase Receipt", "read"):
			received_week = _count(
				"Purchase Receipt", {**proj_in, "docstatus": 1, "posting_date": [">=", week_ago]}
			)
		return on_order, on_order_ct, overdue_del, mrs_pending, received_week

	# --- role → snapshot + alerts ---
	stage_alert = _alert(
		"stages",
		_("Stage approvals pending"),
		stage_pending,
		_("{0} awaiting your approval").format(stage_pending) if stage_pending else _("No stages waiting"),
		"check-circle",
		"/stage-plannings?status=Pending Approval",
		stage_pending > 0,
	)
	sco_alert = _alert(
		"sco",
		_("Pending SCOs"),
		pending_scos_ct,
		_("{0} awaiting approval").format(pending_scos_ct)
		if pending_scos_ct
		else _("No scope changes waiting"),
		"refresh-ccw",
		"/sco",
		pending_scos_ct > 0,
	)

	if view in _ADMIN_ROLES:
		snapshot = [
			_tile(_("Active projects"), active_ct, "clipboard-list", to="/projects?status=active"),
			_tile(_("Open tasks"), open_tasks, "check-circle", "info", to=_open_tasks_link()),
			_tile(_("Users"), users, "users", "success", to="/settings/users"),
			_tile(
				_("Pending stage approvals"),
				stage_pending,
				"check-circle",
				"warning" if stage_pending else "brand",
				to="/stage-plannings?status=Pending Approval",
			),
		]
		alerts = [
			stage_alert,
			sco_alert,
			_alert(
				"overdue",
				_("Overdue tasks"),
				overdue_tasks,
				_("{0} past their end date").format(overdue_tasks) if overdue_tasks else _("Nothing overdue"),
				"refresh-ccw",
				_open_tasks_link(overdue_before=str(today)),
				overdue_tasks > 0,
				"danger",
			),
		]
	elif view == "director":
		recv, pay, overdue_recv = finance()
		snapshot = [
			_tile(_("Active projects"), active_ct, "clipboard-list"),
			_tile(_("Projects at risk"), at_risk, "chart-line", "danger" if at_risk else "success"),
			_tile(_("Receivables"), recv, "banknote", "info", "currency"),
			_tile(_("Payables"), pay, "receipt", "warning", "currency"),
		]
		alerts = [
			stage_alert,
			sco_alert,
			_alert(
				"recv",
				_("Overdue receivables"),
				overdue_recv,
				_("{0} invoice(s) past due").format(overdue_recv)
				if overdue_recv
				else _("No customer invoices past due"),
				"banknote",
				"/project-finance",
				overdue_recv > 0,
				"danger",
			),
		]
	elif view == "pm":
		on_order, on_order_ct, overdue_del, mrs_pending, _rw = procurement()
		snapshot = [
			_tile(_("Active projects"), active_ct, "clipboard-list", to="/projects?status=active"),
			_tile(_("Open tasks"), open_tasks, "check-circle", "info", to=_open_tasks_link()),
			_tile(
				_("Stage approvals"),
				stage_pending,
				"check-circle",
				"warning" if stage_pending else "success",
				to="/stage-plannings?status=Pending Approval",
			),
			_tile(
				_("MRs awaiting approval"),
				mrs_pending,
				"procurement",
				"warning" if mrs_pending else "muted",
				# Match the count (docstatus 0 = drafts awaiting approval); the old ?status=Pending
				# Approval was neither a real MR state nor read by the list.
				to=_filtered("/procurement/material-requests", [["docstatus", "=", 0]]),
			),
		]
		alerts = [
			stage_alert,
			_alert(
				"mrs",
				_("MRs awaiting approval"),
				mrs_pending,
				_("{0} request(s) to review").format(mrs_pending)
				if mrs_pending
				else _("No requests waiting"),
				"procurement",
				_filtered("/procurement/material-requests", [["docstatus", "=", 0]]),
				mrs_pending > 0,
			),
			_alert(
				"overdue-del",
				_("Overdue deliveries"),
				overdue_del,
				_("{0} PO(s) past required-by").format(overdue_del)
				if overdue_del
				else _("Supply is on schedule"),
				"refresh-ccw",
				"/procurement/purchase-orders",
				overdue_del > 0,
				"danger",
			),
		]
	elif view == "accountant":
		recv, pay, overdue_recv = finance()
		# Cash and bank is the company's own money: company-wide readers only.
		cash = _cash_and_bank(company) if money_scope is None else 0
		to_verify = _count("Expense Entry", {"company": company, "docstatus": 0})
		petty = _count("Petty Cash Request", {"company": company, "status": "Requested"})
		snapshot = [
			_tile(_("Cash & bank"), cash, "wallet", "brand", "currency"),
			_tile(_("Receivables"), recv, "banknote", "info", "currency"),
			_tile(_("Payables"), pay, "receipt", "warning", "currency"),
			_tile(_("Expenses to verify"), to_verify, "file-text", "danger" if to_verify else "success"),
		]
		alerts = [
			_alert(
				"exp",
				_("Expenses to verify"),
				to_verify,
				_("{0} draft expense(s) to submit").format(to_verify)
				if to_verify
				else _("Verification queue is clear"),
				"file-text",
				"/project-finance/expenses",
				to_verify > 0,
				"danger",
			),
			_alert(
				"petty",
				_("Petty cash to disburse"),
				petty,
				_("{0} request(s) to disburse").format(petty) if petty else _("No requests waiting"),
				"wallet",
				"/project-finance/petty-cash",
				petty > 0,
			),
			_alert(
				"recv",
				_("Overdue receivables"),
				overdue_recv,
				_("{0} invoice(s) past due").format(overdue_recv)
				if overdue_recv
				else _("No customer invoices past due"),
				"banknote",
				"/project-finance",
				overdue_recv > 0,
				"danger",
			),
		]
	elif view == "estimator":
		draft_boqs, approved_boqs = boqs()
		templates = _count("Estimate Template", {})
		assemblies = _count("Assembly", {})
		snapshot = [
			_tile(_("Draft BOQs"), draft_boqs, "file-text", "warning"),
			_tile(_("Approved BOQs"), approved_boqs, "check-circle", "success"),
			_tile(_("Estimate templates"), templates, "layout-grid", "info"),
			_tile(_("Assemblies"), assemblies, "chart-bar"),
		]
		alerts = [
			_alert(
				"drafts",
				_("Draft BOQs"),
				draft_boqs,
				_("{0} open").format(draft_boqs) if draft_boqs else _("No drafts in flight"),
				"file-text",
				"/boq",
				draft_boqs > 0,
				"info",
			),
			_alert(
				"templates",
				_("Estimate templates"),
				templates,
				_("{0} configured").format(templates),
				"layout-grid",
				"/estimation",
				templates > 0,
				"info",
			),
			_alert(
				"assemblies",
				_("Assemblies"),
				assemblies,
				_("{0} in the library").format(assemblies),
				"chart-bar",
				"/assembly",
				assemblies > 0,
				"info",
			),
		]
	elif view == "qs":
		draft_boqs, approved_boqs = boqs()
		mbs = _count("Measurement Book", {"company": company, "status": "Draft"})
		snapshot = [
			_tile(_("Draft BOQs"), draft_boqs, "file-text", "warning"),
			_tile(_("Approved BOQs"), approved_boqs, "check-circle", "success"),
			_tile(_("MBs to certify"), mbs, "clipboard-list", "danger" if mbs else "muted"),
			_tile(_("Active projects"), active_ct, "building-2"),
		]
		alerts = [
			_alert(
				"mbs",
				_("MBs to certify"),
				mbs,
				_("{0} awaiting certification").format(mbs) if mbs else _("No draft measurement books"),
				"clipboard-list",
				"/measurement-books",
				mbs > 0,
				"danger",
			),
			_alert(
				"drafts",
				_("Draft BOQs"),
				draft_boqs,
				_("{0} open").format(draft_boqs) if draft_boqs else _("No drafts in flight"),
				"file-text",
				"/boq",
				draft_boqs > 0,
				"info",
			),
			sco_alert,
		]
	elif view == "procurement":
		on_order, on_order_ct, overdue_del, mrs_pending, received_week = procurement()
		snapshot = [
			_tile(_("MRs to approve"), mrs_pending, "clipboard-list", "warning" if mrs_pending else "muted"),
			_tile(_("Received this week"), received_week, "check-circle", "success"),
			_tile(_("On order"), on_order, "procurement", "brand", "currency"),
			_tile(
				_("Overdue deliveries"), overdue_del, "refresh-ccw", "danger" if overdue_del else "success"
			),
		]
		alerts = [
			_alert(
				"overdue-del",
				_("Overdue deliveries"),
				overdue_del,
				_("{0} PO(s) past required-by").format(overdue_del)
				if overdue_del
				else _("Supply is on schedule"),
				"refresh-ccw",
				"/procurement/purchase-orders",
				overdue_del > 0,
				"danger",
			),
			_alert(
				"mrs",
				_("MRs to approve"),
				mrs_pending,
				_("{0} request(s) to review").format(mrs_pending)
				if mrs_pending
				else _("No requests waiting"),
				"clipboard-list",
				"/procurement/material-requests",
				mrs_pending > 0,
			),
			_alert(
				"on-order",
				_("On order"),
				on_order_ct,
				_("{0} PO(s) awaiting delivery").format(on_order_ct)
				if on_order_ct
				else _("Nothing on order"),
				"procurement",
				"/procurement/purchase-orders",
				on_order_ct > 0,
				"info",
			),
		]
	elif view == "store-keeper":
		on_order, on_order_ct, overdue_del, _mp, received_week = procurement()
		snapshot = [
			_tile(_("Deliveries open"), on_order_ct, "procurement"),
			_tile(_("Received this week"), received_week, "stock", "success"),
			_tile(_("Overdue deliveries"), overdue_del, "refresh-ccw", "danger" if overdue_del else "muted"),
			_tile(_("Active projects"), active_ct, "building-2", "info"),
		]
		alerts = [
			_alert(
				"overdue-del",
				_("Overdue deliveries"),
				overdue_del,
				_("{0} PO(s) past required-by").format(overdue_del)
				if overdue_del
				else _("Nothing overdue on the way"),
				"refresh-ccw",
				"/procurement/purchase-orders",
				overdue_del > 0,
				"danger",
			),
			_alert(
				"open-del",
				_("Deliveries open"),
				on_order_ct,
				_("{0} awaiting receipt").format(on_order_ct) if on_order_ct else _("No open deliveries"),
				"procurement",
				"/procurement/purchase-orders",
				on_order_ct > 0,
			),
			_alert(
				"received",
				_("Received this week"),
				received_week,
				_("{0} receipt(s) booked").format(received_week)
				if received_week
				else _("Nothing received yet"),
				"stock",
				"/procurement/receipts",
				received_week > 0,
				"success",
			),
		]
	elif view == "foreman":
		att_today = _count(
			"Field Attendance", {"company": company, "date": str(today), "docstatus": ["<", 2]}
		)
		snapshot = [
			_tile(_("Attendance today"), att_today, "users", "success" if att_today else "warning"),
			_tile(_("My open tasks"), my_open, "check-circle"),
			_tile(_("Overdue"), my_overdue, "refresh-ccw", "danger" if my_overdue else "muted"),
			_tile(
				_("Progress today"),
				my_progress_today,
				"file-text",
				"success" if my_progress_today else "warning",
			),
		]
		alerts = [
			_alert(
				"att",
				_("Attendance today"),
				att_today,
				_("{0} sheet(s) marked").format(att_today)
				if att_today
				else _("Not marked yet — mark it before noon"),
				"users",
				"/workforce",
				att_today > 0,
				"success",
			),
			_alert(
				"overdue",
				_("My overdue tasks"),
				my_overdue,
				_("{0} past their end date").format(my_overdue)
				if my_overdue
				else _("On track — nothing past due"),
				"refresh-ccw",
				"/tasks",
				my_overdue > 0,
				"danger",
			),
			_alert(
				"progress",
				_("Progress today"),
				my_progress_today,
				_("{0} filed today").format(my_progress_today)
				if my_progress_today
				else _("No entries filed yet"),
				"file-text",
				"/progress-entries",
				my_progress_today > 0,
				"success",
			),
		]
	elif view == "hr-manager":
		att_week = _count("Field Attendance", {"company": company, "docstatus": 1, "date": [">=", week_ago]})
		ot_hours = _sum("Overtime Attendance Register", {"company": company}, "overtime_hours")
		workers = _count("Employee", {"status": "Active"})
		snapshot = [
			_tile(_("Active workers"), workers, "users", "brand"),
			_tile(_("Attendance this week"), att_week, "check-circle", "success" if att_week else "muted"),
			_tile(_("Overtime (hrs) this week"), round(ot_hours), "calendar", "info"),
			_tile(_("Active projects"), active_ct, "building-2"),
		]
		alerts = [
			_alert(
				"att-week",
				_("Attendance this week"),
				att_week,
				_("{0} sheet(s) submitted").format(att_week) if att_week else _("No sheets submitted yet"),
				"check-circle",
				"/workforce",
				att_week > 0,
				"success",
			),
			_alert(
				"ot",
				_("Overtime this week"),
				round(ot_hours),
				_("{0} hrs across the crews").format(round(ot_hours))
				if ot_hours
				else _("No overtime recorded"),
				"calendar",
				"/workforce",
				ot_hours > 0,
			),
			_alert(
				"workers",
				_("Active workers"),
				workers,
				_("{0} on the books").format(workers),
				"users",
				"/workforce",
				workers > 0,
				"info",
			),
		]
	else:  # site-engineer, and a persona of the Site kind or of no kind
		snapshot = [
			_tile(_("My open tasks"), my_open, "check-circle"),
			_tile(_("Due this week"), my_due_week, "calendar", "info"),
			_tile(_("Overdue"), my_overdue, "refresh-ccw", "danger" if my_overdue else "muted"),
			_tile(
				_("Progress today"),
				my_progress_today,
				"file-text",
				"success" if my_progress_today else "warning",
			),
		]
		on_order, on_order_ct, overdue_del, _mp, _rw = procurement()
		alerts = [
			_alert(
				"overdue",
				_("My overdue tasks"),
				my_overdue,
				_("{0} past their end date").format(my_overdue)
				if my_overdue
				else _("On track — nothing past due"),
				"refresh-ccw",
				"/tasks",
				my_overdue > 0,
				"danger",
			),
			_alert(
				"deliveries",
				_("Deliveries expected"),
				overdue_del,
				_("{0} PO(s) past required-by").format(overdue_del)
				if overdue_del
				else _("Nothing overdue on the way"),
				"procurement",
				"/procurement/purchase-orders",
				overdue_del > 0,
			),
			_alert(
				"progress",
				_("Progress today"),
				my_progress_today,
				_("{0} filed today").format(my_progress_today)
				if my_progress_today
				else _("No entries filed yet"),
				"file-text",
				"/progress-entries",
				my_progress_today > 0,
				"success",
			),
		]

	cta = _cta(view)

	return {
		"role": role,
		"greeting_sub": _GREETINGS.get(role)
		or (_GREETINGS[view] if home_kind(role) else "Here is a snapshot of your work today."),
		"snapshot": snapshot,
		"cta": cta,
		"alerts": alerts,
		# --- the overview DashboardView (/dashboard) shows below the persona's tiles ---
		"kpis": {
			"active_projects": active_ct,
			"open_tasks": open_tasks,
			"overdue_tasks": overdue_tasks,
			"pending_scos": pending_scos_ct,
			"progress_today": progress_today,
			"users": users,
			"total_order_book": order_book,
		},
		"projects": projects,
		"pending_scos": [{"id": s.name, "title": s.title or s.name, "impact": flt(s.impact)} for s in scos],
		"tasks_in_progress": tasks_in_progress,
	}
