# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the BuildSuite Workspace registry — the backend source of truth for which SPA
workspaces exist, their order/metadata, and which roles may see each one.

This replaces the hand-maintained WORKSPACE_VISIBILITY / WORKSPACE_ORDER / WORKSPACE_META
matrices in frontend/src/data/roles.js + data/workspaces.js. `visible_to` below is
transcribed from that WORKSPACE_VISIBILITY sheet (the personas with a non-null access
level); each persona maps to its managed role via PERSONA_ROLE. Create-only and idempotent:
safe to run from install, the setup action and patches, never overwriting a site's edits.
"""

import frappe

from buildsuite_core.permissions.roles import (
	ACCOUNTANT,
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	ESTIMATOR,
	FOREMAN,
	HR_MANAGER,
	PM,
	PROCUREMENT_OFFICER,
	QS,
	SITE_ENGINEER,
	STORE_KEEPER,
	SYSTEM_MANAGER,
)

# Persona id (roles.js / seed_personas slug) -> the single role it manages.
PERSONA_ROLE = {
	"director": DIRECTOR,
	"pm": PM,
	"estimator": ESTIMATOR,
	"qs": QS,
	"site-engineer": SITE_ENGINEER,
	"foreman": FOREMAN,
	"procurement": PROCUREMENT_OFFICER,
	"store-keeper": STORE_KEEPER,
	"accountant": ACCOUNTANT,
	"hr-manager": HR_MANAGER,
	"admin": SYSTEM_MANAGER,
	"bsa": BUILDSUITE_ADMINISTRATOR,
}

# Canonical workspaces, in sidebar order (list index -> sort_order), as in the prototype: Sales
# right after Site Execution. `visibility` = the
# WORKSPACE_VISIBILITY sheet: persona -> access hint (the persona is visible when present;
# the hint is cosmetic only). admin/bsa are on every workspace as "full".
WORKSPACES = [
	# --- BuildSuite (native SPA) workspaces ---
	{
		"slug": "site-execution",
		"label": "Site Execution",
		"icon": "🏗️",
		"route": "/site-execution",
		"description": "Projects, work packages, tasks, schedule.",
		"visibility": {
			"director": "full",
			"pm": "full",
			"estimator": "read",
			"qs": "read",
			"site-engineer": "full",
			"foreman": "create-own",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "sales",
		"label": "Sales",
		"icon": "📈",
		"route": "/sales",
		"description": "Customers, quotations, tenders, and payment terms.",
		# The Estimator and the QS price the work and manage leads and quotations (client decision,
		# 2026-12-16); the PM is not on it.
		"visibility": {
			"director": "full",
			"estimator": "full",
			"qs": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "estimation",
		"label": "Estimation",
		"icon": "📐",
		"route": "/estimation",
		"description": "BOQ, Rate Master, revision compare.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"estimator": "full",
			"qs": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "procurement",
		"label": "Procurement",
		"icon": "🛒",
		"route": "/procurement",
		"description": "Material requests, supplier follow-up, GRN.",
		"visibility": {
			"director": "full",
			"pm": "approve",
			"site-engineer": "create-own",
			"foreman": "create-own",
			"procurement": "full",
			"store-keeper": "full",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "stock",
		"label": "Stock",
		"icon": "📦",
		"route": "/stock",
		"description": "Stock entries, items, stock balance and ledger.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"qs": "read",  # the material at site and the stock balance, against the BOQ
			"site-engineer": "read",
			"procurement": "read",
			"store-keeper": "full",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "subcontract",
		"label": "Subcontract",
		"icon": "🤝",
		"route": "/subcontract",
		"description": "Vendors, work orders, RA bills, retention.",
		"visibility": {
			"director": "full",
			"pm": "approve",
			"estimator": "read",
			"qs": "full",
			"site-engineer": "read",
			"procurement": "full",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "workforce",
		"label": "Workforce",
		"icon": "👷",
		"route": "/workforce",
		"description": "Crews, overtime, wages to contractor.",
		"visibility": {
			"director": "read",
			"pm": "approve",
			"site-engineer": "full",
			"foreman": "full",
			"accountant": "read",
			"hr-manager": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "equipment",
		"label": "Equipment",
		"icon": "🔧",
		"route": "/equipment",
		"description": "Plant & machinery register and usage.",
		"visibility": {
			"director": "read",
			"pm": "approve",
			"site-engineer": "full",
			"foreman": "full",
			"procurement": "full",
			"store-keeper": "full",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "project-finance",
		"label": "Project Finance",
		"icon": "💵",
		"route": "/project-finance",
		"description": "Petty cash, cost summary, project P&L.",
		"visibility": {
			"director": "full",
			"pm": "full",
			"estimator": "self-service",
			"qs": "read",
			"site-engineer": "self-service",
			"foreman": "self-service",
			"procurement": "self-service",
			"store-keeper": "self-service",
			"accountant": "full",
			"hr-manager": "self-service",
			"admin": "full",
			"bsa": "full",
		},
	},
	# --- Inherited ERPNext workspaces (link out to the Frappe desk) ---
	{
		"slug": "accounting",
		"label": "Accounting",
		"icon": "📊",
		"route": "/accounting",
		"group": "erpnext",
		"description": "Inherited from ERPNext.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"accountant": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "buying",
		"label": "Buying",
		"icon": "📥",
		"route": "/buying",
		"group": "erpnext",
		"description": "Inherited from ERPNext.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"procurement": "full",
			"store-keeper": "read",
			"accountant": "read",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "assets",
		"label": "Assets",
		"icon": "🏭",
		"route": "/assets",
		"group": "erpnext",
		"description": "Inherited from ERPNext — extended for Plant & Machinery.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"site-engineer": "read",
			"foreman": "read",
			"accountant": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
	{
		"slug": "hr",
		"label": "HR",
		"icon": "👤",
		"route": "/hr",
		"group": "erpnext",
		"description": "Inherited from Frappe HR — office staff only.",
		"visibility": {
			"director": "full",
			"pm": "read",
			"estimator": "self-service",
			"qs": "self-service",
			"site-engineer": "self-service",
			"foreman": "self-service",
			"procurement": "self-service",
			"store-keeper": "self-service",
			"accountant": "full",
			"hr-manager": "full",
			"admin": "full",
			"bsa": "full",
		},
	},
]


# The fields a seed fills on an existing workspace only while the site has left them empty.
_FILL_IF_EMPTY = ("label", "icon", "route", "description")


def seed_workspaces():
	"""Create the BuildSuite Workspace records that are missing (create-only, idempotent). On a
	workspace that exists, only empty fields and missing Visible-To roles are filled: a site's own
	label, icon, route, order, description and access levels are never overwritten, and no role is
	removed. Roles that don't exist on the site yet are skipped, so it's safe to run before the
	permission seed completes."""
	if not frappe.db.exists("DocType", "BuildSuite Workspace"):
		return  # schema not migrated yet

	for order, ws in enumerate(WORKSPACES):
		roles = [
			{"role": PERSONA_ROLE[p], "access": level}
			for p, level in ws["visibility"].items()
			if frappe.db.exists("Role", PERSONA_ROLE[p])
		]
		values = {
			"label": ws["label"],
			"icon": ws.get("icon", ""),
			"route": ws.get("route", f"/{ws['slug']}"),
			"description": ws.get("description", ""),
		}
		if not frappe.db.exists("BuildSuite Workspace", ws["slug"]):
			doc = frappe.new_doc("BuildSuite Workspace")
			doc.update(values)
			doc.slug = ws["slug"]
			doc.workspace_group = ws.get("group", "buildsuite")
			doc.sort_order = order
			doc.set("roles", roles)
			doc.insert(ignore_permissions=True)
			continue

		doc = frappe.get_doc("BuildSuite Workspace", ws["slug"])
		changed = False
		for field in _FILL_IF_EMPTY:
			if not doc.get(field) and values[field]:
				doc.set(field, values[field])
				changed = True
		have = {r.role for r in doc.roles}
		for row in roles:
			if row["role"] not in have:
				doc.append("roles", row)
				changed = True
		if changed:
			doc.save(ignore_permissions=True)

	seed_workspace_shortcuts()
	# No commit here: its callers (install, migrate patches, the setup background job) commit.


# Per-workspace quick-nav shortcut tiles: every tile a BuildSuite workspace page shows above its
# Records and Reports groups, in display order. Who sees each one is not set here: it follows
# Frappe permissions on what it opens (read on the DocType behind the route,
# permissions.resource_map.SHORTCUT_ROUTE_RESOURCES; api.workspace_setting.get_workspace_shortcuts).
# `section` groups tiles under a heading after the main grid (e.g. Estimation's "Setup").
SHORTCUTS = {
	"site-execution": [
		{"label": "Projects", "icon": "clipboard-list", "route": "/projects", "sort": 1},
		{"label": "Tasks", "icon": "check-circle", "route": "/tasks", "sort": 3},
		{"label": "Progress Entries", "icon": "file-text", "route": "/progress-entries", "sort": 5},
		{"label": "Scope Change Orders", "icon": "refresh-ccw", "route": "/sco", "sort": 6},
		{"label": "Schedule", "icon": "calendar", "route": "/schedule", "sort": 7},
	],
	"sales": [
		{"label": "Leads", "icon": "users", "route": "/leads", "sort": 1},
		{"label": "Customers", "icon": "users-round", "route": "/customers", "sort": 2},
		{"label": "Quotations", "icon": "file-text", "route": "/quotations", "sort": 3},
		{"label": "Tenders", "icon": "clipboard-list", "route": "/tenders", "sort": 4},
		{
			"label": "Payment terms templates",
			"icon": "calendar",
			"route": "/payment-term-templates",
			"sort": 5,
			"section": "Setup",
			"description": "Reusable payment schedules to load into a quotation or tender.",
		},
	],
	"estimation": [
		{"label": "BOQ", "icon": "chart-bar", "route": "/boq", "sort": 1},
		{"label": "Leads", "icon": "users", "route": "/leads", "sort": 2},
		{
			"label": "Rate Master",
			"icon": "tag",
			"route": "/rate-master",
			"sort": 3,
			"section": "Setup",
			"description": "Price book for materials, labour, and equipment.",
		},
		{
			"label": "Assembly",
			"icon": "layout-grid",
			"route": "/assembly",
			"sort": 4,
			"section": "Setup",
			"description": "Rate-analysis recipes built from rate-master resources.",
		},
		{
			"label": "Estimate Template",
			"icon": "file-text",
			"route": "/estimate-template",
			"sort": 5,
			"section": "Setup",
			"description": "Reusable BOQ skeletons of assemblies and resources.",
		},
	],
	"procurement": [
		{
			"label": "Material Requests",
			"icon": "clipboard-list",
			"route": "/procurement/material-requests",
			"sort": 1,
		},
		{
			"label": "Requests for Quotation",
			"icon": "clipboard-list",
			"route": "/procurement/rfqs",
			"sort": 2,
		},
		{
			"label": "Supplier Quotations",
			"icon": "tag",
			"route": "/procurement/supplier-quotations",
			"sort": 3,
		},
		{
			"label": "Purchase Orders",
			"icon": "file-text",
			"route": "/procurement/purchase-orders",
			"sort": 4,
		},
		{"label": "Purchase Receipts", "icon": "check-circle", "route": "/procurement/receipts", "sort": 5},
		{"label": "Supplier Bills", "icon": "wallet", "route": "/procurement/supplier-bills", "sort": 6},
		{"label": "Suppliers", "icon": "building-2", "route": "/project-finance/suppliers", "sort": 7},
	],
	"stock": [
		{"label": "Stock Entry", "icon": "stock", "route": "/stock/stock-entries", "sort": 1},
		{"label": "Item", "icon": "tag", "route": "/stock/items", "sort": 2},
		{"label": "Warehouse", "icon": "building-2", "route": "/stock/warehouses", "sort": 3},
		{"label": "Purchase Receipt", "icon": "check-circle", "route": "/procurement/receipts", "sort": 4},
	],
	"subcontract": [
		{"label": "Subcontractors", "icon": "users-2", "route": "/subcontractors", "sort": 1},
		{"label": "Work Orders", "icon": "clipboard-list", "route": "/subcontractor-work-orders", "sort": 2},
		{
			"label": "Subcontractor Manpower",
			"icon": "hard-hat",
			"route": "/subcontractor-manpower",
			"sort": 3,
		},
		{"label": "Measurement Books", "icon": "chart-bar", "route": "/measurement-books", "sort": 4},
		{"label": "Subcontractor Bills", "icon": "file-text", "route": "/subcontractor-bills", "sort": 5},
	],
	"workforce": [
		{"label": "Field Employees", "icon": "hard-hat", "route": "/field-employees", "sort": 1},
		{"label": "Crews", "icon": "users-2", "route": "/crews", "sort": 2},
		{"label": "Field Attendance", "icon": "clipboard-list", "route": "/field-attendance", "sort": 3},
		{"label": "Timesheets", "icon": "calendar", "route": "/timesheets", "sort": 4},
	],
	"equipment": [
		{"label": "Machinery Register", "icon": "wrench", "route": "/machinery", "sort": 1},
		{"label": "Machinery Usage", "icon": "clipboard-list", "route": "/machinery-usage", "sort": 2},
	],
	# Project Finance shows its shortcuts as its "Records" group.
	"project-finance": [
		{"label": "Petty Cash", "icon": "hand-coins", "route": "/project-finance/petty-cash", "sort": 1},
		{"label": "Expenses", "icon": "receipt", "route": "/project-finance/expenses", "sort": 2},
		{"label": "Invoices", "icon": "file-text", "route": "/project-finance/invoices", "sort": 3},
		{"label": "Bills", "icon": "banknote", "route": "/project-finance/bills", "sort": 4},
		{"label": "Payments", "icon": "refresh-ccw", "route": "/project-finance/payments", "sort": 5},
		{"label": "Customers", "icon": "users-round", "route": "/project-finance/customers", "sort": 6},
		{"label": "Suppliers", "icon": "building-2", "route": "/project-finance/suppliers", "sort": 7},
	],
}


def seed_workspace_shortcuts(mark_existing_standard: bool = False):
	"""Create the seeded shortcut tiles that are missing (create-only: a workspace's tile is there
	when a row has its label or its route) and mark them standard. A shortcut that already exists is never changed, so a site's edits
	(label, icon, route, order, enabled) stay. `mark_existing_standard` (the one-off patch only)
	flags rows that already match a seed entry as standard, which changes nothing they show."""
	if not frappe.db.exists("DocType", "BuildSuite Workspace Shortcut"):
		return

	for workspace, shortcuts in SHORTCUTS.items():
		if not frappe.db.exists("BuildSuite Workspace", workspace):
			continue
		for sc in shortcuts:
			# A site may rename a shipped tile or point it elsewhere: either still counts as it.
			name = frappe.db.get_value(
				"BuildSuite Workspace Shortcut", {"workspace": workspace, "label": sc["label"]}
			) or frappe.db.get_value(
				"BuildSuite Workspace Shortcut", {"workspace": workspace, "route": sc["route"]}
			)
			if name:
				if mark_existing_standard:
					frappe.db.set_value(
						"BuildSuite Workspace Shortcut", name, "is_standard", 1, update_modified=False
					)
				continue
			doc = frappe.new_doc("BuildSuite Workspace Shortcut")
			doc.update(
				{
					"workspace": workspace,
					"label": sc["label"],
					"link_type": "Route",
					"icon": sc["icon"],
					"route": sc["route"],
					"sort_order": sc["sort"],
					"section": sc.get("section", ""),
					"description": sc.get("description", ""),
					"enabled": 1,
					"is_standard": 1,
				}
			)
			doc.insert(ignore_permissions=True)
