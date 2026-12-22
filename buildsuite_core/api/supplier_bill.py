# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Finance > Bills — the direct SUPPLIER bill, a thin front-end over ERPNext's
Purchase Invoice (money out). Mirrors the customer-invoice (Sales Invoice) wrapper: create a
draft, submit (posts the payable), and pay (a real Payment Entry from a Bank/Cash account).
Subcontractor bills are a separate doctype and reuse their own screens; the Bills panel lists
both via list_payables. Single-company for now (see the single-company seam)."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from buildsuite_core.utils.payment import check_can_adjust_advance, check_can_record_advance
from buildsuite_core.utils.payment_review import post_or_review, review_response
from buildsuite_core.utils.project import default_company

PI = "Purchase Invoice"
PE = "Payment Entry"
SERVICE_ITEM = "Supplier Charges"
SERVICE_ITEM_GROUP = "Services"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _company_for(project=None):
	if project:
		return frappe.db.get_value("Project", project, "company") or default_company()
	return default_company()


def _company_currency(company):
	return frappe.db.get_value("Company", company, "default_currency")


def _resolve_conversion_rate(currency, company_currency, posting_date, supplied=None):
	"""The transaction→company exchange rate ERPNext stores on the bill. 1 when the bill is
	already in company currency. Otherwise honour a rate the user typed; failing that, ask
	ERPNext's Currency Exchange (buying side) for the rate on the posting date. We don't invent
	FX — this just surfaces the rate ERPNext itself would use."""
	if not currency or currency == company_currency:
		return 1.0
	if supplied:
		return flt(supplied)
	try:
		from erpnext.setup.utils import get_exchange_rate

		return flt(get_exchange_rate(currency, company_currency, posting_date, "for_buying")) or 1.0
	except Exception:
		return 1.0


def _payable_account(company, currency):
	"""The Creditors account a foreign-currency bill posts to. ERPNext won't let a USD invoice
	settle against an NGN payable — the party account's currency must match the bill's. Reuse an
	existing payable account already in that currency, else create one under the company's payable
	group. Returns None for company-currency bills (ERPNext picks the default)."""
	company_currency = _company_currency(company)
	if not currency or currency == company_currency:
		return None
	existing = frappe.db.get_value(
		"Account",
		{"company": company, "account_currency": currency, "account_type": "Payable", "is_group": 0},
		"name",
	)
	if existing:
		return existing
	default_payable = frappe.db.get_value("Company", company, "default_payable_account")
	parent = frappe.db.get_value("Account", default_payable, "parent_account") if default_payable else None
	if not parent:
		parent = frappe.db.get_value(
			"Account", {"company": company, "root_type": "Liability", "is_group": 1}, "name"
		)
	return (
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": f"Creditors ({currency})",
				"parent_account": parent,
				"company": company,
				"account_type": "Payable",
				"account_currency": currency,
				"root_type": "Liability",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _base_outstanding(grand_total, outstanding, base_grand_total):
	"""Outstanding in COMPANY currency. There is no base_outstanding_amount field, so scale the
	reliable base_grand_total by the unpaid fraction — currency-agnostic and identical to the
	raw outstanding when the bill is already in company currency (rate = 1)."""
	grand_total = flt(grand_total)
	if not grand_total:
		return 0.0
	return flt(base_grand_total) * flt(outstanding) / grand_total


def ensure_bill_item():
	"""A generic non-stock purchase Item that bill lines hang off (the description carries the
	real detail)."""
	if frappe.db.exists("Item", SERVICE_ITEM):
		return SERVICE_ITEM
	if not frappe.db.exists("Item Group", SERVICE_ITEM_GROUP):
		parent = frappe.db.get_value("Item Group", {"is_group": 1}, "name") or "All Item Groups"
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": SERVICE_ITEM_GROUP, "parent_item_group": parent}
		).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": SERVICE_ITEM,
			"item_name": SERVICE_ITEM,
			"item_group": SERVICE_ITEM_GROUP,
			"stock_uom": "Nos",
			"is_stock_item": 0,
			"is_sales_item": 0,
			"is_purchase_item": 1,
		}
	).insert(ignore_permissions=True)
	return SERVICE_ITEM


def _expense_account(company):
	acc = frappe.db.get_value("Company", company, "default_expense_account")
	if acc:
		return acc
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	return _ensure_account(company, "Cost of Goods Sold", "Expense", "Expense Account", "Expenses")


def _payment_summary(name):
	pi = frappe.db.get_value(
		PI, name, ["grand_total", "outstanding_amount", "status", "docstatus"], as_dict=True
	)
	if not pi or pi.docstatus == 0:
		return {"invoiced": 0, "paid": 0, "outstanding": 0, "status": "Draft"}
	invoiced = flt(pi.grand_total)
	outstanding = flt(pi.outstanding_amount)
	paid = invoiced - outstanding
	if pi.docstatus == 2:
		status = "Cancelled"
	elif outstanding <= 0.01 and invoiced > 0:
		status = "Paid"
	elif paid > 0.01:
		status = "Partly Paid"
	else:
		status = "Unpaid"
	return {"invoiced": invoiced, "paid": paid, "outstanding": outstanding, "status": status}


def _ref_is_advance(pe_type, paid_amount, unallocated, allocated):
	"""True when a Payment Entry linked to a bill is a supplier ADVANCE (on-account money adjusted
	against the bill) rather than a plain payment raised for that one bill. A payment (via
	record_payment) is a Pay fully consumed 1:1 by the bill; an advance still carries unallocated
	money or funds more than this allocation."""
	if pe_type != "Pay":
		return False
	return flt(unallocated) > 0.01 or flt(paid_amount) - flt(allocated) > 0.01


def _pe_meta(pe_name):
	"""Display fields for an advance's Payment Entry — when it was paid, from which account and
	the entry's total — so the bill's Advance Payments table can show them (matches the prototype)."""
	row = frappe.db.get_value(PE, pe_name, ["posting_date", "paid_from", "paid_amount"], as_dict=True) or {}
	return {
		"paid_on": row.get("posting_date"),
		"paid_from": row.get("paid_from"),
		"advance_amount": flt(row.get("paid_amount")),
	}


def _linked_advances(doc):
	"""Advances adjusted against this bill, one entry per Payment Entry with its TOTAL applied.

	Draft → the native `advances` table. Submitted → the advance Payment Entry's references to
	this bill, SUMMED per Payment Entry (a partial advance may be reconciled in several steps).
	A Payment Entry counts as an advance when it was set on the bill before submit (its
	advances-table row is retained after submit) or when it is an on-account payment reconciled
	after submit — a plain cash payment is neither."""
	if doc.docstatus == 0:
		return [
			{
				"payment_entry": a.reference_name,
				"allocated": flt(a.allocated_amount),
				**_pe_meta(a.reference_name),
			}
			for a in doc.advances
			if a.reference_type == PE and flt(a.allocated_amount) > 0
		]

	refs = frappe.get_all(
		"Payment Entry Reference",
		filters={"reference_doctype": PI, "reference_name": doc.name, "docstatus": 1},
		fields=["parent", "allocated_amount"],
		order_by="creation asc",
	)
	totals, order = {}, []
	for r in refs:
		if r.parent not in totals:
			totals[r.parent] = 0
			order.append(r.parent)
		totals[r.parent] += flt(r.allocated_amount)

	table_pes = {
		a.reference_name for a in doc.advances if a.reference_type == PE and flt(a.allocated_amount) > 0
	}
	out = []
	for pe_name in order:
		total = totals[pe_name]
		is_advance = pe_name in table_pes
		if not is_advance:
			pe = frappe.db.get_value(
				PE,
				pe_name,
				["payment_type", "paid_amount", "unallocated_amount", "custom_is_bs_advance"],
				as_dict=True,
			)
			# The durable flag (set when the advance was recorded / linked) is authoritative;
			# fall back to the unallocated-leftover heuristic for legacy entries without it —
			# without the flag a fully-consumed advance is indistinguishable from a receipt.
			is_advance = bool(pe) and (
				pe.custom_is_bs_advance
				or _ref_is_advance(pe.payment_type, pe.paid_amount, pe.unallocated_amount, total)
			)
		if is_advance:
			out.append({"payment_entry": pe_name, "allocated": total, **_pe_meta(pe_name)})
	return out


def _pi_has_header_tds_category():
	"""Older ERPNext keeps the withholding category on the Purchase Invoice; v16 moved it to each
	line (with the computed TDS in Tax Withholding Entries)."""
	return frappe.get_meta(PI).has_field("tax_withholding_category")


def _tds_summary(doc):
	"""TDS as ERPNext computed it on the bill: { apply_tds, category, rate, amount, note }.
	Older ERPNext adds the TDS as a tax row (is_tax_withholding_account), already deducted from the
	grand total; v16 records it in Tax Withholding Entries, outside the invoice. `note` says why
	nothing is withheld when the category applies but the amount is 0 (e.g. under its threshold)."""
	if _pi_has_header_tds_category():
		category = doc.get("tax_withholding_category")
	else:
		category = next(
			(r.get("tax_withholding_category") for r in doc.items if r.get("tax_withholding_category")), None
		)
	in_taxes = sum(flt(t.tax_amount) for t in doc.taxes if t.get("is_tax_withholding_account"))
	entries = doc.get("tax_withholding_entries") or []
	in_entries = sum(flt(e.get("withholding_amount")) for e in entries)
	rate = next((flt(e.get("tax_rate")) for e in entries if e.get("tax_rate")), 0)
	if not rate and category:
		rate = flt(
			frappe.db.get_value(
				"Tax Withholding Rate",
				{"parent": category},
				"tax_withholding_rate",
				order_by="from_date desc",
			)
		)
	amount = in_taxes or in_entries
	note = ""
	if doc.get("apply_tds") and category and not amount:
		note = next((e.get("under_withheld_reason") for e in entries if e.get("under_withheld_reason")), "")
	return {
		"apply_tds": bool(doc.get("apply_tds")),
		"category": category,
		"rate": rate,
		"amount": amount,
		"in_taxes": bool(in_taxes),  # already deducted in the grand total (older ERPNext)
		"note": note,
	}


def _serialize(doc):
	advances = _linked_advances(doc)
	adjusted = sum(a["allocated"] for a in advances)
	pay = _payment_summary(doc.name)
	# Advance adjustment settles the payable but is not a cash payment — split it out of "Paid"
	# so the totals read the way the prototype shows them.
	pay["advance_adjusted"] = adjusted
	if doc.docstatus == 1:
		pay["paid"] = max(flt(pay["paid"]) - adjusted, 0)
	return {
		"name": doc.name,
		"kind": "supplier",
		"supplier": doc.supplier,
		"supplier_name": doc.supplier_name,
		"supplier_gstin": frappe.db.get_value("Supplier", doc.supplier, "tax_id") if doc.supplier else None,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None,
		"company": doc.company,
		"date": str(doc.posting_date) if doc.posting_date else None,
		"due_date": str(doc.due_date) if doc.due_date else None,
		"bill_no": doc.bill_no,
		"bill_date": str(doc.bill_date) if doc.bill_date else None,
		"taxes_and_charges": doc.taxes_and_charges,
		"additional_discount_on": doc.apply_discount_on or "Net Total",
		"additional_discount_percentage": doc.additional_discount_percentage,
		"discount_amount": doc.discount_amount,
		"terms": doc.terms,
		"tc_name": doc.tc_name,
		"docstatus": doc.docstatus,
		"net_total": doc.net_total,
		"total_taxes_and_charges": doc.total_taxes_and_charges,
		"grand_total": doc.grand_total,
		# Currency as ERPNext holds it: the bill's own transaction currency + the rate to the
		# company currency, plus the company-currency (base_*) equivalents it computed.
		"currency": doc.currency,
		"conversion_rate": doc.conversion_rate,
		"company_currency": _company_currency(doc.company),
		"base_net_total": doc.base_net_total,
		"base_total_taxes_and_charges": doc.base_total_taxes_and_charges,
		"base_grand_total": doc.base_grand_total,
		"advance_adjusted": adjusted,
		"advances": advances,
		"items": [
			{
				"item_code": r.item_code,
				"description": r.description,
				"qty": r.qty,
				"uom": r.uom,
				"rate": r.rate,
				"amount": r.amount,
				"purchase_order": r.get("purchase_order"),
				"po_detail": r.get("po_detail"),
			}
			for r in doc.items
		],
		# Taxes and Charges, without the TDS row older ERPNext adds: TDS is shown on its own (tds).
		"taxes": [
			{
				"charge_type": t.charge_type,
				"account_head": t.account_head,
				"description": t.description,
				"rate": t.rate,
				"tax_amount": t.tax_amount,
			}
			for t in doc.taxes
			if not t.get("is_tax_withholding_account")
		],
		"total": doc.total,
		"tds": _tds_summary(doc),
		"payment": pay,
	}


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def get_bill(name: str):
	doc = frappe.get_doc(PI, name)
	doc.check_permission("read")
	return _serialize(doc)


@frappe.whitelist()
def list_payables(company: str | None = None):
	"""Unified Bills list: direct supplier Purchase Invoices + submitted Subcontractor Bills.
	A subcontractor bill's own generated PI (which carries `subcontractor_bill`) is excluded so
	it isn't counted twice. Read as the user (frappe.get_list): each kind only when they may read
	it, and only the records their projects' scope shows them."""
	from buildsuite_core.utils.project import company_scope

	company = company or company_scope()  # None when awareness off → all companies
	rows = []

	# Direct supplier bills — Purchase Invoices NOT generated by a subcontractor bill.
	has_link = frappe.get_meta(PI).has_field("subcontractor_bill")
	pi_filters = {"docstatus": ["<", 2]}
	if company:
		pi_filters["company"] = company
	if has_link:
		pi_filters["subcontractor_bill"] = ["in", ["", None]]
	for pi in _read_as_user(
		PI,
		filters=pi_filters,
		fields=[
			"name",
			"supplier",
			"supplier_name",
			"project",
			"posting_date",
			"due_date",
			"currency",
			"grand_total",
			"base_grand_total",
			"outstanding_amount",
			"status",
			"docstatus",
		],
		order_by="posting_date desc, creation desc",
	):
		outstanding = flt(pi.outstanding_amount) if pi.docstatus == 1 else 0
		rows.append(
			{
				"kind": "supplier",
				"name": pi.name,
				"party": pi.supplier_name or pi.supplier,
				"project": pi.project,
				"date": str(pi.posting_date) if pi.posting_date else None,
				"due_date": str(pi.due_date) if pi.due_date else None,
				# `total`/`outstanding` are in the bill's own currency (for per-row display);
				# `base_*` are company currency (for the header total that sums across bills).
				"currency": pi.currency,
				"total": flt(pi.grand_total),
				"base_total": flt(pi.base_grand_total),
				"outstanding": outstanding,
				"base_outstanding": _base_outstanding(pi.grand_total, outstanding, pi.base_grand_total),
				"retention": 0,  # direct supplier bills carry no retention
				"docstatus": pi.docstatus,
				"status": _pay_status(pi.docstatus, flt(pi.grand_total), flt(pi.outstanding_amount)),
			}
		)

	# Submitted subcontractor bills — outstanding read through their generated PI.
	sb_filters = {"docstatus": 1}
	if company:
		sb_filters["company"] = company
	for sb in _read_as_user(
		"Subcontractor Bill",
		filters=sb_filters,
		fields=[
			"name",
			"subcontractor_name",
			"company",
			"project",
			"date",
			"bill_type",
			"net_payable",
			"retention_amount",
			"purchase_invoice",
			"ra_no",
		],
		order_by="date desc, creation desc",
	):
		grand = flt(sb.net_payable)
		outstanding = grand
		# Subcontractor bills are raised in the company currency; read the generated PI's own
		# currency + base total when one exists so the figures line up with ERPNext.
		currency = _company_currency(sb.company) if sb.company else None
		base_grand = grand
		if sb.purchase_invoice and frappe.db.exists(PI, sb.purchase_invoice):
			pi = frappe.db.get_value(
				PI,
				sb.purchase_invoice,
				["currency", "grand_total", "base_grand_total", "outstanding_amount"],
				as_dict=True,
			)
			currency = pi.currency or currency
			grand = flt(pi.grand_total)
			base_grand = flt(pi.base_grand_total)
			outstanding = flt(pi.outstanding_amount)
		rows.append(
			{
				"kind": "subcontractor",
				"name": sb.name,
				"party": sb.subcontractor_name,
				"project": sb.project,
				"date": str(sb.date) if sb.date else None,
				"due_date": None,
				"currency": currency,
				"total": grand,
				"base_total": base_grand,
				"outstanding": outstanding,
				"base_outstanding": _base_outstanding(grand, outstanding, base_grand),
				"retention": flt(sb.retention_amount),
				"bill_type": sb.bill_type,
				"docstatus": 1,
				"status": _pay_status(1, grand, outstanding),
			}
		)

	rows.sort(key=lambda r: (r["date"] or ""), reverse=True)
	return rows


def _read_as_user(doctype, **kwargs):
	"""frappe.get_list for every matching row, or nothing when the user may not read `doctype`."""
	if not frappe.has_permission(doctype, "read"):
		return []
	return frappe.get_list(doctype, limit_page_length=0, **kwargs)


def _pay_status(docstatus, grand, outstanding):
	if docstatus == 0:
		return "Draft"
	if docstatus == 2:
		return "Cancelled"
	if outstanding <= 0.01 and grand > 0:
		return "Paid"
	if grand - outstanding > 0.01:
		return "Partly Paid"
	return "Unpaid"


@frappe.whitelist()
def payables_summary(company: str | None = None):
	"""Header totals for the Bills panel (matches the prototype): outstanding Payable,
	Retention held (withheld on non-final subcontractor bills), and supplier Advances paid."""
	from buildsuite_core.api.invoice import _unallocated_advances
	from buildsuite_core.utils.project import company_scope

	company = company or company_scope()  # None when awareness off → all companies
	# Sum in COMPANY currency (base_outstanding) — bills may be in different currencies, so the
	# raw outstanding figures can't be added directly.
	rows = list_payables(company)
	total = sum(flt(r["base_outstanding"]) for r in rows)
	# Retention held on the non-final subcontractor bills the user may see (the same rows).
	retention = sum(
		flt(r["retention"]) for r in rows if r["kind"] == "subcontractor" and r.get("bill_type") != "Final"
	)
	advances = _unallocated_advances("Pay", "Supplier", company)
	return {
		"outstanding": total,
		"retention": retention,
		"advances": advances,
	}


@frappe.whitelist()
def list_billable_purchase_orders(company: str | None = None):
	"""Submitted Purchase Orders that still have something to bill (per_billed < 100) — the
	'From Purchase Order' picker. A supplier bill raised against one pre-fills from its lines."""
	company = company or default_company()
	# Read as the person (frappe.get_list): the orders they may see.
	return frappe.get_list(
		"Purchase Order",
		filters={
			"docstatus": 1,
			"company": company,
			"status": ["not in", ["Closed", "Cancelled"]],
			"per_billed": ["<", 100],
		},
		fields=[
			"name",
			"supplier",
			"supplier_name",
			"project",
			"transaction_date",
			"grand_total",
			"per_billed",
		],
		order_by="transaction_date desc, name desc",
		limit_page_length=0,
	)


def _billed_qty_by_po_item(purchase_order, exclude_bill=None):
	"""Quantity already on the PO's live bills (Draft or Submitted, not Cancelled), per PO item.
	Drafts count too, so a second bill started while one is in progress can't bill the same
	quantity again."""
	filters = {"purchase_order": purchase_order, "docstatus": ["<", 2], "parenttype": "Purchase Invoice"}
	if exclude_bill:
		filters["parent"] = ["!=", exclude_bill]
	out = {}
	for row in frappe.get_all("Purchase Invoice Item", filters=filters, fields=["po_detail", "qty"]):
		if row.po_detail:
			out[row.po_detail] = out.get(row.po_detail, 0) + flt(row.qty)
	return out


def has_billable_quantity(po):
	"""Whether a submitted PO (a Purchase Order doc) still has quantity to bill — the same count
	get_po_bill_lines makes, without building the lines. Drives the PO page's "+ Create supplier
	bill"."""
	if po.docstatus != 1 or po.status == "Closed":
		return False
	basis = "receipt" if flt(po.per_received) > 0 else "order"
	billed = _billed_qty_by_po_item(po.name)
	return any(
		(flt(row.received_qty) if basis == "receipt" else flt(row.qty)) - billed.get(row.name, 0) > 1e-6
		for row in po.items
	)


def _check_po_bill_limits(items, exclude_bill=None):
	"""A bill line linked to a PO line may not take it past what is left: the larger of ordered
	and received, less what the PO's other live bills hold (_billed_qty_by_po_item)."""
	asked = {}
	for r in items:
		if r.get("purchase_order") and r.get("po_detail"):
			key = (r["purchase_order"], r["po_detail"])
			asked[key] = asked.get(key, 0) + (flt(r.get("qty")) or 1)
	billed_by_po = {}
	for (po_name, po_detail), qty in asked.items():
		row = frappe.db.get_value(
			"Purchase Order Item",
			{"name": po_detail, "parent": po_name},
			["qty", "received_qty", "uom", "item_name"],
			as_dict=True,
		)
		if not row:
			frappe.throw(_("Line {0} is not on purchase order {1}.").format(po_detail, po_name))
		if po_name not in billed_by_po:
			billed_by_po[po_name] = _billed_qty_by_po_item(po_name, exclude_bill)
		left = max(flt(row.qty), flt(row.received_qty)) - billed_by_po[po_name].get(po_detail, 0)
		if qty > left + 1e-6:
			frappe.throw(
				_("Only {0} {1} of {2} is left to bill on {3}.").format(
					frappe.format(max(left, 0), {"fieldtype": "Float"}), row.uom, row.item_name, po_name
				)
			)


@frappe.whitelist()
def get_po_bill_lines(purchase_order: str, exclude_bill: str | None = None):
	"""Everything a supplier bill raised from a Purchase Order starts with: its supplier, project
	and currency, its taxes, and one line per PO item with what is left to bill, at the PO rate
	and linked to the PO line (po_detail), so the PO is marked billed when the bill is submitted.

	What is left to bill (`basis`):
	- "receipt": once anything has been received, what was received and is not yet billed;
	- "order": with nothing received, the ordered quantity not yet billed — as ERPNext's own
	  PO -> Purchase Invoice does.
	Billed means on any of the PO's live bills (_billed_qty_by_po_item), so nothing is billed
	twice. `max_qty` is a line's ceiling: the larger of ordered and received, less billed.
	`exclude_bill` leaves out a bill being edited, so its own quantities are not counted against it.
	"""
	# ERPNext moved make_purchase_invoice into a `mapper` submodule in newer versions;
	# older versions keep it in purchase_order.py. Support both.
	try:
		from erpnext.buying.doctype.purchase_order.mapper import make_purchase_invoice
	except ModuleNotFoundError:
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

	po = frappe.get_doc("Purchase Order", purchase_order)
	po.check_permission("read")
	if po.docstatus != 1:
		frappe.throw(_("Only a submitted purchase order can be billed."))

	basis = "receipt" if flt(po.per_received) > 0 else "order"
	billed = _billed_qty_by_po_item(po.name, exclude_bill)
	# Rates, UOMs, item names and the order's taxes, as ERPNext maps a PO to a Purchase Invoice.
	mapped = make_purchase_invoice(purchase_order)
	mapped_by_detail = {it.get("po_detail"): it for it in mapped.items}

	lines = []
	for row in po.items:
		done = billed.get(row.name, 0)
		left = (flt(row.received_qty) if basis == "receipt" else flt(row.qty)) - done
		ceiling = max(flt(row.qty), flt(row.received_qty)) - done
		if left <= 0:
			continue
		it = mapped_by_detail.get(row.name)
		lines.append(
			{
				"item_code": row.item_code,
				"description": (it.item_name if it else None) or row.item_name or row.description,
				"qty": left,
				"max_qty": ceiling,
				"uom": row.uom,
				"rate": flt(it.rate if it else row.rate),
				"purchase_order": po.name,
				"po_detail": row.name,
			}
		)
	return {
		"purchase_order": po.name,
		"supplier": po.supplier,
		"supplier_name": po.supplier_name,
		"project": po.project,
		"currency": po.currency,
		"basis": basis,
		# The bill starts with the order's taxes, as ERPNext copies them.
		"taxes_and_charges": mapped.get("taxes_and_charges") or po.get("taxes_and_charges") or "",
		"taxes": [
			{
				"charge_type": t.charge_type,
				"account_head": t.account_head,
				"rate": flt(t.rate),
				"description": t.description,
			}
			for t in (mapped.get("taxes") or po.get("taxes") or [])
		],
		"lines": lines,
	}


@frappe.whitelist()
def get_item_details(item_code: str):
	"""Item master defaults for a direct bill line — the item name, its stock UOM and a buying
	rate (Item Price buying list, else last purchase rate) to pre-fill qty x rate."""
	it = frappe.db.get_value("Item", item_code, ["item_name", "stock_uom", "description"], as_dict=True) or {}
	rate = frappe.db.get_value("Item Price", {"item_code": item_code, "buying": 1}, "price_list_rate") or 0
	if not rate:
		rate = frappe.db.get_value("Item", item_code, "last_purchase_rate") or 0
	return {
		"item_name": it.get("item_name"),
		"uom": it.get("stock_uom"),
		"rate": flt(rate),
		"description": it.get("item_name") or it.get("description"),
	}


# --------------------------------------------------------------------------- #
# Writes
# --------------------------------------------------------------------------- #
@frappe.whitelist(methods=["POST"])
def save_bill(payload: str):
	"""Create or edit a DRAFT supplier Purchase Invoice. Same shape as the customer invoice,
	plus an optional supplier bill_no/bill_date (the supplier's own reference)."""
	data = frappe.parse_json(payload)

	supplier = data.get("supplier")
	if not supplier:
		frappe.throw(_("Supplier is required."))
	items = data.get("items") or []
	if not items:
		frappe.throw(_("Add at least one bill line."))

	project = data.get("project")
	company = _company_for(project)

	name = data.get("name")
	if name and frappe.db.exists(PI, name):
		pi = frappe.get_doc(PI, name)
		pi.check_permission("write")
		if pi.docstatus != 0:
			frappe.throw(_("Only a draft bill can be edited."))
		pi.set("items", [])
		pi.set("taxes", [])
	else:
		pi = frappe.new_doc(PI)

	pi.company = company
	# Supplier is a global ERPNext party — usable across companies (no cross-company guard).
	pi.supplier = supplier
	pi.set_posting_time = 1
	pi.posting_date = data.get("date") or nowdate()
	# Bill currency: default to the company currency (unchanged behaviour), but honour a currency
	# the form sends so a foreign-supplier bill can be raised in the supplier's currency. ERPNext
	# then computes every base_* amount from this rate — we don't pre-compute any amounts.
	company_currency = _company_currency(company)
	pi.currency = data.get("currency") or company_currency
	pi.conversion_rate = _resolve_conversion_rate(
		pi.currency, company_currency, pi.posting_date, data.get("conversion_rate")
	)
	# A foreign-currency bill must post to a payable account in that currency (ERPNext rule).
	credit_to = _payable_account(company, pi.currency)
	if credit_to:
		pi.credit_to = credit_to
	pi.bill_no = data.get("bill_no") or None
	pi.bill_date = data.get("bill_date") or None
	pi.due_date = data.get("due_date") or pi.posting_date
	pi.project = project or None
	pi.update_stock = 0

	# TDS (withholding): the category ERPNext computes it from. Set on the bill on older ERPNext,
	# on each line on v16; ERPNext works the amount out (thresholds included) when it saves.
	apply_tds = bool(data.get("apply_tds")) and bool(data.get("tax_withholding_category"))
	tds_category = data.get("tax_withholding_category") if apply_tds else None
	header_tds = _pi_has_header_tds_category()

	fallback_item = ensure_bill_item()
	_check_po_bill_limits(items, exclude_bill=pi.name if not pi.is_new() else None)
	expense = _expense_account(company)
	cost_center = frappe.db.get_value("Company", company, "cost_center")
	for r in items:
		qty = flt(r.get("qty")) or 1
		# Real Item when the line carries one (Item picker / PO prefill); else the generic
		# service item, with the free-text detail on the description (backward compatible).
		line_item = r.get("item_code") or fallback_item
		row = {
			"item_code": line_item,
			"description": r.get("description")
			or frappe.db.get_value("Item", line_item, "item_name")
			or SERVICE_ITEM,
			"qty": qty,
			"rate": flt(r.get("rate")),
			"expense_account": expense,
			"cost_center": cost_center,
			"project": project or None,
		}
		if r.get("uom"):
			row["uom"] = r.get("uom")
		if tds_category and not header_tds:
			row["tax_withholding_category"] = tds_category  # v16: TDS is per line
		# Link back to the Purchase Order line so ERPNext tracks billed qty on the PO.
		if r.get("purchase_order") and r.get("po_detail"):
			row["purchase_order"] = r.get("purchase_order")
			row["po_detail"] = r.get("po_detail")
		pi.append("items", row)

	pi.taxes_and_charges = data.get("taxes_and_charges") or None
	rows = data.get("taxes")
	if rows is None and pi.taxes_and_charges:
		rows = _template_rows(pi.taxes_and_charges)
	for t in rows or []:
		if not t.get("account_head"):
			continue
		pi.append(
			"taxes",
			{
				"charge_type": t.get("charge_type") or "On Net Total",
				"account_head": t.get("account_head"),
				"description": t.get("description") or t.get("account_head"),
				"rate": flt(t.get("rate")),
				"category": "Total",
				"add_deduct_tax": "Add",
			},
		)

	pi.apply_discount_on = data.get("additional_discount_on") or "Net Total"
	pi.additional_discount_percentage = flt(data.get("additional_discount_percentage"))
	pi.discount_amount = flt(data.get("discount_amount"))
	pi.tc_name = data.get("tc_name") or None
	pi.terms = data.get("terms") or None

	for t in pi.taxes:
		if t.account_head and frappe.db.get_value("Account", t.account_head, "company") != company:
			frappe.throw(_("Tax account {0} does not belong to company {1}.").format(t.account_head, company))

	pi.flags.ignore_permissions = True
	# set_missing_values / validate pull the supplier's party details (its default billing Address
	# and Contact, the payable / tax Accounts). Rendering the address checks the person's own read on
	# that Address, which Frappe clears for no ignore flag: whoever writes bills reads Address and
	# Contact, narrowed to the parties on their projects (permissions/project_scope), so the bill is
	# built and saved as the person. The owner / modified_by restore below stays as a safeguard.
	actual_user = frappe.session.user
	was_new = pi.is_new()
	if header_tds:
		pi.tax_withholding_category = tds_category
	pi.set_missing_values()
	# set_missing_values turns TDS on for a supplier that has a category; the bill's own choice wins.
	pi.apply_tds = 1 if apply_tds else 0
	pi.save()
	restore = {"modified_by": actual_user}
	if was_new:
		restore["owner"] = actual_user
	frappe.db.set_value(PI, pi.name, restore, update_modified=False)
	return {"name": pi.name}


def _guard_workflow():
	"""When a site configures an active workflow for Purchase Invoice, submission and
	cancellation must flow through it (buildsuite_core.api.workflow.apply_action), not these
	direct docstatus endpoints — the Vue detail view already routes to the workflow when one
	is active; this is the server-side backstop against drift."""
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(PI):
		frappe.throw(_("Purchase Invoice is governed by a workflow — use a workflow action."))


@frappe.whitelist(methods=["POST"])
def submit_bill(name: str):
	_guard_workflow()
	pi = frappe.get_doc(PI, name)
	pi.check_permission("submit")
	pi.flags.ignore_permissions = True
	pi.submit()
	return {"name": pi.name, "payment": _payment_summary(name)}


@frappe.whitelist(methods=["POST"])
def cancel_bill(name: str):
	_guard_workflow()
	pi = frappe.get_doc(PI, name)
	pi.check_permission("cancel")
	pi.flags.ignore_permissions = True
	pi.cancel()
	return {"name": name, "cancelled": True}


@frappe.whitelist(methods=["POST"])
def delete_bill(name: str):
	pi = frappe.get_doc(PI, name)
	pi.check_permission("delete")
	if pi.docstatus != 0:
		frappe.throw(_("Only a draft bill can be deleted."))
	frappe.delete_doc(PI, name)
	return {"name": name, "deleted": True}


# --------------------------------------------------------------------------- #
# Pay (Payment Entry against the PI)
# --------------------------------------------------------------------------- #
@frappe.whitelist(methods=["POST"])
def record_payment(
	name: str,
	amount: str | float | None = None,
	date: str | None = None,
	mode_of_payment: str | None = None,
	pay_from: str | None = None,
	reference_no: str | None = None,
):
	"""Create + submit a Payment Entry paying the bill FROM a Bank/Cash account.
	While the payment approval flow is on it waits in review instead (utils.payment_review)."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	pi = frappe.get_doc(PI, name)
	pi.check_permission("write")
	if pi.docstatus != 1:
		frappe.throw(_("Submit the bill before paying it."))

	pe = get_payment_entry(PI, name)
	if date:
		pe.posting_date = date
	if pay_from:
		if frappe.db.get_value("Account", pay_from, "company") != pe.company:
			frappe.throw(_("Account {0} does not belong to company {1}.").format(pay_from, pe.company))
		pe.paid_from = pay_from
		pe.paid_from_account_currency = frappe.db.get_value("Account", pay_from, "account_currency")
	if amount:
		pe.paid_amount = flt(amount)
		pe.received_amount = flt(amount)
		if pe.references:
			pe.references[0].allocated_amount = flt(amount)
	if mode_of_payment:
		pe.mode_of_payment = mode_of_payment
	# ERPNext makes Reference No + Date mandatory for a Bank Mode of Payment; we keep them
	# OPTIONAL for the user by defaulting them when none was supplied (harmless for cash).
	pe.reference_no = reference_no or "Payment"
	pe.reference_date = date or nowdate()
	pe.flags.ignore_permissions = True
	in_review = post_or_review(pe)
	return {"payment_entry": pe.name, "payment": _payment_summary(name), **review_response(in_review)}


@frappe.whitelist()
def list_payments(name: str):
	"""Cash payments allocated to this bill — plain Payment Entries only. Adjusted supplier
	advances are excluded here; they show under the bill's Advance Payments instead."""
	doc = frappe.get_doc(PI, name)
	doc.check_permission("read")
	advance_pes = {a["payment_entry"] for a in _linked_advances(doc)}
	refs = frappe.get_all(
		"Payment Entry Reference",
		filters={"reference_doctype": PI, "reference_name": name, "docstatus": 1},
		fields=["parent", "allocated_amount"],
	)
	out = []
	for r in refs:
		if r.parent in advance_pes:
			continue
		pe = frappe.db.get_value(
			PE, r.parent, ["posting_date", "mode_of_payment", "reference_no"], as_dict=True
		)
		if not pe:
			continue
		out.append(
			{
				"payment_entry": r.parent,
				"date": str(pe.posting_date) if pe.posting_date else None,
				"mode_of_payment": pe.mode_of_payment,
				"reference_no": pe.reference_no,
				"amount": flt(r.allocated_amount),
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def record_advance(
	supplier: str | None,
	amount: str | float,
	date: str | None = None,
	pay_from: str | None = None,
	mode_of_payment: str | None = None,
	reference_no: str | None = None,
):
	"""Pay a supplier an advance BEFORE (or without) a bill — a submitted on-account Payment
	Entry whose full amount stays unallocated until a later bill draws it down. While the payment
	approval flow is on it waits in review first (utils.payment_review)."""
	from erpnext.accounts.party import get_party_account

	if not supplier:
		frappe.throw(_("Supplier is required."))
	check_can_record_advance("Supplier", supplier)
	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Enter an amount greater than zero."))
	if not pay_from:
		frappe.throw(_("Choose the Bank/Cash account to pay from."))

	company = default_company()
	if frappe.db.get_value("Account", pay_from, "company") != company:
		frappe.throw(_("Account {0} does not belong to company {1}.").format(pay_from, company))

	payable = get_party_account("Supplier", supplier, company)
	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = "Pay"
	pe.company = company
	pe.posting_date = date or nowdate()
	pe.party_type = "Supplier"
	pe.party = supplier
	pe.party_account = payable
	pe.paid_to = payable
	pe.paid_to_account_currency = frappe.db.get_value("Account", payable, "account_currency")
	pe.paid_from = pay_from
	pe.paid_from_account_currency = frappe.db.get_value("Account", pay_from, "account_currency")
	pe.paid_amount = amount
	pe.received_amount = amount
	if mode_of_payment:
		pe.mode_of_payment = mode_of_payment
	if reference_no:
		pe.reference_no = reference_no
		pe.reference_date = date or nowdate()
	pe.custom_is_bs_advance = 1  # durable marker — a fully-consumed advance must never read as a payment
	pe.set_missing_values()
	in_review = post_or_review(pe)
	return {"payment_entry": pe.name, **review_response(in_review)}


# --------------------------------------------------------------------------- #
# Adjust a supplier advance against a bill (ERPNext-native)
#   Draft     → the Purchase Invoice `advances` child table (reconciles on submit).
#   Submitted → Payment Reconciliation (link) / Unreconcile Payment (unlink).
# --------------------------------------------------------------------------- #
def _payable_for(supplier, company):
	from erpnext.accounts.party import get_party_account

	return get_party_account("Supplier", supplier, company)


def _draft_committed(pe_names):
	"""How much of each Payment Entry is already earmarked on DRAFT bills' advances tables. A
	draft advance does not reduce the Payment Entry's `unallocated_amount`, so we net it off
	ourselves — otherwise an advance already linked on a draft keeps showing as fully available
	and can be linked again and again."""
	if not pe_names:
		return {}
	rows = frappe.get_all(
		"Purchase Invoice Advance",
		filters={"reference_type": PE, "reference_name": ["in", list(pe_names)], "docstatus": 0},
		fields=["reference_name", "allocated_amount"],
	)
	out = {}
	for r in rows:
		out[r.reference_name] = out.get(r.reference_name, 0) + flt(r.allocated_amount)
	return out


@frappe.whitelist()
def available_advances(name: str):
	"""The bill supplier's on-account advances that can still be adjusted against this bill,
	oldest first — the Payment Entry's unallocated balance net of anything already earmarked on
	any draft bill (including this one)."""
	pi = frappe.get_doc(PI, name)
	pi.check_permission("read")
	rows = frappe.get_all(
		PE,
		filters={
			"docstatus": 1,
			"payment_type": "Pay",
			"party_type": "Supplier",
			"party": pi.supplier,
			"company": pi.company,
			"unallocated_amount": [">", 0.01],
		},
		fields=["name", "posting_date", "unallocated_amount", "mode_of_payment", "reference_no", "paid_from"],
		order_by="posting_date asc, creation asc",
	)
	committed = _draft_committed([r.name for r in rows])
	out = []
	for r in rows:
		remaining = flt(r.unallocated_amount) - flt(committed.get(r.name, 0))
		if remaining <= 0.01:
			continue
		out.append(
			{
				"payment_entry": r.name,
				"date": str(r.posting_date) if r.posting_date else None,
				"unallocated": remaining,
				"mode_of_payment": r.mode_of_payment,
				"reference_no": r.reference_no,
				"pay_from": r.paid_from,
			}
		)
	return out


def _reconcile_advance(pi, pe, amount):
	"""Allocate `amount` of an unallocated advance Payment Entry against a submitted bill via the
	native Payment Reconciliation tool (honours a partial allocation)."""
	pr = frappe.new_doc("Payment Reconciliation")
	pr.company = pi.company
	pr.party_type = "Supplier"
	pr.party = pi.supplier
	pr.receivable_payable_account = _payable_for(pi.supplier, pi.company)
	pr.get_unreconciled_entries()
	inv_d = [i.as_dict() for i in pr.invoices if i.invoice_number == pi.name]
	pay_d = [p.as_dict() for p in pr.payments if p.reference_name == pe.name]
	if not inv_d or not pay_d:
		frappe.throw(_("Could not find the advance or the bill among unreconciled entries."))
	pr.allocate_entries({"invoices": inv_d, "payments": pay_d})
	matched = False
	for a in pr.allocation:
		if a.reference_name == pe.name and a.invoice_number == pi.name:
			a.allocated_amount = amount
			matched = True
		else:
			a.allocated_amount = 0
	pr.set("allocation", [a for a in pr.allocation if flt(a.allocated_amount) > 0])
	if not matched or not pr.allocation:
		frappe.throw(_("Allocation could not be prepared."))
	pr.reconcile()


@frappe.whitelist(methods=["POST"])
def link_advance(name: str, payment_entry: str, amount: str | float):
	"""Adjust `amount` of a supplier advance against this bill, reducing its outstanding."""
	pi = frappe.get_doc(PI, name)
	pi.check_permission("write")
	check_can_adjust_advance()
	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Enter an allocation greater than zero."))

	pe = frappe.get_doc(PE, payment_entry)
	if pe.docstatus != 1 or pe.payment_type != "Pay" or pe.party != pi.supplier:
		frappe.throw(_("{0} is not an advance to this supplier.").format(payment_entry))
	# On-account advance being adjusted — flag it durably so it always reads as an advance
	# (not a payment), even once fully consumed, and to backfill entries made before this flag.
	if not pe.get("custom_is_bs_advance"):
		frappe.db.set_value(PE, payment_entry, "custom_is_bs_advance", 1, update_modified=False)
	available = flt(pe.unallocated_amount)
	if amount > available + 0.01:
		frappe.throw(_("Only {0} is unadjusted on {1}.").format(available, payment_entry))

	if pi.docstatus == 0:
		existing = next(
			(a for a in pi.advances if a.reference_type == PE and a.reference_name == payment_entry), None
		)
		prior = flt(existing.allocated_amount) if existing else 0
		other_rows = sum(flt(a.allocated_amount) for a in pi.advances if a is not existing)
		committed_elsewhere = flt(_draft_committed([payment_entry]).get(payment_entry, 0)) - prior
		pe_room = available - committed_elsewhere - prior
		bill_room = flt(pi.grand_total) - other_rows - prior
		room = min(pe_room, bill_room)
		if room <= 0.01:
			frappe.throw(_("This advance is already fully adjusted against the bill."))
		if amount > room + 0.01:
			frappe.throw(
				_("At most {0} more of {1} can be adjusted against this bill.").format(room, payment_entry)
			)
		if existing:
			existing.advance_amount = available
			existing.allocated_amount = prior + amount
		else:
			pi.append(
				"advances",
				{
					"reference_type": PE,
					"reference_name": payment_entry,
					"advance_amount": available,
					"allocated_amount": amount,
					"remarks": pe.remarks,
				},
			)
		pi.flags.ignore_permissions = True
		pi.save()
	elif pi.docstatus == 1:
		if flt(pi.outstanding_amount) <= 0.01:
			frappe.throw(_("This bill is already settled."))
		_reconcile_advance(pi, pe, min(amount, flt(pi.outstanding_amount)))
	else:
		frappe.throw(_("A cancelled bill cannot take advances."))
	return {"payment": _payment_summary(name)}


@frappe.whitelist(methods=["POST"])
def unlink_advance(name: str, payment_entry: str):
	"""Reverse an advance adjustment — remove the draft `advances` row, or unreconcile the
	Payment Entry from a submitted bill (native Unreconcile Payment)."""
	pi = frappe.get_doc(PI, name)
	pi.check_permission("write")
	check_can_adjust_advance()
	if pi.docstatus == 0:
		pi.set(
			"advances",
			[a for a in pi.advances if not (a.reference_type == PE and a.reference_name == payment_entry)],
		)
		pi.flags.ignore_permissions = True
		pi.save()
	elif pi.docstatus == 1:
		from buildsuite_core.utils.payment import unreconcile_advance

		unreconcile_advance(pi.company, payment_entry, PI, pi.name)
	else:
		frappe.throw(_("Nothing to unlink on a cancelled bill."))
	return {"payment": _payment_summary(name)}


# --------------------------------------------------------------------------- #
# Pickers
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def list_pay_accounts(company: str | None = None):
	"""Bank/Cash accounts a bill can be paid FROM — the active (default) company."""
	company = company or default_company()
	return frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
		fields=["name", "account_type"],
		order_by="account_type, name",
	)


@frappe.whitelist()
def list_tax_templates(company: str | None = None):
	filters = {"disabled": 0}
	if company:
		filters["company"] = company
	return frappe.get_all(
		"Purchase Taxes and Charges Template", filters=filters, fields=["name", "title"], order_by="title asc"
	)


@frappe.whitelist()
def get_tax_template_rows(template: str):
	"""A template's tax rows, for someone who may pick the template (select, which read implies)."""
	doc = frappe.get_doc("Purchase Taxes and Charges Template", template)
	doc.check_permission("select")
	return _tax_template_rows(doc)


def _template_rows(template):
	"""save_bill's expansion of the bill's own template: no picker check, as before."""
	return _tax_template_rows(frappe.get_doc("Purchase Taxes and Charges Template", template))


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
def supplier_withholding_category(supplier: str):
	"""The withholding category set on a supplier: a new bill starts with TDS on, in it, as in Desk."""
	if not supplier or not frappe.has_permission("Supplier", "read", doc=supplier):
		return None
	return frappe.db.get_value("Supplier", supplier, "tax_withholding_category")


@frappe.whitelist()
def list_withholding_categories():
	return frappe.get_all("Tax Withholding Category", pluck="name", order_by="name asc")


@frappe.whitelist()
def get_terms(name: str):
	from buildsuite_core.api.invoice import _html_to_text

	return {"terms": _html_to_text(frappe.db.get_value("Terms and Conditions", name, "terms"))}


@frappe.whitelist()
def list_payment_modes():
	return frappe.get_all("Mode of Payment", fields=["name"], order_by="name", pluck="name")


@frappe.whitelist()
def supplier_bill_purchase_orders(names: str | list | None = None):
	"""{bill: [purchase orders]} for the supplier bills a list is showing. ERPNext keeps the order on
	each bill LINE (a bill can take lines from several orders), not on the bill. Only bills the user
	may read are answered; a bill raised directly (no order) maps to []."""
	names = frappe.parse_json(names) if isinstance(names, str) else names
	names = [n for n in (names or []) if isinstance(n, str)][:500]
	if not names:
		return {}
	readable = frappe.get_list(PI, filters={"name": ["in", names]}, pluck="name", limit_page_length=0)
	out = {n: [] for n in readable}
	if not readable:
		return out
	for row in frappe.get_all(
		"Purchase Invoice Item",
		filters={"parent": ["in", readable], "parenttype": PI},
		fields=["parent", "purchase_order"],
		order_by="parent, idx",
	):
		if row.purchase_order and row.purchase_order not in out[row.parent]:
			out[row.parent].append(row.purchase_order)
	return out
