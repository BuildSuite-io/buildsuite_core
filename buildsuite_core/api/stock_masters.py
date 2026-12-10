# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Stock workspace's masters: Warehouses and Item Groups.

Warehouses come in two kinds on one list: a project's site store (made with the project, carries
its `project`) and a company warehouse (no project: a central store or a yard, added here). The
list pages on the server; for the rows on screen it asks how many items each one holds, read from
Bin, which the stock roles cannot read themselves (a count only, for warehouses the user may read).

Item Groups are ERPNext's tree. The root has no parent; "Materials" and "Assets" are the standard
groups install.create_item_group makes. Those three are never renamed, moved or deleted here.
"""

from collections import Counter

import frappe
from frappe import _
from frappe.query_builder.functions import Count
from frappe.utils import cint

from buildsuite_core.utils.project import default_company

STANDARD_ITEM_GROUPS = ("Materials", "Assets")


# --------------------------------------------------------------------------------------------- #
# Warehouses
# --------------------------------------------------------------------------------------------- #


@frappe.whitelist()
def get_items_in_stock(warehouses: str | list) -> dict:
	"""How many items each of the given warehouses holds (the rows on screen): {warehouse: n}.
	Only warehouses the user may read are counted."""
	if not frappe.has_permission("Warehouse", "read"):
		frappe.throw(_("Not permitted to read warehouses"), frappe.PermissionError)
	names = frappe.parse_json(warehouses) if isinstance(warehouses, str) else warehouses
	names = [n for n in (names or [])[:500] if isinstance(n, str)]
	if not names:
		return {}
	readable = frappe.get_list(
		"Warehouse", filters={"name": ["in", names]}, pluck="name", limit_page_length=0
	)
	counts = _items_in_stock(readable)
	return {n: counts.get(n, 0) for n in readable}


def _items_in_stock(warehouses):
	if not warehouses:
		return {}
	bin_ = frappe.qb.DocType("Bin")
	res = (
		frappe.qb.from_(bin_)
		.select(bin_.warehouse, Count(bin_.item_code).as_("n"))
		.where(bin_.warehouse.isin(warehouses))
		.where(bin_.actual_qty > 0)
		.groupby(bin_.warehouse)
	).run(as_dict=True)
	return {r.warehouse: cint(r.n) for r in res}


def _clean_name(value, what):
	value = (value or "").strip()
	if not value:
		frappe.throw(_("{0} name is required.").format(what))
	return value


@frappe.whitelist(methods=["POST"])
def create_warehouse(warehouse_name: str, company: str | None = None) -> dict:
	"""A company warehouse: no project, under the company's "All Warehouses" group."""
	if not frappe.has_permission("Warehouse", "create"):
		frappe.throw(_("Not permitted to create a warehouse"), frappe.PermissionError)
	warehouse_name = _clean_name(warehouse_name, _("Warehouse"))
	company = company or default_company()
	if frappe.db.exists("Warehouse", {"warehouse_name": warehouse_name, "company": company}):
		frappe.throw(_("A warehouse named {0} already exists.").format(warehouse_name))
	doc = frappe.new_doc("Warehouse")
	doc.warehouse_name = warehouse_name
	doc.company = company
	doc.parent_warehouse = frappe.db.get_value(
		"Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["in", ["", None]]}
	)
	doc.insert()
	return {"name": doc.name, "warehouse_name": doc.warehouse_name}


@frappe.whitelist(methods=["POST"])
def rename_warehouse(name: str, warehouse_name: str) -> dict:
	"""Change the name people see. The record's id stays (ERPNext does not rename warehouses)."""
	doc = frappe.get_doc("Warehouse", name)
	doc.check_permission("write")
	warehouse_name = _clean_name(warehouse_name, _("Warehouse"))
	if warehouse_name != doc.warehouse_name and frappe.db.exists(
		"Warehouse", {"warehouse_name": warehouse_name, "company": doc.company, "name": ["!=", name]}
	):
		frappe.throw(_("A warehouse named {0} already exists.").format(warehouse_name))
	doc.warehouse_name = warehouse_name
	doc.save()
	return {"name": doc.name, "warehouse_name": doc.warehouse_name}


@frappe.whitelist(methods=["POST"])
def delete_warehouse(name: str) -> dict:
	"""Delete a company warehouse. A site store goes with its project; ERPNext refuses one that
	still holds stock or has stock movements."""
	doc = frappe.get_doc("Warehouse", name)
	doc.check_permission("delete")
	if doc.get("project"):
		frappe.throw(_("A site store goes when its project is deleted; it cannot be deleted here."))
	frappe.delete_doc("Warehouse", name)
	return {"ok": True}


# --------------------------------------------------------------------------------------------- #
# Item Groups
# --------------------------------------------------------------------------------------------- #


def _is_standard(name, parent):
	return not parent or name in STANDARD_ITEM_GROUPS


@frappe.whitelist()
def get_item_groups() -> list[dict]:
	"""The whole tree in order (depth-first), each with the items filed directly in it."""
	if not frappe.has_permission("Item Group", "read"):
		frappe.throw(_("Not permitted to read item groups"), frappe.PermissionError)
	groups = frappe.get_list(
		"Item Group",
		fields=["name", "item_group_name", "parent_item_group", "is_group", "lft", "rgt"],
		order_by="lft asc",
		limit_page_length=0,
	)
	counts = Counter()
	if frappe.has_permission("Item", "read"):
		counts.update(frappe.get_list("Item", pluck="item_group", limit_page_length=0))
	for g in groups:
		g["items"] = counts.get(g.name, 0)
		g["standard"] = _is_standard(g.name, g.parent_item_group)
	return groups


@frappe.whitelist(methods=["POST"])
def create_item_group(item_group_name: str, parent_item_group: str, is_group: int = 0) -> dict:
	if not frappe.has_permission("Item Group", "create"):
		frappe.throw(_("Not permitted to create an item group"), frappe.PermissionError)
	item_group_name = _clean_name(item_group_name, _("Group"))
	if frappe.db.exists("Item Group", item_group_name):
		frappe.throw(_("An item group named {0} already exists.").format(item_group_name))
	if not frappe.db.get_value("Item Group", parent_item_group, "is_group"):
		frappe.throw(_("{0} is not a parent group.").format(parent_item_group))
	doc = frappe.get_doc(
		{
			"doctype": "Item Group",
			"item_group_name": item_group_name,
			"parent_item_group": parent_item_group,
			"is_group": cint(is_group),
		}
	).insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def update_item_group(name: str, item_group_name: str, parent_item_group: str, is_group: int = 0) -> dict:
	"""Rename (the items and groups under it follow), move under another parent, or change
	whether it can have groups under it. The standard groups cannot be changed."""
	doc = frappe.get_doc("Item Group", name)
	doc.check_permission("write")
	if _is_standard(doc.name, doc.parent_item_group):
		frappe.throw(_("{0} is a standard group. It cannot be renamed, moved or changed.").format(name))
	item_group_name = _clean_name(item_group_name, _("Group"))
	if not cint(is_group) and frappe.db.exists("Item Group", {"parent_item_group": name}):
		frappe.throw(_("{0} has groups under it, so it must stay a parent group.").format(name))
	doc.parent_item_group = parent_item_group
	doc.is_group = cint(is_group)
	doc.save()
	if item_group_name != doc.name:
		if frappe.db.exists("Item Group", item_group_name):
			frappe.throw(_("An item group named {0} already exists.").format(item_group_name))
		name = frappe.rename_doc("Item Group", doc.name, item_group_name)
	return {"name": name}


@frappe.whitelist(methods=["POST"])
def delete_item_group(name: str) -> dict:
	doc = frappe.get_doc("Item Group", name)
	doc.check_permission("delete")
	if _is_standard(doc.name, doc.parent_item_group):
		frappe.throw(_("{0} is a standard group. It cannot be deleted.").format(name))
	if frappe.db.exists("Item Group", {"parent_item_group": name}):
		frappe.throw(_("{0} has groups under it. Move or delete them first.").format(name))
	if frappe.db.exists("Item", {"item_group": name}):
		frappe.throw(_("{0} still holds items. Move them to another group first.").format(name))
	frappe.delete_doc("Item Group", name)
	return {"ok": True}
