# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""My Work: the signed-in person's home (prototype V3, S479-S481). Today, this week and this month,
for their role; the to-dos panel reads api.todo.

	today   needs  what needs them now: their role's work (overdue tasks, today's site update or
	               attendance, approved requests to order, deliveries due, draft estimates, overdue
	               receivables, attendance drafts) and every Review item waiting on them
	        watch  what to keep an eye on: projects at risk, hindrances, late deliveries
	week    ahead  what falls due in the next 7 days (tasks, stage ends, handovers, deliveries,
	               material needed, RFQs closing, customer payments, tender deadlines)
	month   ahead  the same for days 8-30, and close  the month's loose ends (drafts to certify,
	               submit or verify, deliveries not billed, receivables)

Every source is read as the person (frappe.get_list, behind has_permission): one record type they
cannot read hides its rows instead of failing the page. The person's role is their BuildSuite
persona, as on the old Home (api.home._resolve_role). Each row is { key, title, sub, tone, date?,
action: { label, to }, primary }.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, fmt_money, formatdate, getdate, nowdate

from buildsuite_core.utils.persona import home_kind
from buildsuite_core.utils.task import assigned_to_filter

# The personas of each home kind by default. Kept for existing importers; My Work itself asks
# utils.persona.home_kind, so a site or app can set a persona's kind on its Persona record.
OWNER = {"admin", "bsa", "director"}
OFFICE = OWNER | {"pm", "qs"}
SITE = {"site-engineer", "foreman", "store-keeper"}
WEEK = (1, 7)  # days after today
MONTH = (8, 30)
AHEAD_LIMIT = 12
BEHIND_PACE = 10  # % points behind the expected progress = at risk


def _is(role, *kinds):
	"""Whether the persona ``role`` (a slug) has one of these home kinds (Owner / Office / Site)."""
	return home_kind(role) in kinds


def _role(user):
	from buildsuite_core.api.home import _resolve_role

	return _resolve_role(user)


def _list(doctype, **kwargs):
	"""frappe.get_list for the person, or [] if they cannot read the doctype (or it is missing)."""
	try:
		if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
			return []
		return frappe.get_list(doctype, **kwargs)
	except Exception:
		frappe.log_error(f"My Work: could not read {doctype}")
		return []


def _count(doctype, filters):
	rows = _list(doctype, filters=filters, fields=[{"COUNT": "name", "as": "n"}])
	return cint(rows[0].n) if rows else 0


def _date(value):
	return formatdate(value, "d MMM") if value else ""


def _money(value, company=None):
	currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
	return fmt_money(flt(value), currency=currency)


def _plural(n, one, many=None):
	return f"{n} {one if n == 1 else (many or one + 's')}"


def _row(key, title, sub="", label=None, to=None, tone="info", primary=False, date=None):
	return {
		"key": key,
		"title": title,
		"sub": sub,
		"tone": tone,
		"primary": primary,
		"date": str(date) if date else None,
		"action": {"label": label, "to": to} if label and to else None,
	}


def _project_names(names):
	names = {n for n in names if n}
	if not names:
		return {}
	return dict(
		frappe.get_all(
			"Project", filters={"name": ["in", list(names)]}, fields=["name", "project_name"], as_list=True
		)
	)


def _my_task_filters(user):
	return {
		"_assign": assigned_to_filter(user),
		"task_status": ["!=", "Completed"],
		"is_template": 0,
		"project": ["is", "set"],
	}


# --------------------------------------------------------------------------------------------- #
# today
# --------------------------------------------------------------------------------------------- #


def _needs(role, user, today):
	rows = []
	if role in ("site-engineer", "foreman"):
		pn = {}
		tasks = _list(
			"Task",
			filters={**_my_task_filters(user), "exp_end_date": ["<", today], "progress": ["<", 100]},
			fields=["name", "subject", "project", "progress", "exp_end_date"],
			order_by="exp_end_date asc",
			limit=3,
		)
		pn = _project_names(t.project for t in tasks)
		for t in tasks:
			rows.append(
				_row(
					f"task:{t.name}",
					_("{0} is past its end date").format(t.subject),
					_("{0}% done · was due {1} · {2}").format(
						cint(t.progress), _date(t.exp_end_date), pn.get(t.project) or t.project
					),
					_("Update progress"),
					f"/tasks/{t.name}",
					tone="warning",
					primary=True,
				)
			)
	if role == "site-engineer":
		open_tasks = _count("Task", _my_task_filters(user))
		if open_tasks and not _count("Task Progress Entry", {"entry_date": today, "owner": user}):
			rows.append(
				_row(
					"site-update",
					_("Today's site update is not in yet"),
					_("You have {0}. One entry per task updates its progress and the project's.").format(
						_plural(open_tasks, _("open task"))
					),
					_("File progress"),
					"/progress-entries/new",
					tone="warning",
				)
			)
	if role == "foreman" and not _count("Field Attendance", {"date": today, "docstatus": ["<", 2]}):
		rows.append(
			_row(
				"attendance",
				_("Today's attendance is not marked"),
				_("Wages and labour cost both come from it."),
				_("Mark attendance"),
				"/field-attendance/new",
				tone="warning",
				primary=True,
			)
		)
	if role == "procurement":
		mrs = _list(
			"Material Request",
			filters={
				"docstatus": 1,
				"material_request_type": "Purchase",
				"per_ordered": ["<", 100],
				"status": ["not in", ["Stopped", "Cancelled"]],
			},
			fields=["name", "title", "project", "company"],
			order_by="schedule_date asc",
			limit=3,
		)
		pn = _project_names(m.project for m in mrs)
		for m in mrs:
			rows.append(
				_row(
					f"order:{m.name}",
					_("{0} is approved and not ordered").format(m.title or m.name),
					f"{m.name} · {pn.get(m.project) or m.project or ''}",
					_("Raise PO"),
					f"/procurement/material-requests/{m.name}",
				)
			)
	if role == "store-keeper":
		pos = _list(
			"Purchase Order",
			filters={
				"docstatus": 1,
				"per_received": ["<", 100],
				"schedule_date": ["<=", today],
				"status": ["not in", ["Closed", "Completed"]],
			},
			fields=["name", "supplier", "supplier_name", "project", "per_received"],
			order_by="schedule_date asc",
			limit=2,
		)
		pn = _project_names(p.project for p in pos)
		for p in pos:
			rows.append(
				_row(
					f"grn:{p.name}",
					_("Delivery due from {0}").format(p.supplier_name or p.supplier),
					_("{0} · {1} · {2}% received so far").format(
						p.name, pn.get(p.project) or p.project or "", cint(p.per_received)
					),
					_("Record receipt"),
					"/procurement/receipts/new",
				)
			)
	if role == "estimator":
		for b in _list(
			"BOQ",
			filters={"status": "Draft"},
			fields=["name", "title", "project", "total", "company"],
			order_by="modified desc",
			limit=2,
		):
			rows.append(
				_row(
					f"boq:{b.name}",
					b.title or b.name,
					_("Draft estimate · {0} · {1}").format(
						b.project or _("No project yet"),
						_money(b.total, b.company) if b.total else _("not priced yet"),
					),
					_("Open estimate"),
					f"/boq/{b.name}",
				)
			)
	if role == "accountant":
		n = _count(
			"Sales Invoice", {"docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["<", today]}
		)
		if n:
			rows.append(
				_row(
					"receivables",
					_("{0} past due").format(_plural(n, _("customer invoice"))),
					_("Oldest first in Receivables & Payables."),
					_("Show them"),
					"/project-finance/report/aged",
					tone="warning",
				)
			)
	if role == "hr-manager":
		n = _count("Field Attendance", {"docstatus": 0})
		if n:
			rows.append(
				_row(
					"attendance-drafts",
					_("{0} not submitted").format(_plural(n, _("attendance sheet"))),
					_("Labour cost only counts submitted sheets."),
					_("Open attendance"),
					"/field-attendance",
				)
			)

	# Every decision waiting on the person (Review), without its checks.
	try:
		from buildsuite_core.api.review import _item, _mine, kind_spec, review_kinds
		from buildsuite_core.api.review import _project_names as _review_projects

		mine = [(k, r, d, a) for k in review_kinds() for r, d, a in _mine(k)]
		pn = _review_projects([r for _k, r, _d, _a in mine])
		for k, r, d, a in mine:
			it = _item(k, r, d, a, pn, with_checks=False)
			who = _("from {0}").format(it["from_name"]) if it["from_name"] else ""
			parts = [_("Urgent")] if it["urgent"] else []
			parts += [_(kind_spec(k)["one"]), who, it["project_name"] or ""]
			rows.append(
				_row(
					f"review:{it['key']}",
					it["title"],
					" · ".join(p for p in parts if p),
					_("Review"),
					f"/review?item={it['key']}",
					tone="danger" if it["urgent"] else "warning",
					primary=True,
				)
			)
	except Exception:
		frappe.log_error("My Work: could not read the Review queue")
	return rows


def _at_risk(today):
	from buildsuite_core.api.home import _expected_pct

	out = []
	for p in _list(
		"Project",
		filters={"status": "Open", "is_template": 0}
		if frappe.get_meta("Project").has_field("is_template")
		else {"status": "Open"},
		fields=[
			"name",
			"project_name",
			"project_status",
			"expected_start_date",
			"expected_end_date",
			"percent_complete",
		],
		order_by="expected_end_date asc",
		limit=40,
	):
		reasons = []
		if p.get("project_status") == "Delayed":
			reasons.append(_("flagged delayed"))
		if (
			p.expected_end_date
			and getdate(p.expected_end_date) < getdate(today)
			and flt(p.percent_complete) < 100
		):
			reasons.append(
				_("overdue by {0}").format(_plural(date_diff(today, p.expected_end_date), _("day")))
			)
		if not reasons and p.expected_start_date and p.expected_end_date:
			expected = _expected_pct(
				getdate(today), getdate(p.expected_start_date), getdate(p.expected_end_date)
			)
			if expected is not None and expected - flt(p.percent_complete) > BEHIND_PACE:
				reasons.append(_("{0}% behind pace").format(round(expected - flt(p.percent_complete))))
		if reasons:
			out.append((p, reasons))
		if len(out) >= 3:
			break
	return out


def _watch(role, user, today):
	rows = []
	if _is(role, "Owner") or role in {"pm", "qs", "accountant"}:
		for p, reasons in _at_risk(today):
			first = reasons[0][0].upper() + reasons[0][1:]
			sub = (
				_("Also {0}.").format(", ".join(reasons[1:]))
				if len(reasons) > 1
				else _("{0}% done · due {1}").format(
					cint(p.percent_complete), _date(p.expected_end_date) or "—"
				)
			)
			rows.append(
				_row(
					f"risk:{p.name}",
					f"{p.project_name or p.name}: {first}",
					sub,
					_("Open project"),
					f"/projects/{p.name}",
					tone="warning",
				)
			)
	if _is(role, "Owner") or role in {"pm", "site-engineer"}:
		filters = {"blocker": 1, "entry_date": [">=", add_days(today, -14)]}
		if role == "site-engineer":
			filters["owner"] = user
		seen = set()
		for e in _list(
			"Task Progress Entry",
			filters=filters,
			fields=["name", "task", "blocker_detail", "entry_date"],
			order_by="entry_date desc",
			limit=20,
		):
			if e.task in seen:
				continue
			seen.add(e.task)
			subject = frappe.db.get_value("Task", e.task, "subject") or e.task
			rows.append(
				_row(
					f"hindrance:{e.task}",
					_("Hindrance on {0}").format(subject),
					f"{e.blocker_detail or _('Flagged on the site update.')} · {_date(e.entry_date)}",
					_("Open task"),
					f"/tasks/{e.task}",
					tone="warning",
				)
			)
			if len(seen) >= 2:
				break
	if _is(role, "Owner") or role in {"pm", "procurement", "store-keeper"}:
		pos = _list(
			"Purchase Order",
			filters={
				"docstatus": 1,
				"per_received": ["<", 100],
				"schedule_date": ["<", today],
				"status": ["not in", ["Closed", "Completed"]],
			},
			fields=["name", "supplier", "supplier_name", "project", "per_received", "schedule_date"],
			order_by="schedule_date asc",
			limit=2,
		)
		pn = _project_names(p.project for p in pos)
		for p in pos:
			rows.append(
				_row(
					f"late:{p.name}",
					_("{0} is late on {1}").format(p.supplier_name or p.supplier, p.name),
					_("Was needed by {0} · {1}% received · {2}").format(
						_date(p.schedule_date), cint(p.per_received), pn.get(p.project) or p.project or ""
					),
					_("Open order"),
					f"/procurement/purchase-orders/{p.name}",
				)
			)
	return rows


# --------------------------------------------------------------------------------------------- #
# week / month
# --------------------------------------------------------------------------------------------- #


def _ahead(role, user, start, end):
	rows = []
	between = ["between", [start, end]]
	if _is(role, "Site", "Office", "Owner"):
		filters = {"task_status": ["!=", "Completed"], "is_template": 0, "exp_end_date": between}
		if _is(role, "Site"):
			filters["_assign"] = assigned_to_filter(user)
		tasks = _list(
			"Task",
			filters=filters,
			fields=["name", "subject", "project", "progress", "exp_end_date"],
			order_by="exp_end_date asc",
			limit=AHEAD_LIMIT,
		)
		pn = _project_names(t.project for t in tasks)
		for t in tasks:
			rows.append(
				_row(
					f"task:{t.name}",
					_("{0} is due").format(t.subject),
					_("{0}% done · {1}").format(cint(t.progress), pn.get(t.project) or t.project or ""),
					_("Open task"),
					f"/tasks/{t.name}",
					date=t.exp_end_date,
				)
			)
	if _is(role, "Office", "Owner") or role == "site-engineer":
		stages = _list(
			"Stage Planning",
			filters={"planned_end": between},
			fields=["name", "stage_name", "project", "planned_end"],
			order_by="planned_end asc",
			limit=AHEAD_LIMIT,
		)
		pn = _project_names(s.project for s in stages)
		for s in stages:
			rows.append(
				_row(
					f"stage:{s.name}",
					_("{0} stage should finish").format(s.stage_name or s.name),
					pn.get(s.project) or s.project or "",
					_("Open stage"),
					f"/stage-plannings/{s.name}",
					date=s.planned_end,
				)
			)
	if _is(role, "Owner") or role in {"pm", "accountant"}:
		for p in _list(
			"Project",
			filters={"status": "Open", "expected_end_date": between},
			fields=["name", "project_name", "percent_complete", "expected_end_date"],
			limit=AHEAD_LIMIT,
		):
			rows.append(
				_row(
					f"handover:{p.name}",
					_("{0} is due to hand over").format(p.project_name or p.name),
					_("{0}% done").format(cint(p.percent_complete)),
					_("Progress report"),
					f"/projects/{p.name}/progress-report",
					date=p.expected_end_date,
				)
			)
	if _is(role, "Owner") or role in {"pm", "procurement", "store-keeper"}:
		pos = _list(
			"Purchase Order",
			filters={
				"docstatus": 1,
				"per_received": ["<", 100],
				"schedule_date": between,
				"status": ["not in", ["Closed", "Completed"]],
			},
			fields=["name", "supplier", "supplier_name", "project", "schedule_date"],
			limit=AHEAD_LIMIT,
		)
		pn = _project_names(p.project for p in pos)
		for p in pos:
			rows.append(
				_row(
					f"po:{p.name}",
					_("Delivery due from {0}").format(p.supplier_name or p.supplier),
					f"{p.name} · {pn.get(p.project) or p.project or ''}",
					_("Open order"),
					f"/procurement/purchase-orders/{p.name}",
					date=p.schedule_date,
				)
			)
		mrs = _list(
			"Material Request",
			filters={
				"docstatus": 1,
				"per_ordered": ["<", 100],
				"schedule_date": between,
				"status": ["not in", ["Stopped", "Cancelled"]],
			},
			fields=["name", "title", "project", "status", "schedule_date"],
			limit=AHEAD_LIMIT,
		)
		pn = _project_names(m.project for m in mrs)
		for m in mrs:
			rows.append(
				_row(
					f"mr:{m.name}",
					_("{0} needed on site").format(m.title or m.name),
					f"{m.name} · {m.status} · {pn.get(m.project) or m.project or ''}",
					_("Open request"),
					f"/procurement/material-requests/{m.name}",
					date=m.schedule_date,
				)
			)
	if (_is(role, "Owner") or role in {"procurement"}) and frappe.get_meta("Request for Quotation").has_field(
		"custom_closing_date"
	):
		for r in _list(
			"Request for Quotation",
			filters={"docstatus": 1, "custom_closing_date": between},
			fields=["name", "custom_closing_date"],
			limit=AHEAD_LIMIT,
		):
			rows.append(
				_row(
					f"rfq:{r.name}",
					_("Quotes close on {0}").format(r.name),
					"",
					_("Open request"),
					f"/procurement/rfqs/{r.name}",
					date=r.custom_closing_date,
				)
			)
	if _is(role, "Owner") or role in {"accountant"}:
		for i in _list(
			"Sales Invoice",
			filters={"docstatus": 1, "outstanding_amount": [">", 0], "due_date": between},
			fields=["name", "customer_name", "outstanding_amount", "due_date", "company"],
			limit=AHEAD_LIMIT,
		):
			rows.append(
				_row(
					f"inv:{i.name}",
					_("{0} payment due").format(i.customer_name),
					f"{i.name} · {_money(i.outstanding_amount, i.company)}",
					_("Open invoice"),
					f"/project-finance/invoices/{i.name}",
					date=i.due_date,
				)
			)
	if _is(role, "Owner"):
		for t in _list(
			"BuildSuite Tenders",
			filters={"status": "Draft", "submission_deadline": between},
			fields=["name", "title", "submission_deadline"],
			limit=AHEAD_LIMIT,
		):
			rows.append(
				_row(
					f"tender:{t.name}",
					_("Tender deadline: {0}").format(t.title or t.name),
					_("Still a draft"),
					_("Open tender"),
					f"/tenders/{t.name}",
					date=t.submission_deadline,
				)
			)
	rows.sort(key=lambda r: r["date"] or "")
	return rows


def _close(role):
	groups = []

	def add(key, n, one, sub, to, many=None):
		if n:
			groups.append(_row(f"close:{key}", _plural(n, one, many), sub, _("Open"), to))

	if _is(role, "Owner") or role in {"qs", "pm"}:
		add(
			"mb",
			_count("Measurement Book", {"status": "Draft"}),
			_("measurement book to certify"),
			_("A subcontractor bill only counts certified measurement"),
			"/measurement-books",
			_("measurement books to certify"),
		)
		add(
			"sub-bill",
			_count("Subcontractor Bill", {"docstatus": 0}),
			_("subcontractor bill still in draft"),
			_("Submit before the month closes"),
			"/subcontractor-bills",
			_("subcontractor bills still in draft"),
		)
	if _is(role, "Owner") or role in {"accountant", "procurement", "store-keeper"}:
		add(
			"unbilled",
			_count("Purchase Receipt", {"docstatus": 1, "per_billed": ["<", 100]}),
			_("delivery received and not billed"),
			_("The supplier bill is still to come in"),
			"/procurement/receipts",
			_("deliveries received and not billed"),
		)
	if _is(role, "Owner") or role in {"accountant"}:
		add(
			"expenses",
			_count("Expense Entry", {"docstatus": 0}),
			_("expense to verify"),
			_("Draft expenses are not in the month's cost"),
			"/project-finance/expenses",
		)
		add(
			"receivables",
			_count(
				"Sales Invoice",
				{"docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["<", nowdate()]},
			),
			_("invoice past due to chase"),
			_("Collect before you close"),
			"/project-finance/report/aged",
			_("invoices past due to chase"),
		)
	if _is(role, "Owner") or role in {"hr-manager", "foreman", "site-engineer"}:
		add(
			"attendance",
			_count("Field Attendance", {"docstatus": 0}),
			_("attendance sheet not submitted"),
			_("Labour cost and wages read submitted sheets only"),
			"/field-attendance",
			_("attendance sheets not submitted"),
		)
	if _is(role, "Owner") or role in {"hr-manager"}:
		add(
			"timesheets",
			_count("Timesheet", {"docstatus": 0}),
			_("timesheet not submitted"),
			_("They post labour to the BOQ on submit"),
			"/timesheets",
		)
	return groups


# --------------------------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------------------------- #


def _things(n):
	return _plural(n, _("thing"))


@frappe.whitelist()
def get_my_work(horizon: str = "today") -> dict:
	"""One tab of My Work, plus the item counts of all three (for the tab pills)."""
	horizon = horizon if horizon in ("today", "week", "month") else "today"
	user = frappe.session.user
	role = _role(user)
	today = nowdate()
	week = (add_days(today, WEEK[0]), add_days(today, WEEK[1]))
	month = (add_days(today, MONTH[0]), add_days(today, MONTH[1]))

	needs = _needs(role, user, today)
	ahead_week = _ahead(role, user, *week)
	ahead_month = _ahead(role, user, *month)
	close = _close(role)
	out = {
		"horizon": horizon,
		"role": role,
		"home_kind": home_kind(role),  # for extension slots (SDK 1.12)
		"counts": {"today": len(needs), "week": len(ahead_week), "month": len(ahead_month) + len(close)},
		"windows": {"week": list(week), "month": list(month)},
	}
	if horizon == "today":
		n = len(needs)
		out.update(
			{
				"headline": _("Nothing needs you right now")
				if not n
				else _("{0} needs you today").format(_things(n))
				if n == 1
				else _("{0} need you today").format(_things(n)),
				"needs": needs,
				"watch": _watch(role, user, today),
			}
		)
	elif horizon == "week":
		n = len(ahead_week)
		out.update(
			{
				"headline": _("{0} coming up this week").format(_things(n))
				if n
				else _("Nothing is due this week"),
				"ahead": ahead_week,
			}
		)
	else:
		n, m = len(ahead_month), len(close)
		if m:
			headline = (_("{0} coming up,").format(_things(n)) + " " if n else "") + _(
				"{0} to close out"
			).format(_things(m))
		else:
			headline = (
				_("{0} coming up this month").format(_things(n)) if n else _("Nothing is due this month")
			)
		out.update({"headline": headline, "ahead": ahead_month, "close": close})
	return out
