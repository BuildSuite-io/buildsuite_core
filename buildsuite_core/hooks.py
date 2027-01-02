app_name = "buildsuite_core"
app_title = "BuildSuite Core"
app_publisher = "Infraholic Innovations Pvt. Ltd"
app_description = "A construction operating system built on Frappe"
app_email = "app@buildsuite.io"
app_license = "mit"

# Single source of truth for the frontend website route (the SPA is served at
# /<APP_ROUTE> via the www/<APP_ROUTE>.{py,html} page). The `bench change-app-route`
# command rewrites this token, renames the www page, and updates the frontend
# (frontend/src/utils/appRoute.js) to match. Keep all three in sync.
APP_ROUTE = "core"

# Apps
# ------------------

required_apps = ["erpnext"]

# Shown as an app tile on the /apps launcher grid (the "icon grid" fallback kept alongside the
# new desk Dock). Without this the BuildSuite icon never appears there — Frappe only lists apps
# that register via this hook. Route opens the SPA at /core; the tile is gated by app permission.
add_to_apps_screen = [
	{
		"name": "buildsuite_core",
		"logo": "/assets/buildsuite_core/images/bs-icon.svg",
		"title": "BuildSuite",
		"route": f"/{APP_ROUTE}",
		"has_permission": "buildsuite_core.api.permission.has_app_permission",
	},
	# To-dos are embedded in Core but presented as their own app — own launcher tile, own
	# full-width shell, and Home returns to the desk. The tile opens the SPA's /todo route.
	{
		"name": "buildsuite_todo",
		"logo": "/assets/buildsuite_core/images/to-do-icon.png",
		"title": "To-dos",
		"route": f"/{APP_ROUTE}/todo",
		"has_permission": "buildsuite_core.api.permission.has_app_permission",
	},
]

website_route_rules = [
	{"from_route": f"/{APP_ROUTE}/<path:app_path>", "to_route": APP_ROUTE},
	{"from_route": f"/{APP_ROUTE}", "to_route": APP_ROUTE},
]

# The other BuildSuite apps (each its own page, e.g. BuildSuite Field at /field from BuildSuite
# Pro) are not declared here: an installed app lists itself in its own hooks.py with
# `buildsuite_apps`, and Core's app switcher shows it (buildsuite_core.sdk.apps).

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/buildsuite_core/css/buildsuite_core.css"
# app_include_js = "/assets/buildsuite_core/js/buildsuite_core.js"

# include js, css files in header of web template
# web_include_css = "/assets/buildsuite_core/css/buildsuite_core.css"
# web_include_js = "/assets/buildsuite_core/js/buildsuite_core.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "buildsuite_core/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "buildsuite_core/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "buildsuite_core.utils.jinja_methods",
# 	"filters": "buildsuite_core.utils.jinja_filters"
# }

# Installation
# ------------

after_migrate = "buildsuite_core.install.after_migrate"
before_migrate = "buildsuite_core.install.before_migrate"
# before_install = "buildsuite_core.install.before_install"
after_install = "buildsuite_core.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "buildsuite_core.uninstall.before_uninstall"
# after_uninstall = "buildsuite_core.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "buildsuite_core.utils.before_app_install"
# Another app's buildsuite_workspace_shortcuts are synced when it is installed (and after every
# migrate, install.after_migrate), and removed when it is uninstalled.
after_app_install = "buildsuite_core.sdk.workspaces.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "buildsuite_core.utils.before_app_uninstall"
after_app_uninstall = "buildsuite_core.sdk.workspaces.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "buildsuite_core.build.after_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "buildsuite_core.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	"Project": "buildsuite_core.permissions.project.get_project_permission_query",
	"Task": "buildsuite_core.permissions.task.get_task_permission_query",
	"Work Package": "buildsuite_core.permissions.work_package.get_work_package_permission_query",
	"Task Progress Entry": "buildsuite_core.permissions.task_progress_entry.get_task_progress_entry_permission_query",
	"Stage Planning": "buildsuite_core.permissions.stage_planning.get_stage_planning_permission_query",
	"Scope Change Order": "buildsuite_core.permissions.sco.get_sco_permission_query",
	# Stock Entry: each purpose (Material Issue / Transfer / Receipt) has its own readers.
	"Stock Entry": "buildsuite_core.permissions.stock_entry.get_stock_entry_permission_query",
	# The PM, QS and site team read purchase orders on their own projects only (persona visibility).
	"Purchase Order": "buildsuite_core.permissions.purchase_order.get_purchase_order_permission_query",
	# Petty Cash Request + Expense Entry are scoped NATIVELY: `owner` is the beneficiary
	# (utils/beneficiary_owner), so Role-Permission-Manager "Only If Creator" (if_owner) shows a
	# record to the person it is for — no permission_query_conditions hook needed.
}

has_permission = {
	"Project": "buildsuite_core.permissions.project.has_project_permission",
	"Task": "buildsuite_core.permissions.task.has_task_permission",
	"Work Package": "buildsuite_core.permissions.work_package.has_work_package_permission",
	"Task Progress Entry": "buildsuite_core.permissions.task_progress_entry.has_task_progress_entry_permission",
	"Stage Planning": "buildsuite_core.permissions.stage_planning.has_stage_planning_permission",
	"Scope Change Order": "buildsuite_core.permissions.sco.has_sco_permission",
	"Stock Entry": "buildsuite_core.permissions.stock_entry.has_stock_entry_permission",
	# The Director's write / submit is for the workflow status steps of a submitted document only.
	# The PM, QS and site team open purchase orders on their own projects only.
	"Purchase Order": [
		"buildsuite_core.permissions.procurement_status.has_status_step_permission",
		"buildsuite_core.permissions.purchase_order.has_purchase_order_permission",
	],
	"Material Request": "buildsuite_core.permissions.procurement_status.has_status_step_permission",
	# Petty Cash Request + Expense Entry: native if_owner on `owner` (the beneficiary) — no hook.
}

# The project scope registry (permissions/project_scope.REGISTRY): purchase orders, receipts,
# requests, work orders, bills, invoices, suppliers, customers, addresses and contacts are narrowed
# to what reaches the user's projects. One query hook and one has_permission hook per registered
# doctype, added after any hook the doctype already has (both must pass).
from buildsuite_core.permissions import project_scope as _project_scope


def _with_hook(existing, hook):
	if not existing:
		return hook
	return [*(existing if isinstance(existing, list) else [existing]), hook]


for _doctype in _project_scope.SCOPED_DOCTYPES:
	permission_query_conditions[_doctype] = _with_hook(
		permission_query_conditions.get(_doctype), _project_scope.QUERY_HOOK
	)
	has_permission[_doctype] = _with_hook(has_permission.get(_doctype), _project_scope.HAS_PERMISSION_HOOK)

# Site rules (Project Scope Settings, Desk): any other doctype with its own `project` field, scoped
# by an admin without a code change. One wildcard hook each, returning at once for a doctype with no
# rule (project_scope.site_rule_query_conditions / site_rule_has_permission).
permission_query_conditions["*"] = _with_hook(
	permission_query_conditions.get("*"), _project_scope.SITE_RULE_QUERY_HOOK
)
has_permission["*"] = _with_hook(has_permission.get("*"), _project_scope.SITE_RULE_HAS_PERMISSION_HOOK)

# Extend (not replace) three controllers, Frappe v16's extend_doctype_class: the class is mixed in
# ahead of the doctype's controller, so ERPNext's and other apps' (hrms overrides Project and
# Employee) still apply and upstream fixes keep reaching them. Project: its record name honours the
# BuildSuite Core Settings "Project Naming" option (Project ID vs a naming series). Task: never
# auto-fill the end date from expected_time. Employee: an entered code becomes a worker's name.
extend_doctype_class = {
	"Project": ["buildsuite_core.overrides.project.BuildSuiteProject"],
	"Task": ["buildsuite_core.overrides.task.BuildSuiteTask"],
	"Employee": ["buildsuite_core.overrides.employee.BuildSuiteEmployee"],
}

# Document Events
# ---------------
# Hook on document methods and events

# Team-scoped workflow notifications (utils.team_workflow_notifications) run on these document
# types only, not as a wildcard on every document on the bench (Marketplace guidance): the types
# BuildSuite ships approval workflows for (data/workflows.json, default_workflows.py) and the Field
# app's record types, where a site is likely to add one. A workflow an admin adds on another type
# works as usual but gets Frappe's own notifications only, until its type is added here. An app
# adds its own types in its own doc_events (buildsuite_core.sdk.workflow, SDK 1.11).
# For a workflow ticked "Team-scoped notifications", the next step's users are notified, following
# their persona's project-team setting; on any workflow, when nobody can take the next step, the
# mover and the System Managers are told.
WORKFLOW_NOTIFICATION_DOCTYPES = (
	"Stage Planning",
	"Scope Change Order",
	"Material Request",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
	"Sales Invoice",
	"Subcontractor Bill",
	"Field Attendance",
	"Stock Entry",
	"Subcontractor Manpower Entry",
	"Petty Cash Request",
	"Expense Entry",
)
_NOTIFY_ON_WORKFLOW_CHANGE = "buildsuite_core.utils.team_workflow_notifications.notify_on_workflow_change"

doc_events = {
	"Workflow": {
		"validate": [
			"buildsuite_core.utils.team_workflow_notifications.workflow_validate",
			# Team-scoped approvals: a transition row ticked "Project team only" gets the team condition.
			"buildsuite_core.utils.team_workflow_approvals.workflow_validate",
		]
	},
	# Resend as an Email Account service: pin the account to Resend's SMTP relay before core's
	# validate tests the connection.
	"Email Account": {"before_validate": "buildsuite_core.resend.account.apply_resend_defaults"},
	# Settings > Email by Doctype: a sent mail about a mapped document type goes out from its account.
	"Communication": {"before_insert": "buildsuite_core.utils.email_sender.set_sender_by_doctype"},
	# "Project": {
	# 	"validate": "buildsuite_core.utils.project.create_warehouse_for_project",
	# 	"on_trash": "buildsuite_core.utils.project.delete_warehouse_for_project"
	# },
	"Purchase Receipt": {"on_update": "buildsuite_core.utils.purchase_receipt.create_remarks"},
	# A project that books material cost on the supplier's bill (utils.expense_booking): the bill
	# issues its material to the project, a debit note takes it back, and cancelling undoes either.
	"Purchase Invoice": {
		"before_validate": "buildsuite_core.utils.expense_booking.prepare_bill",
		"validate": "buildsuite_core.utils.labour_booking.validate_purchase_invoice",
		"before_submit": "buildsuite_core.utils.expense_booking.reverse_returned_material",
		"on_submit": "buildsuite_core.utils.expense_booking.book_bill",
		"before_cancel": "buildsuite_core.utils.expense_booking.unbook_bill",
		"on_cancel": "buildsuite_core.utils.expense_booking.unreverse_returned_material",
	},
	# Moving such material to another project carries its cost along.
	"Stock Entry": {
		"validate": "buildsuite_core.utils.expense_booking.validate_stock_entry",
		"before_submit": "buildsuite_core.utils.expense_booking.take_back_moved_material",
		"on_submit": "buildsuite_core.utils.expense_booking.book_arrival",
		"before_cancel": "buildsuite_core.utils.expense_booking.before_cancel_stock_entry",
		"on_cancel": "buildsuite_core.utils.expense_booking.on_cancel_stock_entry",
	},
	# No new material is requested for a Completed (or Cancelled) project: refused on save and
	# submit, so the desk, the SPA and Field agree. Cancel / Stop of an old request still work.
	# ERPNext's status as workflow states (utils.procurement_workflow): a workflow Stop / Resume (MR),
	# Hold / Resume / Close / Re-open (PO) runs ERPNext's update_status; ERPNext's own status change
	# moves the workflow state to match.
	"Material Request": {
		"validate": "buildsuite_core.utils.closed_project.refuse_closed_project",
		"before_update_after_submit": "buildsuite_core.utils.procurement_workflow.before_update_after_submit",
		"on_update_after_submit": "buildsuite_core.utils.procurement_workflow.on_update_after_submit",
		"on_change": "buildsuite_core.utils.procurement_workflow.on_change",
	},
	"Purchase Order": {
		"before_update_after_submit": "buildsuite_core.utils.procurement_workflow.before_update_after_submit",
		"on_update_after_submit": "buildsuite_core.utils.procurement_workflow.on_update_after_submit",
		"on_change": "buildsuite_core.utils.procurement_workflow.on_change",
	},
	# A report's roles can't exceed the visibility of a workspace it's tiled in — grant a role a
	# report only if that role can see the workspace (else the tile never shows). Interactive only;
	# skipped during install/migrate/patch where seeders set the baseline.
	"Report": {"validate": "buildsuite_core.report_access.validate_report_roles"},
	# Reference No is optional in BuildSuite (SPA + mobile); default it for a bank Payment
	# Entry so no path (advance / receipt / bill payment) hits ERPNext's mandatory check.
	# While the payment approval flow is on (an active Workflow on Payment Entry), a payment is
	# posted only by its workflow step, and money in review is held back (utils.payment_review).
	"Payment Entry": {
		"before_validate": "buildsuite_core.utils.payment.default_bank_reference",
		"validate": "buildsuite_core.utils.payment_review.hold_back_in_review",
		"before_submit": "buildsuite_core.utils.payment_review.guard_submit",
	},
	# ERPNext stamps the global default company; BuildSuite resolves the working one (which
	# follows the topbar switcher), and the print's letter head is picked from it.
	# A lead's status follows its quotations — drafts included (see utils.lead).
	"Quotation": {
		"before_insert": "buildsuite_core.utils.quotation.set_company",
		"before_validate": "buildsuite_core.utils.quotation.require_party_and_lines",
		"validate": "buildsuite_core.utils.quotation.clear_milestone_timing",
		"after_insert": "buildsuite_core.utils.lead.sync_quotation_leads",
		"on_update": "buildsuite_core.utils.lead.sync_quotation_leads",
		"on_submit": "buildsuite_core.utils.lead.sync_quotation_leads",
		"on_cancel": "buildsuite_core.utils.lead.sync_quotation_leads",
		"on_trash": "buildsuite_core.utils.lead.sync_quotation_leads_on_delete",
	},
	# ERPNext re-derives a Lead's status on save from SUBMITTED quotations only; re-apply the
	# BuildSuite rule (draft quotations count) after it.
	"Lead": {"validate": "buildsuite_core.utils.lead.apply_quotation_status"},
	# Petty Cash Request + Expense Entry: the beneficiary (requested_by / holder Employee's user)
	# becomes `owner` so native "Only If Creator" DocPerms scope to them; the real entry-maker is
	# kept in `raised_by`. owner must be swapped after_insert (insert() force-sets owner=session.user).
	"Petty Cash Request": {
		"before_insert": "buildsuite_core.utils.beneficiary_owner.stamp_raised_by",
		"after_insert": "buildsuite_core.utils.beneficiary_owner.reassign_owner_to_beneficiary",
	},
	"Expense Entry": {
		"before_insert": "buildsuite_core.utils.beneficiary_owner.stamp_raised_by",
		"after_insert": "buildsuite_core.utils.beneficiary_owner.reassign_owner_to_beneficiary",
	},
	# ERPNext auto-creates a self-service User Permission (own Employee only) when a user is linked
	# to their Employee. For a roster-managing persona that wrongly hides every OTHER employee
	# (empty field-employee list, 403 on any other worker) — drop it so access matches the matrix.
	"User Permission": {
		"after_insert": "buildsuite_core.utils.employee_permissions.drop_self_service_for_managers"
	},
	"Project": {
		"autoname": "buildsuite_core.overrides.project.autoname_project",
		"before_insert": [
			"buildsuite_core.utils.project.set_company_on_insert",
			"buildsuite_core.utils.expense_booking.set_on_insert",
			"buildsuite_core.utils.labour_booking.set_on_insert",
		],
		"validate": [
			"buildsuite_core.utils.expense_booking.validate_mode_change",
			"buildsuite_core.utils.labour_booking.validate_change",
			"buildsuite_core.utils.project.sync_project_status",
			"buildsuite_core.utils.project.enforce_company_rules",
			"buildsuite_core.utils.date_bounds.validate_project_dates",
			"buildsuite_core.overrides.project.reject_duplicate_project_id",
			"buildsuite_core.utils.full_day.validate_project_full_day_hours",
			"buildsuite_core.utils.project_billing.validate_project",
		],
		# create_warehouse_for_project must run after_insert, not on validate: it
		# creates a Warehouse linked to this project, which doesn't exist in the DB
		# until after insert (validate-time creation throws a link error).
		"after_insert": [
			"buildsuite_core.utils.project.seed_from_template_on_insert",
			"buildsuite_core.utils.project.create_warehouse_for_project",
			"buildsuite_core.utils.project.ensure_project_team_membership",
		],
		# PRM-002 — keep team membership in sync when project_manager is
		# (re)assigned; visibility is team-membership based.
		"on_update": [
			"buildsuite_core.utils.project.ensure_project_team_membership",
			"buildsuite_core.utils.expense_booking.apply_mode_change",
		],
		# cascade runs first (it blocks on accounting/stock links); warehouse
		# cleanup follows only if the delete proceeds.
		"on_trash": [
			"buildsuite_core.utils.project.cascade_delete_project",
			"buildsuite_core.utils.project.delete_warehouse_for_project",
		],
	},
	"Task": {
		"before_insert": "buildsuite_core.utils.task.update_task_status_insert",
		"validate": [
			"buildsuite_core.api.schedule.validate_task_dependencies",
			"buildsuite_core.api.schedule.normalize_milestone_task",
			"buildsuite_core.utils.date_bounds.validate_task_dates",
			# Before the status sync: a corrected total can move the task's progress and status.
			"buildsuite_core.utils.progress_measure.validate_task_measure",
			"buildsuite_core.utils.task.update_task_status",
			# Last: a task can't start while a Finish-to-Start predecessor is open.
			"buildsuite_core.utils.task.enforce_predecessor_gate",
		],
		"on_update": [
			"buildsuite_core.utils.task.update_work_package_progress",
			"buildsuite_core.utils.task.update_project_progress",
			"buildsuite_core.utils.task.sync_stage_tasks_on_update",
			"buildsuite_core.utils.task.update_stage_aggregates_on_task",
			# Re-flag downstream schedule conflicts when a task's dates/deps change.
			"buildsuite_core.api.schedule_engine.recompute_conflicts_on_update",
		],
		"on_trash": [
			"buildsuite_core.utils.task.recalculate_work_package_on_task_trash",
			"buildsuite_core.utils.task.update_project_progress",
			"buildsuite_core.utils.task.cascade_delete_task",
			"buildsuite_core.utils.task.sync_stage_tasks_on_delete",
		],
	},
	# Timesheet rows are costed at the worker's daily rate over their project's full day; the cost is
	# recalculated on every draft save and frozen on submit (utils.timesheet).
	"Timesheet": {
		# One timesheet per worker per day, whoever creates it. Before ERPNext's own validate, so
		# the clear message is the one shown (its overlap check would otherwise answer first).
		"before_validate": "buildsuite_core.utils.timesheet.validate_one_timesheet_per_day",
		"validate": [
			"buildsuite_core.utils.timesheet.cost_timesheet",
			# A worker's day: regular time at most one full day, all hours at most 24.
			"buildsuite_core.utils.daily_hours.validate_timesheet_hours",
		],
		# A submitted timesheet writes its rows into the labour registers; cancelling / deleting it
		# removes them (utils.labour_cost is the one reader of those registers).
		"on_submit": "buildsuite_core.utils.timesheet.create_registers_from_timesheet",
		"before_cancel": "buildsuite_core.utils.labour_booking.validate_attendance_cancel",
		"on_cancel": "buildsuite_core.utils.timesheet.cancel_registers_of_timesheet",
		"on_trash": "buildsuite_core.utils.timesheet.delete_registers_of_timesheet",
	},
	# Attendance whose cost is booked to the project (utils.labour_booking) can't be cancelled under it.
	"Field Attendance": {
		"before_cancel": "buildsuite_core.utils.labour_booking.validate_attendance_cancel",
	},
	"Labour Attendance Register": {
		"before_cancel": "buildsuite_core.utils.labour_booking.validate_attendance_cancel",
	},
	"Overtime Attendance Register": {
		"before_cancel": "buildsuite_core.utils.labour_booking.validate_attendance_cancel",
	},
	"Company": {
		"validate": "buildsuite_core.utils.full_day.validate_company_full_day_hours",
		"on_update": [
			"buildsuite_core.utils.petty_cash.create_account",
			"buildsuite_core.utils.consumption_account.create_account",
			"buildsuite_core.utils.branding.rebuild_letter_head_on_company_change",
		],
		"after_rename": "buildsuite_core.utils.branding.rebuild_letter_head_after_company_rename",
		# The only company can't be deleted (every project, account and document hangs off it).
		"on_trash": "buildsuite_core.utils.company_guard.prevent_deleting_last_company",
	},
	# The setup wizard makes the company the default only after creating it: set the Petty Cash
	# Account then (the Company hook above skips a company that isn't the default yet).
	"Global Defaults": {
		"on_update": "buildsuite_core.utils.petty_cash.seed_for_default_company",
	},
	# Direct-in-Desk petty cash disbursement: a Journal Entry linked to a Petty Cash Request
	# (the `petty_cash_request` field) disburses it on submit / reverts on cancel, and carries
	# the holder on its Petty Cash leg — mirroring the Vue app's disburse flow.
	"Journal Entry": {
		"validate": [
			"buildsuite_core.utils.petty_cash.stamp_holder_on_petty_cash_je",
			"buildsuite_core.utils.labour_booking.validate_journal_entry",
		],
		"on_submit": "buildsuite_core.utils.petty_cash.sync_petty_cash_request_on_je_submit",
		"on_cancel": "buildsuite_core.utils.petty_cash.revert_petty_cash_request_on_je_cancel",
	},
	# Hierarchy date-boundary checks — a child's schedule must sit within its
	# parent project (and end >= start on the record itself).
	"Work Package": {"validate": "buildsuite_core.utils.date_bounds.validate_work_package_dates"},
	"Stage Planning": {"validate": "buildsuite_core.utils.date_bounds.validate_stage_planning_dates"},
	# Keep each user's BuildSuite role aligned with their persona. validate covers
	# both create and edit; delete needs no handler (Has Role rows cascade).
	"User": {
		"validate": "buildsuite_core.utils.user.sync_persona_roles",
		# Every new desk user gets an Employee linked to them (utils/user_employee).
		"after_insert": "buildsuite_core.utils.user_employee.create_employee_for_user",
	},
	# Guard the core scheduling Task Types (Activity/Milestone/Inspection) from
	# deletion; admin-added types stay freely deletable.
	"Task Type": {"on_trash": "buildsuite_core.utils.task_type.protect_core_task_types"},
}

for _doctype in WORKFLOW_NOTIFICATION_DOCTYPES:
	_events = doc_events.setdefault(_doctype, {})
	_existing = _events.get("on_change")
	_handlers = [_existing] if isinstance(_existing, str) else list(_existing or [])
	_events["on_change"] = [*_handlers, _NOTIFY_ON_WORKFLOW_CHANGE]
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}

# Scheduled Tasks
# ---------------

scheduler_events = {"daily": ["buildsuite_core.utils.task.update_delayed_tasks"]}

# scheduler_events = {
# 	"all": [
# 		"buildsuite_core.tasks.all"
# 	],
# 	"daily": [
# 		"buildsuite_core.tasks.daily"
# 	],
# 	"hourly": [
# 		"buildsuite_core.tasks.hourly"
# 	],
# 	"weekly": [
# 		"buildsuite_core.tasks.weekly"
# 	],
# 	"monthly": [
# 		"buildsuite_core.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "buildsuite_core.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "buildsuite_core.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "buildsuite_core.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "buildsuite_core.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["buildsuite_core.utils.before_request"]
# after_request = ["buildsuite_core.utils.after_request"]

# Job Events
# ----------
# before_job = ["buildsuite_core.utils.before_job"]
# after_job = ["buildsuite_core.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"buildsuite_core.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# The Resend webhook audit trail (days to keep).
default_log_clearing_doctypes = {"Resend Event Log": 90}

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# Automatically update python controller files with type annotations for this app.
export_python_type_annotations = True

fixtures = [
	{"doctype": "Custom HTML Block", "filters": [["name", "in", ["Site Execution Workspace"]]]},
	# The shipped Workflows are NOT fixtures (a fixture is re-imported over the site's copy on every
	# migrate, discarding admin edits): see buildsuite_core.seed_workflows, create-if-missing.
	# Custom Field and Property Setter are managed via after_migrate / before_migrate
	# hooks in buildsuite_core.install — not as JSON fixtures.
	{
		"doctype": "Workflow State",
		"filters": [
			["workflow_state_name", "in", ["Draft", "Pending Approval", "Approved", "Rejected", "Cancelled"]]
		],
	},
	{
		"doctype": "Workflow Action Master",
		"filters": [
			["workflow_action_name", "in", ["Submit for Approval", "Approve", "Reject", "Revise", "Cancel"]]
		],
	},
]

# include js in doctype views
doctype_js = {
	"Project": "public/js/project.js",
	"Task": "public/js/task.js",
	"Stock Entry": "public/js/stock_entry.js",
	"Material Request": "public/js/material_request.js",
	"Purchase Order": "public/js/purchase_order.js",
	"Purchase Invoice": "public/js/purchase_invoice.js",
	"Purchase Receipt": "public/js/purchase_receipt.js",
	"Journal Entry": "public/js/journal_entry.js",
	"Petty Cash Request": "public/js/petty_cash_request.js",
	"Email Account": "public/js/email_account.js",
}

doctype_list_js = {"Task": "public/js/task_list.js"}
