"""Seed BuildSuite roles and Project/Task DocPerms.

Run idempotently from install.after_migrate / after_install. The CRUD matrices
here are the single source of truth for the per-persona base permissions; the
team-membership scoping (and Task own-scope rules) are layered on top in
buildsuite_core.permissions.project and buildsuite_core.permissions.task.
"""

import frappe
from frappe.utils import cint

# Per-role base permissions on Project at permlevel 0 (from the persona spec).
# System Manager is intentionally absent — it keeps its native full Project perms.
PROJECT_ROLE_PERMS = {
	"BuildSuite Director": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite PM": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Administrator": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite Estimator": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite QS": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Procurement Officer": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Accountant": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite HR Manager": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Site Engineer": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Store Keeper": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Foreman": {"read": 1, "print": 1},
}

# Per-role base permissions on Task at permlevel 0 (from the Task persona spec).
# Site Engineer / Foreman get write+create+delete at the DocPerm level; the
# own-scope restriction (edit/delete only own-created or assigned tasks) is
# enforced in buildsuite_core.permissions.task.has_task_permission, since a
# has_permission hook can only DENY, never widen, a DocPerm grant.
TASK_ROLE_PERMS = {
	"BuildSuite Director": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite PM": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Administrator": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite Estimator": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite QS": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Site Engineer": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "print": 1},
	"BuildSuite Foreman": {"read": 1, "write": 1, "create": 1, "delete": 1, "print": 1},
	"BuildSuite Procurement Officer": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Store Keeper": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Accountant": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite HR Manager": {"read": 1, "report": 1, "print": 1},
}

# Schedule Snapshot (schedule undo + saved revisions) follows Task, except the Director, who only
# reads and deletes them. Capturing, undoing and restoring never use these rights (api.schedule_snapshot
# inserts with ignore_permissions after a Project read check), so the Director still takes revisions
# and restores them; Delete revision on the Schedule is the Schedule Snapshot delete right.
SCHEDULE_SNAPSHOT_ROLE_PERMS = {
	**TASK_ROLE_PERMS,
	"BuildSuite Director": {"read": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
}

# The estimation write roles: BuildSuite Administrator + Director + PM + Estimator +
# QS. System Manager is omitted here — it keeps native full perms on custom doctypes.
_ESTIMATION_ROLES = (
	"BuildSuite Administrator",
	"BuildSuite Director",
	"BuildSuite PM",
	"BuildSuite Estimator",
	"BuildSuite QS",
)

# BOQ (Bill of Quantities) — full CRUD for the estimation roles; everyone else has
# NO access (the Estimation workspace is hidden from them). M2 tightened this from
# the earlier "read for Site Engineer / Foreman / Accountant / HR".
_BOQ_FULL = {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1}
_BOQ_READ = {"read": 1, "report": 1, "export": 1, "print": 1}
BOQ_ROLE_PERMS = {role: _BOQ_FULL for role in _ESTIMATION_ROLES}
BOQ_DOCTYPES = ("BOQ", "BOQ Group", "BOQ Item", "BOQ Sub Item")

# Only these roles may approve a BOQ (mirrors the prototype BOQ_APPROVE_ROLES). The
# approve_boq API enforces this server-side.
BOQ_APPROVE_ROLES = (
	"BuildSuite Director",
	"BuildSuite PM",
	"BuildSuite Administrator",
	"System Manager",
)

# Masters the BOQ tree's link pickers resolve. Any BOQ-readable role needs read on
# these or the pickers 403 (read-only mirror — never write).
BOQ_LINKED_MASTER_DOCTYPES = ("UOM", "Construction Rate Master", "Assembly", "Estimate Template")

# --- M2 estimation masters + Purchase & Stock matrices ----------------------
# Permission-code shorthands (readme: C R W D S X — Create/Read/Write/Delete/Submit/
# Cancel-Amend). CRWDSX = full on a submittable doctype; CRWD = full non-submittable.
_READ = {"read": 1, "report": 1, "export": 1, "print": 1}  # R
_FULL = {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1}  # CRWD
_FULL_SUB = {**_FULL, "submit": 1, "cancel": 1, "amend": 1}  # CRWDSX
_RAISE = {"read": 1, "create": 1, "print": 1}  # CR — raise own records only
_CRWS = {"read": 1, "write": 1, "create": 1, "submit": 1, "report": 1, "print": 1}  # CRWS
_CRW = {"read": 1, "write": 1, "create": 1, "report": 1, "print": 1}  # CRW — edit, no delete
# Select-only: the role may resolve the doctype in a LINK-FIELD PICKER (frappe.get_list honours
# `select` — verified) but cannot list / report / export it. Used for reference masters a persona
# only ever picks, never opens a screen for. Applied with _SELECT_PTYPES so read is cleared.
_SELECT = {"select": 1, "print": 1}  # S — pick in a link field, no read
_SELECT_READ = {"select": 1, "read": 1, "print": 1}  # SR — pick in a link field AND view the record

# Assembly + Estimate Template: full for the estimation roles, hidden for the rest.
ASSEMBLY_TEMPLATE_ROLE_PERMS = {role: _FULL for role in _ESTIMATION_ROLES}
# Rate Master: full for the estimation roles; Procurement Officer is READ-ONLY here
# (the ruling) — it writes to the catalog only via the gated PO-submit dialog, never
# this form. Rate History is the parent's child table, so its read follows Rate Master.
RATE_MASTER_ROLE_PERMS = {
	**{role: _FULL for role in _ESTIMATION_ROLES},
	"BuildSuite Procurement Officer": _READ,
}
# UOM is resolved by the BOQ / Rate Master link pickers, so those roles need read.
_UOM_READ_ROLES = (*_ESTIMATION_ROLES, "BuildSuite Procurement Officer")

# Purchase & Stock (native ERPNext doctypes). `project` is required per config and
# drives warehouse defaulting; the rate-update prompt on PO submit is gated
# separately (RATE_UPDATE_GOVERNANCE_ROLES).
# The Director holds, closes and stops procurement documents through their workflow (Hold / Resume /
# Close / Re-open, Stop / Resume: utils.procurement_workflow). Frappe saves such a step on a
# submitted document only for a user with write AND submit (Document.save checks write, a
# submitted-to-submitted save checks submit), so the Director has both, and nothing else: no create,
# cancel, amend or delete. permissions.procurement_status refuses the write and the submit on any
# document not yet submitted, so it still neither edits nor submits a draft.
_STATUS_STEPS = {**_READ, "write": 1, "submit": 1}
DIRECTOR_STATUS_STEP_PERMS = {"BuildSuite Director": _STATUS_STEPS}
STATUS_STEP_DOCTYPES = ("Purchase Order", "Material Request")
MATERIAL_REQUEST_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _STATUS_STEPS,
	"BuildSuite PM": _CRWS,  # PM authors + submits; approval is the workflow action
	"BuildSuite Site Engineer": _RAISE,  # raise own MR only
	"BuildSuite Foreman": _RAISE,  # raise own MR only
	"BuildSuite Procurement Officer": _FULL_SUB,
	"BuildSuite Store Keeper": _READ,
	"BuildSuite Accountant": _READ,
}
# The site team deletes its OWN draft requests: a second, "Only If Creator" rule (delete on the
# requests they raised). Their main rule (above, raised by the mobile layer) raises and edits; they
# send a request for approval through the Material Request Approval workflow (project team only).
MATERIAL_REQUEST_OWN_RULES = {
	role: {"read": 1, "delete": 1, "if_owner": 1}
	for role in ("BuildSuite Site Engineer", "BuildSuite Foreman")
}
PURCHASE_ORDER_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _STATUS_STEPS,
	"BuildSuite PM": _READ,
	"BuildSuite Procurement Officer": _FULL_SUB,
	"BuildSuite Store Keeper": _READ,
	"BuildSuite Accountant": _READ,
	# The site team confirms deliveries against the order (BuildSuite Field and the desk alike), so
	# they read it; they never raise or change one.
	"BuildSuite Site Engineer": _READ,
	"BuildSuite Foreman": _READ,
	# The QS checks what was ordered and updates a Rate Master from a submitted order
	# (api/rate_master.update_rates_from_po); read only, on their own projects
	# (permissions/purchase_order.py).
	"BuildSuite QS": _READ,
}
# The site team's added Purchase Order read, for existing sites (patches/grant_site_team_po_read).
SITE_TEAM_PO_READ = {
	role: PURCHASE_ORDER_ROLE_PERMS[role] for role in ("BuildSuite Site Engineer", "BuildSuite Foreman")
}
# The QS's added Purchase Order read, for existing sites (patches/grant_qs_purchase_order_read).
QS_PO_READ = {"BuildSuite QS": PURCHASE_ORDER_ROLE_PERMS["BuildSuite QS"]}
# Request for Quotation + Supplier Quotation (and so their comparison): the admin, the Director
# and the Procurement Officer ONLY. The admin and the Procurement Officer raise and send them; the
# Director reads them (ISS-473). What competing suppliers quoted is narrower than a purchase order:
# a PM, store keeper or accountant works from the order that results, not from what the others
# quoted. One matrix for both doctypes, so they cannot drift.
_RFQ_FULL = {**_FULL_SUB, "email": 1}  # CRWDSX + send it to the suppliers
RFQ_ROLE_PERMS = {
	"BuildSuite Administrator": _RFQ_FULL,
	"BuildSuite Director": _READ,
	"BuildSuite Procurement Officer": _RFQ_FULL,
}
RFQ_DOCTYPES = ("Request for Quotation", "Supplier Quotation")
PURCHASE_RECEIPT_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _READ,
	"BuildSuite PM": _READ,
	"BuildSuite Procurement Officer": _FULL_SUB,
	"BuildSuite Store Keeper": _FULL_SUB,  # Store Keeper posts receipts
	"BuildSuite Accountant": _READ,
}
PURCHASE_INVOICE_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	# Supplier Bill — the Director/Owner owns supplier invoicing end to end, so full CRWDSX
	# (not read-only): raise, edit, submit, cancel + amend a supplier invoice.
	"BuildSuite Director": _FULL_SUB,
	"BuildSuite PM": _CRW,  # PM raises + edits supplier bills; the Accountant submits/cancels them
	"BuildSuite Procurement Officer": _READ,
	"BuildSuite Store Keeper": _READ,  # reads supplier bills (custody/receipt context), never edits
	"BuildSuite Accountant": _FULL_SUB,  # Accountant owns invoicing
}
# Stock workspace (prototype S480/S481). Stock Entry is the union over its purposes; who may record
# and read each purpose (Material Issue / Transfer / Receipt) is narrowed in permissions/stock_entry.py.
STOCK_ENTRY_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _FULL_SUB,
	# Issues and transfers, and cancels a wrong one (ISS-474): the one role outside the stores that
	# reverses stock. No delete or amend.
	"BuildSuite PM": {**_CRWS, "cancel": 1},
	"BuildSuite Site Engineer": _CRWS,  # posts Material Issue for consumption
	"BuildSuite Foreman": _CRWS,  # posts Material Issue from site
	"BuildSuite Procurement Officer": _FULL_SUB,
	"BuildSuite Store Keeper": _FULL_SUB,
	"BuildSuite Accountant": _READ,
	# Reads what was issued against each BOQ cost code, to reconcile actuals (ISS-474); the purpose
	# gate (permissions/stock_entry.py) keeps it to Material Issues.
	"BuildSuite QS": _READ,
}
ITEM_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Director": _FULL,
	"BuildSuite PM": _FULL,
	"BuildSuite Estimator": _READ,
	"BuildSuite QS": _READ,
	"BuildSuite Site Engineer": _READ,
	"BuildSuite Procurement Officer": _FULL,  # maintains Item.rate_master
	"BuildSuite Store Keeper": _CRW,  # creates and edits items, never deletes them
	"BuildSuite Accountant": _READ,
	"BuildSuite Foreman": _SELECT_READ,  # picks + views items on requests / issues
}
# Item Group and Warehouse: the stock owners maintain them, the readers below browse them, and
# everyone else may still pick them in a link field (select).
_STOCK_OWNER_ROLES = (
	"BuildSuite Administrator",
	"BuildSuite Director",
	"BuildSuite Store Keeper",
	"BuildSuite Procurement Officer",
)
_MASTER_FULL = {**_FULL, "select": 1}
_MASTER_READ = {**_READ, "select": 1}


def _stock_master_perms(readers, pickers):
	return {
		**{role: _SELECT for role in pickers},
		**{role: _MASTER_READ for role in readers},
		**{role: _MASTER_FULL for role in _STOCK_OWNER_ROLES},
	}


ITEM_GROUP_ROLE_PERMS = _stock_master_perms(
	readers=("BuildSuite PM", "BuildSuite Accountant", "BuildSuite Estimator", "BuildSuite QS"),
	pickers=("BuildSuite Site Engineer", "BuildSuite Foreman"),
)
WAREHOUSE_ROLE_PERMS = _stock_master_perms(
	readers=("BuildSuite PM", "BuildSuite Site Engineer", "BuildSuite Accountant"),
	pickers=(
		"BuildSuite Estimator",
		"BuildSuite QS",
		"BuildSuite Foreman",
		"BuildSuite HR Manager",
	),
)
# Bin (what is on hand per warehouse): whoever records stock movements picks from it, and whoever
# reads the stock reports reads it. Without it the Material Issue form can't list the site stock.
BIN_ROLE_PERMS = {
	role: _READ
	for role in (
		"BuildSuite Administrator",
		"BuildSuite Director",
		"BuildSuite PM",
		"BuildSuite Site Engineer",
		"BuildSuite Foreman",
		"BuildSuite Procurement Officer",
		"BuildSuite Store Keeper",
		"BuildSuite Accountant",
	)
}
# The Stock Ledger and the stock reports: quantities, so whoever reads the stock balance (the QS
# included: report_access._STOCK_REPORT_ROLES).
STOCK_LEDGER_ROLE_PERMS = {
	role: _READ
	for role in (
		"BuildSuite Administrator",
		"BuildSuite Director",
		"BuildSuite PM",
		"BuildSuite QS",
		"BuildSuite Site Engineer",
		"BuildSuite Procurement Officer",
		"BuildSuite Store Keeper",
		"BuildSuite Accountant",
	)
}

# Roles that may confirm a Rate Master rate update from the PO-submit dialog. The
# Procurement Officer is empowered-with-guardrails here even though it is READ-ONLY
# on the Rate Master form. Enforced server-side in buildsuite_core.api.rate_master.
RATE_UPDATE_GOVERNANCE_ROLES = (
	"BuildSuite Director",
	"BuildSuite PM",
	"BuildSuite Estimator",
	"BuildSuite QS",
	"BuildSuite Procurement Officer",
	"BuildSuite Administrator",
	"System Manager",
	"Administrator",
)

# Per-role base permissions on Work Package — read-only for everyone except the
# full-CRUD roles; scope inherits the parent project. No own-scope rules.
WORK_PACKAGE_ROLE_PERMS = {
	"BuildSuite Director": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite PM": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Administrator": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite Estimator": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite QS": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Site Engineer": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Foreman": {"read": 1, "print": 1},
	"BuildSuite Procurement Officer": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Store Keeper": {"read": 1, "report": 1, "print": 1},
	"BuildSuite Accountant": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite HR Manager": {"read": 1, "report": 1, "print": 1},
}

# Per-role base permissions on Task Progress Entry. Procurement Officer and Store
# Keeper are HIDDEN (no DocPerm at all). Site Engineer / Foreman get write+create
# +delete here; the own-scope (edit own; delete own within 24h) is enforced in
# buildsuite_core.permissions.task_progress_entry. HR's labour-fields-only field
# restriction is deferred (read-all at permlevel 0 for now).
TASK_PROGRESS_ENTRY_ROLE_PERMS = {
	"BuildSuite Director": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite PM": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Administrator": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite Estimator": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite QS": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Site Engineer": {"read": 1, "write": 1, "create": 1, "delete": 1, "print": 1},
	"BuildSuite Foreman": {"read": 1, "write": 1, "create": 1, "delete": 1, "print": 1},
	"BuildSuite Accountant": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite HR Manager": {"read": 1, "report": 1, "export": 1},  # print withheld per spec
}

# Per-role base permissions on Stage Planning (permlevel 0). Procurement / Store
# Keeper hidden. Site Engineer / Foreman get write+create+delete with own-scope
# (created-by, Draft/Rejected only) enforced in code. The Submit/Approve/Reject/
# Revise workflow actions live on the Stage Planning Approval workflow, rewired by
# setup_stage_planning_workflow(). Print is granted to every readable role.
STAGE_PLANNING_ROLE_PERMS = {
	"BuildSuite Director": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite PM": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Administrator": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"report": 1,
		"export": 1,
		"print": 1,
	},
	"BuildSuite Estimator": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite QS": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite Site Engineer": {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "print": 1},
	"BuildSuite Foreman": {"read": 1, "write": 1, "create": 1, "delete": 1, "print": 1},
	"BuildSuite Accountant": {"read": 1, "report": 1, "export": 1, "print": 1},
	"BuildSuite HR Manager": {"read": 1, "report": 1, "print": 1},
}

# Reference doctypes the BuildSuite Project / Task / Stage surfaces link to. Any
# role that can READ Project must be able to read these, or the list filters /
# link pickers / template previews 403 (and the SPA surfaces it as an unhandled
# rejection). The rule: "if you can read a Project, you can read what a Project
# links to." We mirror ONLY the role's non-destructive Project permissions
# (read/report/export/print) — BuildSuite never grants write/create/delete on
# these masters, whether they're ERPNext/HR-owned (Company, Customer, Project
# Type, Employee, Task Type) or our own reference data (BuildSuite Project
# Template, read-only for the create-from-template preview/seed).
LINKED_MASTER_DOCTYPES = (
	"Company",  # Projects list multi-company filter
	"Customer",  # New Project -> Client picker
	"Project Type",  # native Internal / External
	"Project Category",  # New Project -> Category picker (drives templating)
	"Employee",  # PM / owner / assignee pickers
	"Task Type",  # New Task -> Task Type picker
	"Persona",  # Users settings -> persona link picker
)
_READONLY_PTYPES = ("read", "report", "export", "print")

# No-DocPerm marker role granted to every persona. Used ONLY as the Stage Planning
# workflow states' `allow_edit` (a mandatory single-role field) so the workflow
# never blocks editing — the real edit gate is DocPerm + has_*_permission.
WORKFLOW_EDITOR_ROLE = "BuildSuite Project User"

# All BuildSuite roles, for the app-level access gate (api.permission).
BUILDSUITE_ROLES = tuple(PROJECT_ROLE_PERMS.keys())

# The persona -> role mapping now lives in the Persona master (seeded from
# buildsuite_core.buildsuite_core.doctype.persona.seed_personas). utils.user reads
# a user's Persona.roles to keep their BuildSuite roles in sync.

# Every flag we may set on a DocPerm — anything not granted is explicitly cleared.
_PTYPES = ("read", "write", "create", "delete", "report", "export", "print")
# Submittable doctypes (Material Request, Purchase Order, Stock Entry, …) also carry
# the transition ptypes.
_SUBMIT_PTYPES = (*_PTYPES, "submit", "cancel", "amend")
# Picker-only reference masters carry `select` too — include it so a _SELECT grant sets select=1
# AND clears read/report/export/print (which are in _PTYPES).
_SELECT_PTYPES = (*_PTYPES, "select")
# A Request for Quotation is emailed to its suppliers from its own page, which Frappe gates on
# the `email` ptype; RFQ_ROLE_PERMS is _FULL_SUB plus that.
_RFQ_PTYPES = (*_SUBMIT_PTYPES, "email")


def _ensure_role(role_name):
	if not frappe.db.exists("Role", role_name):
		frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": role_name,
				"desk_access": 1,
			}
		).insert(ignore_permissions=True)


def _grant_system_manager(doctype):
	"""Re-grant System Manager full access on `doctype`.

	System Manager is Frappe's native super-admin, but a doctype's *Custom* DocPerms COMPLETELY
	override its standard perms — so the moment we add any BuildSuite Custom DocPerm, SM loses
	its native grant unless we re-add it here. Give SM the full set (CRWD, plus submit/cancel/
	amend on submittable doctypes), matching the M-series matrices where SM is full everywhere.
	Idempotent — safe to call from every _apply/_upgrade pass over the same doctype."""
	from frappe.permissions import add_permission, update_permission_property

	ptypes = _SUBMIT_PTYPES if frappe.db.get_value("DocType", doctype, "is_submittable") else _PTYPES
	add_permission(doctype, "System Manager", 0)
	for ptype in ptypes:
		update_permission_property(doctype, "System Manager", 0, ptype, 1, validate=False)


def _role_rule(doctype, role, if_owner=None, strict=False):
	"""The name of the role's level-0 Custom DocPerm on `doctype`: the one with this `if_owner` when
	given and present, else (unless `strict`) the role's oldest rule, else None.

	Frappe's add_permission looks only for a rule with if_owner off, so a role whose rule is "Only
	If Creator" got a new copy of it on every run of the matrix; finding the rule whatever its
	if_owner keeps one rule per role."""
	filters = {"parent": doctype, "role": role, "permlevel": 0}
	if if_owner is not None:
		name = frappe.db.get_value(
			"Custom DocPerm", {**filters, "if_owner": cint(if_owner)}, "name", order_by="creation asc"
		)
		if name or strict:
			return name
	return frappe.db.get_value("Custom DocPerm", filters, "name", order_by="creation asc")


def _ensure_role_rule(doctype, role, if_owner=0):
	"""The role's level-0 rule on `doctype` (see _role_rule), added (read only) when it has none."""
	from frappe.permissions import add_permission

	name = _role_rule(doctype, role, if_owner)
	if name:
		return name
	# add_permission first copies the doctype's standard perms into Custom DocPerm when it has none;
	# when that copy already holds a rule for the role it adds nothing.
	return add_permission(doctype, role, 0) or _role_rule(doctype, role, if_owner)


def _set_rule(name, values):
	from frappe.core.doctype.custom_docperm.custom_docperm import update_custom_docperm

	update_custom_docperm(name, values)


def _apply_role_perms(doctype, role_perms, ptypes=_PTYPES):
	if not frappe.db.exists("DocType", doctype):
		return

	# The matrix is the single source of truth: drop any stale custom grant for a
	# BuildSuite role no longer listed (e.g. a role dropped from an earlier read
	# mirror), so removing a role from a matrix actually revokes its access.
	for role in set(BUILDSUITE_ROLES) - set(role_perms):
		frappe.db.delete("Custom DocPerm", {"parent": doctype, "role": role})

	_grant_system_manager(doctype)

	for role, perms in role_perms.items():
		_ensure_role(role)
		# `if_owner` scopes the whole grant to records the user owns (owner == user). Always set
		# it (default 0) so the matrix stays authoritative — a role never keeps a stale own-scope.
		want = cint(perms.get("if_owner", 0))
		name = _ensure_role_rule(doctype, role, want)
		_set_rule(name, {**{ptype: perms.get(ptype, 0) for ptype in ptypes}, "if_owner": want})


def _apply_own_rules(doctype, own_rules, ptypes=_PTYPES):
	"""A role's SECOND rule on `doctype`, "Only If Creator" (if_owner): what it may do with the records
	it created, on top of its main rule (e.g. delete its own draft). Only that if_owner rule is set;
	the role's main rule is left as the matrix made it."""
	if not frappe.db.exists("DocType", doctype):
		return
	from frappe.permissions import setup_custom_perms

	setup_custom_perms(doctype)
	for role, perms in own_rules.items():
		_ensure_role(role)
		values = {**{ptype: perms.get(ptype, 0) for ptype in ptypes}, "if_owner": 1}
		name = _role_rule(doctype, role, 1, strict=True)
		if name:
			_set_rule(name, values)
			continue
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": 0,
				**values,
			}
		).insert(ignore_permissions=True)


def _grant_missing_role_perms(doctype, role_perms, ptypes=_PTYPES):
	"""For a PATCH on a live site: give a role its default rule on the doctype only when it has
	no rule there yet. A role that already has one — the shipped default or a site's own edit in
	Role Permission Manager — is left exactly as it is, and nothing is ever deleted (unlike
	_apply_role_perms, which makes the matrix authoritative and is for install only)."""
	if not frappe.db.exists("DocType", doctype):
		return
	from frappe.permissions import add_permission, update_permission_property

	for role, perms in role_perms.items():
		if not frappe.db.exists("Role", role):
			continue
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
			continue
		# add_permission first copies the doctype's standard perms into Custom DocPerm when the
		# doctype has none, so those are kept as they are.
		add_permission(doctype, role, 0)
		for ptype in ptypes:
			update_permission_property(doctype, role, 0, ptype, perms.get(ptype, 0), validate=False)


def _raise_missing_role_perms(doctype, role_perms, ptypes=_PTYPES):
	"""For a PATCH on a live site that widens a role's access: give a role with no rule its default
	one (as _grant_missing_role_perms), and turn ON each permission the matrix grants that the role's
	existing rule lacks. A permission is never turned off and no rule is deleted, so a site's own
	extra grants stay."""
	if not frappe.db.exists("DocType", doctype):
		return
	from frappe.permissions import add_permission, update_permission_property

	for role, perms in role_perms.items():
		if not frappe.db.exists("Role", role):
			continue
		rule = frappe.db.get_value(
			"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}, list(ptypes), as_dict=True
		)
		if not rule:
			add_permission(doctype, role, 0)
			for ptype in ptypes:
				update_permission_property(doctype, role, 0, ptype, perms.get(ptype, 0), validate=False)
			continue
		for ptype in ptypes:
			if perms.get(ptype) and not rule.get(ptype):
				update_permission_property(doctype, role, 0, ptype, 1, validate=False)


def _upgrade_role_perms(doctype, role_perms, ptypes=_PTYPES):
	"""Raise perms for specific roles WITHOUT revoking anyone else — layer write/delete on top
	of a read mirror. Customer and Employee are readable by many roles (link pickers), but only
	some may write/delete them; _apply_role_perms would revoke every unlisted role's read, so
	use this to upgrade the writers while the mirror keeps the readers."""
	if not frappe.db.exists("DocType", doctype):
		return

	_grant_system_manager(doctype)
	for role, perms in role_perms.items():
		_ensure_role(role)
		# The role's rule with the same if_owner (its own-scope is not changed here), else its rule.
		name = _ensure_role_rule(doctype, role, cint(perms.get("if_owner", 0)))
		_set_rule(name, {ptype: perms.get(ptype, 0) for ptype in ptypes})


def setup_project_permissions():
	_apply_role_perms("Project", PROJECT_ROLE_PERMS)


def setup_task_permissions():
	_apply_role_perms("Task", TASK_ROLE_PERMS)


def setup_schedule_snapshot_permissions():
	# Schedule undo/revision snapshots follow Task-edit rights (SCHEDULE_SNAPSHOT_ROLE_PERMS: the
	# Director reads and deletes only). Restore additionally enforces per-Task write on save.
	_apply_role_perms("Schedule Snapshot", SCHEDULE_SNAPSHOT_ROLE_PERMS)


def setup_work_package_permissions():
	_apply_role_perms("Work Package", WORK_PACKAGE_ROLE_PERMS)


def setup_task_progress_entry_permissions():
	_apply_role_perms("Task Progress Entry", TASK_PROGRESS_ENTRY_ROLE_PERMS)


def setup_stage_planning_permissions():
	_apply_role_perms("Stage Planning", STAGE_PLANNING_ROLE_PERMS)


def setup_boq_permissions():
	for doctype in BOQ_DOCTYPES:
		_apply_role_perms(doctype, BOQ_ROLE_PERMS)


def setup_estimation_master_permissions():
	"""Assembly / Estimate Template / Rate Master (+ UOM read for their link pickers).
	Rate Master's Rate History is a child table, so its read follows the parent."""
	for doctype in ("Assembly", "Estimate Template"):
		_apply_role_perms(doctype, ASSEMBLY_TEMPLATE_ROLE_PERMS)
	_apply_role_perms("Construction Rate Master", RATE_MASTER_ROLE_PERMS)
	# UOM is a pure link-picker target (unit dropdown on BOQ / Rate Master) — select, not read.
	_apply_role_perms("UOM", {role: _SELECT for role in _UOM_READ_ROLES}, _SELECT_PTYPES)


def setup_purchase_stock_permissions():
	"""BuildSuite-role DocPerms on the native ERPNext buying / stock doctypes."""
	_apply_role_perms("Material Request", MATERIAL_REQUEST_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_own_rules("Material Request", MATERIAL_REQUEST_OWN_RULES, _SUBMIT_PTYPES)
	_apply_role_perms("Purchase Order", PURCHASE_ORDER_ROLE_PERMS, _SUBMIT_PTYPES)
	for doctype in RFQ_DOCTYPES:
		_apply_role_perms(doctype, RFQ_ROLE_PERMS, _RFQ_PTYPES)
	_apply_role_perms("Purchase Receipt", PURCHASE_RECEIPT_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Purchase Invoice", PURCHASE_INVOICE_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Stock Entry", STOCK_ENTRY_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Item", ITEM_ROLE_PERMS)
	# Item Group backs the Item form's item_group picker and Warehouse every stock form's; a role
	# that only picks them gets `select` (natively only ERPNext roles read them, so a BuildSuite
	# persona's picker 403'd on a clean site). The Stock workspace's masters add read and manage.
	_apply_role_perms("Item Group", ITEM_GROUP_ROLE_PERMS, _SELECT_PTYPES)
	_apply_role_perms("Warehouse", WAREHOUSE_ROLE_PERMS, _SELECT_PTYPES)
	_apply_role_perms("Stock Ledger Entry", STOCK_LEDGER_ROLE_PERMS)
	_apply_role_perms("Bin", BIN_ROLE_PERMS)


STOCK_WORKSPACE_PERMS = (
	("Stock Entry", STOCK_ENTRY_ROLE_PERMS, _SUBMIT_PTYPES),
	("Item", ITEM_ROLE_PERMS, _PTYPES),
	("Item Group", ITEM_GROUP_ROLE_PERMS, _SELECT_PTYPES),
	("Warehouse", WAREHOUSE_ROLE_PERMS, _SELECT_PTYPES),
	("Stock Ledger Entry", STOCK_LEDGER_ROLE_PERMS, _PTYPES),
	("Bin", BIN_ROLE_PERMS, _PTYPES),
)


def grant_missing_stock_permissions():
	"""Existing sites: the Stock workspace's grants (STOCK_WORKSPACE_PERMS). A role with no rule on
	the doctype gets its default one; a role that has a rule only gains the permissions it lacks
	(_raise_missing_role_perms). Nothing is lowered or removed."""
	for doctype, role_perms, ptypes in STOCK_WORKSPACE_PERMS:
		_raise_missing_role_perms(doctype, role_perms, ptypes)
		frappe.clear_cache(doctype=doctype)


# The QS on the Stock workspace (2026-12-15): it sees the workspace and opens the stock reports
# (report_access._STOCK_REPORT_ROLES), and the Stock Ledger reads Stock Ledger Entry. Read only.
QS_STOCK_GRANTS = {"BuildSuite QS": STOCK_LEDGER_ROLE_PERMS["BuildSuite QS"]}


def grant_qs_stock_access():
	"""Existing sites: the QS sees the Stock workspace (added to its Visible To where missing), may
	open the stock reports (added to their roles where missing) and reads Stock Ledger Entry (turned
	on where missing). Nothing is lowered or removed and no other role is touched."""
	from buildsuite_core.report_access import _REPORT_ANCHORS, _REPORT_PREFIX, _STOCK_REPORT_ROLES

	qs = "BuildSuite QS"
	if not frappe.db.exists("Role", qs):
		return
	_raise_missing_role_perms("Stock Ledger Entry", QS_STOCK_GRANTS)
	frappe.clear_cache(doctype="Stock Ledger Entry")

	workspace = "BuildSuite Workspace"
	if frappe.db.exists(workspace, "stock"):
		ws = frappe.get_doc(workspace, "stock")
		if not any(r.role == qs for r in ws.roles):
			ws.append("roles", {"role": qs, "access": "read"})
			ws.save(ignore_permissions=True)

	# Material at Site, Stock Ledger and Stock Dashboard: the anchors given the stock report roles.
	stock_reports = [
		_REPORT_PREFIX + name for name, _ref, _route, roles in _REPORT_ANCHORS if roles is _STOCK_REPORT_ROLES
	]
	_add_report_roles(stock_reports, (qs,))


def grant_missing_manpower_permissions():
	"""Existing sites: the Subcontractor Manpower Entry roles get their default rule where they have
	none yet (a brand-new doctype, so in practice all of them). Additive only (see
	_grant_missing_role_perms): a rule a site already has is left exactly as it is."""
	doctype = "Subcontractor Manpower Entry"
	if not frappe.db.exists("DocType", doctype):
		return
	if not frappe.db.exists("Custom DocPerm", {"parent": doctype}):
		_grant_system_manager(doctype)
	_grant_missing_role_perms(doctype, SUBCONTRACTOR_MANPOWER_ROLE_PERMS, _SUBMIT_PTYPES)


def grant_missing_rfq_permissions():
	"""Existing sites: give the Request for Quotation / Supplier Quotation roles their default rule
	where they have none (see _grant_missing_role_perms), and the read on those two doctypes' child
	tables and the pick on their link targets that the screens need. Additive only: a rule a site
	already has, shipped or edited, is left as it is; nothing is reset, lowered or deleted."""
	child_targets, link_targets = {}, {}
	for doctype in RFQ_DOCTYPES:
		if not frappe.db.exists("DocType", doctype):
			continue
		had_custom = frappe.db.exists("Custom DocPerm", {"parent": doctype})
		_raise_pick_only_rules(doctype, RFQ_ROLE_PERMS, _RFQ_PTYPES)
		_grant_missing_role_perms(doctype, RFQ_ROLE_PERMS, _RFQ_PTYPES)
		if not had_custom:
			# The first Custom DocPerm on a doctype overrides its standard perms, System Manager's
			# included (see _grant_system_manager).
			_grant_system_manager(doctype)
		roles = {
			role
			for role in RFQ_ROLE_PERMS
			if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "read": 1})
		}
		meta = frappe.get_meta(doctype)
		for df in meta.get_table_fields():
			if df.options:
				child_targets.setdefault(df.options, set()).update(roles)
		for df in meta.get_link_fields():
			if df.options and df.options not in _READ_MIRROR_DENYLIST:
				link_targets.setdefault(df.options, set()).update(roles)
	_grant_mirror_read(child_targets)
	_grant_link_select(link_targets)


def grant_missing_director_status_step_permissions():
	"""Existing sites: the Director's write and submit on Purchase Order and Material Request
	(DIRECTOR_STATUS_STEP_PERMS), turned on where missing. Nothing is lowered or removed."""
	for doctype in STATUS_STEP_DOCTYPES:
		_raise_missing_role_perms(doctype, DIRECTOR_STATUS_STEP_PERMS, _SUBMIT_PTYPES)
		frappe.clear_cache(doctype=doctype)


# ISS-473: the Director only reads these. A patch turns exactly these flags off on the Director's
# rules on existing sites (remove_director_write_rights); read, select, report, export and print stay.
DIRECTOR_READ_ONLY_REMOVALS = {
	"Request for Quotation": ("write", "create", "delete", "submit", "cancel", "amend", "email", "import"),
	"Supplier Quotation": ("write", "create", "delete", "submit", "cancel", "amend", "email", "import"),
	# Delete stays: it is the Schedule's Delete revision (see SCHEDULE_SNAPSHOT_ROLE_PERMS).
	"Schedule Snapshot": ("write", "create", "import"),
}


def remove_director_write_rights():
	"""Existing sites (an approved removal): turn off DIRECTOR_READ_ONLY_REMOVALS on the BuildSuite
	Director's rules on those doctypes. No other role, doctype or flag is touched, no rule is
	deleted, and a site where the Director holds no rule there is left as it is."""
	for doctype, flags in DIRECTOR_READ_ONLY_REMOVALS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		rules = frappe.get_all(
			"Custom DocPerm",
			filters={"parent": doctype, "role": "BuildSuite Director"},
			fields=["name", *flags],
		)
		for rule in rules:
			off = {flag: 0 for flag in flags if rule.get(flag)}
			if off:
				frappe.db.set_value("Custom DocPerm", rule.name, off)
		frappe.clear_cache(doctype=doctype)


# ISS-474: the PM cancels a wrong stock entry and the QS reads Material Issues.
MATERIAL_ISSUE_GRANTS = {role: STOCK_ENTRY_ROLE_PERMS[role] for role in ("BuildSuite PM", "BuildSuite QS")}


def grant_missing_material_issue_permissions():
	"""Existing sites: the PM's and the QS's Stock Entry rule from the matrix (MATERIAL_ISSUE_GRANTS),
	raised where it lacks a flag and created where the role has none, plus the QS's read on the
	entry's child tables and pick on its link targets, which the screens need. Nothing is lowered or
	removed (see _raise_missing_role_perms)."""
	doctype = "Stock Entry"
	if not frappe.db.exists("DocType", doctype):
		return
	_raise_missing_role_perms(doctype, MATERIAL_ISSUE_GRANTS, _SUBMIT_PTYPES)
	qs = "BuildSuite QS"
	if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": qs, "read": 1}):
		meta = frappe.get_meta(doctype)
		_grant_mirror_read({df.options: {qs} for df in meta.get_table_fields() if df.options})
		_grant_link_select(
			{
				df.options: {qs}
				for df in meta.get_link_fields()
				if df.options and df.options not in _READ_MIRROR_DENYLIST
			}
		)
	frappe.clear_cache(doctype=doctype)


def grant_missing_delivery_permissions():
	"""Existing sites: what confirming a delivery needs, added where missing and never lowered.

	- Purchase Order read for the Site Engineer and the Foreman (SITE_TEAM_PO_READ): a role with no
	  rule gets its default one, a role with a rule only gains the flags it lacks
	  (_raise_missing_role_perms); then the read on the order's child tables and the pick on its
	  link targets that a fresh install's mirror gives them (setup_child_table_read_access).
	- Address and Contact read for every role that may create a Purchase Receipt
	  (setup_receipt_party_permissions turns on select and read only)."""
	_grant_purchase_order_read(SITE_TEAM_PO_READ)
	setup_receipt_party_permissions()
	for party_doctype in RECEIPT_PARTY_DOCTYPES:
		frappe.clear_cache(doctype=party_doctype)


def grant_qs_purchase_order_read():
	"""Existing sites: the QS reads Purchase Orders (QS_PO_READ), for the Rate Master update from a
	submitted order. A QS with no rule gets the read one; a QS rule that only lets them pick an order
	in a link field gains read, report, export and print (_raise_missing_role_perms). Then the read
	on the order's child tables and the pick on its link targets that a fresh install's mirror gives
	(setup_child_table_read_access). Nothing is lowered or removed and no other role is touched;
	the matrix is not re-applied."""
	_grant_purchase_order_read(QS_PO_READ)


def _grant_purchase_order_read(role_perms):
	"""For a PATCH: turn on these roles' Purchase Order rule where it is missing (never lowered),
	then mirror read onto the order's child tables and pick onto its link targets for them."""
	doctype = "Purchase Order"
	if not frappe.db.exists("DocType", doctype):
		return
	_raise_missing_role_perms(doctype, role_perms, _SUBMIT_PTYPES)
	roles = {
		role
		for role in role_perms
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "read": 1})
	}
	child_targets, link_targets = {}, {}
	meta = frappe.get_meta(doctype)
	for df in meta.get_table_fields():
		if df.options:
			child_targets.setdefault(df.options, set()).update(roles)
	for df in meta.get_link_fields():
		if df.options and df.options not in _READ_MIRROR_DENYLIST:
			link_targets.setdefault(df.options, set()).update(roles)
	_grant_mirror_read(child_targets)
	_grant_link_select(link_targets)
	frappe.clear_cache(doctype=doctype)


def _raise_pick_only_rules(doctype, role_perms, ptypes):
	"""For a PATCH: a role whose only rule on the doctype lets it pick the record in a link field
	(no read, write, create, submit or delete) gets its default rights added to that rule.

	_grant_missing_role_perms skips any role that already has a rule, but a pick-only rule is the
	automatic one a link to the doctype brings (Purchase Order Item links Supplier Quotation, so
	every persona has one there). Skipping those left no persona able to read supplier quotations
	on existing sites. Rights are only ever raised, never lowered; a rule with any real right on
	it, shipped or an admin's edit, is left exactly as it is."""
	from frappe.permissions import update_permission_property

	for role, perms in role_perms.items():
		rule = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": doctype, "role": role, "permlevel": 0},
			["read", "write", "create", "submit", "delete"],
			as_dict=True,
		)
		if not rule or any(rule.values()):
			continue
		for ptype in ptypes:
			if perms.get(ptype):
				update_permission_property(doctype, role, 0, ptype, 1, validate=False)


def _readonly_mirror(role_perms):
	"""Reduce a role-perm matrix to its non-destructive ptypes, for read roles.

	Used to derive Company/Customer perms from PROJECT_ROLE_PERMS: a role keeps
	only its read/report/export/print grants (write/create/delete are dropped),
	and roles without read on Project are excluded entirely.
	"""
	return {
		role: {ptype: perms.get(ptype, 0) for ptype in _READONLY_PTYPES}
		for role, perms in role_perms.items()
		if perms.get("read")
	}


def setup_linked_master_permissions():
	"""Grant read-only Company/Customer access to every Project-readable role.

	The Projects list filters on Company and the New Project form links Client to
	Customer; without read on these masters those calls 403. Mirrors only the
	non-destructive Project permissions (see LINKED_MASTER_DOCTYPES note).
	"""
	mirror = _readonly_mirror(PROJECT_ROLE_PERMS)
	for doctype in LINKED_MASTER_DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			_apply_role_perms(doctype, mirror)


# Stage Planning Approval transitions, keyed to BuildSuite roles.
# (state, action, next_state, [roles], own_only)
_STAGE_FULL_ROLES = ["BuildSuite Director", "BuildSuite PM", "BuildSuite Administrator", "System Manager"]
_STAGE_TRANSITIONS = [
	("Draft", "Submit for Approval", "Pending Approval", _STAGE_FULL_ROLES, False),
	(
		"Draft",
		"Submit for Approval",
		"Pending Approval",
		["BuildSuite Site Engineer", "BuildSuite Foreman"],
		True,
	),
	("Pending Approval", "Approve", "Approved", _STAGE_FULL_ROLES, False),
	("Pending Approval", "Reject", "Rejected", _STAGE_FULL_ROLES, False),
	# Rejected is terminal — no Revise after a rejection (a new stage must be created).
	("Approved", "Revise", "Draft", _STAGE_FULL_ROLES, False),
	("Approved", "Cancel", "Cancelled", _STAGE_FULL_ROLES, False),
]


def setup_stage_planning_workflow():
	"""Rewire the Stage Planning Approval workflow to BuildSuite roles.

	States' allow_edit is set to the permissive marker role so the workflow never
	blocks editing (DocPerm + has_stage_planning_permission is the real gate).
	Transitions are rebuilt per the persona matrix; Site Engineer / Foreman can
	only submit their OWN draft stages (workflow condition on doc.owner).
	"""
	if not frappe.db.exists("Workflow", "Stage Planning Approval"):
		return

	wf = frappe.get_doc("Workflow", "Stage Planning Approval")
	for state in wf.states:
		state.allow_edit = WORKFLOW_EDITOR_ROLE

	wf.set("transitions", [])
	for state, action, next_state, roles, own_only in _STAGE_TRANSITIONS:
		condition = "doc.owner == frappe.session.user" if own_only else ""
		for role in roles:
			wf.append(
				"transitions",
				{
					"state": state,
					"action": action,
					"next_state": next_state,
					"allowed": role,
					"condition": condition,
					"allow_self_approval": 1,
				},
			)
	wf.save(ignore_permissions=True)


# --- Subcontract module -------------------------------------------------------
_SUBCONTRACT_FULL_ROLES = (
	"BuildSuite Procurement Officer",
	"BuildSuite PM",
	"BuildSuite Director",
	"BuildSuite Administrator",
)
_SUBCONTRACT_READ_ROLES = ("BuildSuite QS", "BuildSuite Site Engineer", "BuildSuite Accountant")
SUBCONTRACT_ROLE_PERMS = {
	**{role: _FULL for role in _SUBCONTRACT_FULL_ROLES},
	**{role: _READ for role in _SUBCONTRACT_READ_ROLES},
	"BuildSuite PM": _CRW,  # PM maintains subcontractors (edit) but does not delete them
	"BuildSuite QS": _FULL,  # QS maintains subcontractors fully (per the QS ruling), not read-only
	"BuildSuite Accountant": _FULL,  # Accountant maintains subcontractors fully (per the Accountant ruling)
	"BuildSuite Estimator": _READ,  # Estimator reads subcontractors (per the Estimator ruling)
}
# Trade / Delivery Type masters — pure WO link-picker targets (no screen), so everyone in the
# module only SELECTs them; Procurement + admins maintain the master (full CRWD).
SUBCONTRACT_MASTER_ROLE_PERMS = {
	**{role: _SELECT for role in _SUBCONTRACT_FULL_ROLES + _SUBCONTRACT_READ_ROLES},
	"BuildSuite Procurement Officer": _FULL,
	"BuildSuite Administrator": _FULL,
}
# Measurement Book — the QS records + certifies site measurements (full CRUD). The
# Site Engineer only RAISES measurement books (create + read; no edit/delete/certify,
# per the Site Engineer ruling), so it's create-only below, not full. The Director is
# oversight-only (read, per the Director/Owner ruling). The Procurement Officer has NO
# MB access at all (per the Procurement ruling), so it is excluded from the full roles
# and gets no grant (revoked by _apply_role_perms).
_MB_FULL_ROLES = (
	*(r for r in _SUBCONTRACT_FULL_ROLES if r != "BuildSuite Procurement Officer"),
	"BuildSuite QS",
)
MEASUREMENT_BOOK_ROLE_PERMS = {
	**{role: _FULL for role in _MB_FULL_ROLES},
	"BuildSuite Site Engineer": _RAISE,  # raise only — create + read, never edit/delete/certify
	"BuildSuite Director": _READ,  # oversight only — read, never edit
	"BuildSuite Estimator": _READ,  # read-only (per the Estimator ruling)
	"BuildSuite Accountant": _READ,
}
# Subcontractor Bill (RA Bill) — submittable. The QS + subcontract full roles raise and
# submit progress bills; the Accountant + Site Engineer + Estimator read them. Every role that
# can read a Work Order reads Bills too — the WO list shows a "% billed" column sourced from
# them, so a WO reader without Bill read would 403 the whole list.
# NOTE: `_BILL_FULL_ROLES` is shared with the Work Order matrix (where the Director stays
# full CRWDSX). On the Bill, the Director is oversight-only — the explicit `_READ` below wins
# over the `_FULL_SUB` spread, so the Director reads bills but never raises/submits them.
_BILL_FULL_ROLES = (*_SUBCONTRACT_FULL_ROLES, "BuildSuite QS")
SUBCONTRACT_BILL_ROLE_PERMS = {
	**{role: _FULL_SUB for role in _BILL_FULL_ROLES},
	"BuildSuite Director": _READ,  # oversight only — read, never raise/submit a bill
	"BuildSuite PM": _CRW,  # PM prepares bills (create/edit) but the QS submits them
	"BuildSuite Procurement Officer": _CRW,  # prepares bills (create/edit); QS submits, so no S/X
	"BuildSuite Accountant": _FULL_SUB,  # Accountant owns bill posting fully (per the Accountant ruling)
	"BuildSuite Site Engineer": _READ,
	# Estimator has NO Subcontractor Bill access (per the Estimator ruling) — omitted, so
	# _apply_role_perms revokes any prior grant.
}
# Subcontractor Manpower Entry — the site team's daily count of a subcontractor's people
# (submittable). Site Engineer + Foreman file and submit their own; the controller keeps them to
# their own drafts (SubcontractorManpowerEntry._require_own_or_manager). PM, QS and admins manage:
# edit / submit anyone's draft, cancel, amend. Everyone else in Subcontract reads it.
_MANPOWER_FILER = {
	"read": 1,
	"write": 1,
	"create": 1,
	"delete": 1,
	"submit": 1,
	"amend": 1,
	"report": 1,
	"print": 1,
}
SUBCONTRACTOR_MANPOWER_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite PM": _FULL_SUB,
	"BuildSuite QS": _FULL_SUB,
	"BuildSuite Site Engineer": _MANPOWER_FILER,
	"BuildSuite Foreman": _MANPOWER_FILER,
	"BuildSuite Director": _READ,
	"BuildSuite Procurement Officer": _READ,
	"BuildSuite Accountant": _READ,
	"BuildSuite Estimator": _READ,
}
# Subcontractor Work Order — the commitment document is natively submittable (Draft →
# Submitted → Cancelled + Amend), so the full roles get CRWDSX, not just CRWD. QS prepares
# and submits alongside PM / Procurement / Director; Estimator / Site Engineer / Accountant
# read. (Matches the M3 matrix; the old grant gave CRWD only, so no one could submit/cancel.)
SUBCONTRACT_WO_ROLE_PERMS = {
	**{role: _FULL_SUB for role in _BILL_FULL_ROLES},
	"BuildSuite Estimator": _READ,
	"BuildSuite Site Engineer": _READ,
	"BuildSuite Accountant": _READ,
	# The Foreman files the subcontractors' daily headcount against their work orders, so reads
	# them (on their own projects only: permissions/project_scope), as the Site Engineer does.
	"BuildSuite Foreman": _READ,
}
# The Foreman's work-order read, for existing sites (patches/grant_scoped_dependency_access).
SITE_TEAM_WORK_ORDER_READ = {"BuildSuite Foreman": SUBCONTRACT_WO_ROLE_PERMS["BuildSuite Foreman"]}

# A work order's money (the line Rate and Amount, the order's Total Value) is permission level 1 on
# the doctype (client decision, 2026-12-16): the site team (Site Engineer, Foreman) read the scope
# and quantities only. Whoever raises or edits work orders reads and writes the money; the other
# readers read it. Frappe then leaves those fields out of the form, frappe.get_list refuses them and
# apply_fieldlevel_read_permissions blanks them, and the Subcontract endpoints send them as null
# (utils.work_order_rates). A role not listed has no level-1 rule, so sees no rates.
WORK_ORDER_RATE_PERMLEVEL = 1
_RATE_READ = {"read": 1}
_RATE_WRITE = {"read": 1, "write": 1}
WORK_ORDER_RATE_ROLE_PERMS = {
	**{role: _RATE_WRITE for role, perms in SUBCONTRACT_WO_ROLE_PERMS.items() if perms.get("write")},
	**{role: _RATE_READ for role in ("BuildSuite Estimator", "BuildSuite Accountant")},
	"System Manager": _RATE_WRITE,
}
WORK_ORDER_RATE_PTYPES = ("read", "write")


def _level_rule(doctype, role, permlevel):
	return frappe.db.get_value(
		"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0}, "name"
	)


def grant_work_order_rate_permissions():
	"""The level-1 rules on Subcontractor Work Order (WORK_ORDER_RATE_ROLE_PERMS), turned on where
	missing. Add-only and idempotent: a rule a site already has is raised, never lowered, and no
	rule is removed, so it serves install, Restore Default Permissions and the patch alike."""
	from frappe.permissions import add_permission, setup_custom_perms, update_permission_property

	doctype = "Subcontractor Work Order"
	if not frappe.db.exists("DocType", doctype):
		return
	setup_custom_perms(doctype)
	level = WORK_ORDER_RATE_PERMLEVEL
	for role, perms in WORK_ORDER_RATE_ROLE_PERMS.items():
		if not frappe.db.exists("Role", role):
			continue
		if not _level_rule(doctype, role, level):
			add_permission(doctype, role, level)
		rule = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": doctype, "role": role, "permlevel": level, "if_owner": 0},
			list(WORK_ORDER_RATE_PTYPES),
			as_dict=True,
		)
		for ptype in WORK_ORDER_RATE_PTYPES:
			if perms.get(ptype) and not rule.get(ptype):
				update_permission_property(doctype, role, level, ptype, 1, validate=False)
	frappe.clear_cache(doctype=doctype)


# Scope Change Order — role matrix (SCO is header-only + status-based, not submittable,
# so Submit/Cancel don't apply; "full" = CRWD). PM/QS prepare + quantify, Director
# approves; approval is gated in api/sco.py to BOQ_APPROVE_ROLES (PM / Director / Admin).
# The Site Engineer can *raise* (create) and read only their OWN change orders
# (own-scope enforced in permissions/sco.py); Foreman / Store Keeper / HR Manager have
# no access; Estimator / Procurement Officer / Accountant are read-only.
SCO_ROLE_PERMS = {
	"BuildSuite Director": _FULL,
	"BuildSuite PM": _FULL,
	"BuildSuite QS": _FULL,
	"BuildSuite Administrator": _FULL,
	"BuildSuite Estimator": _READ,
	"BuildSuite Site Engineer": _RAISE,  # create-own; cannot approve
	"BuildSuite Procurement Officer": _READ,
	"BuildSuite Accountant": _READ,
}


def setup_sco_permissions():
	_apply_role_perms("Scope Change Order", SCO_ROLE_PERMS)


# --- Project Finance — Petty Cash -------------------------------------------
# Site roles (Site Engineer / Foreman) raise + manage their own requests; finance
# roles have full access. Disbursing is gated in the API by PETTY_CASH_DISBURSE_ROLES,
# not a DocPerm (any writer can save a request; only approvers can disburse).
#
# Visibility is NATIVE — no permission hook. `owner` is the BENEFICIARY (the person the float /
# expense is FOR; see utils/beneficiary_owner), so a role granted "Only If Creator" (if_owner) sees
# exactly the records that belong to them, whether they raised it themselves or an approver raised
# it for them. The real entry-maker is kept in `raised_by`.
#
# SEE-ALL (un-scoped, if_owner off) = System Manager + BuildSuite Administrator / Director /
# Accountant. EVERY other role — the PM included — is if_owner-scoped (own records only). All of
# this is retunable in Role Permission Manager with no code change.
_PETTY_CASH_SITE = {"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "print": 1, "if_owner": 1}
# Raise own (beneficiary) records, and edit or delete them while they may be changed (a request
# still Requested, an expense still a draft: the documents' own rules); nobody else's.
_RAISE_OWN = {**_RAISE, "write": 1, "delete": 1, "if_owner": 1}
_READ_OWN = {**_READ, "if_owner": 1}  # read own (beneficiary) records only
PETTY_CASH_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Director": _FULL,
	"BuildSuite Accountant": _FULL,
	"BuildSuite PM": _PETTY_CASH_SITE,  # own-scoped: PM manages its OWN requests (not an approver here)
	"BuildSuite Site Engineer": _PETTY_CASH_SITE,  # own (beneficiary) scoped natively via if_owner
	"BuildSuite Foreman": _PETTY_CASH_SITE,
	"BuildSuite Store Keeper": _RAISE_OWN,  # raises petty-cash requests (create + read own)
	"BuildSuite Procurement Officer": _RAISE_OWN,
	"BuildSuite Estimator": _RAISE_OWN,
	"BuildSuite HR Manager": _RAISE_OWN,
	"BuildSuite QS": _READ_OWN,
}
# Who may DISBURSE — approve/submit a petty-cash disbursement or an Expense Entry, and (on an
# Expense Entry) set the petty-cash holder for someone else. Finance + admins only: the Accountant,
# the Director/Owner, the BuildSuite Administrator and the System Manager. The PM is intentionally
# NOT here — it manages its OWN petty-cash requests + expense drafts (own-scoped, see
# PETTY_CASH_ROLE_PERMS) but is not an approver. Every non-disburse role's entries stay in Draft and
# default the holder to themselves.
PETTY_CASH_DISBURSE_ROLES = (
	"BuildSuite Accountant",
	"BuildSuite Director",
	"BuildSuite Administrator",
	"System Manager",
)


# Expense Entry (petty-cash / other spend). Site roles raise a draft (which counts as "pending
# approval"); finance roles submit it, which posts the Journal Entry. So submit/cancel is held by
# the finance approvers only, mirroring petty cash. Same native-owner model: `owner` is the
# beneficiary, so own rows are if_owner-scoped; finance/admin see every entry. A submitted entry is
# immutable, so delete only ever hits drafts.
_EXPENSE_ENTRY_DRAFT = {
	"read": 1,
	"write": 1,
	"create": 1,
	"delete": 1,
	"report": 1,
	"print": 1,
	"if_owner": 1,
}
EXPENSE_ENTRY_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _FULL_SUB,
	"BuildSuite Accountant": _FULL_SUB,
	"BuildSuite PM": _EXPENSE_ENTRY_DRAFT,  # own-scoped: PM raises + manages its OWN drafts (finance submits)
	"BuildSuite Site Engineer": _EXPENSE_ENTRY_DRAFT,  # own (beneficiary) scoped natively via if_owner
	"BuildSuite Foreman": _EXPENSE_ENTRY_DRAFT,
	"BuildSuite Store Keeper": _RAISE_OWN,  # raises expense entries (create + read own); finance submits
	"BuildSuite Procurement Officer": _RAISE_OWN,
	"BuildSuite QS": _RAISE_OWN,  # per the QS ruling
	"BuildSuite Estimator": _RAISE_OWN,
	"BuildSuite HR Manager": _RAISE_OWN,
}


# The Accountant runs expenses end to end, so on top of CRWD + submit/cancel/amend it also selects,
# emails, imports and shares them (the Role Permissions Manager row the business set). Those four
# aren't in the matrix's ptypes, so _apply_role_perms never touches them: they're turned on here,
# for the Accountant's one rule (not "Only If Creator"), and never off. Mask stays off.
_ACCOUNTANT_EXPENSE_EXTRA_PTYPES = ("select", "email", "import", "share")
ACCOUNTANT_EXPENSE_ENTRY_PERMS = {
	**_FULL_SUB,
	**{ptype: 1 for ptype in _ACCOUNTANT_EXPENSE_EXTRA_PTYPES},
}


def grant_accountant_expense_entry_rights():
	"""Install and patch: the BuildSuite Accountant's full Expense Entry rule, added where missing
	(never lowered, no other role touched)."""
	_raise_missing_role_perms(
		"Expense Entry",
		{"BuildSuite Accountant": ACCOUNTANT_EXPENSE_ENTRY_PERMS},
		(*_SUBMIT_PTYPES, *_ACCOUNTANT_EXPENSE_EXTRA_PTYPES),
	)


def setup_petty_cash_permissions():
	_apply_role_perms("Petty Cash Request", PETTY_CASH_ROLE_PERMS)
	_apply_role_perms("Expense Entry", EXPENSE_ENTRY_ROLE_PERMS, _SUBMIT_PTYPES)
	grant_accountant_expense_entry_rights()
	# The disburse / expense Journal Entry + its account picker read accounting masters.
	_read = {role: _READ for role in PETTY_CASH_DISBURSE_ROLES}
	_apply_role_perms("Journal Entry", _read)
	# Account also backs the expense_account picker for the roles that RAISE expenses but don't
	# disburse — they must resolve + view an Account in the link field, nothing more (select + read).
	account_perms = {
		**_read,
		"BuildSuite Site Engineer": _SELECT_READ,
		"BuildSuite Foreman": _SELECT_READ,
		"BuildSuite Procurement Officer": _SELECT_READ,
	}
	_apply_role_perms("Account", account_perms, _SELECT_PTYPES)


# --- Terms & Conditions library ---------------------------------------------
# The admin + the roles that author document terms (Accountant / Procurement / Estimator) manage
# the clause library; System Manager is granted by _apply_role_perms. EVERY other BuildSuite role
# gets `select` only — it can pick a clause on a document (the tc_name picker) but never read or
# manage the library here. One combined call: _apply_role_perms drops any BuildSuite role it isn't
# given, so full + select must be applied together (a second call would wipe the first's roles).
_TERMS_FULL_ROLES = (
	"BuildSuite Administrator",
	"BuildSuite Accountant",
	"BuildSuite Procurement Officer",
	"BuildSuite Estimator",
)


def setup_terms_permissions():
	perms = {role: _FULL for role in _TERMS_FULL_ROLES}
	for role in BUILDSUITE_ROLES:
		perms.setdefault(role, _SELECT)  # the rest: select-only
	_apply_role_perms("Terms and Conditions", perms, _SELECT_PTYPES)


def setup_subcontract_permissions():
	# Subcontractors are native Suppliers (supplier_type="Subcontractor") — grant the
	# BuildSuite roles CRUD on Supplier so the Vue "Subcontractor" screens work.
	_apply_role_perms("Supplier", SUBCONTRACT_ROLE_PERMS)
	# Store Keeper posts receipts against suppliers and reads the supplier in that custody/receipt
	# context. This used to arrive as a read-mirror side-effect; now that the mirror only grants
	# `select` on link targets, make Store Keeper's supplier read an explicit, authored grant.
	_upgrade_role_perms("Supplier", {"BuildSuite Store Keeper": _READ}, _PTYPES)
	_apply_role_perms("Subcontractor Work Order", SUBCONTRACT_WO_ROLE_PERMS, _SUBMIT_PTYPES)
	grant_work_order_rate_permissions()  # the money fields (level 1): not the site team
	_apply_role_perms("Measurement Book", MEASUREMENT_BOOK_ROLE_PERMS)
	_apply_role_perms("Subcontractor Bill", SUBCONTRACT_BILL_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Subcontractor Manpower Entry", SUBCONTRACTOR_MANPOWER_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Construction Trade", SUBCONTRACT_MASTER_ROLE_PERMS, _SELECT_PTYPES)
	_apply_role_perms("Subcontract Delivery Type", SUBCONTRACT_MASTER_ROLE_PERMS, _SELECT_PTYPES)
	# The bill's billing pickers (expense account, tax template, withholding category) read
	# ERPNext's accounting masters — grant the finance-facing BuildSuite roles read so the
	# Vue dropdowns populate for non-admin personas.
	_billing_roles = (*_BILL_FULL_ROLES, "BuildSuite Accountant")
	# Account keeps read (it has a Finance Accounts screen + the disburse/JE context reads it).
	_apply_role_perms("Account", {role: _READ for role in _billing_roles})
	# The tax-template masters are pure billing-picker targets (no screen) — select, not read.
	_billing_select = {role: _SELECT for role in _billing_roles}
	for dt in ("Purchase Taxes and Charges Template", "Tax Category", "Tax Withholding Category"):
		_apply_role_perms(dt, _billing_select, _SELECT_PTYPES)


# --- M3 — Workforce -----------------------------------------------------------
# Field Attendance is the muster (submittable): Site Engineer + Foreman submit at
# site; HR Manager has the same rights for office-side correction; PM, Director
# + Accountant read. Estimator / QS / Procurement / Store Keeper have no access.
# Timesheets (native ERPNext) are entered by the muster keepers and the PM, with full rights.
TIMESHEET_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite PM": _FULL_SUB,
	"BuildSuite Site Engineer": _FULL_SUB,
	"BuildSuite Foreman": _FULL_SUB,
	"BuildSuite HR Manager": _FULL_SUB,
	"BuildSuite Director": _READ,
	"BuildSuite Accountant": _READ,
}
# The muster: the PM reads it (the site team and HR keep it), like the Director and the Accountant.
FIELD_ATTENDANCE_ROLE_PERMS = {**TIMESHEET_ROLE_PERMS, "BuildSuite PM": _READ}
# Labour / Overtime Attendance are DERIVED registers — system-written when a Field
# Attendance is submitted. No role edits them directly (corrections go through cancel
# + amend on the muster), so every role that can see them reads them; only HR Manager may
# also create and delete one (below).
DERIVED_ATTENDANCE_ROLE_PERMS = {
	role: _READ
	for role in (
		"BuildSuite Administrator",
		"BuildSuite Director",
		"BuildSuite PM",
		"BuildSuite QS",
		"BuildSuite Site Engineer",
		"BuildSuite Foreman",
		"BuildSuite Accountant",
	)
}
# HR keeps the attendance books, so it may also add a register by hand and delete one (a draft or
# a cancelled one: Frappe never deletes a submitted record). Editing stays with the muster.
HR_ATTENDANCE_REGISTER_PERMS = {"create": 1, "delete": 1}
DERIVED_ATTENDANCE_ROLE_PERMS["BuildSuite HR Manager"] = {**_READ, **HR_ATTENDANCE_REGISTER_PERMS}


# Worker master — the standard Employee doctype (BuildSuite has no separate Field Employee
# doctype). HR owns it; PM + admin tier full; Site Engineer edits (no delete); Director +
# Accountant + Foreman read. Employee is a linked-master read mirror already (every Project
# role reads it for owner/assignee pickers), so this only UPGRADES the writers — it must not
# revoke the pickers' read, hence _upgrade_role_perms.
EMPLOYEE_WRITE_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite PM": _FULL,
	"BuildSuite HR Manager": _FULL,
	"BuildSuite Site Engineer": _CRW,
}
# Crew — standalone labour-grouping master (not tied to a project). Foreman maintains
# membership day to day (edit, no delete); Site Engineer + PM + HR + admin tier full;
# Director reads. Crew Member is a child table and inherits Crew's perms.
CREW_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Director": _READ,
	"BuildSuite PM": _FULL,
	"BuildSuite Site Engineer": _FULL,
	"BuildSuite Foreman": _CRW,
	"BuildSuite HR Manager": _FULL,
}


def setup_workforce_permissions():
	_apply_role_perms("Field Attendance", FIELD_ATTENDANCE_ROLE_PERMS, _SUBMIT_PTYPES)
	# Timesheets (native ERPNext doctype): the muster keepers and the PM.
	_apply_role_perms("Timesheet", TIMESHEET_ROLE_PERMS, _SUBMIT_PTYPES)
	# Worker master + Crew (the M3 matrix missed both — Crew had no BuildSuite grant at all,
	# and Employee was read-only via the picker mirror, so HR/PM/admin couldn't maintain it).
	_upgrade_role_perms("Employee", EMPLOYEE_WRITE_ROLE_PERMS)
	_apply_role_perms("Crew", CREW_ROLE_PERMS)
	for dt in ("Labour Attendance Register", "Overtime Attendance Register"):
		# These registers historically shipped an over-broad `All` grant (write for every
		# user). The derived rule is "no role edits directly", so drop any `All` custom
		# grant before seeding the read-only BuildSuite matrix.
		frappe.db.delete("Custom DocPerm", {"parent": dt, "role": "All"})
		# These are submittable but DERIVED — manage the submit ptypes too, so read-only really
		# means read-only (no role keeps submit/cancel, e.g. from the earlier mobile-full grant).
		_apply_role_perms(dt, DERIVED_ATTENDANCE_ROLE_PERMS, _SUBMIT_PTYPES)


# --- M3 — Equipment -----------------------------------------------------------
# Machinery (the register) — Procurement + Store Keeper maintain it jointly
# (Procurement buys/hires, Store Keeper holds custody); PM may edit; Site Engineer +
# Foreman + Director + Accountant read. Non-submittable master, so CRWD is "full".
MACHINERY_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Procurement Officer": _FULL,
	"BuildSuite Store Keeper": _FULL,
	"BuildSuite PM": _CRW,
	"BuildSuite Director": _READ,
	"BuildSuite Site Engineer": _READ,
	"BuildSuite Foreman": _READ,
	"BuildSuite Accountant": _READ,
}
# Machinery Usage (the plant usage log) — submittable: a saved log is a Draft and only a
# submitted log posts to the BOQ Actual. The site records usage (Foreman + Store Keeper
# create/edit drafts); Site Engineer + PM submit, cancel and amend (CRWDSX); Procurement
# reads it as the basis for hire bills; Director + Accountant read.
MACHINERY_USAGE_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite PM": _FULL_SUB,
	"BuildSuite Site Engineer": _FULL_SUB,
	"BuildSuite Store Keeper": _FULL,
	"BuildSuite Foreman": _CRW,
	"BuildSuite Director": _READ,
	"BuildSuite Procurement Officer": _READ,
	"BuildSuite Accountant": _READ,
}


# Machinery Type — the master the Machinery register's `machinery_type` picker resolves.
# Everyone who can see a machine reads its type; Procurement / Store Keeper / admin maintain
# the list. Without this the type dropdown is empty for every role (it had no grant at all).
MACHINERY_TYPE_ROLE_PERMS = {
	**{role: _READ for role in MACHINERY_ROLE_PERMS},
	"BuildSuite Administrator": _FULL,
	"BuildSuite Procurement Officer": _FULL,
	"BuildSuite Store Keeper": _FULL,
}


def setup_equipment_permissions():
	_apply_role_perms("Machinery", MACHINERY_ROLE_PERMS)
	_apply_role_perms("Machinery Usage", MACHINERY_USAGE_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Machinery Type", MACHINERY_TYPE_ROLE_PERMS)


# --- M3 — Project Finance (customer-side money) -------------------------------
# Sales Invoice (money in) — Director + Accountant raise and submit; PM + QS read
# for billing context. Native ERPNext doctype: BuildSuite DocPerms overlay ERPNext's
# own Accounts roles (which keep their native access).
SALES_INVOICE_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Director": _FULL_SUB,
	"BuildSuite Accountant": _FULL_SUB,
	"BuildSuite PM": _READ,
	"BuildSuite QS": _READ,
	"BuildSuite Estimator": _READ,  # read-only billing context (per the Estimator ruling)
}
# Payment Entry (money movement) — Accountant + admin tier create and submit; it is
# created from the document being settled, never a blank form. Director + PM +
# Procurement read (Procurement to know what is already paid).
PAYMENT_ENTRY_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL_SUB,
	"BuildSuite Accountant": _FULL_SUB,
	"BuildSuite Director": _READ,
	"BuildSuite PM": _READ,
	"BuildSuite Procurement Officer": _READ,
	"BuildSuite Estimator": _READ,  # read-only (customer advances context, per the Estimator ruling)
}


# Customer — the commercial master. Director + Accountant + admin tier maintain it fully
# (incl. delete); PM edits (no delete). It's a linked-master read mirror (every Project role
# reads it for the client picker), so upgrade only the writers without revoking pickers' read.
CUSTOMER_WRITE_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Director": _FULL,
	"BuildSuite Accountant": _FULL,
	"BuildSuite PM": _CRW,
}


# Lead — Sales > Leads, the enquiries a quotation goes to before there is a customer. The people
# who price work (Director, Estimator, QS) and the admin tier manage them; the PM reads them (a
# quotation's lead on a project they run). Converting a lead also needs Customer create, which
# CUSTOMER_WRITE_ROLE_PERMS decides — so a QS manages leads but cannot convert one.
LEAD_ROLE_PERMS = {
	"BuildSuite Administrator": _FULL,
	"BuildSuite Director": _FULL,
	"BuildSuite Estimator": _FULL,
	"BuildSuite QS": _FULL,
	"BuildSuite PM": _READ,
}


# --- Dependency access narrowed by the project scope registry --------------------------------
# These rights exist because another feature needs them, and permissions/project_scope narrows each
# to the records that reach the user's projects (or a lead they may read, or what they created), so
# a team-scoped user gets them for their own work only. Every row is listed in
# docs/permission-exceptions.md.
_PARTY_READ = {"select": 1, "read": 1}
_PARTY_EDIT = {"select": 1, "read": 1, "write": 1, "create": 1}
# Converting a won lead creates its Customer: the lead managers except the QS (a client decision,
# 2026-12-16: the Estimator converts leads, the QS manages them but does not convert them).
LEAD_CONVERTER_ROLES = tuple(
	role for role, perms in LEAD_ROLE_PERMS.items() if perms is _FULL and role != "BuildSuite QS"
)
# Saving a supplier bill or a sales invoice renders the party's address and contact as the person.
BILLING_PARTY_ROLES = tuple(
	sorted(
		{
			role
			for matrix in (PURCHASE_INVOICE_ROLE_PERMS, SALES_INVOICE_ROLE_PERMS)
			for role, perms in matrix.items()
			if perms.get("write")
		}
	)
)


def _scoped_dependency_perms():
	"""doctype -> {role: perms}: the union of what each feature below needs.

	- converting a lead (utils.lead.convert_lead_to_customer, ERPNext's own conversion): the lead
	  converters create the Customer and link and mark the lead's Contact and Address;
	- saving a bill or an invoice: read the party's Address and Contact.

	(Editing a party saves its primary Contact through utils.party.upsert_primary_contact, part of
	the party's record once the caller has checked write on the party: no Contact right here.)"""
	out = {"Customer": {}, "Address": {}, "Contact": {}}

	def add(doctype, roles, perms):
		for role in roles:
			current = out[doctype].setdefault(role, {})
			for ptype, value in perms.items():
				current[ptype] = max(current.get(ptype, 0), value)

	add("Customer", LEAD_CONVERTER_ROLES, {"read": 1, "create": 1})
	add("Address", LEAD_CONVERTER_ROLES, _PARTY_EDIT)
	add("Contact", LEAD_CONVERTER_ROLES, _PARTY_EDIT)
	add("Address", BILLING_PARTY_ROLES, _PARTY_READ)
	add("Contact", BILLING_PARTY_ROLES, _PARTY_READ)
	return out


SCOPED_DEPENDENCY_PERMS = _scoped_dependency_perms()


def setup_scoped_dependency_permissions():
	"""Install: raise each role to the rights above, never lowering one (the roles' other rights on
	Customer / Address / Contact come from the read mirror and the receipt grant)."""
	for doctype, role_perms in SCOPED_DEPENDENCY_PERMS.items():
		for role, perms in role_perms.items():
			_upgrade_role_perms(doctype, {role: perms}, tuple(perms))


def grant_missing_scoped_dependency_permissions():
	"""Existing sites: the rights above and the Foreman's work-order read, turned on where missing
	(a role with no rule gets one). Nothing is lowered or removed (_raise_missing_role_perms)."""
	for doctype, role_perms in SCOPED_DEPENDENCY_PERMS.items():
		ptypes = tuple(sorted({ptype for perms in role_perms.values() for ptype in perms}))
		_raise_missing_role_perms(doctype, role_perms, ptypes)
		frappe.clear_cache(doctype=doctype)
	doctype = "Subcontractor Work Order"
	if frappe.db.exists("DocType", doctype):
		_raise_missing_role_perms(doctype, SITE_TEAM_WORK_ORDER_READ, _SUBMIT_PTYPES)
		roles = {
			role
			for role in SITE_TEAM_WORK_ORDER_READ
			if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "read": 1})
		}
		if roles:
			meta = frappe.get_meta(doctype)
			_grant_mirror_read({df.options: set(roles) for df in meta.get_table_fields() if df.options})
			_grant_link_select(
				{
					df.options: set(roles)
					for df in meta.get_link_fields()
					if df.options and df.options not in _READ_MIRROR_DENYLIST
				}
			)
		frappe.clear_cache(doctype=doctype)


# Quotations to leads and customers: whoever manages leads raises, sends (submit), accepts and
# rejects them; the PM reads them (a quotation behind a project they run).
QUOTATION_ROLE_PERMS = {
	**{role: _FULL_SUB for role, perms in LEAD_ROLE_PERMS.items() if perms is _FULL},
	"BuildSuite PM": _READ,
}
# The small masters the sales forms pick from. A lead's Source is a Link to UTM Source (ERPNext
# v16); rejecting a quotation picks lost reasons and competitors, which the managers may add.
_SALES_MASTER_PERMS = {
	**{role: _CRW for role, perms in LEAD_ROLE_PERMS.items() if perms is _FULL},
	"BuildSuite PM": _READ,
}

# One table for the sales area: doctype -> (role perms, ptypes). Install applies it in full
# (setup_lead_permissions); an existing site only gets the rules it is missing
# (grant_missing_sales_permissions), so a site's own permission edits are never undone.
SALES_PERMS = {
	"Lead": (LEAD_ROLE_PERMS, _PTYPES),
	"Quotation": (QUOTATION_ROLE_PERMS, _SUBMIT_PTYPES),
	"UTM Source": ({role: _READ for role in LEAD_ROLE_PERMS}, _PTYPES),
	"Quotation Lost Reason": (_SALES_MASTER_PERMS, _PTYPES),
	"Competitor": (_SALES_MASTER_PERMS, _PTYPES),
}
# ERPNext's own report on why quotations are lost (by reason or by competitor): the "Why we lose"
# tile in Sales. Its roles are Sales User / Manager, so the sales personas are added.
SALES_REPORTS = ("Lost Quotations",)


def setup_lead_permissions():
	"""Install: the sales area's default permissions."""
	for doctype, (role_perms, ptypes) in SALES_PERMS.items():
		_apply_role_perms(doctype, role_perms, ptypes)
	# The Lost Quotations report's roles are added in restore_role_permissions, once the report
	# tiles and the workspace registry they are checked against are seeded.


# Who sees the Sales workspace besides the Director and the admins (client decision, 2026-12-16).
SALES_WORKSPACE_ROLES = ("BuildSuite Estimator", "BuildSuite QS")


def grant_sales_workspace_access():
	"""Existing sites: the Estimator and the QS see the Sales workspace (added to its Visible To where
	missing) and open its reports (Lost Quotations, the "Why we lose" tile: added to the report's
	roles where missing). Nothing is lowered or removed and no other role is touched."""
	workspace = "BuildSuite Workspace"
	if frappe.db.exists(workspace, "sales"):
		ws = frappe.get_doc(workspace, "sales")
		have = {r.role for r in ws.roles}
		missing = [
			role for role in SALES_WORKSPACE_ROLES if role not in have and frappe.db.exists("Role", role)
		]
		for role in missing:
			ws.append("roles", {"role": role, "access": "full"})
		if missing:
			ws.save(ignore_permissions=True)
	_add_report_roles(SALES_REPORTS, SALES_WORKSPACE_ROLES)


def grant_missing_sales_permissions():
	"""Existing sites: add only the sales rules a site does not have yet (see
	_grant_missing_role_perms). Nothing is reset, lowered or deleted."""
	for doctype, (role_perms, ptypes) in SALES_PERMS.items():
		_grant_missing_role_perms(doctype, role_perms, ptypes)
	_add_report_roles(SALES_REPORTS, LEAD_ROLE_PERMS)


def _add_report_roles(reports, roles):
	"""Add the roles to each report's roles where missing (never removes one). Only roles that can
	see a workspace the report is tiled in are added — the rule report_access.validate_report_roles
	enforces on an admin's save, so the grant is usable and the report stays saveable."""
	from buildsuite_core.report_access import _grantable_roles

	for report in reports:
		if not frappe.db.exists("Report", report):
			continue
		grantable, constrained, _slugs = _grantable_roles(report)
		have = set(
			frappe.get_all("Has Role", filters={"parenttype": "Report", "parent": report}, pluck="role")
		)
		for role in roles:
			if role in have or not frappe.db.exists("Role", role) or (constrained and role not in grantable):
				continue
			# A row of its own, not a save of the Report: saving re-validates every role the report
			# already has (ERPNext's Sales User can't see the Sales workspace) and would be refused.
			frappe.get_doc(
				{
					"doctype": "Has Role",
					"parenttype": "Report",
					"parentfield": "roles",
					"parent": report,
					"role": role,
				}
			).insert(ignore_permissions=True)
		frappe.clear_document_cache("Report", report)


def setup_project_finance_permissions():
	_apply_role_perms("Sales Invoice", SALES_INVOICE_ROLE_PERMS, _SUBMIT_PTYPES)
	_apply_role_perms("Payment Entry", PAYMENT_ENTRY_ROLE_PERMS, _SUBMIT_PTYPES)
	# Customer was read-only for everyone via the picker mirror, so even admins couldn't
	# delete it. Upgrade the commercial writers on top of that mirror.
	_upgrade_role_perms("Customer", CUSTOMER_WRITE_ROLE_PERMS)
	setup_project_finance_report_access()


# ERPNext's General Ledger + Profit and Loss Statement, opened through the in-app renderer.
# run_report gates on BOTH the report's own roles (Accounts User/Manager/Auditor) and report
# permission on the ref doctype (GL Entry) — neither of which the BuildSuite finance personas have,
# so the reports 403 for them. Grant both, to the Director and the Accountant only: the PM and the
# QS see neither the ledger nor the profit and loss (PM_QS_FINANCE_REPORT_REMOVALS).
_PF_ERPNEXT_REPORTS = ("General Ledger", "Profit and Loss Statement")
_PF_REPORT_ROLES = (
	"BuildSuite Administrator",
	"BuildSuite Director",
	"BuildSuite Accountant",
)
# Accounting Dimension read was given with the reports (their filter scripts list the dimensions).
# The PM and the QS keep it: it is the list of dimensions, not money, and removing it was not part of
# the approved change.
_ACCOUNTING_DIMENSION_READ_ROLES = (*_PF_REPORT_ROLES, "BuildSuite PM", "BuildSuite QS")


def setup_project_finance_report_access():
	"""Let the BuildSuite finance personas run the ERPNext reports the Project Finance tiles use.
	Re-applied every after_migrate: ERPNext's standard-report sync rewrites the report roles, so
	this self-heals."""
	# Report roles — standard reports can't be doc.save()d (developer-mode guard), so add the
	# Has Role child rows directly.
	for report in _PF_ERPNEXT_REPORTS:
		if not frappe.db.exists("Report", report):
			continue
		for role in _PF_REPORT_ROLES:
			if frappe.db.exists("Role", role) and not frappe.db.exists(
				"Has Role", {"parenttype": "Report", "parent": report, "role": role}
			):
				frappe.get_doc(
					{
						"doctype": "Has Role",
						"parenttype": "Report",
						"parentfield": "roles",
						"parent": report,
						"role": role,
					}
				).insert(ignore_permissions=True)
	# Read + report on GL Entry (the reports' ref doctype), layered on ERPNext's own perms.
	_upgrade_role_perms("GL Entry", {role: _READ for role in _PF_REPORT_ROLES})
	# ERPNext's report filter scripts read the dimension list with a permission-checked
	# frappe.db.get_list("Accounting Dimension"); without read the Desk shows "Insufficient
	# Permission for Accounting Dimension" to these personas (only System/Accounts Manager have it).
	_upgrade_role_perms(
		"Accounting Dimension", {role: {"read": 1} for role in _ACCOUNTING_DIMENSION_READ_ROLES}
	)


# Approved removal (2026-12-15): the PM and the QS no longer see the General Ledger or the profit and
# loss. Existing sites lose exactly these: the roles on the reports (ERPNext's two and our own
# Profit and Loss anchor) and the read on GL Entry those reports needed. Nothing else they do reads
# GL Entry through a permission check (the project actuals, BOQ actuals and the other finance
# endpoints query the ledger directly), so the read goes too.
PM_QS_FINANCE_ROLES = ("BuildSuite PM", "BuildSuite QS")
PM_QS_FINANCE_REPORT_REMOVALS = (*_PF_ERPNEXT_REPORTS, "BuildSuite Profit and Loss")
_GL_ENTRY_READ_FLAGS = tuple(_READ)


def remove_pm_qs_finance_report_access():
	"""Existing sites (an approved removal): take the PM and the QS off the General Ledger and the
	profit and loss reports (PM_QS_FINANCE_REPORT_REMOVALS) and turn off the read on GL Entry that
	came with them (_GL_ENTRY_READ_FLAGS; a rule left with nothing on is deleted). No other role,
	report, doctype or flag is touched. Idempotent."""
	for report in PM_QS_FINANCE_REPORT_REMOVALS:
		if not frappe.db.exists("Report", report):
			continue
		frappe.db.delete(
			"Has Role",
			{"parenttype": "Report", "parent": report, "role": ("in", PM_QS_FINANCE_ROLES)},
		)
		frappe.clear_document_cache("Report", report)

	doctype = "GL Entry"
	if not frappe.db.exists("DocType", doctype):
		return
	rules = frappe.get_all(
		"Custom DocPerm",
		filters={"parent": doctype, "role": ("in", PM_QS_FINANCE_ROLES)},
		fields=["name", *_PTYPES, "select", "submit", "cancel", "amend", "email", "import", "share"],
	)
	for rule in rules:
		left = [
			ptype
			for ptype, on in rule.items()
			if ptype != "name" and on and ptype not in _GL_ENTRY_READ_FLAGS
		]
		if not left:
			frappe.delete_doc("Custom DocPerm", rule.name, ignore_permissions=True, force=True)
			continue
		off = {flag: 0 for flag in _GL_ENTRY_READ_FLAGS if rule.get(flag)}
		if off:
			frappe.db.set_value("Custom DocPerm", rule.name, off)
	frappe.clear_cache(doctype=doctype)


def _ensure_workflow_state(name):
	if not frappe.db.exists("Workflow State", name):
		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": name}).insert(
			ignore_permissions=True
		)


def _ensure_workflow_action(name):
	if not frappe.db.exists("Workflow Action Master", name):
		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": name}).insert(
			ignore_permissions=True
		)


def setup_subcontractor_wo_workflow():
	"""The Work Order is now natively submittable (docstatus: Draft → Submitted → Cancelled +
	Amend), so the old approval Workflow is retired. Delete it idempotently — migrate keeps it
	gone even if a stale record survives."""
	if frappe.db.exists("Workflow", "Subcontractor Work Order Approval"):
		frappe.delete_doc(
			"Workflow", "Subcontractor Work Order Approval", ignore_permissions=True, force=True
		)


# Core/system doctypes never auto-granted by the read mirror, even if a BuildSuite doctype
# links to them — read here would be an over-grant, not a display convenience.
_READ_MIRROR_DENYLIST = {
	"User",
	"Role",
	"DocType",
	"DocField",
	"DocPerm",
	"Custom DocPerm",
	"Custom Field",
	"Property Setter",
	"Workflow",
	"Print Format",
	"Report",
	"Page",
	"File",
	"Server Script",
	"Client Script",
	"Webhook",
	"Email Account",
}


def setup_child_table_read_access():
	"""Give each BuildSuite role the MINIMAL grant on the doctypes referenced by every parent it
	can read — `read` on the parent's child (Table) doctypes, `select` on its Link-field targets.

	Custom DocPerms completely override standard perms, so a role granted read on a parent has NO
	grant on the child tables its detail view renders (line items 403) or on the masters its Link
	fields point at (the picker dropdown / link validation fails). We close both gaps, but with the
	RIGHT ptype for each:

	- Child tables get `read`: their rows ARE the parent's data, rendered inline with it.
	- Link targets get `select`, NOT `read`. `select` is all a link field needs — the picker
	  endpoint (`frappe.get_list`) and link validation honour it — whereas `read` would ALSO let
	  the persona list / report / export / open that master and surface its Desk workspace. Blanket
	  `read` on every link target is exactly what leaked almost all of ERPNext into every persona
	  (Stock Entry → Work Order → all of Manufacturing, …). A reference granted with `select` is
	  harmless: pick-ability, not browse. This matches the `_SELECT` convention the base matrix
	  already uses for picker-only masters (see the resync_picker_select_permissions patch).

	Layered on top of existing perms (never revokes), system doctypes excluded — idempotent."""
	# Parents = doctypes with a REAL perm-map grant, identified by print=1 (every perm shorthand
	# — _READ/_FULL/_RAISE/… — carries it). This excludes the mirror's OWN grants (read=1/print=0
	# on child tables, select=1/print=0 on link targets), so a re-run doesn't treat a mirrored
	# doctype as a parent and fan out second-order — that's what keeps after_migrate fast.
	grants = frappe.get_all(
		"Custom DocPerm",
		filters={"read": 1, "print": 1, "permlevel": 0, "role": ["in", list(BUILDSUITE_ROLES)]},
		fields=["parent as doctype", "role"],
	)
	roles_by_parent = {}
	for g in grants:
		roles_by_parent.setdefault(g.doctype, set()).add(g.role)

	# child_targets get `read` (line items); link_targets get `select` (pick-only reference).
	child_targets, link_targets = {}, {}
	for parent, roles in roles_by_parent.items():
		if not frappe.db.exists("DocType", parent):
			continue
		meta = frappe.get_meta(parent)
		for df in meta.get_table_fields():
			if df.options:
				child_targets.setdefault(df.options, set()).update(roles)
		for df in meta.get_link_fields():
			if df.options and df.options not in _READ_MIRROR_DENYLIST:
				link_targets.setdefault(df.options, set()).update(roles)

	_grant_mirror_read(child_targets)
	_grant_link_select(link_targets)


def _grant_mirror_read(desired):
	"""Grant `read` on each child-table ref in `desired` to the roles that lack it. One bulk read of
	the current state first, so a steady-state re-run (after_migrate) does zero writes, stays fast."""
	if not desired:
		return
	have = {}
	for row in frappe.get_all(
		"Custom DocPerm",
		filters={"parent": ["in", list(desired)], "permlevel": 0, "read": 1},
		fields=["parent as doctype", "role"],
	):
		have.setdefault(row.doctype, set()).add(row.role)

	for ref, roles in desired.items():
		missing = roles - have.get(ref, set())
		if not missing:
			continue
		if not frappe.db.exists("DocType", ref) or frappe.get_meta(ref).issingle:
			continue
		_upgrade_role_perms(ref, {role: {"read": 1} for role in missing}, ptypes=("read",))


def _had_rule(doctype, roles):
	"""The roles that already have a level-0 rule on `doctype`: a Custom DocPerm row, or, while the
	doctype still runs on its standard permissions (no Custom DocPerm yet), a standard DocPerm row.
	add_permission copies those standard rows in on the first change, so they count as existing."""
	source = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	return set(
		frappe.get_all(
			source,
			filters={"parent": doctype, "permlevel": 0, "role": ["in", list(roles)]},
			pluck="role",
		)
	)


def _grant_link_select(link_targets):
	"""Grant `select` (pick-only) on each link target to the roles that lack it.

	`add_permission` seeds read=1 on a fresh Custom DocPerm row — the exact over-grant we are
	removing — so on a row this call CREATES for a role with no authored grant (print=0) that read
	is stripped straight back off, leaving `select` alone. A rule the role already had is never
	lowered: its read stays whatever it was (an admin may have granted read without print), and
	select is only added alongside it."""
	if not link_targets:
		return
	have_select, have_authored = {}, {}
	for row in frappe.get_all(
		"Custom DocPerm",
		filters={"parent": ["in", list(link_targets)], "permlevel": 0},
		fields=["parent as doctype", "role", "select", "print"],
	):
		if row.get("select"):
			have_select.setdefault(row.doctype, set()).add(row.role)
		if row.get("print"):
			have_authored.setdefault(row.doctype, set()).add(row.role)

	for ref, roles in link_targets.items():
		missing = roles - have_select.get(ref, set())
		if not missing:
			continue
		if not frappe.db.exists("DocType", ref) or frappe.get_meta(ref).issingle:
			continue
		existing = _had_rule(ref, missing)
		_upgrade_role_perms(ref, {role: {"select": 1} for role in missing}, ptypes=("select",))
		for role in missing - have_authored.get(ref, set()) - existing:
			# pick-only role: drop the read add_permission seeded so this reference is select-only.
			frappe.db.set_value(
				"Custom DocPerm",
				{"parent": ref, "role": role, "permlevel": 0},
				"read",
				0,
				update_modified=False,
			)


# --- Mobile app permissions (additional, layered on the base matrix) -----------
# A companion mobile app (a separate app) authenticates as BuildSuite users and needs extra
# DocPerms on top of the base matrix, per the mobile-permissions sheet. Applied with
# _upgrade_role_perms so it only RAISES perms, never revokes a base grant; each call passes only
# the ptypes it grants, so unlisted ptypes (e.g. delete) keep their base value.
_MOBILE_FULL = {"select": 1, "read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1, "print": 1}
_MOBILE_CRW = {"select": 1, "read": 1, "write": 1, "create": 1, "print": 1}  # Select/Read/Write/Create
_MOBILE_SR = {"select": 1, "read": 1, "print": 1}  # Select, Read

_M_PM = "BuildSuite PM"
_M_ENGINEER = "BuildSuite Site Engineer"
_M_FOREMAN = "BuildSuite Foreman"
# Roles that may create a Field Attendance muster (from FIELD_ATTENDANCE_ROLE_PERMS).
_MOBILE_FIELD_ATT_ROLES = (_M_ENGINEER, _M_FOREMAN, "BuildSuite HR Manager")
# Every BuildSuite persona — an Expense Entry can be raised by all of them (→ Account read), and
# File is available to all in the mobile app.
_MOBILE_ALL_ROLES = (
	"BuildSuite Director",
	_M_PM,
	"BuildSuite QS",
	"BuildSuite Estimator",
	_M_ENGINEER,
	_M_FOREMAN,
	"BuildSuite Procurement Officer",
	"BuildSuite Store Keeper",
	"BuildSuite Accountant",
	"BuildSuite HR Manager",
)


# Address and Contact: whoever may record a Purchase Receipt READS them (and keeps the pick every
# persona has). ERPNext fills a new receipt's supplier and company address and contact with the
# person's own permission (erpnext.accounts.party._get_party_details -> render_address /
# get_contact_details, check_permissions=True), so a select-only role cannot save a receipt.
# Read lets these roles list addresses and contacts on the desk too; nothing more (no write).
RECEIPT_PARTY_DOCTYPES = ("Address", "Contact")
_RECEIPT_PARTY_PERM = {"select": 1, "read": 1}
_RECEIPT_PARTY_PTYPES = tuple(_RECEIPT_PARTY_PERM)


def _receipt_creator_roles():
	"""The BuildSuite roles that may create a Purchase Receipt: the base matrix plus the mobile
	layer (setup_mobile_permissions grants the site team the full receipt lifecycle; the PM only
	reads receipts)."""
	base = {role for role, perms in PURCHASE_RECEIPT_ROLE_PERMS.items() if perms.get("create")}
	return sorted(base | {_M_ENGINEER, _M_FOREMAN})


def receipt_party_role_perms():
	return {role: _RECEIPT_PARTY_PERM for role in _receipt_creator_roles()}


def setup_receipt_party_permissions():
	"""Read (with select) on Address and Contact for every role that may create a Purchase Receipt.
	Raises only: no other role's rule and no other flag is touched."""
	for doctype in RECEIPT_PARTY_DOCTYPES:
		_upgrade_role_perms(doctype, receipt_party_role_perms(), _RECEIPT_PARTY_PTYPES)


def _mobile_perm(roles, perm):
	return {role: perm for role in roles}


def setup_mobile_permissions():
	"""Extra DocPerms for the companion mobile app, layered on the base matrix (never revokes).
	Source: the mobile-permissions sheet — Select/Read/Write/Create/Submit/Cancel per doctype."""
	full, crw, sr = tuple(_MOBILE_FULL), tuple(_MOBILE_CRW), tuple(_MOBILE_SR)
	eng_fore = (_M_ENGINEER, _M_FOREMAN)
	eng_fore_pm = (_M_ENGINEER, _M_FOREMAN, _M_PM)

	# Account — anyone who can raise an expense reads/selects accounts in the mobile form.
	_upgrade_role_perms("Account", _mobile_perm(_MOBILE_ALL_ROLES, _MOBILE_SR), sr)
	# Material Request + Stock Entry — Site Engineer + Foreman, full lifecycle.
	_upgrade_role_perms("Material Request", _mobile_perm(eng_fore, _MOBILE_FULL), full)
	_upgrade_role_perms("Stock Entry", _mobile_perm(eng_fore, _MOBILE_FULL), full)
	# Field Attendance muster — field-attendance creators get the full lifecycle. The Labour /
	# Overtime Attendance Registers are DERIVED (generated when the muster is submitted; "no role
	# edits directly" per DERIVED_ATTENDANCE_ROLE_PERMS), so mobile only reads them — they keep the
	# base matrix's read-only grant, never write/create/submit here.
	_upgrade_role_perms("Field Attendance", _mobile_perm(_MOBILE_FIELD_ATT_ROLES, _MOBILE_FULL), full)
	# File — every persona (attach field photos / receipts).
	_upgrade_role_perms("File", _mobile_perm(_MOBILE_ALL_ROLES, _MOBILE_CRW), crw)
	# Journal Entry + Item — Site Engineer + Foreman, read/select only.
	_upgrade_role_perms("Journal Entry", _mobile_perm(eng_fore, _MOBILE_SR), sr)
	_upgrade_role_perms("Item", _mobile_perm(eng_fore, _MOBILE_SR), sr)
	# Task Progress Entry — Site Engineer + Foreman + PM, create/edit.
	_upgrade_role_perms("Task Progress Entry", _mobile_perm(eng_fore_pm, _MOBILE_CRW), crw)
	# Purchase Receipt — Site Engineer + Foreman, full lifecycle (the PM reads receipts: base matrix).
	_upgrade_role_perms("Purchase Receipt", _mobile_perm(eng_fore, _MOBILE_FULL), full)
	# UOM — Site Engineer + Foreman + PM, read/select.
	_upgrade_role_perms("UOM", _mobile_perm(eng_fore_pm, _MOBILE_SR), sr)


def restore_role_permissions():
	"""Re-apply the BuildSuite DocPerm matrix — the role perms for every managed doctype plus the
	child-table read mirror — WITHOUT re-seeding the workspace / persona / report registries or
	the workflows. This is the perm-only slice behind the admin 'Restore Default Permissions'
	action; setup_record_permissions() wraps it with workflow + registry seeding for install/patch.
	"""
	setup_project_permissions()
	setup_task_permissions()
	setup_schedule_snapshot_permissions()
	setup_work_package_permissions()
	setup_task_progress_entry_permissions()
	setup_stage_planning_permissions()
	setup_boq_permissions()
	setup_estimation_master_permissions()
	setup_purchase_stock_permissions()
	setup_linked_master_permissions()
	setup_subcontract_permissions()
	setup_sco_permissions()
	setup_petty_cash_permissions()
	setup_terms_permissions()
	setup_workforce_permissions()
	setup_equipment_permissions()
	setup_project_finance_permissions()
	setup_lead_permissions()
	setup_mobile_permissions()  # extra DocPerms for the companion mobile app (layered)
	setup_receipt_party_permissions()  # Address + Contact read for whoever records a receipt
	setup_scoped_dependency_permissions()  # lead conversion, bills / invoices, party contacts
	# Mirror read to child tables of everything the BuildSuite roles can read (must run AFTER
	# all the parent grants above are in place).
	setup_child_table_read_access()


def setup_record_permissions():
	"""Seed roles + DocPerms + workflows + registries for every BuildSuite-scoped doctype."""
	from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
		seed_workspaces,
	)
	from buildsuite_core.buildsuite_core.doctype.persona.seed_personas import repair_default_personas
	from buildsuite_core.buildsuite_core.doctype.workspace_setting.seed_workspace_reports import (
		seed_workspace_reports,
	)

	# The DocPerm matrix (role perms + child-table read mirror).
	restore_role_permissions()
	_ensure_role(WORKFLOW_EDITOR_ROLE)
	setup_stage_planning_workflow()
	setup_subcontractor_wo_workflow()
	# Personas map to the roles ensured above. Use repair (not plain seed) so an existing
	# persona that was created empty — the persona-creation patches run BEFORE the roles
	# exist, and plain seed_personas skips already-created personas — gets its missing
	# default roles backfilled now that the roles are in place.
	repair_default_personas()
	# Per-workspace report tiles (Query Reports + the Workspace Setting table).
	seed_workspace_reports()
	# The workspace registry (sidebar visibility + order + metadata). Runs after the roles
	# above exist so each workspace's Visible-To roles resolve.
	seed_workspaces()
	# Sales reports for the sales personas — after the tiles and the registry above, so only roles
	# that can see where a report is tiled are given it.
	_add_report_roles(SALES_REPORTS, LEAD_ROLE_PERMS)
	# The bespoke reports' Report anchors (Project Finance, Procurement, Workforce, the quotation
	# comparison) get their persona roles here, now that the roles exist. On a fresh install the
	# anchors are first created by seed_master_data BEFORE this runs, when no BuildSuite role exists
	# yet, so they were left with the admin roles only and no persona could see a procurement report.
	from buildsuite_core.report_access import reset_report_roles_to_matrix, seed_report_anchors

	seed_report_anchors()
	reset_report_roles_to_matrix()
