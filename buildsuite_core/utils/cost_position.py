# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A project's cost position by cost code: budget, committed and actual, and what is left.

  budget_by_code(project)     planned per BOQ group code, over every Approved BOQ;
  committed_by_code(project)  submitted Subcontractor Work Order lines plus submitted Purchase Order
                              lines, per group code (po_committed_by_code is the PO half);
  committed_by_item(project)  the same two sources, per BOQ item code;
  actual_by_code(project)     the actuals log (api.boq_actuals rails: material issues, subcontractor
                              bills, expenses, journal entries, machinery, labour) summed per group
                              and per item;
  code_balance(project, code) budget, committed, actual and available for one group code.

For one resource (a Construction Rate Master) on one BOQ line, as the approved estimate states it
today: allowed_qty, consumed_qty, frozen_rate, and approval_route for going over (nobody yet).

Every figure is for the one project (no sub-projects, no dates) and keyed by the stored code string.
These are unchecked reads: the whitelisted wrappers (api.subcontract.committed_by_cost_code,
committed_by_cost_item, api.boq_actuals.get_actuals_summary, api.cost_report) keep their own checks.

Not here, on purpose: the project dashboard's "committed" (work order totals of the project and its
sub-projects, open POs' grand totals), the procurement report's consumption_by_cost_code (list price
by label, every Material Issue type) and the labour cost summary's code buckets. They are other
measures, not other copies of these."""

import frappe
from frappe.utils import flt

from buildsuite_core.utils.boq_lookup import approved_boq, approved_boqs

WORK_ORDER = "Subcontractor Work Order"
PURCHASE_ORDER = "Purchase Order"


def budget_by_code(project, boqs: list | None = None) -> dict:
	"""Planned per BOQ group code over every Approved BOQ of the project (boqs: their names, when
	the caller has them): {code: {"name": group name, "planned": sum of BOQ Item.planned_amount
	(before margin and tax), "heads": {cost_head: planned}}}. Codes are stable across revisions, so
	two Approved BOQs sharing a code add up. Groups with a blank code are left out."""
	if boqs is None:
		boqs = approved_boqs(project)
	if not boqs:
		return {}
	groups = frappe.get_all(
		"BOQ Group",
		filters={"boq": ["in", boqs]},
		fields=["name", "code", "group_name"],
	)
	items = frappe.get_all(
		"BOQ Item",
		filters={"boq": ["in", boqs]},
		fields=["boq_group", "planned_amount", "cost_head"],
	)
	items_by_group = {}
	for it in items:
		items_by_group.setdefault(it.boq_group, []).append(it)

	agg = {}  # code -> {name, planned, heads{cost_head: planned}}
	for g in groups:
		code = g.code or ""
		if not code:
			continue
		bucket = agg.setdefault(code, {"name": g.group_name, "planned": 0.0, "heads": {}})
		for it in items_by_group.get(g.name, []):
			amt = flt(it.planned_amount)
			bucket["planned"] += amt
			if it.cost_head:
				bucket["heads"][it.cost_head] = bucket["heads"].get(it.cost_head, 0) + amt
	return agg


def committed_by_code(project) -> dict:
	"""Submitted commitment per cost-code group: Subcontractor Work Order line `amount` (no tax) plus
	po_committed_by_code. Only submitted (docstatus 1) orders count. Lines with no group are left
	out, an item-only line included. {} for no project."""
	if not project:
		return {}
	out = {}
	wos = frappe.get_all(
		WORK_ORDER,
		filters={"project": project, "docstatus": 1},
		pluck="name",
	)
	if wos:
		rows = frappe.get_all(
			"Subcontractor Work Order Line",
			filters={"parent": ["in", wos]},
			fields=["cost_code_group", "amount"],
		)
		for r in rows:
			code = r.cost_code_group or ""
			if not code:
				continue
			out[code] = out.get(code, 0) + (r.amount or 0)

	# Purchase Orders commit against the same BOQ groups (S384); fold their submitted lines in.
	for code, amount in (po_committed_by_code(project) or {}).items():
		out[code] = out.get(code, 0) + amount
	return out


def po_committed_by_code(project) -> dict:
	"""Submitted Purchase Order line `amount` per cost-code group: transaction currency, before tax
	and header discount, any PO status, however much is received. POs are single company currency
	(conversion 1), so the line amount is already in company currency. Lines with no group are left
	out (api.procurement_docs.po_uncoded_committed reports them)."""
	if not project:
		return {}
	pos = frappe.get_all(
		PURCHASE_ORDER,
		filters={"project": project, "docstatus": 1},
		pluck="name",
	)
	if not pos:
		return {}
	rows = frappe.get_all(
		"Purchase Order Item",
		filters={"parent": ["in", pos]},
		fields=["custom_cost_code_group", "amount"],
	)
	out = {}
	for r in rows:
		code = r.custom_cost_code_group or ""
		if not code:
			continue
		out[code] = out.get(code, 0) + (r.amount or 0)
	return out


def committed_by_item(project) -> dict:
	"""Submitted commitment per BOQ item code: the same two sources as committed_by_code, counting
	only lines coded to an item; a line coded to the group alone stays in the group figure."""
	if not project:
		return {}
	out = {}
	sources = (
		(WORK_ORDER, "Subcontractor Work Order Line", "cost_code_item"),
		(PURCHASE_ORDER, "Purchase Order Item", "custom_cost_code_item"),
	)
	for parent_doctype, line_doctype, item_field in sources:
		parents = frappe.get_all(parent_doctype, filters={"project": project, "docstatus": 1}, pluck="name")
		if not parents:
			continue
		for r in frappe.get_all(
			line_doctype,
			filters={"parent": ["in", parents], item_field: ["is", "set"]},
			fields=[item_field, "amount"],
		):
			code = r.get(item_field)
			out[code] = out.get(code, 0) + flt(r.amount)
	return out


def actual_by_code(project) -> dict:
	"""Actual cost per code from the actuals log (api.boq_actuals). An item-coded line credits its
	item AND its group (roll up, never down). Returns

	  by_group[code] = {actual, by_cost_type{}, item_coded, group_coded, items[]}
	  by_item[code]  = {actual, by_cost_type{}}
	  total          = every entry, including item-only lines that reach no group."""
	from buildsuite_core.api.boq_actuals import _actual_entries

	entries = _actual_entries(project)
	by_group = {}
	by_item = {}
	for e in entries:
		amt = flt(e["amount"])
		is_item = e["cost_code_type"] == "Item" and e["item_code"]
		if e["group_code"]:
			g = by_group.setdefault(
				e["group_code"],
				{"actual": 0, "by_cost_type": {}, "item_coded": 0, "group_coded": 0, "items": set()},
			)
			g["actual"] += amt
			g["by_cost_type"][e["cost_type"]] = g["by_cost_type"].get(e["cost_type"], 0) + amt
			if is_item:
				g["item_coded"] += amt
				g["items"].add(e["item_code"])
			else:
				g["group_coded"] += amt
		if is_item:
			it = by_item.setdefault(e["item_code"], {"actual": 0, "by_cost_type": {}})
			it["actual"] += amt
			it["by_cost_type"][e["cost_type"]] = it["by_cost_type"].get(e["cost_type"], 0) + amt
	for g in by_group.values():
		g["items"] = sorted(g["items"])
	return {
		"by_group": by_group,
		"by_item": by_item,
		"total": sum(flt(e["amount"]) for e in entries),
	}


def code_balance(project, code) -> dict:
	"""Budget, committed, actual and available for one BOQ group code of the project.

	available = budget - actual, the cost report's rule (its variance is actual - planned):
	committed is shown, not deducted, because a commitment becomes actual when it is billed or
	consumed and would otherwise count twice. A code on no Approved BOQ has a budget of 0."""
	budget = flt((budget_by_code(project).get(code) or {}).get("planned", 0))
	committed = flt(committed_by_code(project).get(code, 0))
	actual = flt((actual_by_code(project)["by_group"].get(code) or {}).get("actual", 0))
	return {"budget": budget, "committed": committed, "actual": actual, "available": budget - actual}


# ---------------------------------------------------------------------------------------------
# Quantity, rate and approval helpers for one resource on one BOQ line. They state today's
# meaning only; nothing calls them yet.
# ---------------------------------------------------------------------------------------------


def _approved_lines(project, boq_item) -> list:
	"""Names of the BOQ Item rows with code `boq_item` on the project's Approved BOQ with the highest
	revision ([] when there is none)."""
	boq = approved_boq(project)
	if not boq or not boq_item:
		return []
	return frappe.get_all("BOQ Item", filters={"boq": boq, "code": boq_item}, pluck="name")


def allowed_qty(project, boq_item, rate_master) -> float:
	"""How much of a resource (a Construction Rate Master) the approved estimate allows on one BOQ
	line: the sum of the Total Qty (BOQ Sub Item.qty) of the line's sub-items for that rate master,
	on the project's Approved BOQ with the highest revision (boq_lookup.approved_boq). boq_item is the
	line's code, which is stable across revisions.

	The Total Qty is what the BOQ stores today: coefficient x driving quantity, written when an
	assembly is exploded onto the line; a resource added to a line on its own stores none (0). It is
	not recomputed when the line's planned quantity changes. 0 when there is no Approved BOQ, no such
	line or no such resource on it."""
	lines = _approved_lines(project, boq_item)
	if not lines or not rate_master:
		return 0.0
	qtys = frappe.get_all(
		"BOQ Sub Item", filters={"boq_item": ["in", lines], "rate_master": rate_master}, pluck="qty"
	)
	return flt(sum(flt(q) for q in qtys))


def consumed_qty(project, boq_item, rate_master, exclude=None) -> float:
	"""How much of a resource has been consumed on one BOQ line: the stock quantity (Stock Entry
	Detail.transfer_qty, in the item's stock unit) of the items linked to that rate master
	(Item.custom_rate_master) on the project's submitted Material Issues whose header is coded to
	that line (custom_cost_code_item = boq_item, type Group or Item). These are the documents the BOQ
	Actual's material rail counts today (api.boq_actuals._material_entries); a draft or cancelled
	issue does not count. exclude: a Stock Entry name to leave out (the one being checked)."""
	if not (project and boq_item and rate_master):
		return 0.0
	from frappe.query_builder.functions import Sum

	entry = frappe.qb.DocType("Stock Entry")
	detail = frappe.qb.DocType("Stock Entry Detail")
	item = frappe.qb.DocType("Item")
	query = (
		frappe.qb.from_(detail)
		.join(entry)
		.on(entry.name == detail.parent)
		.join(item)
		.on(item.name == detail.item_code)
		.select(Sum(detail.transfer_qty))
		.where(detail.parenttype == "Stock Entry")
		.where(entry.project == project)
		.where(entry.docstatus == 1)
		.where(entry.purpose == "Material Issue")
		.where(entry.custom_cost_code_type.isin(["Group", "Item"]))
		.where(entry.custom_cost_code_item == boq_item)
		.where(item.custom_rate_master == rate_master)
	)
	if exclude:
		query = query.where(entry.name != exclude)
	return flt(query.run()[0][0])


def frozen_rate(project, boq_item, rate_master):
	"""The rate the approved estimate holds for a resource on one BOQ line: BOQ Sub Item.rate, the
	Rate Master's rate snapshotted when the sub-item was saved, on the project's Approved BOQ with
	the highest revision. A later change to the Rate Master does not move it. None when the approved
	estimate has no such sub-item; with several, the first created."""
	lines = _approved_lines(project, boq_item)
	if not lines or not rate_master:
		return None
	rates = frappe.get_all(
		"BOQ Sub Item",
		filters={"boq_item": ["in", lines], "rate_master": rate_master},
		pluck="rate",
		order_by="creation asc",
		limit=1,
	)
	return flt(rates[0]) if rates else None


def approval_route(doc, kind, excess_value):
	"""Who must approve a document that goes past the approved estimate (kind: "quantity" or "rate";
	excess_value: the money over the estimate). Today nobody: going over needs no extra approval, so
	this returns None. It is the one place a later approval rule plugs into."""
	return None
