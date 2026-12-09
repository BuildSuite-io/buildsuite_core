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

Who sees deliveries: whoever reads purchase orders (as on the desk), and whoever may record a
Purchase Receipt on a project they can read. The site team (Site Engineer, Foreman) is the second
kind: they confirm deliveries but do not read purchase orders on the desk (prototype goodsReceipt
without readPurchaseOrder), so for them the orders are read with get_all, pinned to the project,
and only delivery facts are returned.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from buildsuite_core.api.procurement_docs import (
	PURCHASE_ORDER,
	PURCHASE_RECEIPT,
	_apply_receipt_lines,
	_company_for,
	_default_warehouse,
	_make_purchase_receipt,
	_project_name,
)
from buildsuite_core.utils.session import as_administrator

# An order still awaiting delivery. Kept identical to api.field.get_project's Deliveries tile,
# so the list the tile opens has the tile's count.
OPEN_ORDER_FILTERS = {
	"docstatus": 1,
	"per_received": ["<", 100],
	"status": ["not in", ["On Hold", "Closed", "Completed", "Cancelled"]],
}
# A project rarely has this many orders open at once; the cap keeps the phone's list bounded.
MAX_ORDERS = 200
MAX_LINES = 100

# What the unmatched-delivery pickers may search, and the field each shows as its label.
_MASTERS = {"Supplier": "supplier_name", "Item": "item_name"}


def _project(project):
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	return doc


def _sees_all_orders():
	"""Someone who reads purchase orders on the desk sees them as the desk does (get_list)."""
	return frappe.has_permission(PURCHASE_ORDER, "read")


def _receives_on(project):
	"""Someone who may record a receipt on a project they can read receives its deliveries,
	without reading purchase orders on the desk (the prototype's site team: goodsReceipt without
	readPurchaseOrder)."""
	return (
		bool(project)
		and frappe.has_permission(PURCHASE_RECEIPT, "create")
		and frappe.has_permission("Project", "read", doc=project)
	)


def _open_orders(project, **query):
	"""The project's open orders, or None when the person may not see its deliveries."""
	query["filters"] = {**OPEN_ORDER_FILTERS, "project": project}
	if _sees_all_orders():
		return frappe.get_list(PURCHASE_ORDER, **query)
	if _receives_on(project):
		# get_all, not get_list: the site team may not read purchase orders on the desk, yet confirms
		# their deliveries. The read is pinned to one project they can read and to open orders, and
		# only delivery facts leave this module (no rates, amounts or terms).
		return frappe.get_all(PURCHASE_ORDER, **query)
	return None


def count_open_deliveries(project: str) -> int | None:
	"""How many of the project's orders are still awaiting delivery, for the project home's
	Deliveries tile; None when the person may not see the project's deliveries. Same rule and
	filters as get_deliveries, so the tile's number is the list's length."""
	if not frappe.has_permission("Project", "read", doc=project):
		return None
	rows = _open_orders(project, fields=[{"COUNT": "name", "as": "n"}])
	if rows is None:
		return None
	return cint(rows[0].n) if rows else 0


@frappe.whitelist()
def get_deliveries(project: str) -> dict:
	"""The project's open purchase orders, earliest expected first (no date last), each with its
	item count and first item. For whoever reads purchase orders, or may record a receipt on this
	project; anyone else gets none, as the tile shows none."""
	doc = _project(project)
	out = {"project": doc.name, "project_name": doc.project_name or doc.name, "orders": []}
	orders = _open_orders(
		project,
		fields=["name", "supplier", "supplier_name", "schedule_date", "per_received", "status"],
		order_by="schedule_date asc, name asc",
		limit=MAX_ORDERS,
	)
	if not orders:
		return out
	# The orders were just read under the rule above, so their lines may be read too.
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
		out["orders"].append(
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
	# Orders with no expected date go last, as on the prototype.
	out["orders"].sort(key=lambda o: o["schedule_date"] or "9999-12-31")
	return out


def _order_for_delivery(purchase_order):
	"""The submitted order, once the person may receive against it: they read purchase orders, or
	may record a receipt on the order's project and read that project."""
	po = frappe.get_doc(PURCHASE_ORDER, purchase_order)
	if not (po.has_permission("read") or _receives_on(po.project)):
		frappe.throw(_("Not permitted to receive against {0}").format(purchase_order), frappe.PermissionError)
	if po.docstatus != 1:
		frappe.throw(_("{0} is not an order awaiting delivery.").format(purchase_order))
	return po


@frappe.whitelist()
def get_delivery(purchase_order: str) -> dict:
	"""One order to confirm on site: who delivers, when it is expected, its status (nothing is
	received against an order on hold or closed) and each line's ordered, received and still-to-come
	quantity. Delivery facts only (no rates or amounts)."""
	po = _order_for_delivery(purchase_order)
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
				"qty": flt(it.qty),
				"received_qty": flt(it.received_qty),
				"remaining": max(0.0, flt(it.qty) - flt(it.received_qty)),
			}
			for it in po.items
		],
	}


@frappe.whitelist()
def confirm_delivery(purchase_order: str, items: str | list, posting_date: str | None = None) -> dict:
	"""A DRAFT Purchase Receipt against the order, built as the desk's save_purchase_receipt builds
	one: ERPNext's order-to-receipt mapping, then the received quantities (zero lines dropped) and
	the project's store. Posting it is a separate step (submit_purchase_receipt), so photos attach
	first and a failed posting keeps the draft."""
	frappe.has_permission(PURCHASE_RECEIPT, "create", throw=True)
	_order_for_delivery(purchase_order)
	lines = frappe.parse_json(items) if isinstance(items, str) else items
	lines = [l for l in (lines or []) if isinstance(l, dict)]
	# Only the mapping runs elevated: ERPNext's mapper checks read on the source order, which the
	# site team lacks. It builds an unsaved document; nothing is written as Administrator.
	with as_administrator():
		doc = _make_purchase_receipt(purchase_order)
	_apply_receipt_lines(doc, lines)
	if not doc.get("items"):
		frappe.throw(_("Enter at least one received quantity."))
	doc.posting_date = posting_date or nowdate()
	doc.set_posting_time = 1
	# The mapping ran as Administrator; the receipt is the person's.
	doc.owner = frappe.session.user
	for row in doc.items:
		row.owner = frappe.session.user
	doc.insert()
	return {"name": doc.name, "purchase_order": purchase_order, "project": doc.project}


@frappe.whitelist()
def search_delivery_masters(doctype: str, txt: str = "") -> list[dict]:
	"""Suppliers or items matching what the person typed, for the unmatched-delivery form. Read
	with their permissions (frappe.get_list); select access is enough, as for a link field."""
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
	rows = frappe.get_list(
		doctype,
		filters=filters,
		or_filters=or_filters,
		fields=["name", label],
		order_by=f"{label} asc",
		limit=10,
	)
	return [{"value": r.name, "label": r.get(label) or r.name} for r in rows]


@frappe.whitelist()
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
