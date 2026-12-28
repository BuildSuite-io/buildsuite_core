# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted endpoints for the Subcontractor Bill — the Vue front-end of the bill DocType.

Two modes: a Work Order bill (lines derived from certified Measurement Books) and a Direct
bill (free-text charge lines). Submit generates a linked Purchase Invoice; payment is a real
ERPNext Payment Entry against that PI. Taxes are country-agnostic (any Purchase Taxes and
Charges Template)."""

import frappe
from frappe import _
from frappe.utils import flt

from buildsuite_core.permissions.subcontractor_bill import (
	BILL_LINE,
	BILL_TAX,
	blank_bill_money,
	can_read_bill_money,
)
from buildsuite_core.permissions.work_order import can_read_rates
from buildsuite_core.sdk.custom_fields import apply_custom_fields, custom_field_values
from buildsuite_core.utils import cost_code
from buildsuite_core.utils.amend import amended_copy
from buildsuite_core.utils.payment_review import post_or_review, review_response

BILL = "Subcontractor Bill"
WORK_ORDER = "Subcontractor Work Order"
WO_LINE = "Subcontractor Work Order Line"


# --------------------------------------------------------------------------- #
# Serialisation
# --------------------------------------------------------------------------- #
def _effective_company(doc):
	"""The company the bill's accounting is anchored to — the project's company when there is
	a project (re-derived so a Draft saved before the anchoring fix still serves the right
	one for the Vue tax/account pickers), else the stored/default company."""
	if doc.project:
		return frappe.db.get_value("Project", doc.project, "company") or doc.company
	return doc.company


def _linked_advances_for_bill(doc):
	"""Advances adjusted against this bill — read through its generated Purchase Invoice, reusing
	the supplier-bill logic (the subcontractor is the PI's supplier)."""
	from buildsuite_core.api import supplier_bill as _sb

	if not doc.purchase_invoice or not frappe.db.exists("Purchase Invoice", doc.purchase_invoice):
		return []
	pi = frappe.get_doc("Purchase Invoice", doc.purchase_invoice)
	return _sb._linked_advances(pi)


def _serialize(doc):
	money = can_read_bill_money()
	advances = _linked_advances_for_bill(doc) if money else []
	adjusted = sum(a["allocated"] for a in advances) if money else None
	pay = _payment_summary(doc)
	wo_labels = (
		dict(
			frappe.get_all(
				WO_LINE,
				filters={"parent": doc.work_order, "parenttype": WORK_ORDER},
				fields=["name", "cost_code_label"],
				as_list=True,
			)
		)
		if doc.work_order and not doc.is_direct
		else {}
	)
	# Advance adjustment settles the payable but is not a cash payment — split it out of "Paid".
	pay["advance_adjusted"] = adjusted
	if doc.docstatus == 1 and money:
		pay["paid"] = max(flt(pay["paid"]) - adjusted, 0)
	if not money:
		# The bill's money is level 1 (permissions/subcontractor_bill): the Site Engineer gets the
		# payment state, not the amounts. Every key stays, null.
		pay.update({"invoiced": None, "paid": None, "outstanding": None})
	out = {
		**custom_field_values(doc),
		"name": doc.name,
		"is_direct": doc.is_direct,
		"advance_adjusted": adjusted,
		"advances": advances,
		"work_order": doc.work_order,
		"delivery_type": frappe.db.get_value(WORK_ORDER, doc.work_order, "delivery_type")
		if doc.work_order
		else None,
		"ra_no": doc.ra_no,
		"subcontractor": doc.subcontractor,
		"subcontractor_name": doc.subcontractor_name,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None,
		"company": _effective_company(doc),
		"date": str(doc.date) if doc.date else None,
		"supplier_invoice_no": doc.supplier_invoice_no,
		"supplier_invoice_date": str(doc.supplier_invoice_date) if doc.supplier_invoice_date else None,
		"bill_type": doc.bill_type,
		"retention_percent": doc.retention_percent,
		"status": doc.status,
		"docstatus": doc.docstatus,
		"taxes_and_charges": doc.taxes_and_charges,
		"tax_category": doc.tax_category,
		"apply_tds": doc.apply_tds,
		"tax_withholding_category": doc.tax_withholding_category,
		"tds_rate": doc.tds_rate,
		"additional_discount_on": doc.additional_discount_on,
		"additional_discount_percentage": doc.additional_discount_percentage,
		"discount_amount": doc.discount_amount,
		"advance_recovery": doc.advance_recovery,
		"expense_account": doc.expense_account,
		# Totals waterfall
		"gross": doc.gross,
		"taxable_value": doc.taxable_value,
		"total_taxes": doc.total_taxes,
		"grand_total": doc.grand_total,
		"tds_amount": doc.tds_amount,
		"retention_amount": doc.retention_amount,
		"invoice_value": doc.invoice_value,
		"net_payable": doc.net_payable,
		"purchase_invoice": doc.purchase_invoice,
		"amended_from": doc.amended_from,
		"lines": [
			{
				"name": r.name,
				"work_order_line": r.work_order_line,
				"scope": r.scope,
				"cost_code_type": r.cost_code_type,
				"cost_code_group": r.cost_code_group,
				"cost_code_item": r.cost_code_item,
				"cost_code_label": r.cost_code_label,
				# The Work Order line's own code (its Committed), shown when the bill's differs.
				"work_order_cost_code_label": wo_labels.get(r.work_order_line),
				"uom": r.uom,
				"rate": r.rate,
				"measured_qty_to_date": r.measured_qty_to_date,
				"previous_qty": r.previous_qty,
				"this_period_qty": r.this_period_qty,
				"this_period_amount": r.this_period_amount,
			}
			for r in doc.lines
		],
		"taxes": [
			{
				"name": t.name,
				"charge_type": t.charge_type,
				"account_head": t.account_head,
				"description": t.description,
				"rate": t.rate,
				"tax_amount": t.tax_amount,
			}
			for t in doc.taxes
		],
		"payment": pay,
		"actions": _available_actions(doc),
	}
	blank_bill_money(out, BILL, money)
	for line in out["lines"]:
		blank_bill_money(line, BILL_LINE, money)
	for tax in out["taxes"]:
		blank_bill_money(tax, BILL_TAX, money)
	return out


def _available_actions(doc):
	if doc.docstatus == 0:
		return ["edit", "submit", "delete"]
	if doc.docstatus == 1:
		acts = []
		if _payment_summary(doc)["outstanding"] > 0.01:
			acts.append("pay")
		acts.append("cancel")
		return acts
	return ["amend", "delete"]  # cancelled


def _invoiced_total(pi):
	"""What the invoice is owed. ERPNext measures its outstanding from the rounded total when the
	invoice rounds, so Paid must be measured from the same figure, not from the grand total (a
	bill of 4,987.50 invoiced as 4,988 would otherwise show Paid -0.50 before any payment)."""
	return flt(pi.rounded_total) or flt(pi.grand_total)


def _payment_summary(doc):
	"""Read payment state THROUGH the generated PI (the bill stores none of its own)."""
	if not doc.purchase_invoice or not frappe.db.exists("Purchase Invoice", doc.purchase_invoice):
		return {"invoiced": 0, "paid": 0, "outstanding": 0, "status": "Unpaid"}
	pi = frappe.db.get_value(
		"Purchase Invoice",
		doc.purchase_invoice,
		["grand_total", "rounded_total", "outstanding_amount", "status"],
		as_dict=True,
	)
	invoiced = _invoiced_total(pi)
	outstanding = flt(pi.outstanding_amount)
	paid = max(invoiced - outstanding, 0)
	if outstanding <= 0.01 and invoiced > 0:
		status = "Paid"
	elif paid > 0.01:
		status = "Partly Paid"
	else:
		status = "Unpaid"
	return {"invoiced": invoiced, "paid": paid, "outstanding": outstanding, "status": status}


def _require_bill_money():
	"""Refuse a reader without the bill's level-1 read (the Site Engineer): a bill's payments and
	advances are its money (permissions/subcontractor_bill)."""
	if not can_read_bill_money():
		frappe.throw(_("You don't have access to this bill's payments."), frappe.PermissionError)


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def get_bill(name: str):
	doc = frappe.get_doc(BILL, name)
	doc.check_permission("read")
	return _serialize(doc)


@frappe.whitelist()
def list_bills(project: str | None = None):
	"""Subcontractor Bills for the list — the workflow state (from docstatus) plus the derived
	payment status (Unpaid / Partly Paid / Paid) read through each bill's generated Purchase
	Invoice, so the list can show both badges."""
	from buildsuite_core.utils.project import company_scope

	PI = "Purchase Invoice"
	# Scope to the switcher's working company only when company awareness is enabled (else all).
	money = can_read_bill_money()
	filters = {}
	scope = company_scope()
	if scope:
		filters["company"] = scope
	if project:
		filters["project"] = project
	# Read as the user (frappe.get_list): a role with no bill read is refused, and the project scope
	# keeps the rest to the bills they may open.
	bills = frappe.get_list(
		BILL,
		filters=filters,
		fields=[
			"name",
			"ra_no",
			"is_direct",
			"subcontractor_name",
			"project",
			"date",
			# The amounts are level 1: asked for only by someone who reads them (else refused).
			*(("gross", "retention_amount", "net_payable") if money else ()),
			"docstatus",
			"purchase_invoice",
		],
		order_by="date desc, creation desc",
	)
	pi_names = [b.purchase_invoice for b in bills if b.purchase_invoice]
	pis = {}
	if pi_names:
		for pi in frappe.get_all(
			PI,
			filters={"name": ["in", pi_names]},
			fields=["name", "grand_total", "rounded_total", "outstanding_amount"],
		):
			pis[pi.name] = pi
	out = []
	for b in bills:
		pay = None
		if b.docstatus == 1 and b.purchase_invoice in pis:
			pi = pis[b.purchase_invoice]
			grand, outstanding = _invoiced_total(pi), flt(pi.outstanding_amount)
			if outstanding <= 0.01 and grand > 0:
				pay = "Paid"
			elif grand - outstanding > 0.01:
				pay = "Partly Paid"
			else:
				pay = "Unpaid"
		out.append(
			{
				"name": b.name,
				"ra_no": b.ra_no,
				"is_direct": b.is_direct,
				"subcontractor_name": b.subcontractor_name,
				"project": b.project,
				"date": str(b.date) if b.date else None,
				"gross": flt(b.gross) if money else None,
				"retention_amount": flt(b.retention_amount) if money else None,
				"net_payable": flt(b.net_payable) if money else None,
				"status": {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(b.docstatus, "Draft"),
				"payment_status": pay,
			}
		)
	return out


@frappe.whitelist()
def get_wo_bill_context(work_order: str):
	"""Everything the New (Work Order) bill screen needs: WO header, the derived this-period
	lines (measured - previously billed - claimed by the WO's other drafts), those drafts, and
	the next RA number."""
	from buildsuite_core.api.subcontract import _wo_state, get_wo_measurements
	from buildsuite_core.buildsuite_core.doctype.subcontractor_bill.subcontractor_bill import (
		claimed_in_other_drafts,
		previously_billed_by_line,
	)

	wo = frappe.get_doc(WORK_ORDER, work_order)
	wo.check_permission("read")
	measured = get_wo_measurements(work_order).get("measured_by_line", {})
	previous = previously_billed_by_line(work_order)
	in_drafts, open_drafts = claimed_in_other_drafts(work_order)

	lines = []
	for row in wo.lines:
		m = flt(measured.get(row.name, 0))
		p = flt(previous.get(row.name, 0))
		tpq = max(0.0, m - p - flt(in_drafts.get(row.name, 0)))
		lines.append(
			{
				"work_order_line": row.name,
				"scope": row.scope,
				"cost_code_label": row.cost_code_label,
				# The picker object, where the bill's own code starts (it may be changed on the bill).
				"cost_code": cost_code.from_fields(row),
				"uom": row.uom,
				"rate": row.rate,
				"measured_qty_to_date": m,
				"previous_qty": p,
				"this_period_qty": tpq,
				"this_period_amount": tpq * flt(row.rate),
				"in_other_drafts": flt(in_drafts.get(row.name, 0)),
			}
		)
	existing = frappe.get_all(BILL, filters={"work_order": work_order, "docstatus": ["<", 2]}, pluck="ra_no")
	if not can_read_rates():
		# The work order's money is null for a user without its level-1 read (permissions/work_order).
		for line in lines:
			line.update({"rate": None, "this_period_amount": None})
	return {
		"work_order": wo.name,
		"subcontractor": wo.subcontractor,
		"subcontractor_name": wo.subcontractor_name,
		"project": wo.project,
		"project_name": frappe.db.get_value("Project", wo.project, "project_name"),
		"company": wo.company,
		"retention_percent": wo.retention_percent,
		# Work Order state is derived from docstatus (Phase 2 dropped the stored `status` field);
		# reading wo.status raised AttributeError on migrated sites that never had that field.
		"status": _wo_state(wo),
		"total_value": wo.total_value if can_read_rates() else None,
		"next_ra_no": max([r for r in existing if r] or [0]) + 1,
		# Draft bills on this WO: what they claim is left out of this bill's this-period qty.
		"open_drafts": open_drafts,
		"lines": lines,
	}


@frappe.whitelist()
def list_tax_templates(company: str | None = None):
	"""Purchase Taxes and Charges Templates for the picker — dynamic, whatever the site's
	compliance app has seeded (GST, VAT, none). Not GST-specific."""
	filters = {"disabled": 0}
	if company:
		filters["company"] = company
	return frappe.get_all(
		"Purchase Taxes and Charges Template", filters=filters, fields=["name", "title"], order_by="title asc"
	)


@frappe.whitelist()
def get_tax_template_rows(template: str):
	"""Resolve a template's tax rows into the bill's tax-table shape, for someone who may pick the
	template (select, which read implies)."""
	doc = frappe.get_doc("Purchase Taxes and Charges Template", template)
	doc.check_permission("select")
	return _tax_template_rows(doc)


def _tax_template_rows(doc):
	return [
		{
			"charge_type": t.charge_type,
			"account_head": t.account_head,
			"description": t.description or t.account_head,
			"rate": t.rate,
		}
		for t in doc.taxes
	]


@frappe.whitelist()
def list_withholding_categories():
	return frappe.get_all("Tax Withholding Category", fields=["name"], order_by="name asc")


# --------------------------------------------------------------------------- #
# Writes
# --------------------------------------------------------------------------- #
@frappe.whitelist(methods=["POST"])
def save_bill(payload: str):
	"""Create or update a DRAFT bill (both modes). WO-bill lines are re-derived server-side
	from the Measurement Books (never trusted from the client); direct-bill lines are taken
	from the payload."""
	data = frappe.parse_json(payload)
	name = data.get("name")

	if name and frappe.db.exists(BILL, name):
		doc = frappe.get_doc(BILL, name)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft bill can be edited."))
	else:
		doc = frappe.new_doc(BILL)

	doc.is_direct = 1 if data.get("is_direct") else 0
	doc.date = data.get("date")
	doc.supplier_invoice_no = (data.get("supplier_invoice_no") or "").strip() or None
	doc.supplier_invoice_date = data.get("supplier_invoice_date") or None
	doc.bill_type = data.get("bill_type") or "Normal"

	if doc.is_direct:
		doc.work_order = None
		doc.subcontractor = data.get("subcontractor")
		doc.project = data.get("project")
		doc.retention_percent = flt(data.get("retention_percent"))
		doc.set("lines", [])
		for row in data.get("lines") or []:
			amount = flt(
				row.get("amount") if row.get("amount") is not None else row.get("this_period_amount")
			)
			if not (row.get("scope") or "").strip() and amount <= 0:
				continue
			doc.append(
				"lines",
				{
					"scope": (row.get("scope") or "").strip(),
					# Persist the full cost code (type + group + item), not just the label —
					# the BOQ actuals log joins on cost_code_group / cost_code_item.
					**cost_code.copy(row),
					# A legacy client sends the label alone, as `cost_code`.
					"cost_code_label": row.get("cost_code_label") or row.get("cost_code") or "",
					"this_period_amount": amount,
				},
			)
	else:
		doc.work_order = data.get("work_order")
		if data.get("retention_percent") not in (None, ""):
			doc.retention_percent = flt(data.get("retention_percent"))
		doc.fetch_lines()  # re-derive lines from certified MBs
		_set_line_cost_codes(doc, data.get("lines"))

	# Billing block.
	doc.taxes_and_charges = data.get("taxes_and_charges")
	doc.tax_category = data.get("tax_category")
	doc.apply_tds = 1 if data.get("apply_tds") else 0
	doc.tax_withholding_category = data.get("tax_withholding_category")
	doc.additional_discount_on = data.get("additional_discount_on") or "Net Total"
	doc.additional_discount_percentage = flt(data.get("additional_discount_percentage"))
	doc.discount_amount = flt(data.get("discount_amount"))
	doc.advance_recovery = flt(data.get("advance_recovery"))
	if "expense_account" in data:
		doc.expense_account = data.get("expense_account")

	# Taxes: explicit rows if given, else expand the chosen template.
	rows = data.get("taxes")
	if rows is None and doc.taxes_and_charges:
		rows = _tax_template_rows(
			frappe.get_doc("Purchase Taxes and Charges Template", doc.taxes_and_charges)
		)
	doc.set("taxes", [])
	for t in rows or []:
		doc.append(
			"taxes",
			{
				"charge_type": t.get("charge_type") or "On Net Total",
				"account_head": t.get("account_head"),
				"description": t.get("description"),
				"rate": flt(t.get("rate")),
			},
		)

	apply_custom_fields(doc, data.get("custom_fields"))  # an installed app's Custom Fields (allow-listed)
	doc.flags.ignore_permissions = True
	doc.save()
	return _serialize(doc)


def _set_line_cost_codes(doc, rows):
	"""A Work Order bill's own cost code per line, sent as {work_order_line, cost_code} where
	cost_code is the picker object (None clears it). Lines not sent keep the code they have. Only
	the code moves, never a quantity or an amount. A code other than the Work Order line's must be
	on the project's approved estimate; the Work Order line itself is never changed."""
	sent = {
		r.get("work_order_line"): r.get("cost_code")
		for r in rows or []
		if isinstance(r, dict) and r.get("work_order_line") and "cost_code" in r
	}
	if not sent:
		return
	wo_codes = {
		r.name: (r.cost_code_group or "", r.cost_code_item or "")
		for r in frappe.get_doc(WORK_ORDER, doc.work_order).lines
	}
	for line in doc.lines:
		if line.work_order_line not in sent:
			continue
		line.update(cost_code.to_fields(sent[line.work_order_line]))
		if not (line.cost_code_group or line.cost_code_item):
			line.update(dict.fromkeys(cost_code.FIELDS, ""))
			continue
		if (line.cost_code_group, line.cost_code_item) != wo_codes.get(line.work_order_line):
			cost_code.validate(doc.project, line, _("Line {0}").format(line.idx))


def _guard_workflow():
	"""When a site configures an active workflow for Subcontractor Bill, submission and
	cancellation must flow through it (buildsuite_core.api.workflow.apply_action). The
	workflow's submit transition still runs on_submit (Purchase Invoice generation); this
	guard only stops the direct docstatus endpoints from bypassing the state machine."""
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(BILL):
		frappe.throw(_("Subcontractor Bill is governed by a workflow — use a workflow action."))


@frappe.whitelist(methods=["POST"])
def submit_bill(name: str):
	_guard_workflow()
	doc = frappe.get_doc(BILL, name)
	doc.check_permission("submit")
	doc.submit()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_bill(name: str):
	_guard_workflow()
	doc = frappe.get_doc(BILL, name)
	doc.check_permission("cancel")
	doc.cancel()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def delete_bill(name: str):
	doc = frappe.get_doc(BILL, name)
	doc.check_permission("delete")
	if doc.docstatus == 1:
		frappe.throw(_("Cancel a submitted bill before deleting it."))
	frappe.delete_doc(BILL, name)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def amend_bill(name: str):
	"""Amend a cancelled bill — a fresh editable Draft copy linked via amended_from; the original
	stays Cancelled."""
	src = frappe.get_doc(BILL, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled bill can be amended."))
	amended = amended_copy(src)
	amended.purchase_invoice = None  # a fresh Purchase Invoice is generated on resubmit
	amended.flags.ignore_permissions = True
	amended.insert()
	return _serialize(amended)


# --------------------------------------------------------------------------- #
# Payment (real ERPNext Payment Entry against the generated PI)
# --------------------------------------------------------------------------- #
@frappe.whitelist(methods=["POST"])
def make_payment_entry(name: str):
	"""Create a DRAFT Payment Entry against the bill's Purchase Invoice and return its name, so
	the Vue 'Make Payment' button can open it in Desk (/app/payment-entry/<name>) pre-filled for
	the user to review + submit."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("read")
	if not bill.purchase_invoice:
		frappe.throw(_("This bill has no Purchase Invoice yet — submit it first."))

	pe = get_payment_entry("Purchase Invoice", bill.purchase_invoice)
	pe.flags.ignore_permissions = True
	pe.insert()  # draft — the user reviews + submits it in Desk
	return {"payment_entry": pe.name}


@frappe.whitelist(methods=["POST"])
def record_payment(
	name: str,
	amount: str | float | None = None,
	date: str | None = None,
	mode_of_payment: str | None = None,
	paid_from: str | None = None,
	reference_no: str | None = None,
):
	"""Create + submit a Payment Entry against the bill's Purchase Invoice. While the payment
	approval flow is on it waits in review instead (utils.payment_review)."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("write")
	if not bill.purchase_invoice:
		frappe.throw(_("This bill has no Purchase Invoice yet — submit it first."))

	pe = get_payment_entry("Purchase Invoice", bill.purchase_invoice)
	if date:
		pe.posting_date = date
	if paid_from:
		# The funding Bank/Cash account (defaults otherwise to the company's default).
		if frappe.db.get_value("Account", paid_from, "company") != pe.company:
			frappe.throw(_("Account {0} does not belong to company {1}.").format(paid_from, pe.company))
		pe.paid_from = paid_from
		pe.paid_from_account_currency = frappe.db.get_value("Account", paid_from, "account_currency")
	if amount:
		pe.paid_amount = flt(amount)
		pe.received_amount = flt(amount)
		if pe.references:
			pe.references[0].allocated_amount = flt(amount)
	if mode_of_payment:
		pe.mode_of_payment = mode_of_payment
	if reference_no:
		pe.reference_no = reference_no
		pe.reference_date = date or bill.date
	pe.flags.ignore_permissions = True
	in_review = post_or_review(pe)
	return {
		"payment_entry": pe.name,
		"payment": _payment_summary(frappe.get_doc(BILL, name)),
		**review_response(in_review),
	}


@frappe.whitelist()
def list_pay_accounts(company: str | None = None):
	"""Bank/Cash accounts a bill can be paid FROM — the active (default) company, excluding
	the Petty Cash float. See the single-company seam."""
	from buildsuite_core.utils.petty_cash import get_petty_cash_account
	from buildsuite_core.utils.project import default_company

	company = company or default_company()
	petty = get_petty_cash_account(company)
	accounts = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
		fields=["name", "account_type"],
		order_by="account_type, name",
	)
	return [a for a in accounts if a.name != petty]


@frappe.whitelist()
def list_payment_modes():
	"""Configured Modes of Payment (for the payment modal's select)."""
	return frappe.get_all("Mode of Payment", fields=["name"], order_by="name", pluck="name")


@frappe.whitelist()
def list_payments(name: str):
	"""Cash payments allocated to this bill's PI — advances are excluded (they show under the
	bill's Advance Payments instead), reusing the supplier-bill logic."""
	from buildsuite_core.api import supplier_bill as _sb

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("read")
	_require_bill_money()
	if not bill.purchase_invoice:
		return []
	return _sb.list_payments(bill.purchase_invoice)


# --------------------------------------------------------------------------- #
# Adjust a subcontractor advance against the bill — reconciled against the bill's generated
# Purchase Invoice (the subcontractor is the PI's supplier). Available only after submit, when
# the PI exists; delegates to the supplier-bill advance logic.
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def available_advances(name: str):
	"""On-account advances paid to this subcontractor that can be adjusted against the bill."""
	from buildsuite_core.api import supplier_bill as _sb

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("read")
	_require_bill_money()
	if not bill.purchase_invoice or not frappe.db.exists("Purchase Invoice", bill.purchase_invoice):
		return []
	return _sb.available_advances(bill.purchase_invoice)


@frappe.whitelist(methods=["POST"])
def link_advance(name: str, payment_entry: str, amount: str | float):
	"""Adjust `amount` of a subcontractor advance against this bill, reducing its outstanding."""
	from buildsuite_core.api import supplier_bill as _sb

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("write")
	if not bill.purchase_invoice:
		frappe.throw(_("Submit the bill first — advances link to its Purchase Invoice."))
	_sb.link_advance(bill.purchase_invoice, payment_entry, amount)
	return {"payment": _serialize(frappe.get_doc(BILL, name))["payment"]}


@frappe.whitelist(methods=["POST"])
def unlink_advance(name: str, payment_entry: str):
	"""Reverse an advance adjustment on this bill (native Unreconcile Payment)."""
	from buildsuite_core.api import supplier_bill as _sb

	bill = frappe.get_doc(BILL, name)
	bill.check_permission("write")
	if not bill.purchase_invoice:
		frappe.throw(_("This bill has no Purchase Invoice."))
	_sb.unlink_advance(bill.purchase_invoice, payment_entry)
	return {"payment": _serialize(frappe.get_doc(BILL, name))["payment"]}
