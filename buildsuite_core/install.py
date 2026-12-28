import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from buildsuite_core.custom_property_list.custom_field import CUSTOM_FIELD
from buildsuite_core.custom_property_list.property_field import (
	PROJECT_SCOPE_INDEXED_DOCTYPES,
	get_property_setters,
)
from buildsuite_core.permissions.roles import BUILDSUITE_ADMINISTRATOR, SYSTEM_MANAGER

# Default DocPerms are applied by permissions.setup.setup_record_permissions — invoked on
# demand via the Restore Default Permissions admin action (api.role_permissions), NOT on migrate.
from buildsuite_core.utils.project import backfill_project_status
from buildsuite_core.utils.task import backfill_native_task_type, backfill_task_status


def after_install():
	print(_("Creating Custom Fields..."))
	create_custom_fields(CUSTOM_FIELD, ignore_validate=True)
	make_property_setters()
	ensure_project_scope_indexes()
	ensure_full_day_permissions()
	seed_master_data()
	# A fresh install has no DocPerms/personas/workspaces to clobber, so seed the full registry
	# (roles + personas + workspaces + workflows + report tiles + the default DocPerm matrix) here.
	# This is NOT done on migrate — an app update must not reset a client's permission tuning (see
	# after_migrate). The persona-seeding patches don't help a fresh site either: Frappe marks every
	# patches.txt entry complete-without-running on install, so without this the new site would boot
	# with an empty persona list and no BuildSuite roles. An admin can re-run it any time via the
	# "Set up app data" action in BuildSuite Core Settings (api.role_permissions.setup_app_data).
	from buildsuite_core.permissions.setup import setup_record_permissions

	setup_record_permissions()
	# The project scope rules BuildSuite ships (Subcontractor Bill). Patches don't run on install.
	from buildsuite_core.buildsuite_core.doctype.project_scope_settings.project_scope_settings import (
		seed_standard_rules,
	)

	seed_standard_rules()


def after_migrate():
	print(_("Creating Custom Fields..."))
	create_custom_fields(CUSTOM_FIELD, ignore_validate=True)
	make_property_setters()
	ensure_project_scope_indexes()
	ensure_full_day_permissions()
	# Backfill task_status + the native `type` on Tasks that predate the fields (idempotent).
	backfill_task_status()
	backfill_native_task_type()
	backfill_project_status()
	# Safety net for the task_type -> native `type` migration: after_migrate runs last,
	# so it reliably removes the retired custom column/record even when the patch's drop
	# (post_model_sync) races with doctype sync on the one-time transition migrate. The
	# native `type` is already populated by backfill_native_task_type() above, so this is
	# safe; it is a no-op on every subsequent migrate.
	drop_legacy_task_type_field()
	backfill_work_order_company()
	backfill_bill_company()
	seed_master_data()
	# Shortcuts other apps add to (or hide from) a BuildSuite workspace through their hooks.py
	# (buildsuite_workspace_shortcuts): created where missing, a site's edits kept.
	from buildsuite_core.sdk.workspaces import sync_app_shortcuts

	sync_app_shortcuts()
	# The roles this site gave ERPNext's reports, if migrate reset them (before_migrate noted them).
	from buildsuite_core.permissions.standard_report_roles import restore_report_roles

	restore_report_roles()
	# NOTE: an app update no longer touches DocPerms. The SPA now derives its gating entirely
	# from backend DocPerms, so silently re-applying the default matrix on migrate would clobber
	# a client's own permission tuning. Restoring the shipped defaults (which includes the
	# child-table read-mirror) is now an explicit admin action —
	# api.role_permissions.restore_default_role_permissions, surfaced in BuildSuite Core Settings.


def _backfill_project_company(doctype, extra_where=""):
	"""Re-anchor a doctype's `company` to its project's company where they drifted. Idempotent."""
	rows = frappe.db.sql(
		# doctype + extra_where are server-controlled (hardcoded call sites), no user input.
		"""select d.name, p.company as project_company
		from `tab"""
		+ doctype
		+ """` d join `tabProject` p on p.name = d.project
		where d.company != p.company and p.company is not null and p.company != '' """
		+ extra_where,
		as_dict=True,
	)
	for r in rows:
		frappe.db.set_value(doctype, r.name, "company", r.project_company, update_modified=False)


def backfill_work_order_company():
	"""Re-anchor any Subcontractor Work Order whose company drifted from its project's company
	(historically the WO could inherit the user's default company). The bill's generated PI
	validates the project against this company, so a mismatch would block posting."""
	_backfill_project_company("Subcontractor Work Order")


def backfill_bill_company():
	"""Re-anchor DRAFT Subcontractor Bills whose company drifted from their project's — so the
	Vue tax/account pickers filter to the right company and the PI can post."""
	_backfill_project_company(
		"Subcontractor Bill", extra_where="and d.docstatus = 0 and d.project is not null"
	)


def drop_legacy_task_type_field():
	"""Idempotently remove the retired custom `task_type` Select (column + record).
	Scheduling type now lives on the native `type` Link. No-op once removed."""
	if frappe.db.has_column("Task", "task_type"):
		frappe.db.sql_ddl("alter table `tabTask` drop column `task_type`")
	frappe.db.delete("Custom Field", {"dt": "Task", "fieldname": "task_type"})
	frappe.clear_cache(doctype="Task")


def seed_master_data():
	# Project Categories (our construction categories) — the New Project form and
	# project templates key off these; the native Project Type stays Internal/External.
	from buildsuite_core.buildsuite_core.doctype.project_category.seed_categories import seed_categories

	seed_categories()
	create_item_group()

	# Project Type stays native ERPNext (Internal / External) — construction
	# categories now live in Project Category above. ERPNext ships "External"; we
	# add "Internal". (The legacy category Project Types are pruned by a patch.)
	for pt in ("Internal", "External"):
		if not frappe.db.exists("Project Type", pt):
			frappe.get_doc({"doctype": "Project Type", "project_type": pt}).insert(ignore_permissions=True)

	# Task Type uses Prompt autoname (the type name IS the record name) and has no
	# `task_type` field — set the name directly.
	task_types = ["Activity", "Milestone", "Inspection"]
	for tt in task_types:
		if not frappe.db.exists("Task Type", tt):
			frappe.get_doc({"doctype": "Task Type", "name": tt}).insert(ignore_permissions=True)

	# Project Templates (Commercial / Residential / Infrastructure) — one ERPNext
	# Project Template per Project Category, carrying default work packages, stages
	# and tasks. Idempotent (skips a template that already exists).
	from buildsuite_core.buildsuite_core.doctype.project_category.seed_project_templates import (
		seed_project_templates,
	)

	seed_project_templates()

	# Subcontract module masters — Construction Trades + Work Order Delivery Types.
	from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_subcontract import (
		seed_subcontract_masters,
	)

	seed_subcontract_masters()

	# Material Trades — what a supplier sells (kept apart from the subcontractor Construction Trades).
	from buildsuite_core.buildsuite_core.doctype.material_trade.seed_material_trades import (
		seed_material_trades,
	)

	seed_material_trades()

	seed_employee_accounting_dimension()
	seed_invoice_terms()
	seed_rfq_terms()
	seed_finance_accounts()
	seed_lead_sources()

	# Report permission anchors — a Report record per bespoke (custom-UI) report so its workspace
	# tile + route are gated by the Report's roles, like the file-based reports already are.
	from buildsuite_core.report_access import seed_report_anchors

	seed_report_anchors()
	# Opt-in (inactive) approval workflows for the submittable finance + procurement documents —
	# created once, never clobbered, so an admin's activation survives migrate. See
	# buildsuite_core.default_workflows.
	from buildsuite_core.default_workflows import seed_default_workflows

	seed_default_workflows()

	# Enrol the app's record doctypes in the global-search index so the command palette can find
	# their records by content (adds the missing ones + a one-time background reindex).
	from buildsuite_core.api.search import sync_global_search_doctypes

	sync_global_search_doctypes()

	# Seed the Project Settings tab template (every toggleable tab shown) so the project view has a
	# baseline to resolve against. Create-if-missing — an admin's edits survive.
	from buildsuite_core.api.project_settings import seed_project_settings

	seed_project_settings()

	# Add the 'In Progress' status option to Frappe's ToDo (the top-nav to-do board's third column).
	from buildsuite_core.api.todo import ensure_todo_status_option

	ensure_todo_status_option()

	# Custom print formats for Sales Invoice + Subcontractor Work Order matching the prototype layout,
	# seeded as each doctype's default so the SPA's print view picks them up. See print_formats.
	from buildsuite_core.print_formats import seed_print_formats

	seed_print_formats()

	# Shipped approval workflows — created only when missing, so an admin's edits survive migrate.
	from buildsuite_core.seed_workflows import seed_workflows

	seed_workflows()


# Sales-invoice Terms & Conditions boilerplate (plain text — kept human-friendly, no HTML).
INVOICE_TERMS = [
	(
		"Standard Sales Invoice",
		"1. Payment: Payment is due by the due date stated on this invoice. Interest may be charged on overdue amounts as per the contract.\n"
		"2. Taxes: Amounts are exclusive of taxes unless stated; GST is charged as itemised on this invoice.\n"
		"3. Disputes: Any discrepancy must be notified in writing within 7 days of receipt of this invoice.\n"
		"4. Remittance: Payment by account-payee instrument or bank transfer to the account communicated separately, quoting this invoice number.",
	),
	(
		"RA / Milestone Billing",
		"1. Basis: This invoice is raised against the certified work-done / milestone stated in the line items, as per the contract billing schedule.\n"
		"2. Certification: Quantities and values are as certified by the client's engineer; recovery of advances and retention (if applicable) is as per contract.\n"
		"3. Payment: Due by the stated due date. Delays beyond the credit period attract interest as per contract.\n"
		"4. Taxes: GST as itemised. TDS, if deducted, must be deposited and certificates furnished within statutory timelines.\n"
		"5. Disputes: Discrepancies must be raised in writing within 7 days; undisputed amounts shall not be withheld.",
	),
	(
		"Advance-adjusted Invoice",
		"1. Adjustment: This invoice is net of advances received and adjusted as itemised/communicated.\n"
		"2. Payment: Balance due by the stated due date to the designated bank account, quoting this invoice number.\n"
		"3. Taxes: GST as itemised on this invoice.\n"
		"4. Disputes: Any discrepancy must be notified in writing within 7 days of receipt.",
	),
]


# Where a lead came from. ERPNext seeds most of these as UTM Sources (a lead's Source in v16);
# BuildSuite adds the ones a construction enquiry also arrives by. Create-if-missing.
LEAD_SOURCES = ("Walk In", "Reference", "Advertisement", "Website", "Cold Calling", "Exhibition", "Campaign")


def seed_lead_sources():
	if not frappe.db.exists("DocType", "UTM Source"):
		return
	for source in LEAD_SOURCES:
		if not frappe.db.exists("UTM Source", source):
			# UTM Source is named by prompt: the name IS the source.
			frappe.get_doc({"doctype": "UTM Source", "name": source}).insert(ignore_permissions=True)


# The standard clause a new Request for Quotation starts with ("Offer this one first" under
# Settings > Terms & conditions). Rich text: it prints on the request each supplier receives.
RFQ_TERMS_TITLE = "Request for Quotation: standard terms"
RFQ_TERMS = """<ol>
<li><strong>Reference and closing date.</strong> Quote against the request number above and send
your quotation by the "Quote by" date. A late quotation may not be considered.</li>
<li><strong>Validity.</strong> Your quotation stays valid for at least 30 days from its date.</li>
<li><strong>Prices.</strong> Quote a rate per unit for each item, in the currency of this request,
including packing, loading, transport and unloading at the project site. Show applicable taxes
separately.</li>
<li><strong>Specification.</strong> Supply material that meets the description and any standard
given for each item, and state the make or brand offered. Test certificates are to come with the
delivery where the item calls for them.</li>
<li><strong>Delivery.</strong> State your lead time from the date of order. Deliveries are to the
project site during working hours; part deliveries are accepted unless the order says otherwise.</li>
<li><strong>Part quotations.</strong> You may quote for some items only; leave out the ones you
cannot supply. We may order all, part, or none of the items, and may order items from different
suppliers.</li>
<li><strong>Payment.</strong> State your payment terms. Payment is made against your invoice and
the material received at site.</li>
<li><strong>No commitment.</strong> This request and your quotation do not commit either side. An
order is placed only by our purchase order.</li>
</ol>"""


def seed_rfq_terms():
	"""Seed the standard Request for Quotation clause (idempotent: created only if missing, so an
	admin's edits survive). It is the default ("Offer this one first") unless the site already has
	another Request for Quotation clause marked default."""
	if frappe.db.exists("Terms and Conditions", RFQ_TERMS_TITLE):
		return
	has_default = frappe.db.exists(
		"Terms and Conditions",
		{"custom_applicable_for": "Request for Quotation", "custom_is_default": 1},
	)
	frappe.get_doc(
		{
			"doctype": "Terms and Conditions",
			"title": RFQ_TERMS_TITLE,
			"custom_applicable_for": "Request for Quotation",
			"custom_is_default": 0 if has_default else 1,
			"buying": 1,
			"selling": 0,
			"terms": RFQ_TERMS,
		}
	).insert(ignore_permissions=True)


def seed_invoice_terms():
	"""Seed the standard sales-invoice Terms & Conditions templates (idempotent). Stored as
	plain text so the invoice's terms box shows friendly text, not raw HTML."""
	for title, terms in INVOICE_TERMS:
		if frappe.db.exists("Terms and Conditions", title):
			continue
		frappe.get_doc(
			{"doctype": "Terms and Conditions", "title": title, "selling": 1, "terms": terms}
		).insert(ignore_permissions=True)


# Ledger accounts every BuildSuite finance posting depends on. Users never configure these —
# the generated documents (petty cash, expense reimbursements, subcontractor retention, plant
# recovery) post to/from them. Seeded per company; "Petty Cash" is handled separately because it
# is the imprest float the petty-cash setting points at. (name, root_type, account_type, parent).
# Retention/Reimbursements/Advances carry a BLANK account_type on purpose: the ERPNext "Payable"
# type forces a party subledger on every line, but these are held against the company, not a
# party. Plant Recovery is a contra-expense (credited when internal plant is recovered).
FINANCE_ACCOUNTS = [
	("Petty Cash Advances", "Asset", "", "Current Assets"),
	("Reimbursements Payable", "Liability", "", "Current Liabilities"),
	("Retention Payable", "Liability", "", "Current Liabilities"),
	("Plant Recovery", "Expense", "", "Expenses"),
	("Cash", "Asset", "Cash", "Cash In Hand"),
	("Bank", "Asset", "Bank", "Bank Accounts"),
]


def seed_company_accounts(company):
	"""Create the BuildSuite ledger accounts a finance posting depends on, for ONE company.
	Idempotent — reuses accounts a prior pass (or ERPNext's default CoA) already created."""
	from buildsuite_core.utils.consumption_account import ensure_account as ensure_consumption_account
	from buildsuite_core.utils.petty_cash import resolve_petty_cash_account
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	resolve_petty_cash_account(company)  # the "Petty Cash" imprest float (Cash In Hand)
	# "Material Consumed at Site": where a Material Issue's cost goes (Direct Expenses).
	ensure_consumption_account(company)
	for account_name, root_type, account_type, parent_hint in FINANCE_ACCOUNTS:
		_ensure_account(company, account_name, root_type, account_type, parent_hint)


def seed_finance_accounts():
	"""Seed the finance ledger accounts for EVERY company, then point the petty-cash setting at
	the default company's Petty Cash float. Idempotent; a company that can't be seeded (e.g. a
	part-configured Chart of Accounts) is logged and skipped so it never breaks migrate."""
	for company in frappe.get_all("Company", pluck="name"):
		try:
			seed_company_accounts(company)
		except Exception:
			frappe.log_error(
				title=f"BuildSuite: could not seed finance accounts for {company}"[:140],
				message=frappe.get_traceback(),
			)
	_seed_default_petty_cash_account()


def _seed_default_petty_cash_account():
	"""Default the configurable Petty Cash Account (BuildSuite Core Settings) to the default
	company's Petty Cash ledger — so petty cash and expenses have a float to post to/from out of
	the box. Respects a valid account an admin has chosen, and leaves it unset (for the admin to
	pick) when the chart offers several candidates."""
	from buildsuite_core.utils.petty_cash import seed_default_petty_cash_account

	seed_default_petty_cash_account()


def seed_employee_accounting_dimension():
	"""Register an 'Employee' Accounting Dimension.

	Lets the petty-cash holder (and any accounting posting) be stamped natively as the
	`employee` dimension on Journal Entry Account / GL Entry — settable on any account
	(Cash/Bank included, where party_type is disallowed) and groupable in the standard
	General Ledger / Financial Statements. ERPNext creates the `employee` Link→Employee
	field on the accounting doctypes on insert; where our (legacy) custom field of the
	same name already exists it is reused, so existing data is preserved. Optional (not
	mandatory) on every voucher.
	"""
	if frappe.db.exists("Accounting Dimension", {"document_type": "Employee"}):
		return
	frappe.get_doc({"doctype": "Accounting Dimension", "document_type": "Employee"}).insert(
		ignore_permissions=True
	)


def create_item_group():
	# Rename ERPNext's default "Raw Material" → "Materials" and "Asset" → "Assets". Idempotent:
	# if the target already exists (a prior migrate renamed it, but ERPNext re-seeded the source),
	# merge the stray source into the target instead of a plain rename — a plain rename onto an
	# existing name throws "Another Item Group … exists" and aborts the migrate.
	for src, dst in (("Raw Material", "Materials"), ("Asset", "Assets")):
		if not frappe.db.exists("Item Group", src):
			continue
		merge = bool(frappe.db.exists("Item Group", dst))
		frappe.rename_doc("Item Group", src, dst, force=1, merge=merge)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- persist Item Group renames during install/migrate


def ensure_full_day_permissions():
	"""Company.full_day_hours sits at permlevel 1; only System Manager and BuildSuite Administrator
	may read or edit it. Idempotent."""
	from frappe.permissions import add_permission, update_permission_property

	for role in (SYSTEM_MANAGER, BUILDSUITE_ADMINISTRATOR):
		if not frappe.db.exists("Role", role):
			continue
		add_permission("Company", role, 1)
		for ptype in ("read", "write"):
			update_permission_property("Company", role, 1, ptype, 1)


def before_migrate():
	delete_custom_fields(CUSTOM_FIELD)
	# migrate may import an ERPNext report again and reset its roles; after_migrate puts them back.
	from buildsuite_core.permissions.standard_report_roles import remember_report_roles

	remember_report_roles()


def delete_custom_fields(custom_fields):
	for doctypes, fields in custom_fields.items():
		if isinstance(fields, dict):
			fields = [fields]

		if isinstance(doctypes, str):
			doctypes = (doctypes,)

		for doctype in doctypes:
			frappe.db.delete(
				"Custom Field",
				{
					"fieldname": ("in", [field["fieldname"] for field in fields]),
					"dt": doctype,
				},
			)

			frappe.clear_cache(doctype=doctype)


def make_property_setters():
	# Written only where a value differs — frappe.make_property_setter would delete and re-insert
	# every setter on every migrate (see utils.property_setter).
	from buildsuite_core.utils.property_setter import ensure_property_setter

	for property_setter in get_property_setters():
		ensure_property_setter(property_setter, validate_fields_for_doctype=False)


def ensure_project_scope_indexes():
	"""An index on `project` for each ERPNext doctype the project scope registry filters by project
	(PROJECT_SCOPE_INDEXED_DOCTYPES). The search_index property setters keep it through a later
	schema sync; this adds it where the column has none yet. Adds only, never drops."""
	for doctype in PROJECT_SCOPE_INDEXED_DOCTYPES:
		if not frappe.db.has_column(doctype, "project"):
			continue
		if frappe.db.get_column_index(f"tab{doctype}", "project", unique=False):
			continue
		frappe.db.add_index(doctype, ["project"])
