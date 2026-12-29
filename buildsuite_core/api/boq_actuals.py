# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BOQ actuals — the cost-code actuals log (BuildSuite Core · BOQ Actuals & Commitments).

Real spend reaches the BOQ through the cost code, never through a BOQ record id. Three rails
produce actual cost — Material Consumption (Stock Entry / Material Issue), Subcontractor Bill,
and Expense Entry — each carrying a cost code (a group like "D" or an item like "D.02", scoped
to the project). Which BOQ a code lands on is decided at read time by the Approved revision.

This module is the "actuals log" as a DERIVED GETTER (decision D4, kept as a getter until
volume demands a real DocType): every contribution is computed live from the submitted source
documents, never hand-edited. Because it reads only submitted docs, cancelling a source removes
its entries for free (R3), and actuals resolve identically in every revision (R8). The summary
here is the single calculation path behind the BOQ Actual column (R2), and the same entries feed
the per-code drill-down (R1).

Rails (all post on Submit, reverse on Cancel):
  Material Consumption   qty x valuation rate  (Stock Entry.total_outgoing_value)  -> "Material"
  Subcontractor Bill     this-period amount    (Subcontractor Bill Line)           -> "Subcontract"
  Expense Entry          expense amount        (Expense Entry Table)               -> "Overhead"
  Journal Entry          line debit            (Journal Entry Account.debit)        -> "Overhead"
  Machinery Usage        qty x rate + fuel     (Machinery Usage)                    -> "Plant"
  Labour Attendance      daily wage            (Labour Attendance Register)         -> "Labour"
  Overtime Attendance    hours x overtime rate (Overtime Attendance Register)       -> "Labour"
  The two attendance rails read the registers a submitted Field Attendance creates, not the sheet;
  cancelling the sheet cancels them. A register with no cost code does not post.

Cost is recognised at consumption, not at purchase — a Purchase Receipt increases stock but
does not touch BOQ actual. (A project may book material on the supplier's bill instead; the bill then
makes the Material Issue, so the rail is the same. See utils.expense_booking.) The Subcontractor Work Order (Committed) is a separate promise and
lives in its own column (see subcontract.committed_by_cost_code), not here.
"""

import frappe
from frappe.utils import flt


def _material_entries(project):
	"""Submitted Material Issues (Stock Entry) charged to a cost code. The code lives on the
	Stock Entry header (one code per issue); the amount is the issue's outgoing value.

	A project that books material on the supplier's bill (utils.expense_booking) also has receipts that
	take booked cost back, when material moved to another project or was returned: those count
	negative. An ordinary Material Receipt is stock coming in and is not a cost."""
	out = []
	coded = {
		"project": project,
		"docstatus": 1,
		"custom_cost_code_type": ["in", ["Group", "Item"]],
	}
	rows = frappe.get_all(
		"Stock Entry",
		filters={**coded, "purpose": "Material Issue"},
		fields=[
			"name",
			"posting_date",
			"total_outgoing_value as amount",
			"custom_cost_code_type",
			"custom_cost_code_group",
			"custom_cost_code_item",
			"custom_cost_code_label",
		],
	)
	taken_back = frappe.get_all(
		"Stock Entry",
		filters={**coded, "purpose": "Material Receipt"},
		or_filters={"custom_source_bill": ["is", "set"], "custom_source_entry": ["is", "set"]},
		fields=[
			"name",
			"posting_date",
			"total_incoming_value as amount",
			"custom_cost_code_type",
			"custom_cost_code_group",
			"custom_cost_code_item",
			"custom_cost_code_label",
		],
	)
	for r in taken_back:
		r.amount = -flt(r.amount)
	rows += taken_back
	for r in rows:
		if not (r.custom_cost_code_group or r.custom_cost_code_item):
			continue
		out.append(
			{
				"cost_code_type": r.custom_cost_code_type,
				"group_code": r.custom_cost_code_group or "",
				"item_code": r.custom_cost_code_item or "",
				"cost_type": "Material",
				"amount": flt(r.amount),
				"source_doctype": "Stock Entry",
				"source_name": r.name,
				"source_line": None,
				"party": None,
				"date": str(r.posting_date) if r.posting_date else None,
				"label": r.custom_cost_code_label or "",
			}
		)
	return out


def _subcontract_entries(project):
	"""Submitted Subcontractor Bill lines — this-period certified amount, by cost code."""
	bills = {
		b.name: b
		for b in frappe.get_all(
			"Subcontractor Bill",
			filters={"project": project, "docstatus": 1},
			fields=["name", "date", "subcontractor_name", "ra_no"],
		)
	}
	if not bills:
		return []
	out = []
	for l in frappe.get_all(
		"Subcontractor Bill Line",
		filters={"parent": ["in", list(bills)]},
		fields=[
			"name",
			"parent",
			"cost_code_type",
			"cost_code_group",
			"cost_code_item",
			"cost_code_label",
			"this_period_amount",
		],
	):
		if not (l.cost_code_group or l.cost_code_item) or flt(l.this_period_amount) == 0:
			continue
		b = bills[l.parent]
		out.append(
			{
				"cost_code_type": l.cost_code_type,
				"group_code": l.cost_code_group or "",
				"item_code": l.cost_code_item or "",
				"cost_type": "Subcontract",
				"amount": flt(l.this_period_amount),
				"source_doctype": "Subcontractor Bill",
				"source_name": l.parent,
				"source_line": l.name,
				"party": b.subcontractor_name,
				"date": str(b.date) if b.date else None,
				"label": l.cost_code_label or (f"Bill {b.ra_no}" if b.ra_no else ""),
			}
		)
	return out


def _expense_entries(project):
	"""Submitted Expense Entry lines charged to a cost code — informal direct cost."""
	heads = {
		e.name: e
		for e in frappe.get_all(
			"Expense Entry",
			filters={"project": project, "docstatus": 1},
			fields=["name", "date"],
		)
	}
	if not heads:
		return []
	out = []
	for r in frappe.get_all(
		"Expense Entry Table",
		filters={"parent": ["in", list(heads)]},
		fields=[
			"name",
			"parent",
			"cost_code_type",
			"cost_code_group",
			"cost_code_item",
			"cost_code_label",
			"amount",
			"expense_account_name",
			"description",
		],
	):
		if not (r.cost_code_group or r.cost_code_item) or flt(r.amount) == 0:
			continue
		e = heads[r.parent]
		out.append(
			{
				"cost_code_type": r.cost_code_type,
				"group_code": r.cost_code_group or "",
				"item_code": r.cost_code_item or "",
				"cost_type": "Overhead",
				"amount": flt(r.amount),
				"source_doctype": "Expense Entry",
				"source_name": r.parent,
				"source_line": r.name,
				"party": r.expense_account_name or None,
				"date": str(e.date) if e.date else None,
				"label": r.cost_code_label or r.description or "",
			}
		)
	return out


def _journal_entries(project):
	"""Submitted Journal Entry (JV) expense lines charged to a cost code — direct GL spend booked
	by a Journal Voucher. The line's DEBIT is the expense; the cost code + project live on the
	Journal Entry Account row (a credit leg carries no debit, so it self-excludes). Child-row
	docstatus mirrors the parent, so filtering docstatus=1 selects lines of submitted JEs."""
	rows = frappe.get_all(
		"Journal Entry Account",
		filters={
			"project": project,
			"docstatus": 1,
			"custom_cost_code_type": ["in", ["Group", "Item"]],
		},
		fields=[
			"name",
			"parent",
			"account",
			"debit_in_account_currency",
			"custom_cost_code_type",
			"custom_cost_code_group",
			"custom_cost_code_item",
			"custom_cost_code_label",
			"user_remark",
		],
	)
	if not rows:
		return []
	parents = {
		je.name: je
		for je in frappe.get_all(
			"Journal Entry",
			filters={"name": ["in", list({r.parent for r in rows})]},
			fields=["name", "posting_date"],
		)
	}
	out = []
	for r in rows:
		amount = flt(r.debit_in_account_currency)
		if not (r.custom_cost_code_group or r.custom_cost_code_item) or amount == 0:
			continue
		je = parents.get(r.parent)
		out.append(
			{
				"cost_code_type": r.custom_cost_code_type,
				"group_code": r.custom_cost_code_group or "",
				"item_code": r.custom_cost_code_item or "",
				"cost_type": "Overhead",
				"amount": amount,
				"source_doctype": "Journal Entry",
				"source_name": r.parent,
				"source_line": r.name,
				"party": r.account or None,
				"date": str(je.posting_date) if je and je.posting_date else None,
				"label": r.custom_cost_code_label or r.user_remark or "",
			}
		)
	return out


def _machinery_entries(project):
	"""Submitted Machinery Usage logs charged to a cost code: quantity x rate + fuel. A Draft
	does not count; cancelling a submitted log removes it."""
	filters = {"project": project, "docstatus": 1, "cost_code_type": ["in", ["Group", "Item"]]}
	rows = frappe.get_all(
		"Machinery Usage",
		filters=filters,
		fields=[
			"name",
			"machine",
			"date",
			"quantity",
			"unit",
			"rate",
			"fuel_cost",
			"cost_code_type",
			"cost_code_group",
			"cost_code_item",
			"cost_code_label",
		],
	)
	machine_names = {
		m.name: m.machinery_name
		for m in frappe.get_all(
			"Machinery",
			filters={"name": ["in", list({r.machine for r in rows})]},
			fields=["name", "machinery_name"],
		)
	}
	out = []
	for r in rows:
		amount = flt(r.quantity) * flt(r.rate) + flt(r.fuel_cost)
		if not (r.cost_code_group or r.cost_code_item) or amount == 0:
			continue
		out.append(
			{
				"cost_code_type": r.cost_code_type,
				"group_code": r.cost_code_group or "",
				"item_code": r.cost_code_item or "",
				"cost_type": "Plant",
				"amount": amount,
				"source_doctype": "Machinery Usage",
				"source_name": r.name,
				"source_line": r.name,
				"party": machine_names.get(r.machine) or r.machine,
				"date": str(r.date) if r.date else None,
				"label": r.cost_code_label or "",
				"machine": r.machine,
				"machine_name": machine_names.get(r.machine) or r.machine,
				"quantity": flt(r.quantity),
				"unit": r.unit,
				"rate": flt(r.rate),
				"fuel": flt(r.fuel_cost),
			}
		)
	return out


def _labour_entries(project):
	"""Submitted labour charged to a cost code, from the one reader of the labour registers
	(utils.labour_cost): attendance rows (Field Attendance sheets) and timesheet rows, each counted
	once. A row's cost code is its own, else its sheet's; rows with none, or no cost, do not post."""
	from buildsuite_core.utils.labour_cost import cost_of, labour_cost_rows

	out = []
	for r in labour_cost_rows({"project": project}):
		code = r["cost_code"]
		amount = cost_of(r)
		if not code or amount == 0:
			continue
		is_overtime = r["doctype"] == "Overtime Attendance Register"
		hours = r["ot_hours"] if is_overtime else r["regular_hours"]
		# Attendance counts in days (a Half Day is half); a timesheet counts in hours.
		in_days = r["source"] == "Attendance" and not is_overtime
		out.append(
			{
				"cost_code_type": (code["type"] or "").title(),
				"group_code": code["group_code"],
				"item_code": code["item_code"] or "",
				"cost_type": "Labour",
				"amount": amount,
				"source_doctype": r["doctype"],
				"source_name": r["name"],
				"source_line": r["name"],
				"party": r["employee_name"],
				"date": str(r["date"]) if r["date"] else None,
				"label": code["label"],
				"employee": r["employee"],
				"employee_name": r["employee_name"],
				"field_attendance": r["field_attendance"],
				"timesheet": r["timesheet"],
				"source": r["source"],
				"kind": "Overtime" if is_overtime else r["status"],
				"quantity": (1 if r["status"] == "Full Day" else 0.5 if r["status"] == "Half Day" else 0)
				if in_days
				else hours,
				"unit": "day" if in_days else "h",
				"rate": amount / hours if hours else 0,
			}
		)
	return out


def _actual_entries(project):
	"""The full actuals log for a project — one line per contributing source line, across all
	rails. Derived live from submitted documents (never stored). This is the single source
	the summary and the drill-down both read, so they can never disagree (R2)."""
	if not project:
		return []
	return (
		_material_entries(project)
		+ _subcontract_entries(project)
		+ _expense_entries(project)
		+ _journal_entries(project)
		+ _machinery_entries(project)
		+ _labour_entries(project)
	)


# The cost types a group row reports, in display order. A type with no source shows "— pending",
# never 0 — a zero claims there was nothing; an em-dash is the truth about our data.
COST_TYPES = ("Material", "Labour", "Plant", "Subcontract", "Overhead")


@frappe.whitelist()
def get_actuals_log(
	project: str,
	cost_type: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	source_doctype: str | None = None,
):
	"""The actuals log, optionally filtered by cost type / date range / source doctype (R4).
	Also the data source for cost-vs-budget."""
	entries = _actual_entries(project)
	if cost_type:
		entries = [e for e in entries if e["cost_type"] == cost_type]
	if source_doctype:
		entries = [e for e in entries if e["source_doctype"] == source_doctype]
	if from_date:
		entries = [e for e in entries if (e["date"] or "") >= from_date]
	if to_date:
		entries = [e for e in entries if (e["date"] or "") <= to_date]
	entries.sort(key=lambda e: (e["group_code"], e["item_code"], e["date"] or ""))
	return entries


@frappe.whitelist()
def get_actuals_summary(project: str):
	"""Per-code actual for the BOQ, plus the coverage split. An item-coded line credits its item
	AND its parent group (roll up, never down); group totals reconcile identically whether the
	lines beneath were coded fine or coarse. Returns:

	  by_group[code] = {actual, by_cost_type{}, item_coded, group_coded, items[]}
	  by_item[code]  = {actual, by_cost_type{}}

	`item_coded` vs `group_coded` drives the reader's coverage line ("₹X of ₹Y tracked at item
	level"). The frontend reads Actual from here — one calculation path, not two (R2). See
	utils.cost_position.actual_by_code."""
	from buildsuite_core.utils.cost_position import actual_by_code

	return actual_by_code(project)


@frappe.whitelist()
def get_actuals_totals(projects: str | list):
	"""Total actual cost per project — the cost-code actuals log summed per project, for the BOQ
	list's Actual column. Takes a JSON list (or comma string) of project ids and returns
	{project: total} in ONE call, so the list doesn't fire a summary request per BOQ. Same
	calculation path as get_actuals_summary, so the list figure reconciles with the BOQ page (R2)."""
	if isinstance(projects, str):
		projects = frappe.parse_json(projects) if projects.strip().startswith("[") else projects.split(",")
	return {
		p: sum(flt(e["amount"]) for e in _actual_entries(p))
		for p in {str(x).strip() for x in (projects or []) if str(x).strip()}
	}


@frappe.whitelist()
def get_actuals_for_code(project: str, group_code: str | None = None, item_code: str | None = None):
	"""The contributing entries behind one code, for the drill-down (R1). An item code returns
	only its own lines; a group code rolls up every line carrying that group (both group-coded
	and item-coded), never splitting a group-coded total down to items by guesswork."""
	entries = _actual_entries(project)
	if item_code:
		sel = [e for e in entries if e["item_code"] == item_code]
	elif group_code:
		sel = [e for e in entries if e["group_code"] == group_code]
	else:
		sel = []
	sel.sort(key=lambda e: (e["cost_type"], e["date"] or "", e["source_name"]))
	return {"entries": sel, "total": sum(flt(e["amount"]) for e in sel)}
