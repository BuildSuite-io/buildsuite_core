# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the per-workspace report-style shortcut tiles (Workspace Setting Single).

Seeds each live workspace's `reports` rows: Site Execution, Subcontract and Procurement.
Idempotent per workspace — a workspace that already has rows is left untouched (respects
admin edits).

Billing and Collection, Subcontractor Position and Material Status are standard Script Reports
(buildsuite_core/report/<slug>/) synced from files — crash-safe on the empty-filter run Frappe
fires on page load (a Query Report's %(x)s substitution would blow up there), and able to return
summary cards. Their roles and filters live in each report's own definition; this module only
drives the workspace tile. Delay Analysis is a bespoke in-app view, tiled as a plain route."""

import frappe

# Delay Analysis is served by a bespoke in-app view (not the flat report renderer), so its
# workspace tile points at this route rather than referencing a Report.
DELAY_ANALYSIS_ROUTE = "/reports/delay-analysis"

# Site Execution report tiles: (report_name_or_label, icon, description). Delay Analysis is a
# route tile; the other three reference their Script Reports by name.
REPORTS = (
	("Delay Analysis", "calendar", "Stages slipping, by how much, and current progress."),
	("Billing and Collection", "banknote", "Invoiced, received, overdue and retention held, per project."),
	(
		"Subcontractor Position",
		"subcontract",
		"WO value, measured, billed, paid, retention and outstanding, per subcontractor.",
	),
	("Material Status", "package", "Ordered → received → consumed → at site, by item."),
)


# The Procurement tile for the Supplier Quotation Comparison (a bespoke in-app view). Named so
# the patch that adds it to existing sites (patches.add_rfq_supplier_quotation) seeds the same row.
SUPPLIER_QUOTATION_COMPARISON_TILE = {
	"label": "Supplier quotation comparison",
	"icon": "tag",
	"route": "/procurement/supplier-quotation-comparison",
	"description": "What each supplier quoted for a request, item by item, with the lowest rate on every line.",
}

# The Subcontract tile for the Subcontractor Labour Count (a bespoke in-app view). Named so the
# patch that adds it to existing sites (patches.add_subcontractor_manpower) seeds the same row.
LABOUR_COUNT_TILE = {
	"label": "Subcontractor Labour Count",
	"icon": "hard-hat",
	"route": "/subcontract/report/labour-count",
	"description": "Man-days on site by subcontractor, what they are worth, and what is billed, paid and still due.",
}

# The Stock workspace's report tiles (prototype S480/S492). Named so the patch that adds the Stock
# workspace to existing sites (patches.add_stock_workspace) seeds the same rows.
STOCK_REPORT_TILES = (
	{
		"label": "Material at site",
		"icon": "package",
		"route": "/stock/report/site-stock",
		"description": "Received minus consumed, per item, at each project store or warehouse.",
	},
	{
		"label": "Stock Ledger",
		"icon": "file-text",
		"route": "/stock/report/stock-ledger",
		"description": "Every movement of every item, line by line, with the balance after it and the document behind it.",
	},
	{
		"label": "Consumption by cost code",
		"icon": "chart-bar",
		"route": "/stock/report/consumption-by-cost-code",
		"description": "Material issued to site, grouped by the cost code it was booked against.",
	},
)

# Former hardcoded workspace tiles (functional ones only — the "coming soon" placeholder
# tiles had no destination and are dropped). Seeded as explicit routes / report references.
_SEED = {
	# Why quotations are lost: ERPNext's own report, grouped by reason or by competitor.
	"sales": (
		{
			"label": "Why we lose",
			"icon": "chart-bar",
			"report": "Lost Quotations",
			"description": "Why quotations were lost, and to whom.",
		},
	),
	# Rate check is a Procurement report also surfaced in Estimation (matrix: "procurement +
	# estimation") — the Estimator/QS who own the Rate Master see it here, since they can't see
	# the Procurement workspace. Same bespoke route; a second tile, in a workspace they can open.
	"estimation": (
		{
			"label": "Purchase rate vs estimate",
			"icon": "chart-bar",
			"route": "/procurement/report/rate-check",
			"description": "What you are paying against the QS rate in the Rate Master.",
		},
	),
	"subcontract": (
		{
			"label": "Work Order Register",
			"icon": "clipboard-list",
			"report": "Subcontractor Work Order Register",
			"description": "Every WO across projects with status + billed-to-date.",
		},
		{
			"label": "Measurement Book Register",
			"icon": "chart-bar",
			"report": "Measurement Book Register",
			"description": "Site measurements certified by the QS, feeding subcontractor bill qty.",
		},
		{
			"label": "Subcontractor Bill Register",
			"icon": "file-text",
			"report": "Subcontractor Bill Register",
			"description": "Running subcontractor bills with retention + net payable rollups.",
		},
		LABOUR_COUNT_TILE,
		{
			"label": "Client Bill Register",
			"icon": "wallet",
			"report": "Client Bill Register",
			"description": "Client interim payment certificates, with total claimed + outstanding.",
		},
		{
			"label": "Subcontractor Ledger",
			"icon": "chart-line",
			"report": "Subcontractor Ledger",
			"description": "Per-sub: committed on WOs, billed net, retention held, still to bill.",
		},
		{
			"label": "Cost Code Variance",
			"icon": "chart-bar",
			"report": "Cost Code Variance",
			"description": "Planned vs Committed vs Actual per BOQ cost code, for a project.",
		},
	),
	"workforce": (
		{
			"label": "Labour Cost Summary",
			"icon": "chart-bar",
			"route": "/workforce/labour-cost-summary",
			"description": "Hours, man-days and labour cost by project, cost code or worker.",
		},
		{
			"label": "Site Attendance Summary",
			"icon": "hard-hat",
			"route": "/workforce/attendance-summary",
			"description": "Days worked, overtime and labour cost per site — the HR roll-up.",
		},
		{
			"label": "Labour Attendance Register",
			"icon": "clipboard-list",
			"route": "/labour-attendance",
			"description": "Per-worker daily wages — Full Day / Half Day / Absent.",
		},
		{
			"label": "Overtime Attendance Register",
			"icon": "chart-line",
			"route": "/overtime-attendance",
			"description": "Per-worker overtime hours multiplied by the overtime rate.",
		},
	),
	"stock": STOCK_REPORT_TILES,
	# The Equipment page's two report tiles, formerly hard-coded in its view.
	"equipment": (
		{
			"label": "Machinery utilisation",
			"icon": "chart-bar",
			"route": "/machinery-usage",
			"description": "Plant usage + cost by project / task.",
		},
		{
			"label": "Equipment register",
			"icon": "wrench",
			"route": "/machinery",
			"description": "Owned + hired plant with rates.",
		},
	),
	"procurement": (
		{
			"label": "Requests waiting to be ordered",
			"icon": "clipboard-list",
			"route": "/procurement/report/requests-to-order",
			"description": "Asked for by site, not yet on an order.",
		},
		{
			"label": "Delivery follow-up",
			"icon": "chart-line",
			"route": "/procurement/report/delivery-followup",
			"description": "Open orders by the date they were needed, and what is late.",
		},
		{
			"label": "Material at site",
			"icon": "package",
			"route": "/procurement/report/site-stock",
			"description": "Received minus consumed, per item, at each project store.",
		},
		{
			"label": "Purchase rate vs estimate",
			"icon": "chart-bar",
			"route": "/procurement/report/rate-check",
			"description": "What you are paying against the QS rate in the Rate Master.",
		},
		SUPPLIER_QUOTATION_COMPARISON_TILE,
		{
			"label": "Purchase register",
			"icon": "file-text",
			"route": "/procurement/report/purchase-register",
			"description": "Every order line — supplier, item, quantity, rate.",
		},
		{
			"label": "Consumption by cost code",
			"icon": "hard-hat",
			"route": "/procurement/report/consumption-by-cost-code",
			"description": "Material issued to site, against the cost code it was booked to.",
		},
	),
}


# Record (DocType) shortcut tiles seeded per workspace — opened in the generic /records view.
# None are seeded now: Workforce's Timesheets has its own screens (/timesheets) and a built-in
# shortcut on the landing. Kept as a seam for a workspace that wants a generic Records tile.
DOCTYPE_SEED = {"workforce": ()}


def _project_finance_tiles():
	"""Project Finance tiles — all six are bespoke in-app Vue views (real data via
	api.finance_report / api.expense_entry, prototype layout). Profit & Loss is now our own
	account-tree P&L (api.finance_report.profit_and_loss), not the stock ERPNext report, so the
	whole workspace uses our variant; its own filter bar carries project + period."""
	return (
		{
			"label": "Profit & Loss",
			"icon": "chart-line",
			"route": "/project-finance/report/pnl",
			"description": "Income vs direct costs and overheads, by project and period.",
		},
		{
			"label": "Receivables & Payables",
			"icon": "clipboard-list",
			"route": "/project-finance/report/aged",
			"description": "Aged outstanding — who owes us and who we owe.",
		},
		{
			"label": "Financial Position",
			"icon": "wallet",
			"route": "/project-finance/report/position",
			"description": "What we have vs what we owe, and the net position.",
		},
		{
			"label": "Petty Cash",
			"icon": "hand-coins",
			"route": "/project-finance/report/petty",
			"description": "Petty cash ledger — the Petty Cash account, per holder.",
		},
		{
			"label": "Expense Summary",
			"icon": "receipt",
			"route": "/project-finance/report/expenses",
			"description": "Submitted expenses grouped by project, account, cost code, source or person.",
		},
		{
			"label": "Cash & Bank Statement",
			"icon": "banknote",
			"route": "/project-finance/report/cashbank",
			"description": "Per account: opening, movements, closing.",
		},
	)


def _legacy_site_execution_rows():
	"""Admin-edited reports on the deprecated Site Execution Settings Single, if it's
	still around (migration path). Read via raw SQL — the old controller module is gone,
	so frappe.get_single would fail to import it. Empty on a fresh install."""
	if not frappe.db.table_exists("Site Execution Report"):
		return []
	rows = frappe.db.sql(
		"""SELECT report, icon, description FROM `tabSite Execution Report`
		   WHERE parenttype = 'Site Execution Settings' ORDER BY idx""",
		as_dict=True,
	)
	return [
		{"report": r.report, "icon": r.icon or "file-text", "description": r.description or ""}
		for r in rows
		if r.report
	]


def seed_workspace_reports():
	settings = frappe.get_single("Workspace Setting")
	existing = {r.workspace for r in settings.reports}
	changed = False

	# Site Execution — prefer migrated admin config, else the default report set. Delay
	# Analysis is a bespoke in-app view, tiled as a plain route; the rest reference Reports.
	if "site-execution" not in existing:
		legacy = _legacy_site_execution_rows()
		rows = legacy or [
			{"label": name, "route": DELAY_ANALYSIS_ROUTE, "icon": icon, "description": desc}
			if name == "Delay Analysis"
			else {"report": name, "icon": icon, "description": desc}
			for name, icon, desc in REPORTS
		]
		for r in rows:
			settings.append("reports", {"workspace": "site-execution", **r})
		changed = True

	# Subcontract + Procurement — their former hardcoded tiles.
	for slug, rows in _SEED.items():
		if slug in existing:
			continue
		for row in rows:
			settings.append("reports", {"workspace": slug, **row})
		changed = True

	# Project Finance — computed per-site (bespoke in-app views + the pre-filtered ERPNext P&L).
	if "project-finance" not in existing:
		for row in _project_finance_tiles():
			settings.append("reports", {"workspace": "project-finance", **row})
		changed = True

	# Record tiles — only for a workspace that has none yet (respects admin edits).
	have_records = {r.workspace for r in settings.doctypes}
	for slug, rows in DOCTYPE_SEED.items():
		if slug in have_records:
			continue
		for row in rows:
			settings.append("doctypes", {"workspace": slug, **row})
		changed = True

	if changed:
		settings.flags.ignore_permissions = True
		settings.save()
