# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock Dashboard (Stock workspace): what is in stock, what moved this week, and what still needs
attention.

Every figure is counted with the filters the list it opens uses, so the number on a tile equals the
list:

	Items in stock               Material at site rows with something left (procurement_report.site_stock)
	Stock entries this week      submitted entries posted in the last 7 days
	Transfers in draft           Material Transfers not submitted yet
	Issues without a cost code   submitted Material Issues with no cost code picked

Stock entries are read with frappe.get_list, so a purpose the user may not read is not counted.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.utils.project import company_scope

ROUTE = "/stock-dashboard"
PURPOSES = ("Material Issue", "Material Transfer", "Material Receipt")
RECENT = 6


def _company() -> dict:
	c = company_scope()
	return {"company": c} if c else {}


def entry_filters() -> dict:
	"""The stock-entry filters behind each tile (as [field, op, value] lists, which the SPA puts in the
	list's ?filters= so the list shows the same rows)."""
	purposes = ["purpose", "in", list(PURPOSES)]
	return {
		"entries_this_week": [
			purposes,
			["docstatus", "=", 1],
			["posting_date", ">=", add_days(nowdate(), -6)],
		],
		"draft_transfers": [["purpose", "=", "Material Transfer"], ["docstatus", "=", 0]],
		"uncoded_issues": [
			["purpose", "=", "Material Issue"],
			["docstatus", "=", 1],
			["custom_cost_code_type", "is", "not set"],
		],
	}


def _count(filters) -> int:
	company = company_scope()
	if company:
		filters = [*filters, ["company", "=", company]]
	return cint(frappe.get_list("Stock Entry", filters=filters, fields=[{"COUNT": "name", "as": "n"}])[0].n)


def _where(row, wh, projects):
	"""Where the entry moved stock: a site store reads as its project, a company warehouse by name."""

	def place(warehouse):
		w = wh.get(warehouse) or {}
		if w.get("project"):
			return projects.get(w["project"]) or w["project"]
		return w.get("warehouse_name") or warehouse or ""

	if row.purpose == "Material Transfer":
		return f"{place(row.from_warehouse)} → {place(row.to_warehouse)}"
	if row.purpose == "Material Receipt":
		return place(row.to_warehouse)
	return projects.get(row.project) or row.project or place(row.from_warehouse)


def _recent() -> list[dict]:
	rows = frappe.get_list(
		"Stock Entry",
		filters={**_company(), "purpose": ["in", list(PURPOSES)], "docstatus": ["<", 2]},
		fields=["name", "purpose", "posting_date", "docstatus", "project", "from_warehouse", "to_warehouse"],
		order_by="posting_date desc, creation desc",
		limit_page_length=RECENT,
	)
	if not rows:
		return []
	names = [r.name for r in rows]
	# The parents above are the ones this user may read; their lines and places are read with them.
	lines = frappe.get_all(
		"Stock Entry Detail",
		filters={"parent": ["in", names]},
		fields=["parent", "item_code", "item_name", "qty", "s_warehouse", "t_warehouse"],
		order_by="idx asc",
	)
	by_parent = {}
	for line in lines:
		by_parent.setdefault(line.parent, []).append(line)
	for r in rows:
		first = (by_parent.get(r.name) or [None])[0]
		if first:
			r.from_warehouse = r.from_warehouse or first.s_warehouse
			r.to_warehouse = r.to_warehouse or first.t_warehouse
	warehouses = {w for r in rows for w in (r.from_warehouse, r.to_warehouse) if w}
	wh = {
		w.name: w
		for w in frappe.get_all(
			"Warehouse",
			filters={"name": ["in", list(warehouses) or [""]]},
			fields=["name", "warehouse_name", "project"],
		)
	}
	project_ids = {r.project for r in rows if r.project} | {w.project for w in wh.values() if w.project}
	projects = dict(
		frappe.get_all(
			"Project",
			filters={"name": ["in", list(project_ids) or [""]]},
			fields=["name", "project_name"],
			as_list=True,
		)
	)
	out = []
	for r in rows:
		items = by_parent.get(r.name) or []
		out.append(
			{
				"name": r.name,
				"purpose": r.purpose,
				"date": str(r.posting_date) if r.posting_date else None,
				"status": {0: "Draft", 1: "Submitted"}.get(r.docstatus, "Cancelled"),
				"where": _where(r, wh, projects),
				"lines": [{"item": i.item_name or i.item_code, "qty": flt(i.qty)} for i in items],
				"to": f"/stock/material-issue/{r.name}"
				if r.purpose == "Material Issue"
				else f"/stock/stock-entries/{r.name}",
			}
		)
	return out


def _site_stock():
	"""(items in stock, one row per project store) from Material at site, the list the tile opens."""
	from buildsuite_core.api.procurement_report import site_stock

	rows = site_stock()
	stores = {}
	for r in rows:
		s = stores.setdefault(
			r["project"], {"project": r["project"], "name": r["project_name"], "in_stock": 0, "out": 0}
		)
		if flt(r["available"]) > 0:
			s["in_stock"] += 1
		else:
			s["out"] += 1
	codes = dict(
		frappe.get_all(
			"Project",
			filters={"name": ["in", [p for p in stores if p] or [""]]},
			fields=["name", "custom_project_id"],
			as_list=True,
		)
	)
	for s in stores.values():
		s["code"] = codes.get(s["project"]) or ""
	by_store = sorted(stores.values(), key=lambda s: (-s["in_stock"], (s["name"] or "").lower()))
	return sum(1 for r in rows if flt(r["available"]) > 0), by_store


@frappe.whitelist()
def get_dashboard() -> dict:
	if not is_route_permitted(ROUTE):
		frappe.throw(_("You are not permitted to open the Stock Dashboard."), frappe.PermissionError)
	filters = entry_filters()
	if not frappe.get_meta("Stock Entry").has_field("custom_cost_code_type"):
		filters.pop("uncoded_issues")  # no cost codes on this site: nothing to count
	items_in_stock, by_store = _site_stock()
	can_read = bool(frappe.has_permission("Stock Entry", "read"))
	return {
		"items_in_stock": items_in_stock,
		**{key: _count(f) if can_read else 0 for key, f in filters.items()},
		"filters": filters,
		"recent": _recent() if can_read else [],
		"by_store": by_store,
		"can_read_entries": can_read,
	}
