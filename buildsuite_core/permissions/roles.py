"""Role names and role groups: the one place the app spells them.

Import the constant for a single role (``PM``, ``SYSTEM_MANAGER``) and the named group for a
set of roles (``ADMIN_ROLES``). Each group keeps the type and order its callers had: a group read
with ``&`` is a set, one placed into DocPerm rows, workflow rows or messages keeps its order, and
two groups with the same members but a different type or order stay separate (see
``docs/shared-helpers.md``).

The per-doctype permission maps (``*_ROLE_PERMS``) stay in ``permissions/setup.py``, and the
groups derived from them (``BUILDSUITE_ROLES``, ``LEAD_CONVERTER_ROLES``, ``BILLING_PARTY_ROLES``,
``utils/employee_permissions.ROSTER_ROLES``) stay beside the map they read.
"""

# --- BuildSuite roles ---------------------------------------------------------------------------
ACCOUNTANT = "BuildSuite Accountant"
BUILDSUITE_ADMINISTRATOR = "BuildSuite Administrator"
DIRECTOR = "BuildSuite Director"
ESTIMATOR = "BuildSuite Estimator"
FOREMAN = "BuildSuite Foreman"
HR_MANAGER = "BuildSuite HR Manager"
PM = "BuildSuite PM"
PROCUREMENT_OFFICER = "BuildSuite Procurement Officer"
QS = "BuildSuite QS"
SITE_ENGINEER = "BuildSuite Site Engineer"
STORE_KEEPER = "BuildSuite Store Keeper"
# No-DocPerm marker role granted to every persona (permissions/setup.WORKFLOW_EDITOR_ROLE).
PROJECT_USER = "BuildSuite Project User"

# --- Frappe and ERPNext roles -------------------------------------------------------------------
SYSTEM_MANAGER = "System Manager"
# The Administrator, All and Guest roles. Where "Administrator" or "Guest" names the user, the
# code keeps the user name; these are for role checks only.
ADMINISTRATOR = "Administrator"
ALL = "All"
GUEST = "Guest"
STOCK_MANAGER = "Stock Manager"
STOCK_USER = "Stock User"
MANUFACTURING_MANAGER = "Manufacturing Manager"
MANUFACTURING_USER = "Manufacturing User"

# --- Admin --------------------------------------------------------------------------------------
# The app's admin gate (settings, users, personas, templates, workspaces, Project Settings,
# Company.full_day_hours). A set: read with `set(frappe.get_roles()) & ADMIN_ROLES`.
ADMIN_ROLES = {SYSTEM_MANAGER, BUILDSUITE_ADMINISTRATOR}
# The same two as the ordered tuple report_access appends to every report's roles
# (report_access._ADMIN_ROLES: concatenated with tuples, so it stays a tuple).
REPORT_ADMIN_ROLES = (BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER)
# The roles that see every project and every to-do (permissions/project EXEMPT_ROLES,
# api/todo _CAN_SEE_ALL).
OVERSIGHT_ROLES = {DIRECTOR, SYSTEM_MANAGER, BUILDSUITE_ADMINISTRATOR}
# Same members, ordered: who takes the plain Hold / Close / Stop steps on a procurement document
# (utils/procurement_workflow._PLAIN_ROLES).
PLAIN_STATUS_ROLES = (DIRECTOR, BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER)
# Roles that always see every project (permissions/project).
ALWAYS_ALL_ROLES = {SYSTEM_MANAGER}
# Roles a persona change never strips from a user (utils/user).
PROTECTED_ROLES = {ADMINISTRATOR, ALL, GUEST}

# --- Leadership: Director, PM and the admins ----------------------------------------------------
# Full write on Task, Task Progress Entry and Stage Planning (a set).
LEADERSHIP_ROLES = {DIRECTOR, PM, BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER}
# Who may approve a BOQ or an SCO (a tuple; api/boq, api/sco, api/review).
BOQ_APPROVE_ROLES = (DIRECTOR, PM, BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER)
# The Stage Planning Approval transitions' roles (a list, placed into the workflow rows).
STAGE_FULL_ROLES = [DIRECTOR, PM, BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER]

# --- Site team ----------------------------------------------------------------------------------
# Site Engineer and Foreman: own-scope on Stage Planning and Task Progress Entry, team-only
# projects, site-confined expenses (a set).
SITE_TEAM_ROLES = {SITE_ENGINEER, FOREMAN}
# Own-scope on an SCO: the Site Engineer only, not the Foreman (permissions/sco).
SCO_OWN_SCOPE_ROLES = {SITE_ENGINEER}
# Roles that see every SCO of their projects, not only their own (permissions/sco).
SCO_BROADER_ROLES = {
	DIRECTOR,
	PM,
	QS,
	BUILDSUITE_ADMINISTRATOR,
	SYSTEM_MANAGER,
	ESTIMATOR,
	PROCUREMENT_OFFICER,
	ACCOUNTANT,
}
# Roles whose project visibility follows the persona setting (permissions/project).
FLIP_ROLES = {
	PM,
	HR_MANAGER,
	ESTIMATOR,
	QS,
	PROCUREMENT_OFFICER,
	STORE_KEEPER,
	ACCOUNTANT,
}
# Roles whose Purchase Order read is narrowed to their projects (permissions/purchase_order).
PO_SCOPED_ROLES = frozenset(
	{
		PM,
		SITE_ENGINEER,
		FOREMAN,
		STORE_KEEPER,
		QS,
	}
)

# --- Finance: Accountant, Director and the admins -----------------------------------------------
# Who disburses petty cash and approves expenses (a tuple; permissions/setup, api/review,
# api/petty_cash, api/expense_entry).
PETTY_CASH_DISBURSE_ROLES = (ACCOUNTANT, DIRECTOR, BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER)
# Same members, as a set: who manages finance accounts (api/finance_account._MANAGE_ROLES).
FINANCE_MANAGE_ROLES = {SYSTEM_MANAGER, BUILDSUITE_ADMINISTRATOR, DIRECTOR, ACCOUNTANT}
# Same members, as a frozenset: who reads the finance overview (api/finance_report).
FINANCE_OVERVIEW_ROLES = frozenset(
	{
		DIRECTOR,
		ACCOUNTANT,
		BUILDSUITE_ADMINISTRATOR,
		SYSTEM_MANAGER,
	}
)
# An expense entry from these is never site-confined (buildsuite_core/doctype/expense_entry).
UNRESTRICTED_EXPENSE_ROLES = {
	ACCOUNTANT,
	DIRECTOR,
	BUILDSUITE_ADMINISTRATOR,
	SYSTEM_MANAGER,
	ADMINISTRATOR,
}
# Project Finance reports (permissions/setup._PF_REPORT_ROLES).
PF_REPORT_ROLES = (
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	ACCOUNTANT,
)
# Accounting Dimension read (permissions/setup).
ACCOUNTING_DIMENSION_READ_ROLES = (*PF_REPORT_ROLES, PM, QS)
# PM and QS: the finance reports and ledger read removed from them (permissions/setup).
PM_QS_FINANCE_ROLES = (PM, QS)

# --- Estimation and sales -----------------------------------------------------------------------
# The estimation write roles (BOQ, Assembly Template, Rate Master).
ESTIMATION_ROLES = (
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	PM,
	ESTIMATOR,
	QS,
)
# UOM read: the estimation roles plus the Procurement Officer.
UOM_READ_ROLES = (*ESTIMATION_ROLES, PROCUREMENT_OFFICER)
# Who may confirm a Rate Master update from the PO-submit dialog (api/rate_master).
RATE_UPDATE_GOVERNANCE_ROLES = (
	DIRECTOR,
	PM,
	ESTIMATOR,
	QS,
	PROCUREMENT_OFFICER,
	BUILDSUITE_ADMINISTRATOR,
	SYSTEM_MANAGER,
	ADMINISTRATOR,
)
# Who sees the Sales workspace besides the Director and the admins.
SALES_WORKSPACE_ROLES = (ESTIMATOR, QS)
# Who maintains the Terms and Conditions library.
TERMS_FULL_ROLES = (
	BUILDSUITE_ADMINISTRATOR,
	ACCOUNTANT,
	PROCUREMENT_OFFICER,
	ESTIMATOR,
)

# --- Procurement and stock ----------------------------------------------------------------------
# The stock owners that maintain Item Group and Warehouse (permissions/setup).
STOCK_OWNER_ROLES = (
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	STORE_KEEPER,
	PROCUREMENT_OFFICER,
)
# Same members, another order: the Stock Entry owners (permissions/stock_entry._OWNERS).
STOCK_ENTRY_OWNER_ROLES = (
	DIRECTOR,
	BUILDSUITE_ADMINISTRATOR,
	STORE_KEEPER,
	PROCUREMENT_OFFICER,
)
# Roles that see and record every Stock Entry purpose, as ERPNext ships them
# (permissions/stock_entry).
STOCK_UNRESTRICTED_ROLES = {
	SYSTEM_MANAGER,
	STOCK_MANAGER,
	STOCK_USER,
	MANUFACTURING_MANAGER,
	MANUFACTURING_USER,
}
# The stock reports (report_access._STOCK_REPORT_ROLES). One object: permissions/setup finds the
# stock anchors by identity (`roles is _STOCK_REPORT_ROLES`).
STOCK_REPORT_ROLES = (
	DIRECTOR,
	PM,
	QS,
	SITE_ENGINEER,
	PROCUREMENT_OFFICER,
	STORE_KEEPER,
	ACCOUNTANT,
)
# The procurement and finance documents these roles see whole (permissions/project_scope).
COMPANY_WIDE_DOCUMENT_ROLES = (
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	PROCUREMENT_OFFICER,
	ACCOUNTANT,
)
# The roles of the opt-in Purchase Order Approval sites had before Purchase Order shipped its own
# workflow (default_workflows; read by the patch add_procurement_status_workflows).
LEGACY_PURCHASE_ORDER_ROLES = [
	PROCUREMENT_OFFICER,
	PM,
	BUILDSUITE_ADMINISTRATOR,
	SYSTEM_MANAGER,
]

# --- Subcontract --------------------------------------------------------------------------------
SUBCONTRACT_FULL_ROLES = (
	PROCUREMENT_OFFICER,
	PM,
	DIRECTOR,
	BUILDSUITE_ADMINISTRATOR,
)
SUBCONTRACT_READ_ROLES = (QS, SITE_ENGINEER, ACCOUNTANT)
# Measurement Book: the subcontract full roles without the Procurement Officer, plus the QS.
MB_FULL_ROLES = (
	*(r for r in SUBCONTRACT_FULL_ROLES if r != PROCUREMENT_OFFICER),
	QS,
)
# Subcontractor Bill and Work Order: the subcontract full roles plus the QS.
BILL_FULL_ROLES = (*SUBCONTRACT_FULL_ROLES, QS)

# --- Mobile app ---------------------------------------------------------------------------------
# Who may create a Field Attendance muster.
MOBILE_FIELD_ATT_ROLES = (SITE_ENGINEER, FOREMAN, HR_MANAGER)
# Every BuildSuite persona but the BuildSuite Administrator.
MOBILE_ALL_ROLES = (
	DIRECTOR,
	PM,
	QS,
	ESTIMATOR,
	SITE_ENGINEER,
	FOREMAN,
	PROCUREMENT_OFFICER,
	STORE_KEEPER,
	ACCOUNTANT,
	HR_MANAGER,
)
