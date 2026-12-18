# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Stock workspace on existing sites.

- Stock Entry, Item, Item Group, Warehouse and Stock Ledger Entry: each role gets the Stock
  workspace's grants it lacks (permissions.setup.grant_missing_stock_permissions). A permission a
  role already has is never lowered and no rule is removed.
- The Stock Ledger and Stock Dashboard report anchors are created, and the Accountant may open
  Material at Site (the stock reports' audience) unless the site already set its roles otherwise.
- The Stock workspace, until now the inherited ERPNext placeholder, becomes the BuildSuite one at
  /stock, placed after Procurement. Who sees it is left as the site has it.
- The Stock workspace gets its report tiles when it has none.

Additive and idempotent.
"""

import frappe

from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.buildsuite_workspace import (
	WORKSPACE,
	resolve_duplicate_sort_orders,
)
from buildsuite_core.buildsuite_core.doctype.workspace_setting.seed_workspace_reports import (
	STOCK_REPORT_TILES,
)
from buildsuite_core.permissions.setup import grant_missing_stock_permissions
from buildsuite_core.report_access import seed_report_anchors

_MATERIAL_AT_SITE = "BuildSuite Material at Site"
_ACCOUNTANT = "BuildSuite Accountant"


def execute():
	grant_missing_stock_permissions()
	seed_report_anchors()
	_let_accountant_open_material_at_site()
	_make_stock_a_buildsuite_workspace()
	_add_stock_report_tiles()


def _let_accountant_open_material_at_site():
	if not frappe.db.exists("Report", _MATERIAL_AT_SITE) or not frappe.db.exists("Role", _ACCOUNTANT):
		return
	report = frappe.get_doc("Report", _MATERIAL_AT_SITE)
	if any(r.role == _ACCOUNTANT for r in report.roles):
		return
	report.append("roles", {"role": _ACCOUNTANT})
	report.flags.ignore_permissions = True
	report.save()


def _make_stock_a_buildsuite_workspace():
	if not frappe.db.exists(WORKSPACE, "stock"):
		return
	ws = frappe.get_doc(WORKSPACE, "stock")
	# Read as a stored value: the Group field is retired, so on a migrated site it is a leftover
	# column (and absent on a new one).
	if ws.get("workspace_group") == "buildsuite":
		return
	ws.route = "/stock"
	ws.description = "Stock entries, items, stock balance and ledger."
	if frappe.db.exists(WORKSPACE, "procurement"):
		# Right after Procurement; saving pushes the workspaces from there down by one.
		ws.sort_order = int(frappe.db.get_value(WORKSPACE, "procurement", "sort_order") or 0) + 1
	ws.save(ignore_permissions=True)
	resolve_duplicate_sort_orders()


def _add_stock_report_tiles():
	settings = frappe.get_single("Workspace Setting")
	if any(r.workspace == "stock" for r in settings.reports):
		return
	for tile in STOCK_REPORT_TILES:
		settings.append("reports", {"workspace": "stock", **tile})
	settings.flags.ignore_permissions = True
	settings.save()
