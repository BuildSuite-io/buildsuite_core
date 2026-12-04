# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite workspaces: no two share a Sort Order, and Sales sits right after Site Execution (as
in the prototype) where it is still where BuildSuite put it.

1. Workspaces sharing a Sort Order are untangled: of two, the one changed most recently keeps it,
   the rest move down (gaps an admin left are kept).
2. Sales moves to right after Site Execution only if it is still in a shipped place: right after
   Estimation (the old seed) or last of the BuildSuite workspaces (where the Sales patch added it).
   A site whose admin placed Sales elsewhere is left alone."""

import frappe

from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.buildsuite_workspace import (
	WORKSPACE,
	resolve_duplicate_sort_orders,
)


def execute():
	if not frappe.db.exists("DocType", WORKSPACE):
		return
	resolve_duplicate_sort_orders()

	if not (frappe.db.exists(WORKSPACE, "sales") and frappe.db.exists(WORKSPACE, "site-execution")):
		return
	order = frappe.get_all(
		WORKSPACE, filters={"workspace_group": "buildsuite"}, order_by="sort_order asc", pluck="name"
	)
	at = order.index("sales")
	shipped = (at > 0 and order[at - 1] == "estimation") or at == len(order) - 1
	target = order.index("site-execution") + 1
	if not shipped or at == target:
		return
	after = int(frappe.db.get_value(WORKSPACE, "site-execution", "sort_order") or 0) + 1
	sales = frappe.get_doc(WORKSPACE, "sales")
	sales.sort_order = after
	sales.save(ignore_permissions=True)  # pushes the workspaces from there down by one
	resolve_duplicate_sort_orders()
