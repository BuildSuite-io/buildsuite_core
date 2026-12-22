# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Finance > Suppliers master. Subcontractors ARE suppliers (ERPNext
model) of type "Subcontractor" — this master lists both, so the Vue panel shows a
single unified list where subcontractor rows route into the Subcontract module and
regular suppliers are created / edited here. Contact person / phone / email live on
a linked Contact (see utils.party); "advance paid" is the supplier's unallocated
Payment Entry balance."""

import frappe
from frappe import _

from buildsuite_core.utils.party import (
	can_read_advances,
	primary_contact,
	unallocated_advance,
	upsert_primary_contact,
)

# Regular-supplier types (the modal's options). "Subcontractor" is reserved for the
# Subcontract module's master, so it is not offered here.
_SUPPLIER_TYPES = ("Company", "Individual", "Partnership")


def _trades_by_supplier():
	"""{supplier name: [trade, ...]} for every regular supplier's Trades (one query)."""
	out = {}
	for r in frappe.get_all(
		"Supplier Trade",
		filters={"parenttype": "Supplier", "parentfield": "custom_trades"},
		fields=["parent", "trade"],
		order_by="idx asc",
	):
		out.setdefault(r.parent, []).append(r.trade)
	return out


def _set_trades(doc, trades):
	"""Replace the supplier's Trades with `trades` (names of enabled Construction Trades). A trade
	the supplier already has is kept even if it has since been disabled, so saving the supplier
	with its current list still works."""
	current = {r.trade for r in doc.get("custom_trades") or []}
	wanted = []
	for t in trades or []:
		t = (t or "").strip()
		if t and t not in wanted:
			enabled = frappe.db.get_value("Construction Trade", t, "enabled")
			if enabled is None:
				frappe.throw(_("Trade {0} does not exist.").format(t))
			if not enabled and t not in current:
				frappe.throw(_("Trade {0} is disabled.").format(t))
			wanted.append(t)
	doc.set("custom_trades", [{"trade": t} for t in wanted])


def _default_supplier_group(subcontractor=False):
	if subcontractor:
		return "Subcontractor"
	return (
		frappe.db.get_default("supplier_group")
		or frappe.db.get_value("Supplier Group", {"is_group": 0, "name": ["!=", "Subcontractor"]}, "name")
		or frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
	)


@frappe.whitelist()
def list_suppliers():
	"""Every supplier (incl. subcontractors) with type, trade, tax id, primary contact
	and advance paid — most-recently-updated first. `updated`/`created` are returned so the
	list can be re-sorted by either client-side. Subcontractor rows carry is_subcontractor + trade.
	Read as the user (Supplier read, and their User Permissions); the advance is a Payment Entry
	figure, so it is None for someone who can't read Payment Entries."""
	if not frappe.has_permission("Supplier", "read"):
		frappe.throw(_("You are not permitted to read suppliers."), frappe.PermissionError)
	rows = frappe.get_list(
		"Supplier",
		fields=["name", "supplier_name", "supplier_type", "tax_id", "custom_trade", "modified", "creation"],
		order_by="modified desc",
	)
	sees_advances = can_read_advances()
	trades = _trades_by_supplier()
	out = []
	for s in rows:
		is_sub = s.supplier_type == "Subcontractor"
		contact = primary_contact("Supplier", s.name)
		out.append(
			{
				"id": s.name,
				"name": s.supplier_name,
				"type": s.supplier_type or "",
				"is_subcontractor": is_sub,
				"trade": s.custom_trade or "" if is_sub else "",
				"trades": trades.get(s.name, []),
				"gstin": s.tax_id or "",
				"contactPerson": contact["contact_person"],
				"phone": contact["phone"],
				"email": contact["email"],
				"advance": unallocated_advance("Supplier", s.name) if sees_advances else None,
				"updated": str(s.modified or ""),
				"created": str(s.creation or ""),
			}
		)
	return out


@frappe.whitelist(methods=["POST"])
def create_supplier(
	supplier_name: str,
	supplier_type: str = "Company",
	gstin: str | None = None,
	contact_person: str | None = None,
	phone: str | None = None,
	email: str | None = None,
	trades: list[str] | None = None,
):
	"""Create a regular Supplier (subcontractors are created in the Subcontract module)."""
	supplier_name = (supplier_name or "").strip()
	if not supplier_name:
		frappe.throw(_("Supplier name is required."))
	if not frappe.has_permission("Supplier", "create"):
		frappe.throw(_("You are not permitted to create a supplier."), frappe.PermissionError)

	if supplier_type not in _SUPPLIER_TYPES:
		supplier_type = "Company"
	if frappe.db.exists("Supplier", {"supplier_name": supplier_name}):
		frappe.throw(_("A supplier named {0} already exists.").format(supplier_name))

	doc = frappe.new_doc("Supplier")
	doc.supplier_name = supplier_name
	doc.supplier_type = supplier_type
	doc.supplier_group = _default_supplier_group()
	doc.tax_id = (gstin or "").strip() or None
	_set_trades(doc, trades)
	doc.insert(ignore_permissions=True)

	upsert_primary_contact("Supplier", doc.name, doc.supplier_name, contact_person, phone, email)
	return {"name": doc.name, "supplier_name": doc.supplier_name}


@frappe.whitelist(methods=["POST"])
def update_supplier(
	name: str,
	new_name: str | None = None,
	supplier_type: str | None = None,
	gstin: str | None = None,
	contact_person: str | None = None,
	phone: str | None = None,
	email: str | None = None,
	trades: list[str] | None = None,
):
	"""Update a supplier's name / type / tax id / trades and its primary contact. Subcontractors
	are managed in the Subcontract module, not here. `trades` replaces the list when given."""
	if not frappe.has_permission("Supplier", "write"):
		frappe.throw(_("You are not permitted to edit a supplier."), frappe.PermissionError)

	doc = frappe.get_doc("Supplier", name)
	if doc.supplier_type == "Subcontractor":
		frappe.throw(_("Subcontractors are managed in the Subcontract module."))

	new_name = (new_name or "").strip()
	if new_name and new_name != doc.supplier_name:
		if frappe.db.exists("Supplier", {"supplier_name": new_name, "name": ["!=", name]}):
			frappe.throw(_("A supplier named {0} already exists.").format(new_name))
		doc.supplier_name = new_name

	if supplier_type in _SUPPLIER_TYPES:
		doc.supplier_type = supplier_type
	if gstin is not None:
		doc.tax_id = gstin.strip() or None
	if trades is not None:
		_set_trades(doc, trades)
	doc.save(ignore_permissions=True)

	upsert_primary_contact("Supplier", doc.name, doc.supplier_name, contact_person, phone, email)
	return {"name": doc.name, "supplier_name": doc.supplier_name}


@frappe.whitelist()
def list_construction_trades():
	"""The enabled trades a supplier can be given (the picker's "Add a trade" list)."""
	return frappe.get_list(
		"Construction Trade",
		filters={"enabled": 1},
		pluck="name",
		order_by="name asc",
	)


@frappe.whitelist(methods=["POST"])
def create_construction_trade(trade_name: str):
	"""Add a trade to the Construction Trade master, enabled, from the supplier form's "Create new
	trade". An existing trade is returned as it is; a switched-off one is refused. Needs create
	on Construction Trade."""
	name = (trade_name or "").strip()
	if not name:
		frappe.throw(_("Trade name is required."))
	if frappe.db.exists("Construction Trade", name):
		if not frappe.db.get_value("Construction Trade", name, "enabled"):
			frappe.throw(_("The trade {0} is switched off in Construction Trade.").format(name))
		return {"name": name}
	doc = frappe.get_doc({"doctype": "Construction Trade", "trade_name": name, "enabled": 1})
	doc.insert()
	return {"name": doc.name}


@frappe.whitelist()
def supplier_trade_map():
	"""Every supplier with its trades and primary contact, for the supplier pickers on the RFQ
	and Purchase Order (the trade filter, and the RFQ's checkbox list):
	[{"name", "supplier_name", "trades": [...], "contact_person", "email_id"}], by supplier name."""
	trades = _trades_by_supplier()
	out = []
	for s in frappe.get_list("Supplier", fields=["name", "supplier_name"], order_by="supplier_name asc"):
		contact = primary_contact("Supplier", s.name)
		out.append(
			{
				"name": s.name,
				"supplier_name": s.supplier_name,
				"trades": trades.get(s.name, []),
				"contact_person": contact["contact_person"],
				"email_id": contact["email"],
			}
		)
	return out
