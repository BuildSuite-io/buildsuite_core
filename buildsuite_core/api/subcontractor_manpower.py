# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor manpower: the daily count of a subcontractor's people on site, and what it is
for. Endpoints for the entry screens (list / new / detail), the work order's Manpower tab, the
manpower check on a bill, the Subcontractor Labour Count report, and billing a Man-day work order
straight from the count. The rules live in utils.subcon_manpower; nothing here posts cost."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from buildsuite_core.buildsuite_core.doctype.subcontractor_bill.subcontractor_bill import (
	previously_billed_by_line,
)
from buildsuite_core.buildsuite_core.doctype.subcontractor_manpower_entry.subcontractor_manpower_entry import (
	is_manpower_manager,
)
from buildsuite_core.permissions.subcontractor_bill import can_read_bill_money
from buildsuite_core.permissions.work_order import WORK_ORDER_LINE, blank_rates, can_read_rates
from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.utils import cost_code
from buildsuite_core.utils.amend import amended_copy
from buildsuite_core.utils.full_day import get_full_day_hours
from buildsuite_core.utils.subcon_manpower import (
	BILL,
	ENTRY,
	LATE_FILING_DAYS,
	MANPOWER_BILL_TOLERANCE_PCT,
	MEASUREMENT_BOOK,
	ROW,
	WORK_ORDER,
	billing_basis,
	compare_man_days,
	days_late,
	is_man_day,
	manpower_log,
	project_scope,
	r2,
	shift_names,
)

LABOUR_COUNT_ROUTE = "/subcontract/report/labour-count"

# The labour grades a subcontractor supplies, suggested first on a manpower row. Anything else
# typed there is kept on the row and suggested next time (manpower_trade_suggestions).
LABOUR_GRADES = (
	"Mason",
	"Plaster mason",
	"Helper",
	"Carpenter",
	"Bar bender",
	"Welder",
	"Painter",
	"Electrician",
	"Plumber",
)

_ROW_FIELDS = (
	"trade",
	"headcount",
	"overtime_hours",
	"billable",
	"work_order_line",
	*cost_code.FIELDS,
)


def _state(docstatus):
	return {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(cint(docstatus), "Draft")


def _require(doctype, ptype, doc=None):
	if not frappe.has_permission(doctype, ptype, doc=doc):
		frappe.throw(_("Not permitted"), frappe.PermissionError)


def _user_name(user):
	if not user:
		return None
	return frappe.db.get_value("User", user, "full_name") or user


def _wo_lines(wo_name):
	return frappe.get_all(
		"Subcontractor Work Order Line",
		filters={"parent": wo_name, "parenttype": WORK_ORDER},
		fields=[
			"name",
			"scope",
			"trade",
			"uom",
			"qty",
			"rate",
			"cost_code_type",
			"cost_code_group",
			"cost_code_item",
			"cost_code_label",
		],
		order_by="idx asc",
	)


def wo_lines_for_user(wo_name, visible=None):
	"""_wo_lines as the person may see them: the Rate is null for a user without the work order's
	level-1 read (the site team, permissions/work_order). The key stays, so the payload keeps its
	shape for every client."""
	if visible is None:
		visible = can_read_rates()
	return [blank_rates(line, WORK_ORDER_LINE, visible) for line in _wo_lines(wo_name)]


def _line_label(line):
	return (line.get("trade") or line.get("scope") or line.get("name") or "").strip()


# --------------------------------------------------------------------------- #
# The entry form
# --------------------------------------------------------------------------- #
def manpower_trade_suggestions():
	"""Trade names for a manpower row: the labour grades, then the Construction Trade master, then
	any trade already written on a work order line or an entry. Each name once, whatever its case."""
	seen, out = set(), []

	def add(t):
		v = (t or "").strip()
		if v and v.lower() not in seen:
			seen.add(v.lower())
			out.append(v)

	for t in LABOUR_GRADES:
		add(t)
	for t in frappe.get_all("Construction Trade", filters={"enabled": 1}, pluck="trade_name"):
		add(t)
	for t in frappe.get_all(
		"Subcontractor Work Order Line", filters={"trade": ["is", "set"]}, pluck="trade", distinct=True
	):
		add(t)
	for t in frappe.get_all(ROW, filters={"trade": ["is", "set"]}, pluck="trade", distinct=True, limit=500):
		add(t)
	return out


@frappe.whitelist()
def trade_suggestions():
	"""Trade names suggested on a manpower row or a Man-day work order line."""
	if not (frappe.has_permission(ENTRY, "read") or frappe.has_permission(WORK_ORDER, "read")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return manpower_trade_suggestions()


@frappe.whitelist()
def form_context():
	"""What the entry form picks from: the submitted work orders (with their lines and basis) the
	person may read, grouped by project, the full day per project and the trade suggestions. Read
	as the person (frappe.get_list): the site team read work orders on their own projects only
	(permissions/project_scope)."""
	_require(ENTRY, "create")
	# The projects and subcontractors the person can read: an entry needs neither a work order.
	masters = {
		"projects": [
			{"value": p.name, "label": p.project_name or p.name, "full_day_hours": get_full_day_hours(p.name)}
			for p in frappe.get_list(
				"Project", fields=["name", "project_name"], order_by="project_name asc", limit_page_length=0
			)
		],
		"subcontractors": [
			{"value": s.name, "label": s.supplier_name or s.name}
			for s in frappe.get_list(
				"Supplier",
				filters={"supplier_type": "Subcontractor"},
				fields=["name", "supplier_name"],
				order_by="supplier_name asc",
				limit_page_length=0,
			)
		],
	}
	if not frappe.has_permission(WORK_ORDER, "read"):
		return {
			**masters,
			"work_orders": [],
			"trades": manpower_trade_suggestions(),
			"shifts": shift_names(),
			"today": nowdate(),
		}
	wos = frappe.get_list(
		WORK_ORDER,
		filters={"docstatus": 1},
		fields=["name", "project", "subcontractor", "subcontractor_name", "billing_basis", "company"],
		order_by="date desc",
		limit_page_length=0,
	)
	projects = {}
	visible = can_read_rates()
	for w in wos:
		w["billing_basis"] = billing_basis(w)
		w["lines"] = wo_lines_for_user(w.name, visible)
		projects.setdefault(w.project, None)
	names = (
		dict(
			frappe.get_all(
				"Project",
				filters={"name": ["in", list(projects)]},
				fields=["name", "project_name"],
				as_list=True,
			)
		)
		if projects
		else {}
	)
	subs = {w.subcontractor for w in wos}
	trades = (
		dict(
			frappe.get_all(
				"Supplier",
				filters={"name": ["in", list(subs)]},
				fields=["name", "custom_trade"],
				as_list=True,
			)
		)
		if subs
		else {}
	)
	for w in wos:
		w["subcontractor_trade"] = trades.get(w.subcontractor) or ""
	listed = {p["value"] for p in masters["projects"]}
	return {
		**masters,
		# A project with a work order that the person cannot list by name still shows.
		"projects": masters["projects"]
		+ [
			{"value": p, "label": names.get(p) or p, "full_day_hours": get_full_day_hours(p)}
			for p in projects
			if p not in listed
		],
		"subcontractors": masters["subcontractors"],
		"work_orders": wos,
		"trades": manpower_trade_suggestions(),
		"shifts": shift_names(),
		"today": nowdate(),
	}


@frappe.whitelist()
def last_entry(project: str, subcontractor: str, before_date: str | None = None):
	"""The latest submitted entry for a subcontractor on a project before a date: "same as
	yesterday" copies its rows."""
	_require(ENTRY, "read")
	filters = {"project": project, "subcontractor": subcontractor, "docstatus": 1}
	if before_date:
		filters["date"] = ["<", before_date]
	name = frappe.db.get_value(ENTRY, filters, "name", order_by="date desc, creation desc")
	if not name:
		return None
	doc = frappe.get_doc(ENTRY, name)
	return {
		"name": doc.name,
		"date": str(doc.date),
		"work_order": doc.work_order,
		"rows": [{k: r.get(k) for k in _ROW_FIELDS} for r in doc.rows],
	}


def _serialize(doc):
	wo = frappe.db.get_value(WORK_ORDER, doc.work_order, ["billing_basis", "docstatus"], as_dict=True) or {}
	lines = {line.name: line for line in _wo_lines(doc.work_order)} if doc.work_order else {}
	full_day = doc.full_day_hours or get_full_day_hours(doc.project, doc.company)
	late = days_late(doc.date, doc.submitted_on)
	own = doc.owner == frappe.session.user
	manager = is_manpower_manager()
	can_write = frappe.has_permission(ENTRY, "write", doc=doc)
	draft, submitted, cancelled = doc.docstatus == 0, doc.docstatus == 1, doc.docstatus == 2
	return {
		"name": doc.name,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None,
		"subcontractor": doc.subcontractor,
		"subcontractor_name": doc.subcontractor_name,
		"work_order": doc.work_order,
		"billing_basis": billing_basis(wo),
		"date": str(doc.date) if doc.date else None,
		"shift": doc.shift or "Day",
		"full_day_hours": flt(doc.full_day_hours) or None,
		"full_day_hours_now": full_day,
		"remarks": doc.remarks,
		"docstatus": doc.docstatus,
		"status": _state(doc.docstatus),
		"amended_from": doc.amended_from,
		"filed_by": doc.owner,
		"filed_by_name": _user_name(doc.owner),
		"created_on": str(doc.creation) if doc.creation else None,
		"submitted_on": str(doc.submitted_on) if doc.submitted_on else None,
		"days_late": late,
		"filed_late": late > LATE_FILING_DAYS,
		"total_headcount": doc.total_headcount,
		"total_man_days": doc.total_man_days,
		"measured_status": doc.measured_status,
		"rows": [
			{
				"name": r.name,
				**{k: r.get(k) for k in _ROW_FIELDS},
				"billable": bool(r.billable),
				"man_days": r.man_days,
				"measurement_book": r.measurement_book,
				"line_label": _line_label(lines[r.work_order_line]) if r.work_order_line in lines else None,
			}
			for r in doc.rows
		],
		"actions": {
			"edit": draft and can_write and (own or manager),
			"submit": draft and frappe.has_permission(ENTRY, "submit", doc=doc) and (own or manager),
			"delete": ((draft and (own or manager)) or (cancelled and manager))
			and frappe.has_permission(ENTRY, "delete", doc=doc),
			"cancel": submitted and manager,
			"amend": cancelled and frappe.has_permission(ENTRY, "amend", doc=doc),
		},
	}


@frappe.whitelist()
def get_entry(name: str):
	doc = frappe.get_doc(ENTRY, name)
	doc.check_permission("read")
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def save_entry(payload: str):
	"""Create or update a DRAFT entry (header + rows)."""
	data = frappe.parse_json(payload)
	name = data.get("name")
	if name and frappe.db.exists(ENTRY, name):
		doc = frappe.get_doc(ENTRY, name)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft entry can be edited."))
	else:
		doc = frappe.new_doc(ENTRY)
	for k in ("project", "subcontractor", "work_order", "date", "shift", "remarks"):
		if k in data:
			doc.set(k, data.get(k))
	doc.set("rows", [])
	for row in data.get("rows") or []:
		doc.append("rows", {k: row.get(k) for k in _ROW_FIELDS})
	doc.save()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def submit_entry(name: str):
	doc = frappe.get_doc(ENTRY, name)
	doc.check_permission("submit")
	doc.submit()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_entry(name: str):
	doc = frappe.get_doc(ENTRY, name)
	doc.check_permission("cancel")
	doc.cancel()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def amend_entry(name: str):
	"""A corrected draft from a cancelled entry: new record, new rows, linked by amended_from."""
	src = frappe.get_doc(ENTRY, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled entry can be amended."))
	copy = amended_copy(src)
	copy.insert()
	return _serialize(copy)


@frappe.whitelist(methods=["POST"])
def delete_entry(name: str):
	doc = frappe.get_doc(ENTRY, name)
	doc.check_permission("delete")
	if doc.docstatus == 1:
		frappe.throw(_("A submitted entry can't be deleted. Cancel it first."))
	frappe.delete_doc(ENTRY, name)
	return {"deleted": name}


# --------------------------------------------------------------------------- #
# Work order: the Manpower tab, and measuring a Man-day order from the log
# --------------------------------------------------------------------------- #
def _proposal(wo_name, lines, from_date=None, to_date=None, entries=None):
	"""Book entries a Man-day order would get from its unmeasured billable rows: one per line,
	quantity = man-days, carrying the line's cost code and the rows it came from."""
	rows = [
		r
		for r in manpower_log(work_order=wo_name, from_date=from_date, to_date=to_date, billable_only=True)
		if not r.mb and r.work_order_line and (entries is None or r.entry in entries)
	]
	by_line = {}
	for r in rows:
		by_line.setdefault(r.work_order_line, []).append(r)
	out = []
	for line in lines:
		rs = by_line.get(line.name)
		if not rs:
			continue
		dates = sorted({r.date for r in rs})
		out.append(
			{
				"description": _("{0}: man-days {1} to {2} ({3} days)").format(
					_line_label(line), dates[0], dates[-1], len(dates)
				),
				"work_order_line": line.name,
				"cost_code_type": line.cost_code_type,
				"cost_code_group": line.cost_code_group,
				"cost_code_item": line.cost_code_item,
				"cost_code_label": line.cost_code_label,
				"uom": line.uom,
				"quantity": r2(sum(r.man_days for r in rs)),
				"source_manpower_rows": json.dumps([r.row for r in rs]),
				"dates": dates,
			}
		)
	return out


@frappe.whitelist()
def work_order_manpower(work_order: str, from_date: str | None = None, to_date: str | None = None):
	"""The work order's Manpower tab: per line (billable) or per trade (info only), days on site and
	man-days recorded, measured and not yet measured; the daily entries; and, for a Man-day order,
	what "Measure from manpower log" would put in a book for the range."""
	wo = frappe.get_doc(WORK_ORDER, work_order)
	wo.check_permission("read")
	_check_period(from_date, to_date)
	lines = _wo_lines(work_order)
	by_name = {line.name: line for line in lines}
	summary = {}
	for r in manpower_log(work_order=work_order):
		billable = r.billable and r.work_order_line in by_name
		key = r.work_order_line if billable else f"info:{(r.trade or '').lower()}"
		b = summary.setdefault(
			key,
			{
				"key": key,
				"label": _line_label(by_name[r.work_order_line]) if billable else r.trade,
				"billable": billable,
				"awarded": flt(by_name[r.work_order_line].qty) if billable else None,
				"uom": by_name[r.work_order_line].uom if billable else None,
				"days": set(),
				"man_days": 0.0,
				"in_mb": 0.0,
				"not_in_mb": 0.0,
			},
		)
		b["days"].add(r.date)
		b["man_days"] += r.man_days
		if r.mb:
			b["in_mb"] += r.man_days
		else:
			b["not_in_mb"] += r.man_days
	rows = [
		{
			**b,
			"days": len(b["days"]),
			"man_days": r2(b["man_days"]),
			"in_mb": r2(b["in_mb"]),
			"not_in_mb": r2(b["not_in_mb"]),
		}
		for b in summary.values()
	]
	entries = frappe.get_all(
		ENTRY,
		filters={"work_order": work_order},
		fields=["name", "date", "shift", "docstatus", "total_headcount", "total_man_days", "submitted_on"],
		order_by="date desc, creation desc",
	)
	for e in entries:
		e["status"] = _state(e.docstatus)
		e["date"] = str(e.date) if e.date else None
		e["filed_late"] = days_late(e.date, e.submitted_on) > LATE_FILING_DAYS
	man_day = is_man_day(wo)
	proposal = _proposal(work_order, lines, from_date, to_date) if man_day else []
	return {
		"billing_basis": billing_basis(wo),
		"man_day": man_day,
		"summary": rows,
		"entries": entries,
		"proposal": proposal,
		"unmeasured": r2(sum(r["not_in_mb"] for r in rows if r["billable"])),
		"can_record": wo.docstatus == 1 and bool(frappe.has_permission(ENTRY, "create")),
		"can_measure": man_day
		and wo.docstatus == 1
		and bool(frappe.has_permission(MEASUREMENT_BOOK, "create")),
	}


def _make_book(wo, entries, date, remarks):
	mb = frappe.new_doc(MEASUREMENT_BOOK)
	mb.work_order = wo.name
	mb.project = wo.project
	mb.date = date
	mb.measured_by = frappe.session.user
	mb.remarks = remarks
	for e in entries:
		mb.append(
			"entries",
			{k: e.get(k) for k in e if k != "dates"},
		)
	mb.insert()
	return mb


@frappe.whitelist(methods=["POST"])
def measure_from_manpower(work_order: str, from_date: str | None = None, to_date: str | None = None):
	"""A Draft Measurement Book from a Man-day order's unmeasured manpower in a date range. The QS
	then reviews and certifies it the usual way; the bill follows from certified measurement."""
	_require(MEASUREMENT_BOOK, "create")
	wo = frappe.get_doc(WORK_ORDER, work_order)
	wo.check_permission("read")
	if not is_man_day(wo):
		frappe.throw(_("Only a Man-day work order is measured from the manpower log."))
	if wo.docstatus != 1:
		frappe.throw(_("Submit the work order first."))
	entries = _proposal(work_order, _wo_lines(work_order), from_date, to_date)
	if not entries:
		frappe.throw(_("No submitted, unmeasured manpower in that period."))
	first = min(d for e in entries for d in e["dates"])
	last = max(d for e in entries for d in e["dates"])
	mb = _make_book(wo, entries, to_date or last, _("From the manpower log, {0} to {1}.").format(first, last))
	return {"measurement_book": mb.name}


# --------------------------------------------------------------------------- #
# The manpower check on a bill
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def bill_manpower_check(bill: str):
	"""Man-day order: per line, man-days claimed to date (certified measurement) against man-days
	recorded to the end of the bill's period. Both cumulative, so a book that straddles two bills
	raises no false alarm. Any other order: man-days on site in the bill period, by trade, and the
	quantity billed per man-day. Warns; never blocks."""
	doc = frappe.get_doc(BILL, bill)
	doc.check_permission("read")
	if not doc.work_order or not frappe.has_permission(ENTRY, "read"):
		return None
	wo = frappe.get_doc(WORK_ORDER, doc.work_order)
	prev = frappe.get_all(
		BILL,
		filters={"work_order": wo.name, "ra_no": ["<", cint(doc.ra_no)], "docstatus": ["<", 2]},
		fields=["date"],
		order_by="ra_no desc",
		limit=1,
	)
	period_from = str(prev[0].date) if prev and prev[0].date else None
	period_to = str(doc.date) if doc.date else nowdate()
	period = [
		r
		for r in manpower_log(work_order=wo.name, to_date=period_to)
		if not period_from or r.date > period_from
	]
	by_trade = {}
	for r in period:
		by_trade[r.trade] = r2(by_trade.get(r.trade, 0) + r.man_days)
	out = {
		"basis": billing_basis(wo),
		"period_from": period_from,
		"period_to": period_to,
		"period_man_days": r2(sum(r.man_days for r in period)),
		"by_trade": by_trade,
		"entries": len({r.entry for r in period}),
		"tolerance_pct": MANPOWER_BILL_TOLERANCE_PCT,
		"lines": [],
		"flagged": False,
		"qty_per_man_day": None,
		"uom": None,
	}
	if is_man_day(wo):
		# A bill raised from the count covers a chosen period: compare to the end of it, or days
		# deliberately left for the next bill read as a shortfall.
		up_to = str(doc.manpower_to) if doc.manpower_to else period_to
		out["period_to"] = up_to
		recorded = manpower_log(work_order=wo.name, to_date=up_to, billable_only=True)
		labels = {line.name: _line_label(line) for line in wo.lines}
		lines = []
		for bl in doc.lines:
			rec = sum(r.man_days for r in recorded if r.work_order_line == bl.work_order_line)
			lines.append(
				{
					"line": bl.work_order_line,
					"label": labels.get(bl.work_order_line) or bl.scope,
					**compare_man_days(bl.measured_qty_to_date, rec),
				}
			)
		out["lines"] = lines
		out["flagged"] = any(x["flagged"] for x in lines)
		return out
	qty = sum(flt(bl.this_period_qty) for bl in doc.lines)
	uoms = {line.uom for line in wo.lines}
	out["uom"] = next(iter(uoms)) if len(uoms) == 1 else None
	if out["period_man_days"] and out["uom"]:
		out["qty_per_man_day"] = r2(qty / out["period_man_days"])
	return out


# --------------------------------------------------------------------------- #
# Subcontractor Labour Count
# --------------------------------------------------------------------------- #
def _require_report():
	if not is_route_permitted(LABOUR_COUNT_ROUTE):
		frappe.throw(_("You don't have access to this report."), frappe.PermissionError)


def _bill_payment(bill_name, pi):
	from buildsuite_core.api.subcontractor_bill import _payment_summary

	return _payment_summary(frappe._dict(purchase_invoice=pi))


def _count_for_work_orders(wos, from_date=None, to_date=None):
	"""One row per work order: the count in the period, and the money to date (<= to_date)."""
	up_to = to_date or "9999-12-31"
	names = [w.name for w in wos]
	period_log = manpower_log(work_orders=names, from_date=from_date, to_date=to_date)
	to_date_log = manpower_log(work_orders=names, to_date=to_date)
	# A bill counts toward the period by the days it covers (manpower_to), not its bill date; a bill
	# with no covered days (raised by hand) counts by its date.
	bills = [
		b
		for b in frappe.get_all(
			BILL,
			filters={"work_order": ["in", names or [""]], "docstatus": ["<", 2]},
			fields=[
				"name",
				"work_order",
				"docstatus",
				"gross",
				"net_payable",
				"retention_amount",
				"purchase_invoice",
				"date",
				"manpower_to",
			],
		)
		if str(b.manpower_to or b.date) <= up_to
	]
	bill_lines = frappe.get_all(
		"Subcontractor Bill Line",
		filters={"parent": ["in", [b.name for b in bills] or [""]], "parenttype": BILL},
		fields=["parent", "work_order_line", "this_period_qty"],
	)
	project_names = dict(
		frappe.get_all(
			"Project",
			filters={"name": ["in", list({w.project for w in wos}) or [""]]},
			fields=["name", "project_name"],
			as_list=True,
		)
	)
	out = []
	for wo in wos:
		man_day = is_man_day(wo)
		period = [r for r in period_log if r.work_order == wo.name]
		upto = [r for r in to_date_log if r.work_order == wo.name]
		wbills = [b for b in bills if b.work_order == wo.name]
		wbill_names = {b.name for b in wbills}
		# Billed means submitted: a draft bill is not billed until it is submitted (its gross is shown
		# as in_draft, and its lines stay pending).
		submitted = [b for b in wbills if b.docstatus == 1]
		submitted_names = {b.name for b in submitted}
		lines = []
		if man_day:
			for line in _wo_lines(wo.name):
				rows = [r for r in upto if r.billable and r.work_order_line == line.name]
				md = sum(r.man_days for r in rows)
				billed_qty = sum(
					flt(bl.this_period_qty)
					for bl in bill_lines
					if bl.parent in submitted_names and bl.work_order_line == line.name
				)
				rate = flt(line.rate)
				lines.append(
					{
						"line": line.name,
						"trade": _line_label(line),
						"rate": rate,
						"uom": line.uom,
						"period_man_days": r2(
							sum(r.man_days for r in period if r.billable and r.work_order_line == line.name)
						),
						"man_days": r2(md),
						"value": r2(md * rate),
						"billed_qty": r2(billed_qty),
						"billed": r2(billed_qty * rate),
						"pending_qty": r2(md - billed_qty),
						"not_in_mb": r2(sum(r.man_days for r in rows if not r.mb)),
					}
				)
		pay = [_bill_payment(b.name, b.purchase_invoice) for b in submitted]
		billed = r2(sum(flt(b.gross) for b in submitted))
		value = r2(sum(line["value"] for line in lines)) if man_day else None
		trades = {}
		for r in period:
			trades[r.trade] = r2(trades.get(r.trade, 0) + r.man_days)
		draft = next((b.name for b in wbills if b.docstatus == 0), None)
		out.append(
			{
				"work_order": wo.name,
				"subcontractor": wo.subcontractor,
				"subcontractor_name": wo.subcontractor_name,
				"project": wo.project,
				"project_name": project_names.get(wo.project) or wo.project,
				"basis": billing_basis(wo),
				"man_day": man_day,
				"days": len({r.date for r in period}),
				"dates": sorted({r.date for r in period}),
				"period_people": sum(cint(r.headcount) for r in period),
				"period_man_days": r2(sum(r.man_days for r in period)),
				"trades": trades,
				"lines": lines,
				"value": value,
				"billed": billed,
				"not_billed": r2(value - billed) if man_day else None,
				"in_draft": r2(sum(flt(b.gross) for b in wbills if b.docstatus == 0)),
				"draft_bill": draft,
				"net_payable": r2(sum(flt(b.net_payable) for b in submitted)),
				"paid": r2(sum(p["paid"] for p in pay)),
				"outstanding": r2(sum(p["outstanding"] for p in pay)),
				"retention": r2(sum(flt(b.retention_amount) for b in submitted)),
				"bills": sorted(wbill_names),
				"unbilled_entries": sorted(
					{r.entry for r in upto if r.billable and not r.mb and r.work_order_line}
				)
				if man_day
				else [],
			}
		)
	return out


def _work_orders_in_scope(project=None, subcontractor=None, work_order=None):
	"""Work orders with manpower on the log, or paid per man-day; a project includes its sub-projects."""
	with_log = set(frappe.get_all(ENTRY, filters={"docstatus": 1}, pluck="work_order", distinct=True))
	filters = {"docstatus": ["<", 2]}
	if project:
		filters["project"] = ["in", project_scope(project)]
	if subcontractor:
		filters["subcontractor"] = subcontractor
	if work_order:
		filters["name"] = work_order
	wos = frappe.get_all(
		WORK_ORDER,
		filters=filters,
		fields=[
			"name",
			"subcontractor",
			"subcontractor_name",
			"project",
			"billing_basis",
			"delivery_type",
			"docstatus",
		],
	)
	return [w for w in wos if w.name in with_log or is_man_day(w)]


# A bill's money in the count's payload (permissions/subcontractor_bill): null, keys kept, for a reader
# without the bill's level-1 read (the Site Engineer), per work order, per line and per bill.
# Not yet billed is worth less billed, so it goes too.
_WO_BILL_MONEY = ("billed", "not_billed", "in_draft", "net_payable", "paid", "outstanding", "retention")
_BILL_MONEY = ("gross", "retention", "net", "paid", "outstanding")


def _bills_and_payments(work_orders, to_date=None, money=True):
	if not work_orders:
		return []
	filters = {"work_order": ["in", work_orders], "docstatus": ["<", 2]}
	if to_date:
		filters["date"] = ["<=", to_date]
	bills = frappe.get_all(
		BILL,
		filters=filters,
		fields=[
			"name",
			"ra_no",
			"date",
			"work_order",
			"subcontractor",
			"project",
			"docstatus",
			"gross",
			"retention_amount",
			"net_payable",
			"purchase_invoice",
			"manpower_from",
			"manpower_to",
		],
		order_by="date desc, name desc",
	)
	from buildsuite_core.api.subcontractor_bill import list_payments

	out = []
	for b in bills:
		if not money:
			out.append(
				{
					"name": b.name,
					"ra_no": b.ra_no,
					"date": str(b.date) if b.date else None,
					"work_order": b.work_order,
					"subcontractor": b.subcontractor,
					"project": b.project,
					"status": _state(b.docstatus),
					**dict.fromkeys(_BILL_MONEY),
					"payments": [],
					"period": {"from": str(b.manpower_from), "to": str(b.manpower_to)}
					if b.manpower_from and b.manpower_to
					else None,
				}
			)
			continue
		payable = b.docstatus == 1
		p = _bill_payment(b.name, b.purchase_invoice) if payable else {"paid": 0, "outstanding": 0}
		out.append(
			{
				"name": b.name,
				"ra_no": b.ra_no,
				"date": str(b.date) if b.date else None,
				"work_order": b.work_order,
				"subcontractor": b.subcontractor,
				"project": b.project,
				"status": _state(b.docstatus),
				"gross": flt(b.gross),
				"retention": flt(b.retention_amount),
				"net": flt(b.net_payable),
				"paid": flt(p["paid"]),
				"outstanding": flt(p["outstanding"]),
				"payments": list_payments(b.name) if payable else [],
				"period": {"from": str(b.manpower_from), "to": str(b.manpower_to)}
				if b.manpower_from and b.manpower_to
				else None,
			}
		)
	return out


def _check_period(from_date, to_date):
	"""A period runs from its From date to its To date: From after To is an empty period, so refuse it."""
	if from_date and to_date and str(from_date) > str(to_date):
		frappe.throw(_("The From date ({0}) is after the To date ({1}).").format(from_date, to_date))


@frappe.whitelist()
def labour_count(
	project: str | None = None,
	subcontractor: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
):
	"""The Subcontractor Labour Count, one row per subcontractor: man-days in the period, and to
	date what the man-day work is worth, billed, not yet billed, paid and still payable. Each row
	carries its work orders, and its bills with their payments (the drill-down)."""
	_require_report()
	from_date = from_date or None
	to_date = to_date or None
	_check_period(from_date, to_date)
	wos = _work_orders_in_scope(project or None, subcontractor or None)
	per_wo = _count_for_work_orders(wos, from_date, to_date)
	# What the man-days are worth is the work order's rates: null for the site team (the keys stay).
	rates_visible = can_read_rates()
	if not rates_visible:
		for w in per_wo:
			w.update({"value": None, "not_billed": None})
			for line in w["lines"]:
				# A line's billed is its billed man-days at the rate, so it goes with the rate.
				line.update({"rate": None, "value": None, "billed": None})
	# What is billed, paid and still payable is the bills' money: null for the Site Engineer.
	money = can_read_bill_money()
	if not money:
		for w in per_wo:
			w.update(dict.fromkeys(_WO_BILL_MONEY))
			for line in w["lines"]:
				line["billed"] = None
	bills = _bills_and_payments([w.name for w in wos], to_date, money)
	by_sub = {}
	for w in per_wo:
		by_sub.setdefault(w["subcontractor"], []).append(w)
	trades = (
		dict(
			frappe.get_all(
				"Supplier",
				filters={"name": ["in", list(by_sub)]},
				fields=["name", "custom_trade"],
				as_list=True,
			)
		)
		if by_sub
		else {}
	)
	rows = []
	for sub, ws in by_sub.items():
		md = [w for w in ws if w["man_day"]]
		wo_names = {w["work_order"] for w in ws}
		rows.append(
			{
				"subcontractor": sub,
				"name": ws[0]["subcontractor_name"] or sub,
				"trade": trades.get(sub) or "",
				"work_orders": ws,
				"bills": [b for b in bills if b["work_order"] in wo_names],
				"period_man_days": r2(sum(w["period_man_days"] for w in ws)),
				"days": len({d for w in ws for d in w["dates"]}),
				"value": r2(sum(w["value"] for w in md)) if md and rates_visible else None,
				"not_billed": r2(sum(w["not_billed"] for w in md))
				if md and rates_visible and money
				else None,
				**{
					key: r2(sum(w[key] for w in ws)) if money else None
					for key in ("billed", "paid", "outstanding", "retention", "in_draft")
				},
				"unbilled_days": sum(len(w["unbilled_entries"]) for w in ws),
				"has_man_day": bool(md),
			}
		)
	rows.sort(key=lambda r: (r["name"] or "").lower())
	return {
		"rows": rows,
		"can_bill": can_bill_from_manpower(),
		"subcontractors": sorted(
			({"value": r["subcontractor"], "label": r["name"]} for r in rows),
			key=lambda o: o["label"].lower(),
		),
	}


@frappe.whitelist()
def labour_count_filters():
	"""Projects holding subcontract work, with their parents (a project includes its sub-projects),
	and the subcontractors with manpower on the log."""
	_require_report()
	wo_projects = set(
		frappe.get_all(WORK_ORDER, filters={"docstatus": ["<", 2]}, pluck="project", distinct=True)
	)
	ids = set()
	for p in wo_projects:
		while p and p not in ids:
			ids.add(p)
			p = frappe.db.get_value("Project", p, "parent_project")
	info = {
		p.name: p
		for p in frappe.get_all(
			"Project",
			filters={"name": ["in", list(ids) or [""]]},
			fields=["name", "project_name", "parent_project"],
		)
	}

	def label(pid):
		p = info.get(pid)
		if not p:
			return pid
		parent = info.get(p.parent_project)
		return f"{parent.project_name} › {p.project_name}" if parent else p.project_name  # noqa: RUF001 -- the breadcrumb chevron the screens show

	subs = frappe.get_all(
		WORK_ORDER,
		filters={"name": ["in", [w.name for w in _work_orders_in_scope()] or [""]]},
		fields=["subcontractor", "subcontractor_name"],
		distinct=True,
	)
	return {
		"projects": sorted(({"value": p, "label": label(p)} for p in ids), key=lambda o: o["label"].lower()),
		"subcontractors": sorted(
			({"value": s.subcontractor, "label": s.subcontractor_name or s.subcontractor} for s in subs),
			key=lambda o: o["label"].lower(),
		),
	}


# --------------------------------------------------------------------------- #
# Bill straight from the count
# --------------------------------------------------------------------------- #
def can_bill_from_manpower() -> bool:
	"""Billing from the count makes, certifies and bills in one go, so only someone who could do
	each step by hand may: create + certify (write) a Measurement Book and create a bill."""
	return bool(
		frappe.has_permission(MEASUREMENT_BOOK, "create")
		and frappe.has_permission(MEASUREMENT_BOOK, "write")
		and frappe.has_permission(BILL, "create")
	)


def _blocker(wo):
	if not wo:
		return {"reason": _("Pick a work order.")}
	if not is_man_day(wo):
		return {
			"reason": _(
				"{0} is paid on {1}, so its rates are per unit of work, not per man-day. Bill it from a "
				"Measurement Book. To pay this subcontractor per man-day, the work order needs billing "
				"basis Man-day, with a man-day rate for each trade."
			).format(wo.name, _(billing_basis(wo))),
			"work_order": wo.name,
		}
	if not can_bill_from_manpower():
		return {
			"reason": _(
				"Only a PM, QS or admin can bill from the count: it certifies the measurement on the way."
			)
		}
	if wo.docstatus != 1:
		return {"reason": _("Submit the work order first."), "work_order": wo.name}
	draft = frappe.db.get_value(BILL, {"work_order": wo.name, "docstatus": 0}, "name")
	if draft:
		return {
			"reason": _(
				"{0} is still a draft on this work order. Submit or delete it first, so two bills can't claim the same days."
			).format(draft),
			"bill": draft,
		}
	return {"reason": ""}


@frappe.whitelist()
def bill_dialog_context(project: str | None = None, subcontractor: str | None = None):
	"""The Create bill dialog: every submitted work order that is Man-day or has manpower on the log
	(a project includes its sub-projects), with its basis."""
	_require_report()
	wos = [w for w in _work_orders_in_scope(project or None, subcontractor or None) if w.docstatus == 1]
	return {
		"work_orders": [
			{
				"name": w.name,
				"subcontractor": w.subcontractor,
				"subcontractor_name": w.subcontractor_name,
				"project": w.project,
				"basis": billing_basis(w),
				"delivery_type": w.delivery_type,
			}
			for w in wos
		],
	}


def _unmeasured_days(wo, lines):
	rates = {line.name: flt(line.rate) for line in lines}
	days = {}
	for r in manpower_log(work_order=wo.name, billable_only=True):
		if r.mb or not r.work_order_line:
			continue
		d = days.setdefault(
			r.entry,
			{"entry": r.entry, "date": r.date, "shift": r.shift, "people": 0, "man_days": 0.0, "value": 0.0},
		)
		d["people"] += cint(r.headcount)
		d["man_days"] += r.man_days
		d["value"] += r.man_days * rates.get(r.work_order_line, 0)
	return sorted(
		({**d, "man_days": r2(d["man_days"]), "value": r2(d["value"])} for d in days.values()),
		key=lambda d: (d["date"], d["entry"]),
	)


def _preview(wo, lines, entries):
	"""What a bill raised from these entries would carry: per line, the man-days from them PLUS
	anything already certified but not billed (a bill always takes all of it, so say so)."""
	from buildsuite_core.api.subcontract import get_wo_measurements

	pick = set(entries)
	rows = [
		r
		for r in manpower_log(work_order=wo.name, billable_only=True)
		if r.entry in pick and not r.mb and r.work_order_line
	]
	measured = get_wo_measurements(wo.name).get("measured_by_line", {})
	previous = previously_billed_by_line(wo.name)
	retention_pct = flt(wo.retention_percent)
	out = []
	for line in lines:
		from_log = r2(sum(r.man_days for r in rows if r.work_order_line == line.name))
		carried = max(0.0, round(flt(measured.get(line.name)) - flt(previous.get(line.name)), 3))
		qty = round(from_log + carried, 3)
		if qty <= 0:
			continue
		out.append(
			{
				"line": line.name,
				"trade": _line_label(line),
				"rate": flt(line.rate),
				"from_log": from_log,
				"carried": carried,
				"qty": qty,
				"amount": r2(qty * flt(line.rate)),
			}
		)
	gross = r2(sum(x["amount"] for x in out))
	retention = r2(gross * retention_pct / 100)
	dates = sorted({r.date for r in rows})
	return {
		"lines": out,
		"gross": gross,
		"retention_percent": retention_pct,
		"retention": retention,
		"net": r2(gross - retention),
		"days": len(dates),
		"from": dates[0] if dates else None,
		"to": dates[-1] if dates else None,
		"man_days": r2(sum(r.man_days for r in rows)),
	}


@frappe.whitelist()
def bill_days(work_order: str, entries: str | None = None):
	"""For one work order in the dialog: what blocks a bill, the days not yet measured, and the
	preview for the ticked days (all of them when none are given)."""
	_require_report()
	wo = frappe.get_doc(WORK_ORDER, work_order)
	lines = _wo_lines(work_order)
	blocker = _blocker(wo)
	if not is_man_day(wo):
		return {"blocker": blocker, "days": [], "preview": None, "basis": billing_basis(wo)}
	days = _unmeasured_days(wo, lines)
	picked = frappe.parse_json(entries) if entries else [d["entry"] for d in days]
	preview = _preview(wo, lines, picked)
	if not can_read_rates():
		# The days' worth and the bill preview are the work order's rates: null for the site team.
		for d in days:
			d["value"] = None
		for line in preview["lines"]:
			line.update({"rate": None, "amount": None})
		preview.update({"gross": None, "retention": None, "net": None})
	return {
		"blocker": blocker,
		"basis": billing_basis(wo),
		"days": days,
		"preview": preview,
	}


@frappe.whitelist(methods=["POST"])
def create_bill_from_manpower(work_order: str, entries: str, date: str | None = None):
	"""A Draft bill straight from chosen manpower entries, in one go: a Measurement Book is made from
	them and certified in the user's name (the paper trail stays; billing is unchanged), then the
	bill is raised from certified measurement as always. All or nothing: the request rolls back if
	any step fails."""
	_require_report()
	wo = frappe.get_doc(WORK_ORDER, work_order)
	blocker = _blocker(wo)
	if blocker["reason"]:
		frappe.throw(blocker["reason"])
	picked = set(frappe.parse_json(entries) or [])
	lines = _wo_lines(work_order)
	proposal = _proposal(work_order, lines, entries=picked)
	if not proposal:
		frappe.throw(_("Pick at least one day that isn't in a Measurement Book yet."))
	dates = sorted({d for e in proposal for d in e["dates"]})
	mb = _make_book(
		wo,
		proposal,
		dates[-1],
		_("From the manpower count, {0} to {1}, billed in one step.").format(dates[0], dates[-1]),
	)
	mb.status = "Certified"
	mb.certified_by = frappe.session.user
	mb.save()

	bill = frappe.new_doc(BILL)
	bill.work_order = work_order
	bill.date = date or nowdate()
	bill.source_measurement_book = mb.name
	bill.manpower_from = dates[0]
	bill.manpower_to = dates[-1]
	bill.fetch_lines()
	if flt(bill.gross) <= 0:
		frappe.throw(_("The bill couldn't be raised, so nothing was changed."))
	bill.insert()
	return {"bill": bill.name, "measurement_book": mb.name}
