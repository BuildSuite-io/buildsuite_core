# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Claims to the client (the Client Bill DocType; prototype S529, S530): the rules, in one place.

A claim is cumulative. Each line says how much is done to date, and the period is that less what the
client has already CERTIFIED, never less what was merely claimed, so work the client cut last time
is claimed again. Lines are matched by code: a BOQ revision gives them new ids.

How much is done comes from certified measurement where there is any in the line's own unit, and from
the linked task's progress otherwise, so a job with no measurement book can still be claimed.

What a line is sold at (``price_source``):

- ``Certified Before``: already certified at this rate, so it does not move;
- ``Offer``: the won quotation or tender prices it;
- ``Margin``: the estimate's rate (our cost) plus a margin, the line's own or the claim's overall
  one. Never the estimate's rate alone: that is cost.

Cost and margin are ours: they are not on the print."""

import frappe
from frappe.utils import cint, flt

from buildsuite_core.utils.progress_measure import measure_from_boq_line, qty_done
from buildsuite_core.utils.won_offer import QUOTATION, TENDER

BILL = "Client Bill"
SETTINGS = "BuildSuite Core Settings"
LABELS = ("Progress Claim", "RA Bill", "Payment Application")
OPEN = ("Draft", "Submitted")
QTY_PRECISION = 6  # a third of a lump sum must not lose money to rounding
TOLERANCE = 1e-6


def claim_label() -> str:
	"""What the site calls the document. The DocType stays Client Bill."""
	label = frappe.db.get_single_value(SETTINGS, "client_claim_label")
	return label if label in LABELS else LABELS[0]


def key_of(code) -> str:
	return (code or "").strip().lower()


def clean_margin(value) -> float:
	return min(max(flt(value, 2), 0), 1000)


def sheet_row_qty(row) -> float:
	"""One row of a measurement sheet: a blank dimension counts as 1, a deduction is negative."""
	qty = 1.0
	for field in ("nos", "length", "breadth", "depth"):
		value = row.get(field)
		qty *= 1 if value in (None, "") else flt(value)
	return flt(-qty if cint(row.get("is_deduction")) else qty, 3)


# --- what a claim is made of --------------------------------------------------------------------


def approved_boq(project):
	return frappe.db.get_value("BOQ", {"project": project, "status": "Approved"}, "name")


def boq_items(boq) -> dict:
	"""{key: item} of a BOQ's lines, in the order they read, each with its group's code."""
	if not boq:
		return {}
	groups = {
		g.name: (i, g.code)
		for i, g in enumerate(
			frappe.get_all(
				"BOQ Group",
				filters={"boq": boq},
				fields=["name", "code"],
				order_by="idx_order asc, creation asc",
			)
		)
	}
	rows = frappe.get_all(
		"BOQ Item",
		filters={"boq": boq},
		fields=["name", "code", "description", "unit", "planned_qty", "rate", "task", "boq_group"],
		order_by="idx asc, creation asc",
	)
	rows.sort(key=lambda r: groups.get(r.boq_group, (len(groups), ""))[0])
	for r in rows:
		r.group_code = groups.get(r.boq_group, (0, ""))[1]
	return {key_of(r.code) or r.name.lower(): r for r in rows}


def quantities_done(project, items) -> dict:
	"""{key: (quantity, "Measurement" | "Task progress")} for the lines something says so about."""
	measured = {}
	for e in frappe.get_all(
		"Measurement Book Entry",
		filters={
			"parenttype": "Measurement Book",
			"parent": (
				"in",
				frappe.get_all(
					"Measurement Book", filters={"project": project, "status": "Certified"}, pluck="name"
				)
				or [""],
			),
		},
		fields=["cost_code_item", "work_order_line", "uom", "quantity", "is_deduction"],
	):
		key = key_of(e.cost_code_item)
		item = items.get(key)
		# Another unit (the men of a man-day order) measures something else than this line.
		if item and key_of(e.uom) == key_of(item.unit):
			measured[key] = measured.get(key, 0) + (-1 if e.is_deduction else 1) * flt(e.quantity)

	tasks = {
		t.name: t
		for t in frappe.get_all(
			"Task",
			filters={"name": ("in", [i.task for i in items.values() if i.task] or [""])},
			fields=["name", "progress", "progress_uom", "progress_total_qty"],
		)
	}
	out = {}
	for key, item in items.items():
		if key in measured:
			out[key] = (flt(measured[key], QTY_PRECISION), "Measurement")
		elif item.task in tasks:
			task = tasks[item.task]
			same = key_of(task.progress_uom) == key_of(item.unit) and flt(task.progress_total_qty) == flt(
				item.planned_qty
			)
			# A task measured in this line's own unit and quantity knows the exact figure.
			qty = qty_done(task.name) if same else flt(task.progress) / 100 * flt(item.planned_qty)
			out[key] = (flt(qty, QTY_PRECISION), "Task progress")
	return out


def certified_before(project, claim_no=None) -> dict:
	"""{key: {qty, rate}} the client has certified to date, before claim ``claim_no``."""
	filters = {"project": project, "status": "Certified"}
	if claim_no:
		filters["claim_no"] = ("<", claim_no)
	out = {}
	for bill in frappe.get_all(BILL, filters=filters, pluck="name", order_by="claim_no asc"):
		for line in frappe.get_all(
			"Client Bill Line",
			filters={"parenttype": BILL, "parent": bill},
			fields=["code", "certified_qty_to_date", "rate"],
		):
			out[key_of(line.code)] = {"qty": flt(line.certified_qty_to_date), "rate": flt(line.rate)}
	return out


# --- what a line is sold at ---------------------------------------------------------------------


def won_offers(project, boq) -> list:
	"""The won quotations and tenders behind a project: its contract first, then others on it, then
	those priced from its estimate that were never linked."""
	contract = frappe.db.get_value("Project", project, "custom_contract_document")
	lineage = frappe.get_all("BOQ", filters={"project": project}, pluck="name") or [""]
	rows = []
	for doctype, won in (
		(QUOTATION, {"docstatus": 1, "accepted_on": ("is", "set")}),
		(TENDER, {"status": "Awarded"}),
	):
		for r in frappe.get_all(
			doctype,
			filters=won,
			or_filters=[["project", "=", project], ["source_boq", "in", lineage]],
			fields=["name", "project", "source_boq"],
			order_by="creation asc",
		):
			if r.project in (None, "", project):
				rows.append((r.name != contract, r.source_boq not in lineage, not r.project, doctype, r.name))
	return [(r[3], r[4]) for r in sorted(rows)]


def offer_prices(project, boq, items) -> dict:
	"""{key: {rate, doctype, name}} for the lines a won offer prices, before tax. An offer made line
	by line is read directly; one made per group is a lump for the group, so each of its lines takes
	the group's mark-up."""
	out = {}
	for doctype, name in won_offers(project, boq):
		for line in _offer_lines(doctype, name):
			price = {"doctype": doctype, "name": name}
			group = line.source_ref and frappe.db.get_value(
				"BOQ Group", line.source_ref, ["name", "code"], as_dict=True
			)
			if not group:
				if key_of(line.code) in items:
					out.setdefault(key_of(line.code), {**price, "rate": flt(line.rate, 2)})
				continue
			cost = sum(
				flt(a)
				for a in frappe.get_all("BOQ Item", filters={"boq_group": group.name}, pluck="planned_amount")
			)
			if cost <= 0:
				continue
			for key, item in items.items():
				if key_of(item.group_code) == key_of(group.code):
					rate = flt(flt(item.rate) * flt(line.amount) / cost, 2)
					out.setdefault(key, {**price, "rate": rate})
	return out


def _offer_lines(doctype, name) -> list:
	if doctype == QUOTATION:
		return frappe.get_all(
			"Quotation Item",
			filters={"parent": name, "source": "BOQ"},
			fields=["code", "source_ref", "base_net_rate as rate", "base_net_amount as amount"],
			order_by="idx asc",
		)
	return frappe.get_all(
		"BuildSuite Tenders Items",
		filters={"parent": name, "source": "BOQ"},
		fields=["code", "source_ref", "sell_rate as rate", "amount"],
		order_by="idx asc",
	)


def starting_margin(project, boq) -> float:
	"""The overall margin the next claim starts with: the last claim's, else the estimate's."""
	last = frappe.get_all(
		BILL, filters={"project": project}, pluck="margin_percent", order_by="claim_no desc", limit=1
	)
	return clean_margin(last[0] if last else frappe.db.get_value("BOQ", boq, "margin_rate"))


def set_price(line, overall, before, offer):
	"""Where ``line``'s rate comes from, and the rate itself."""
	line.offer_type = line.offer = None
	if before:
		line.price_source, line.rate = "Certified Before", before["rate"]
	elif offer:
		line.price_source, line.rate = "Offer", offer["rate"]
		line.offer_type, line.offer = offer["doctype"], offer["name"]
	else:
		line.price_source = "Margin"
		margin = flt(line.margin_percent) if cint(line.own_margin) else flt(overall)
		if flt(line.cost_rate) > 0:
			line.rate = flt(flt(line.cost_rate) * (1 + margin / 100), 2)
		else:
			line.rate = max(flt(line.rate, 2), 0)  # nothing to add a margin to: the typed rate stands
	if line.price_source != "Margin":
		line.own_margin = line.margin_percent = 0


def new_line(key, item, done, before) -> dict:
	"""A claim line for a BOQ line, claimed at what is done to date."""
	qty = done.get(key, (0, None))[0]
	previous = before.get(key, {}).get("qty", 0)
	return {
		"code": item.code,
		"valuation": "Quantity" if measure_from_boq_line(item) else "Percent",
		"claimed_qty_to_date": max(qty, previous),
	}


def refresh_lines(bill):
	"""Bring a draft's lines in line with the BOQ, the progress and the prices. What the person
	decides is kept: the quantity to date, how it is shown, and margins."""
	bill.boq = approved_boq(bill.project) or bill.boq
	items = boq_items(bill.boq)
	done = quantities_done(bill.project, items)
	before = certified_before(bill.project, bill.claim_no)
	offers = offer_prices(bill.project, bill.boq, items)
	sheets = {}
	for row in bill.measurements:
		row.quantity = sheet_row_qty(row)
		sheets[key_of(row.code)] = sheets.get(key_of(row.code), 0) + row.quantity
	for line in bill.lines:
		key = key_of(line.code)
		item = items.get(key)
		if item:
			line.boq_item, line.description, line.uom = item.name, item.description, item.unit
			line.contract_qty, line.cost_rate = flt(item.planned_qty), flt(item.rate)
		line.measured_qty_to_date, line.progress_source = done.get(key, (0, None))
		line.previous_qty = before.get(key, {}).get("qty", 0)
		if key in sheets:
			line.claimed_qty_to_date = sheets[key]
		line.claimed_qty_to_date = max(flt(line.claimed_qty_to_date, QTY_PRECISION), 0)
		set_price(line, bill.margin_percent, before.get(key), offers.get(key))
	order = {key: i for i, key in enumerate(items)}
	bill.lines.sort(key=lambda line: order.get(key_of(line.code), len(order)))
	for i, line in enumerate(bill.lines, 1):
		line.idx = i


def recompute(bill):
	"""Every derived figure on a claim. The one writer of them."""
	certified = bill.status == "Certified"
	for line in bill.lines:
		line.this_period_qty = flt(flt(line.claimed_qty_to_date) - flt(line.previous_qty), QTY_PRECISION)
		line.this_period_amount = flt(line.this_period_qty * flt(line.rate), 2)
		if not certified:
			line.certified_qty_to_date, line.reason = 0, None
		qty = flt(flt(line.certified_qty_to_date) - flt(line.previous_qty), QTY_PRECISION) if certified else 0
		line.certified_qty = qty
		line.certified_amount = flt(qty * flt(line.rate), 2)
	pct = flt(bill.retention_percent)
	# What the client pays as payment stages (an advance, say) is not paid again here.
	share = flt(bill.stage_share_percent)
	bill.gross = flt(sum(flt(line.this_period_amount) for line in bill.lines), 2)
	bill.retention_amount = flt(bill.gross * pct / 100, 2)
	bill.stage_deduction = flt(bill.gross * share / 100, 2)
	bill.net_claimable = flt(bill.gross - bill.stage_deduction - bill.retention_amount, 2)
	bill.certified_gross = flt(sum(flt(line.certified_amount) for line in bill.lines), 2)
	bill.certified_retention = flt(bill.certified_gross * pct / 100, 2)
	bill.certified_stage_deduction = flt(bill.certified_gross * share / 100, 2)
	bill.certified_net = flt(
		bill.certified_gross - bill.certified_stage_deduction - bill.certified_retention, 2
	)


# --- where a claim stands -----------------------------------------------------------------------


def invoices_of(names) -> dict:
	"""{claim: its live Sales Invoice}. A cancelled one does not count: the claim can be invoiced
	again."""
	if not names:
		return {}
	return {
		i.custom_client_bill: i
		for i in frappe.get_all(
			"Sales Invoice",
			filters={"custom_client_bill": ("in", list(names)), "docstatus": ("<", 2)},
			fields=[
				"name",
				"custom_client_bill",
				"docstatus",
				"grand_total",
				"rounded_total",
				"outstanding_amount",
			],
		)
	}


def invoice_total(invoice) -> float:
	"""What the client was asked to pay: rounded when the invoice is."""
	return flt(invoice.rounded_total) or flt(invoice.grand_total)


def claim_status(bill, invoice) -> str:
	"""Draft, Submitted and Certified are stored; the rest is read from the figures and the
	invoice."""
	if bill.status != "Certified":
		return bill.status
	if invoice:
		if not invoice.docstatus:
			return "Invoice Drafted"
		if flt(invoice.outstanding_amount) <= 0.01:
			return "Paid"
		if invoice_total(invoice) - flt(invoice.outstanding_amount) > 0.01:
			return "Partly Paid"
		return "Invoiced"
	return "Partly Certified" if flt(bill.certified_gross) < flt(bill.gross) - 0.005 else "Certified"


def claim_value(bill) -> float:
	"""What a claim is worth today: what was certified, or what was claimed until then. A draft is
	worth nothing yet."""
	if bill.status == "Draft":
		return 0
	return flt(bill.certified_gross if bill.status == "Certified" else bill.gross)
