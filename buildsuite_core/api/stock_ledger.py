# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock Ledger (Stock workspace): one row per movement line, newest first, with the item's balance
in that warehouse after it and the document behind it.

Read from ERPNext's own Stock Ledger Entry, so the balance is the one ERPNext keeps
(`qty_after_transaction`, worked out over every movement): a filtered row still shows the true
balance. Cancelled movements are left out. Paged on the server.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.utils.project import company_scope

ROUTE = "/stock/report/stock-ledger"
PAGE_LENGTH = 100
MAX_PAGE_LENGTH = 500
# The purposes the filter offers. A Purchase Receipt is its own voucher; the others are Stock
# Entry purposes.
PURPOSES = ("Purchase Receipt", "Material Issue", "Material Transfer", "Material Receipt")


def _check_access():
	if not is_route_permitted(ROUTE) or not frappe.has_permission("Stock Ledger Entry", "read"):
		frappe.throw(_("You are not permitted to open the Stock Ledger."), frappe.PermissionError)


def _base_filters() -> dict:
	filters = {"is_cancelled": 0}
	company = company_scope()
	if company:
		filters["company"] = company
	return filters


def _project_warehouses(project: str) -> list[str]:
	return frappe.get_all("Warehouse", filters={"project": project}, pluck="name")


def _narrow(filters: dict, project=None, warehouse=None, item=None, purpose=None) -> dict | None:
	"""The ledger filters for the chosen project, warehouse, item and purpose. None when nothing can
	match (a purpose with no documents)."""
	f = dict(filters)
	if warehouse:
		f["warehouse"] = warehouse
	if project:
		# A project's movements are those in its own stores; a project with none falls back to the
		# project the documents carry.
		stores = _project_warehouses(project)
		if stores:
			if warehouse and warehouse not in stores:
				return None
			if not warehouse:
				f["warehouse"] = ["in", stores]
		else:
			f["project"] = project
	if item:
		f["item_code"] = item
	if purpose == "Purchase Receipt":
		f["voucher_type"] = "Purchase Receipt"
	elif purpose in PURPOSES:
		entries = frappe.get_all(
			"Stock Entry", filters={"purpose": purpose, "docstatus": 1}, pluck="name", limit_page_length=0
		)
		if not entries:
			return None
		f["voucher_type"] = "Stock Entry"
		f["voucher_no"] = ["in", entries]
	return f


def _count(filters) -> int:
	return cint(
		frappe.get_list("Stock Ledger Entry", filters=filters, fields=[{"COUNT": "name", "as": "n"}])[0].n
	)


def _sum(filters) -> float:
	row = frappe.get_list("Stock Ledger Entry", filters=filters, fields=[{"SUM": "actual_qty", "as": "q"}])
	return flt(row[0].q) if row else 0.0


def _distinct(field, filters) -> list[str]:
	return [
		r[field]
		for r in frappe.get_list(
			"Stock Ledger Entry", filters=filters, fields=[field], group_by=field, limit_page_length=0
		)
		if r[field]
	]


def _voucher_route(voucher_type, voucher_no, purpose):
	if voucher_type == "Stock Entry":
		if purpose == "Material Issue":
			return f"/stock/material-issue/{voucher_no}"
		return f"/stock/stock-entries/{voucher_no}"
	if voucher_type == "Purchase Receipt":
		return f"/procurement/receipts/{voucher_no}"
	return None


def _options(base: dict, project=None, warehouse=None) -> dict:
	"""The filter choices: what has moved, whatever the other filters say (items follow the chosen
	project or warehouse)."""
	warehouses = _distinct("warehouse", base)
	wh = {
		w.name: w
		for w in frappe.get_all(
			"Warehouse",
			filters={"name": ["in", warehouses or [""]]},
			fields=["name", "warehouse_name", "project"],
		)
	}
	project_ids = {w.project for w in wh.values() if w.project} | set(_distinct("project", base))
	projects = {
		p.name: p
		for p in frappe.get_all(
			"Project",
			filters={"name": ["in", list(project_ids) or [""]]},
			fields=["name", "project_name", "custom_project_id"],
		)
	}
	item_filters = _narrow(base, project=project, warehouse=warehouse)
	items = _distinct("item_code", item_filters) if item_filters is not None else []
	names = dict(
		frappe.get_all(
			"Item", filters={"name": ["in", items or [""]]}, fields=["name", "item_name"], as_list=True
		)
	)
	return {
		"projects": sorted(
			(
				{"value": p.name, "label": p.project_name or p.name, "hint": p.custom_project_id or ""}
				for p in projects.values()
			),
			key=lambda o: o["label"].lower(),
		),
		"warehouses": sorted(
			({"value": w.name, "label": w.warehouse_name or w.name} for w in wh.values()),
			key=lambda o: o["label"].lower(),
		),
		"items": sorted(
			(
				{"value": i, "label": names.get(i) or i, "hint": i if names.get(i) not in (None, i) else ""}
				for i in items
			),
			key=lambda o: o["label"].lower(),
		),
	}


@frappe.whitelist()
def get_ledger(
	project: str | None = None,
	warehouse: str | None = None,
	item: str | None = None,
	purpose: str | None = None,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
) -> dict:
	"""One page of movements (newest first) for the filters, with how many match, how many there are
	in all, and the filter choices. In / Out totals only when one item in one place is chosen: across
	places a transfer would count on both sides."""
	_check_access()
	start = max(cint(start), 0)
	page_length = min(max(cint(page_length) or PAGE_LENGTH, 1), MAX_PAGE_LENGTH)
	purpose = purpose if purpose in PURPOSES else None

	base = _base_filters()
	filters = _narrow(base, project=project, warehouse=warehouse, item=item, purpose=purpose)
	out = {
		"rows": [],
		"total": 0,
		"all": _count(base),
		"start": start,
		"page_length": page_length,
		"totals": None,
		"options": _options(base, project=project, warehouse=warehouse),
		"purposes": list(PURPOSES),
	}
	if filters is None:
		return out

	out["total"] = _count(filters)
	sles = frappe.get_list(
		"Stock Ledger Entry",
		filters=filters,
		fields=[
			"name",
			"posting_date",
			"warehouse",
			"item_code",
			"actual_qty",
			"qty_after_transaction",
			"stock_uom",
			"voucher_type",
			"voucher_no",
		],
		order_by="posting_datetime desc, creation desc",
		limit_start=start,
		limit_page_length=page_length,
	)

	entries = {s.voucher_no for s in sles if s.voucher_type == "Stock Entry"}
	purpose_of = dict(
		frappe.get_all(
			"Stock Entry",
			filters={"name": ["in", list(entries) or [""]]},
			fields=["name", "purpose"],
			as_list=True,
		)
	)
	wh_names = dict(
		frappe.get_all(
			"Warehouse",
			filters={"name": ["in", list({s.warehouse for s in sles}) or [""]]},
			fields=["name", "warehouse_name"],
			as_list=True,
		)
	)
	item_names = dict(
		frappe.get_all(
			"Item",
			filters={"name": ["in", list({s.item_code for s in sles}) or [""]]},
			fields=["name", "item_name"],
			as_list=True,
		)
	)
	for s in sles:
		p = purpose_of.get(s.voucher_no) if s.voucher_type == "Stock Entry" else s.voucher_type
		qty = flt(s.actual_qty)
		out["rows"].append(
			{
				"id": s.name,
				"date": str(s.posting_date) if s.posting_date else None,
				"warehouse": s.warehouse,
				"warehouse_name": wh_names.get(s.warehouse) or s.warehouse,
				"item": s.item_code,
				"item_name": item_names.get(s.item_code) or s.item_code,
				"purpose": p or s.voucher_type,
				"in_qty": qty if qty > 0 else 0,
				"out_qty": -qty if qty < 0 else 0,
				"balance": flt(s.qty_after_transaction),
				"uom": s.stock_uom or "",
				"voucher_type": s.voucher_type,
				"voucher_no": s.voucher_no,
				"to": _voucher_route(s.voucher_type, s.voucher_no, p),
			}
		)

	if item and (project or warehouse):
		out["totals"] = {
			"in_qty": _sum({**filters, "actual_qty": [">", 0]}),
			"out_qty": -_sum({**filters, "actual_qty": ["<", 0]}),
		}
	return out
