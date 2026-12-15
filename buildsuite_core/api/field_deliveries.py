# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): deliveries on site (prototype S231, SiteDeliveriesFlow).

	get_deliveries               a project's purchase orders still awaiting delivery, with what
	                             each one carries, for the phone's cards. count_open_deliveries is
	                             the same count for the project home's Deliveries tile.
	get_delivery                 one order's lines to confirm: ordered, received, still to come
	confirm_delivery             a draft Purchase Receipt against the order, built as the desk's
	                             save_purchase_receipt builds one
	search_delivery_masters      suppliers or items to pick when something arrived without a PO
	capture_unmatched_delivery   a draft Purchase Receipt with no purchase order, for the office to
	                             review and post (the prototype's "unmatched receipt")

Who sees deliveries: whoever reads purchase orders, on a project they can read, exactly as on the
desk. Orders are read with frappe.get_list and the receipt is mapped and saved as the person, so
the phone and the web follow one rule (permissions/setup.py PURCHASE_ORDER_ROLE_PERMS).

A receipt takes no more than ERPNext allows, by ERPNext's own rule (StatusUpdater.validate_qty,
which refuses an over-receipt when the receipt is posted): only a stock item is limited, to what
was ordered plus the over-receipt allowance (the Item's own Over Receipt/Delivery Allowance, else
Stock Settings'), and not at all for someone with the role Stock Settings lets over-receive. A
non-stock line, or a line ordered with no quantity, has no limit. A line already fully received is
not received again (ERPNext's order-to-receipt mapping leaves it out). An unmatched delivery has no
order, so no limit.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from buildsuite_core.api.procurement_docs import (
	PURCHASE_ORDER,
	PURCHASE_RECEIPT,
	_apply_receipt_lines,
	_company_for,
	_default_warehouse,
	_make_purchase_receipt,
	_project_name,
)
from buildsuite_core.utils.field_paging import PAGE_LENGTH, like_or_filters, page_args

# An order still awaiting delivery. Kept identical to api.field.get_project's Deliveries tile,
# so the list the tile opens has the tile's count.
OPEN_ORDER_FILTERS = {
	"docstatus": 1,
	"per_received": ["<", 100],
	"status": ["not in", ["On Hold", "Closed", "Completed", "Cancelled"]],
}
MAX_LINES = 100
# How many suppliers or items a typeahead offers at once.
SEARCH_HITS = 10

# What the unmatched-delivery pickers may search, and the field each shows as its label.
_MASTERS = {"Supplier": "supplier_name", "Item": "item_name"}

# The list's search covers the order id and who delivers it.
_SEARCH_FIELDS = ("name", "supplier", "supplier_name")
# The list's sorts: "latest" (the default) is the latest expected date first, "soonest" the
# earliest. Either way an order with no expected date comes after the dated ones, newest order first.
_SORTS = {
	"latest": "schedule_date desc, transaction_date desc, name desc",
	"soonest": "schedule_date asc, transaction_date desc, name asc",
}
_UNDATED_ORDER = "transaction_date desc, name desc"


def _chip_filters(chip):
	"""The list's filter chips, as extra filters: overdue, due this week (today and the 6 days after
	it) or partly received. Anything else is All."""
	today = nowdate()
	# Frappe compares a missing date as the earliest one, so an order with no expected date is
	# left out explicitly: it is neither overdue nor due this week.
	if chip == "overdue":
		return [*_DATED, ["schedule_date", "<", today]]
	if chip == "week":
		return [*_DATED, ["schedule_date", ">=", today], ["schedule_date", "<=", add_days(today, 6)]]
	if chip == "partly":
		return [["per_received", ">", 0]]
	return []


def _project(project):
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	return doc


def _open_orders(project, extra=None, or_filters=None, **query):
	"""The project's open orders (narrowed by `extra` filters and `or_filters`), read as the person
	(frappe.get_list), or None when they may not read purchase orders."""
	if not frappe.has_permission(PURCHASE_ORDER, "read"):
		return None
	filters = [
		[field, *(cond if isinstance(cond, list) else ["=", cond])]
		for field, cond in OPEN_ORDER_FILTERS.items()
	]
	query["filters"] = [*filters, ["project", "=", project], *(extra or [])]
	return frappe.get_list(PURCHASE_ORDER, or_filters=or_filters or None, **query)


def count_open_deliveries(project: str) -> int | None:
	"""How many of the project's orders are still awaiting delivery, for the project home's
	Deliveries tile; None when the person may not see the project's deliveries. Same rule and
	filters as get_deliveries, so the tile's number is the list's length."""
	if not frappe.has_permission("Project", "read", doc=project):
		return None
	return _count_open(project)


def _count_open(project, extra=None, or_filters=None):
	rows = _open_orders(project, extra, or_filters, fields=[{"COUNT": "name", "as": "n"}])
	if rows is None:
		return None
	return cint(rows[0].n) if rows else 0


_DATED = [["schedule_date", "is", "set"]]
_UNDATED = [["schedule_date", "is", "not set"]]
_ORDER_FIELDS = ["name", "supplier", "supplier_name", "schedule_date", "per_received", "status"]


def _page_of_orders(project, start, page_length, extra, or_filters, sort):
	"""One page of the open orders: the dated ones in the chosen order, then those with no expected
	date, newest order first. The query builder takes no expression in ORDER BY, so the dated and
	the undated orders are read as two runs, one after the other. Asks for one row more than the
	page to know whether there is another."""
	want = page_length + 1
	dated_total = _count_open(project, [*extra, *_DATED], or_filters) or 0
	rows = []
	if start < dated_total:
		rows = _open_orders(
			project,
			[*extra, *_DATED],
			or_filters,
			fields=_ORDER_FIELDS,
			order_by=_SORTS.get(sort) or _SORTS["latest"],
			limit_start=start,
			limit_page_length=want,
		)
	if len(rows) < want:
		rows += _open_orders(
			project,
			[*extra, *_UNDATED],
			or_filters,
			fields=_ORDER_FIELDS,
			order_by=_UNDATED_ORDER,
			limit_start=max(start - dated_total, 0),
			limit_page_length=want - len(rows),
		)
	return rows


@frappe.whitelist()
def get_deliveries(
	project: str,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
	search: str | None = None,
	status_filter: str | None = None,
	sort: str | None = None,
) -> dict:
	"""A page of the project's open purchase orders, each with its item count and first item:
	{project, project_name, rows, has_more, total}. `search` matches the order id or the supplier,
	`status_filter` is a chip (overdue / week / partly) and `sort` "latest" (default) or "soonest";
	all are applied on the server, so `total` counts every match. For whoever reads purchase orders
	on a project they can read; anyone else gets none, as the tile shows none."""
	doc = _project(project)
	out = {
		"project": doc.name,
		"project_name": doc.project_name or doc.name,
		"rows": [],
		"has_more": False,
		"total": 0,
	}
	extra = _chip_filters(status_filter)
	or_filters = like_or_filters(_SEARCH_FIELDS, search)
	total = _count_open(project, extra, or_filters)
	if not total:
		return out
	start, page_length = page_args(start, page_length)
	orders = _page_of_orders(project, start, page_length, extra, or_filters, sort)
	out["has_more"] = len(orders) > page_length
	out["total"] = total
	orders = orders[:page_length]
	if not orders:
		return out
	# The orders were just read with the person's permission, so their lines may be read too; only
	# the page's orders are looked at.
	lines = {}
	for row in frappe.get_all(
		"Purchase Order Item",
		filters={"parenttype": PURCHASE_ORDER, "parent": ["in", [o.name for o in orders]]},
		fields=["parent", "item_code", "item_name"],
		order_by="parent asc, idx asc",
	):
		lines.setdefault(row.parent, []).append(row)
	for o in orders:
		items = lines.get(o.name, [])
		first = items[0] if items else None
		out["rows"].append(
			{
				"name": o.name,
				"supplier": o.supplier,
				"supplier_name": o.supplier_name or o.supplier,
				"schedule_date": str(o.schedule_date) if o.schedule_date else None,
				"per_received": flt(o.per_received),
				"status": o.status,
				"item_count": len(items),
				"first_item": (first.item_name or first.item_code) if first else "",
			}
		)
	return out


def _order_for_delivery(purchase_order):
	"""The submitted order, once the person may read it and its project (as on the desk)."""
	po = frappe.get_doc(PURCHASE_ORDER, purchase_order)
	po.check_permission("read")
	if po.project and not frappe.has_permission("Project", "read", doc=po.project):
		frappe.throw(_("Not permitted to receive against {0}").format(purchase_order), frappe.PermissionError)
	if po.docstatus != 1:
		frappe.throw(_("{0} is not an order awaiting delivery.").format(purchase_order))
	return po


def _over_receipt_allowance(item_code):
	"""ERPNext's over-receipt allowance for the item, in percent: the Item's own Over
	Receipt/Delivery Allowance when set, else Stock Settings' (a receipt against an order reads no
	Buying Settings field). ERPNext's own get_allowance_for, with a fallback for an older ERPNext."""
	try:
		from erpnext.controllers.status_updater import get_allowance_for
	except ImportError:
		own = flt(frappe.get_cached_value("Item", item_code, "over_delivery_receipt_allowance"))
		return own or flt(frappe.db.get_single_value("Stock Settings", "over_delivery_receipt_allowance"))
	return flt(get_allowance_for(item_code, qty_or_amount="qty")[0])


def _may_over_receive():
	"""The person has the role Stock Settings lets receive past the allowance."""
	role = frappe.db.get_single_value("Stock Settings", "role_allowed_to_over_deliver_receive")
	return bool(role) and role in frappe.get_roles()


def _line_allowance(it, unlimited):
	"""The over-receipt allowance (percent) ERPNext holds the order line to, or None when it holds
	it to none: ERPNext checks only a stock item ordered with a quantity, and only for someone
	without the over-receive role (erpnext.controllers.status_updater: validate_qty,
	fetch_items_with_pending_qty, check_overflow_with_allowance)."""
	if unlimited or not flt(it.qty):
		return None
	if not cint(frappe.get_cached_value("Item", it.item_code, "is_stock_item")):
		return None
	return _over_receipt_allowance(it.item_code)


def _receivable(it, unlimited):
	"""How much more of the order line may be received now, or None for no limit. A line already
	fully received is not mapped into a receipt again, so nothing more; otherwise ERPNext's most
	(the ordered quantity plus the allowance) less what is already received."""
	qty, received = flt(it.qty), flt(it.received_qty)
	if qty and received >= qty:
		return 0.0
	allowance = _line_allowance(it, unlimited)
	if allowance is None:
		return None
	most = qty * (100 + allowance) / 100
	return max(0.0, flt(most - received, it.precision("qty")))


@frappe.whitelist()
def get_delivery(purchase_order: str) -> dict:
	"""One order to confirm on site: who delivers, when it is expected, its status (nothing is
	received against an order on hold or closed) and each line's ordered, received, still-to-come
	and still-receivable quantity (`receivable`: ERPNext's most for the line, the ordered quantity
	plus its over-receipt allowance, less what is received; None for no limit, as for a non-stock
	item or someone with the over-receive role; 0 once fully received). Delivery facts only (no
	rates)."""
	from buildsuite_core.utils.uom import whole_number_uoms

	po = _order_for_delivery(purchase_order)
	unlimited = _may_over_receive()
	whole = whole_number_uoms(it.uom for it in po.items)
	return {
		"name": po.name,
		"supplier": po.supplier,
		"supplier_name": po.supplier_name or po.supplier,
		"project": po.project,
		"project_name": _project_name(po.project),
		"schedule_date": str(po.schedule_date) if po.schedule_date else None,
		"status": po.status,
		"per_received": flt(po.per_received),
		"blocked": po.status in ("On Hold", "Closed"),
		"items": [
			{
				"name": it.name,
				"item_code": it.item_code,
				"item_name": it.item_name,
				"uom": it.uom,
				"whole_number": it.uom in whole,
				"qty": flt(it.qty),
				"received_qty": flt(it.received_qty),
				"remaining": max(0.0, flt(it.qty) - flt(it.received_qty)),
				"receivable": _receivable(it, unlimited),
			}
			for it in po.items
		],
	}


def _check_over_receipt(po, doc):
	"""Refuse what ERPNext would refuse when the receipt is posted, already when it is saved:
	an order line whose received quantity (what is already received plus this receipt's lines
	against it) is over the ordered quantity by more than its allowance, with ERPNext's 0.01%
	margin (StatusUpdater.check_overflow_with_allowance)."""
	unlimited = _may_over_receive()
	by_name = {it.name: it for it in po.items}
	incoming = {}
	for row in doc.items:
		if row.purchase_order_item in by_name:
			incoming[row.purchase_order_item] = incoming.get(row.purchase_order_item, 0.0) + flt(
				row.received_qty
			)
	for name, qty in incoming.items():
		line = by_name[name]
		allowance = _line_allowance(line, unlimited)
		if allowance is None:
			continue
		ordered = flt(line.qty)
		overflow_percent = (flt(line.received_qty) + qty - ordered) / ordered * 100
		if overflow_percent - allowance <= 0.01:
			continue
		most = _receivable(line, unlimited) or 0.0
		frappe.throw(
			_(
				"{0}: {1} {2} is over the limit by {3}. At most {4} more can be received against {5}. "
				'To allow over receipt, update "Over Receipt/Delivery Allowance" in Stock Settings or the Item.'
			).format(
				frappe.bold(line.item_name or line.item_code),
				qty,
				line.uom or "",
				flt(qty - most, line.precision("qty")),
				most,
				po.name,
			),
			title=_("Limit Crossed"),
		)


@frappe.whitelist(methods=["POST"])
def confirm_delivery(purchase_order: str, items: str | list, posting_date: str | None = None) -> dict:
	"""A DRAFT Purchase Receipt against the order, built as the desk's save_purchase_receipt builds
	one, as the person: ERPNext's order-to-receipt mapping, then the received quantities (zero lines
	dropped, none over the allowance) and the project's store. Posting it is a separate step
	(submit_purchase_receipt), so photos attach first and a failed posting keeps the draft."""
	frappe.has_permission(PURCHASE_RECEIPT, "create", throw=True)
	po = _order_for_delivery(purchase_order)
	lines = frappe.parse_json(items) if isinstance(items, str) else items
	lines = [l for l in (lines or []) if isinstance(l, dict)]
	doc = _make_purchase_receipt(purchase_order)
	_apply_receipt_lines(doc, lines)
	if not doc.get("items"):
		frappe.throw(_("Enter at least one received quantity."))
	_check_over_receipt(po, doc)
	doc.posting_date = posting_date or nowdate()
	doc.set_posting_time = 1
	doc.insert()
	return {"name": doc.name, "purchase_order": purchase_order, "project": doc.project}


@frappe.whitelist()
def search_delivery_masters(doctype: str, txt: str = "") -> dict:
	"""Suppliers or items matching what the person typed, for the unmatched-delivery form:
	{rows: [{value, label}], has_more}; an item also carries its stock unit (uom) and whether that
	unit takes whole numbers only (whole_number). A typeahead, so at most SEARCH_HITS rows; has_more tells the
	screen to ask the person to keep typing. Read with their permissions (frappe.get_list); select
	access is enough, as for a link field."""
	if doctype not in _MASTERS:
		frappe.throw(_("Not allowed."), frappe.PermissionError)
	if not (frappe.has_permission(doctype, "select") or frappe.has_permission(doctype, "read")):
		frappe.throw(_("Not permitted to read {0}").format(_(doctype)), frappe.PermissionError)
	label = _MASTERS[doctype]
	filters = {"disabled": 0}
	if doctype == "Item":
		# A template item is never received itself, only its variants.
		filters["has_variants"] = 0
	txt = (txt or "").strip()
	or_filters = {"name": ["like", f"%{txt}%"], label: ["like", f"%{txt}%"]} if txt else None
	fields = ["name", label]
	if doctype == "Item":
		fields.append("stock_uom")
	rows = frappe.get_list(
		doctype,
		filters=filters,
		or_filters=or_filters,
		fields=fields,
		order_by=f"{label} asc",
		limit=SEARCH_HITS + 1,
	)
	has_more = len(rows) > SEARCH_HITS
	rows = rows[:SEARCH_HITS]
	out = [{"value": r.name, "label": r.get(label) or r.name} for r in rows]
	if doctype == "Item":
		from buildsuite_core.utils.uom import whole_number_uoms

		whole = whole_number_uoms(r.stock_uom for r in rows)
		for row, r in zip(out, rows, strict=True):
			row["uom"] = r.stock_uom
			row["whole_number"] = r.stock_uom in whole
	return {"rows": out, "has_more": has_more}


@frappe.whitelist(methods=["POST"])
def capture_unmatched_delivery(project: str, supplier: str, items: str | list) -> dict:
	"""Something arrived on site with no purchase order: a DRAFT Purchase Receipt on the project
	(company from the project, the project's store as warehouse), remarked for the office, who link
	or raise the paperwork and then post it. Nothing is posted to stock from the phone."""
	frappe.has_permission(PURCHASE_RECEIPT, "create", throw=True)
	doc_project = _project(project)
	lines = frappe.parse_json(items) if isinstance(items, str) else items
	lines = [l for l in (lines or []) if isinstance(l, dict) and l.get("item_code") and flt(l.get("qty")) > 0]
	if not supplier or not frappe.db.exists("Supplier", supplier):
		frappe.throw(_("Pick who delivered it."))
	if not lines:
		frappe.throw(_("Add at least one item that arrived."))
	if len(lines) > MAX_LINES:
		frappe.throw(_("A delivery can have at most {0} items.").format(MAX_LINES))

	company = _company_for(doc_project.name)
	warehouse = _default_warehouse(company, doc_project.name)
	doc = frappe.new_doc(PURCHASE_RECEIPT)
	doc.update(
		{
			"supplier": supplier,
			"company": company,
			"project": doc_project.name,
			"posting_date": nowdate(),
			"set_warehouse": warehouse,
			"remarks": _(
				"Delivered to {0} without a purchase order; captured on site for the office to resolve."
			).format(_project_name(doc_project.name) or doc_project.name),
		}
	)
	for line in lines:
		qty = flt(line.get("qty"))
		doc.append(
			"items",
			{
				"item_code": line["item_code"],
				"qty": qty,
				"received_qty": qty,
				"warehouse": warehouse,
				"project": doc_project.name,
			},
		)
	doc.insert()
	return {"name": doc.name, "items": cint(len(doc.items))}
