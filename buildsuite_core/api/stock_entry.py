# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Stock Entry for the Stock workspace: every movement in one list, and the form for the two
purposes that are not consumption.

	Material Issue     what a site used (api/material_consumption.py owns its form).
	Material Transfer  from one warehouse to another: a project's site store or a company warehouse.
	Material Receipt   stock coming in with no purchase order: opening stock, client free-issue.

Who may record or read each purpose is permissions/stock_entry.py, applied through the Stock Entry
permission hooks, so frappe.get_list and doc.save() enforce it here. A document's company follows
its warehouse (a site store was made under its project's company).
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from buildsuite_core.permissions.stock_entry import STOCK_ENTRY_PURPOSES, purpose_access
from buildsuite_core.utils import cost_code as cost_codes
from buildsuite_core.utils import expense_booking
from buildsuite_core.utils.amend import amended_copy
from buildsuite_core.utils.list_filters import parse_list_filters
from buildsuite_core.utils.project import company_scope

STOCK_ENTRY = "Stock Entry"
TRANSFER = "Material Transfer"
RECEIPT = "Material Receipt"
FORM_PURPOSES = (TRANSFER, RECEIPT)


@frappe.whitelist()
def list_stock_entries(
	start: int = 0,
	page_length: int = 20,
	search: str | None = None,
	purpose: str | None = None,
	project: str | None = None,
	filters: str | None = None,
) -> dict:
	"""One page of Material Issue / Transfer / Receipt entries, with their items and the project of
	each warehouse, plus total_count for the pager. The purposes the user may not read are left out
	by the Stock Entry permission hook."""
	filter_list = parse_list_filters(filters)
	if purpose in STOCK_ENTRY_PURPOSES:
		filter_list.append(["purpose", "=", purpose])
	else:
		filter_list.append(["purpose", "in", list(STOCK_ENTRY_PURPOSES)])
	# An entry's company follows its project (or its warehouse's), so a list read for one project
	# is not company-scoped: the project pins the company, and the working company would hide every
	# entry of a project under another company. The whole list follows the working company while
	# company awareness is on.
	on_project = bool(project and isinstance(project, str))
	scope = None if on_project else company_scope()
	if scope:
		filter_list.append(["company", "=", scope])
	or_filters = None
	if on_project:
		# On the project, or moving into or out of one of its stores.
		stores = frappe.get_all("Warehouse", filters={"project": project}, pluck="name")
		or_filters = [["project", "=", project]]
		if stores:
			or_filters += [["from_warehouse", "in", stores], ["to_warehouse", "in", stores]]
	if search and isinstance(search, str):
		filter_list.append(["name", "in", _names_matching(search.strip(), filter_list)])

	fields = [
		"name",
		"posting_date",
		"purpose",
		"project",
		"from_warehouse",
		"to_warehouse",
		"owner",
		"docstatus",
	]
	rows = frappe.get_list(
		STOCK_ENTRY,
		filters=filter_list,
		or_filters=or_filters,
		fields=fields,
		order_by="posting_date desc, name desc",
		start=cint(start),
		page_length=cint(page_length),
	)
	total_count = frappe.get_list(
		STOCK_ENTRY,
		filters=filter_list,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "count"}],
	)[0].count
	_attach_items(rows)
	_attach_places(rows)
	return {"rows": rows, "total_count": total_count}


def _names_matching(text: str, filter_list: list) -> list:
	"""Entries whose name, remarks, item or warehouse matches `text` (search reaches child rows)."""
	like = f"%{text}%"
	names = set(
		frappe.get_list(
			STOCK_ENTRY,
			filters=filter_list,
			or_filters=[
				["name", "like", like],
				["remarks", "like", like],
				["from_warehouse", "like", like],
				["to_warehouse", "like", like],
				["project", "like", like],
			],
			pluck="name",
			limit_page_length=0,
		)
	)
	names.update(
		frappe.get_all(
			"Stock Entry Detail",
			or_filters=[["item_code", "like", like], ["item_name", "like", like]],
			pluck="parent",
			parent_doctype=STOCK_ENTRY,
		)
	)
	matching_projects = frappe.get_all("Project", filters={"project_name": ["like", like]}, pluck="name")
	if matching_projects:
		names.update(
			frappe.get_all(STOCK_ENTRY, filters={"project": ["in", matching_projects]}, pluck="name")
		)
	# The list query re-applies the permission hook and the other filters; this only narrows.
	return list(names) or [""]


@frappe.whitelist()
def get_stock_entry(name: str) -> dict:
	"""One entry with its items and warehouses (any of the three purposes)."""
	doc = frappe.get_doc(STOCK_ENTRY, name)
	doc.check_permission("read")
	if doc.purpose not in STOCK_ENTRY_PURPOSES:
		frappe.throw(_("{0} is not a stock movement this workspace shows.").format(name))
	return _serialize(doc)


@frappe.whitelist()
def warehouse_options() -> list:
	"""Leaf warehouses to move stock between: each with its company, and for a site store its
	project and the project's status (a finished project's store is not offered for a new move)."""
	filters = {"is_group": 0, "disabled": 0}
	scope = company_scope()
	if scope:
		filters["company"] = scope
	# get_list decides which warehouses the user may pick (record-level permissions apply); a
	# select-only grant returns names alone, so their details are read for those names.
	names = frappe.get_list("Warehouse", filters=filters, pluck="name", limit_page_length=0)
	if not names:
		return []
	rows = frappe.get_all(
		"Warehouse",
		filters={"name": ["in", names]},
		fields=["name", "warehouse_name", "company", "project"],
		order_by="warehouse_name asc",
	)
	projects = {r.project for r in rows if r.project}
	info = (
		{
			p.name: p
			for p in frappe.get_all(
				"Project",
				filters={"name": ["in", list(projects)]},
				fields=["name", "project_name", "project_status"],
			)
		}
		if projects
		else {}
	)
	booked = expense_booking.projects_with_booked_material()
	for r in rows:
		p = info.get(r.project)
		r.project_name = p.project_name if p else None
		r.project_status = p.project_status if p else None
		# Its material is booked by the supplier's bill (utils.expense_booking).
		r.books_on_invoice = expense_booking.books_on_invoice(r.project)
		# Has (or had) material so booked, which can move with its cost.
		r.has_booked = r.books_on_invoice or r.project in booked
	return rows


@frappe.whitelist()
def get_warehouse_stock(warehouse: str, booked: bool = False) -> list:
	"""Items on hand in one warehouse (`actual_qty`: material on order cannot be moved). `booked`: the
	material whose cost its project has already booked on the supplier's bill instead, which is no
	longer in stock but can still move to another project."""
	if not warehouse or not isinstance(warehouse, str):
		return []
	# Only someone who may move stock asks this; Bin itself carries no BuildSuite grant, so it is
	# read here once the user is known to record transfers and to pick this warehouse.
	if "Material Transfer" not in purpose_access()["create"]:
		frappe.throw(_("You cannot move stock between warehouses."), frappe.PermissionError)
	frappe.has_permission("Warehouse", "select", doc=warehouse, throw=True)
	if cint(booked):
		return _booked_stock(frappe.db.get_value("Warehouse", warehouse, "project"))
	return frappe.get_all(
		"Bin",
		filters={"warehouse": warehouse, "actual_qty": [">", 0]},
		fields=["item_code", "item_code.item_name", "actual_qty as available", "stock_uom as uom"],
		order_by="item_code asc",
	)


def _booked_stock(project) -> list:
	if not project:
		return []
	by_item = {}
	for r in expense_booking.booked_rows(project):
		row = by_item.setdefault(
			r.item_code,
			{"item_code": r.item_code, "item_name": r.item_name, "available": 0, "uom": r.stock_uom},
		)
		row["available"] = flt(row["available"] + r.left, 6)
	return [by_item[code] for code in sorted(by_item)]


@frappe.whitelist(methods=["POST"])
def save_stock_entry(
	purpose: str,
	to_warehouse: str,
	items: str,
	from_warehouse: str | None = None,
	posting_date: str | None = None,
	remarks: str | None = None,
	name: str | None = None,
	move_booked: bool = False,
	cost_code: str | None = None,
) -> dict:
	"""Create or update a Draft Material Transfer or Material Receipt. Nothing moves until it is
	submitted.

	`move_booked`: a transfer of material the source project has already booked on the supplier's bill;
	its cost moves with it. `cost_code`: the destination project's cost code, for material that is
	booked there on arrival (utils.expense_booking)."""
	if purpose not in FORM_PURPOSES:
		frappe.throw(_("A stock entry here is a Material Transfer or a Material Receipt."))
	if name:
		if not frappe.db.exists(STOCK_ENTRY, name):
			frappe.throw(_("Stock entry {0} no longer exists.").format(name))
		doc = frappe.get_doc(STOCK_ENTRY, name)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft can be edited."))
		if doc.purpose != purpose:
			frappe.throw(_("The purpose is fixed once the entry exists."))
	else:
		doc = frappe.new_doc(STOCK_ENTRY)
		doc.stock_entry_type = purpose
		doc.purpose = purpose
		doc.check_permission("create")

	is_transfer = purpose == TRANSFER
	source = from_warehouse if is_transfer else None
	target = _warehouse(to_warehouse)
	if is_transfer:
		if not source:
			frappe.throw(_("Pick the warehouse the material is moving from."))
		src = _warehouse(source)
		if src.name == target.name:
			frappe.throw(_("The two warehouses must differ."))
		if src.company != target.company:
			frappe.throw(_("A transfer stays inside one company: both warehouses must belong to it."))

	date = getdate(posting_date or nowdate())
	if date > getdate(nowdate()):
		frappe.throw(_("The date cannot be in the future."))
	rows = _parse_items(items)

	doc.company = target.company
	# Stock Entry needs a project: material going back to a company warehouse leaves the source's.
	doc.project = target.project or (src.project if is_transfer else None) or None
	doc.set_posting_time = 1
	doc.posting_date = date
	doc.from_warehouse = source
	doc.to_warehouse = target.name
	doc.remarks = remarks or ""
	doc.custom_move_booked = 1 if is_transfer and cint(move_booked) else 0
	code = frappe.parse_json(cost_code) if cost_code else None
	doc.update(cost_codes.to_fields(code if isinstance(code, dict) else None, "custom_"))
	doc.set("items", [])
	for row in rows:
		doc.append(
			"items",
			{
				"item_code": row["item_code"],
				"qty": flt(row["qty"]),
				"s_warehouse": source,
				"t_warehouse": target.name,
			},
		)
	doc.save()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def submit_stock_entry(name: str) -> dict:
	"""Post the movement. ERPNext refuses it when the source holds too little."""
	_guard_workflow()
	doc = _form_entry(name)
	doc.submit()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_stock_entry(name: str) -> dict:
	"""Reverse a posted movement."""
	_guard_workflow()
	doc = _form_entry(name)
	doc.cancel()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def amend_stock_entry(name: str) -> dict:
	"""A draft copy of a cancelled movement; the original stays cancelled."""
	src = _form_entry(name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled entry can be amended."))
	if frappe.db.exists(STOCK_ENTRY, {"amended_from": name}):
		frappe.throw(_("This entry is already amended."))
	amended = amended_copy(src)
	amended.insert()
	return _serialize(amended)


def _guard_workflow():
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(STOCK_ENTRY):
		frappe.throw(_("Stock Entry is governed by a workflow — use a workflow action."))


def _form_entry(name: str):
	"""A Material Transfer or Receipt; submit/cancel check their own permission."""
	doc = frappe.get_doc(STOCK_ENTRY, name)
	doc.check_permission("read")
	if doc.purpose not in FORM_PURPOSES:
		frappe.throw(_("{0} is not a Material Transfer or Material Receipt.").format(name))
	return doc


def _warehouse(name):
	if not name or not isinstance(name, str):
		frappe.throw(_("Pick a warehouse."))
	row = frappe.db.get_value(
		"Warehouse", name, ["name", "company", "project", "is_group", "disabled"], as_dict=True
	)
	if not row or row.is_group or row.disabled:
		frappe.throw(_("Warehouse {0} cannot hold stock.").format(name))
	return row


def _parse_items(payload) -> list:
	rows = frappe.parse_json(payload) or []
	if not isinstance(rows, list):
		frappe.throw(_("Expected a list of items."))
	rows = [r for r in rows if isinstance(r, dict) and r.get("item_code")]
	if not rows:
		frappe.throw(_("Add at least one item."))
	if any(flt(r.get("qty")) <= 0 for r in rows):
		frappe.throw(_("Every item needs a quantity above zero."))
	return rows


def _serialize(doc) -> dict:
	places = _warehouse_places({doc.from_warehouse, doc.to_warehouse} - {None, ""})
	return {
		"name": doc.name,
		"purpose": doc.purpose,
		"posting_date": str(doc.posting_date) if doc.posting_date else None,
		"project": doc.project,
		"company": doc.company,
		"from_warehouse": doc.from_warehouse,
		"to_warehouse": doc.to_warehouse,
		"from_place": places.get(doc.from_warehouse),
		"to_place": places.get(doc.to_warehouse),
		"remarks": doc.remarks,
		"owner": doc.owner,
		"docstatus": doc.docstatus,
		"amended_from": doc.amended_from,
		"move_booked": cint(doc.get("custom_move_booked")),
		"source_bill": doc.get("custom_source_bill"),
		"source_entry": doc.get("custom_source_entry"),
		"cost_code_type": doc.get("custom_cost_code_type"),
		"cost_code_group": doc.get("custom_cost_code_group"),
		"cost_code_item": doc.get("custom_cost_code_item"),
		"cost_code_label": doc.get("custom_cost_code_label"),
		"items": [
			{"item_code": r.item_code, "item_name": r.item_name, "qty": r.qty, "uom": r.uom}
			for r in doc.items
		],
	}


def _warehouse_places(names) -> dict:
	"""warehouse -> {warehouse_name, project, project_name}: a site store reads as its project."""
	names = [n for n in names if n]
	if not names:
		return {}
	rows = frappe.get_all(
		"Warehouse", filters={"name": ["in", names]}, fields=["name", "warehouse_name", "project"]
	)
	projects = {r.project for r in rows if r.project}
	project_names = (
		dict(
			frappe.get_all(
				"Project",
				filters={"name": ["in", list(projects)]},
				fields=["name", "project_name"],
				as_list=True,
			)
		)
		if projects
		else {}
	)
	return {
		r.name: {
			"warehouse_name": r.warehouse_name or r.name,
			"project": r.project,
			"project_name": project_names.get(r.project) if r.project else None,
		}
		for r in rows
	}


def _attach_items(rows: list) -> None:
	if not rows:
		return
	lines = frappe.get_all(
		"Stock Entry Detail",
		filters={"parent": ["in", [r.name for r in rows]]},
		fields=["parent", "item_name", "item_code", "qty", "uom"],
		order_by="idx asc",
		parent_doctype=STOCK_ENTRY,
	)
	by_parent: dict[str, list[dict]] = {}
	for line in lines:
		by_parent.setdefault(line.parent, []).append(
			{"label": line.item_name or line.item_code, "qty": line.qty, "uom": line.uom}
		)
	for row in rows:
		row["items"] = by_parent.get(row.name, [])


def _attach_places(rows: list) -> None:
	places = _warehouse_places({w for r in rows for w in (r.from_warehouse, r.to_warehouse)})
	for row in rows:
		row["from_place"] = places.get(row.from_warehouse)
		row["to_place"] = places.get(row.to_warehouse)
