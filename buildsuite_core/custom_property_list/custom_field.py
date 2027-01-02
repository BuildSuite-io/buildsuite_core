CUSTOM_FIELD = {
	# The org-wide ERPNext masters — Supplier, Customer and Item — are global, NOT company-scoped.
	# An Item (like a party) is reused across companies; gating it with a BuildSuite `company` field
	# blocked that and bought nothing, so none of the three carry one. Supplier/Customer were
	# removed in patches.drop_party_company_field; Item in patches.drop_item_company_field.
	"Item": [
		{
			"fieldname": "custom_rate_master",
			"fieldtype": "Link",
			"label": "Rate Master",
			"options": "Construction Rate Master",
			"insert_after": "image",
			"module": "BuildSuite Core",
		},
	],
	# Company branding — drives the shared "BuildSuite Standard" Letter Head used by every
	# print format. The logo + subtext are edited in the SPA (Settings → Company Branding) or
	# Desk; either write rebuilds the letter head (see hooks.py Company.on_update →
	# rebuild_letter_head), so print formats always reflect the current branding.
	"Company": [
		{
			"fieldname": "custom_branding_section",
			"fieldtype": "Section Break",
			"label": "BuildSuite Branding",
			"insert_after": "company_name",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_company_logo",
			"fieldtype": "Attach Image",
			"label": "Company Logo",
			"insert_after": "custom_branding_section",
			"description": "Shown in the letter head on all print formats (PDF/print).",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_letter_head_subtext",
			"fieldtype": "Small Text",
			"label": "Letter Head Subtext",
			"insert_after": "custom_company_logo",
			"description": "Address / GSTIN / contact line shown under the company name in the letter head.",
			"module": "BuildSuite Core",
		},
		{
			# Labour costing — the hours in a full day for this company's projects (a project can
			# set its own). Only a System Manager / BuildSuite Administrator can edit it: permlevel 1,
			# granted to those two roles in install.ensure_full_day_permissions.
			"fieldname": "custom_labour_costing_section",
			"fieldtype": "Section Break",
			"label": "Labour costing",
			"insert_after": "custom_brand_colour",
			"permlevel": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "full_day_hours",
			"fieldtype": "Float",
			"label": "Full day hours",
			"reqd": 1,
			"default": "8",
			"permlevel": 1,
			"insert_after": "custom_labour_costing_section",
			"description": "Hours in a full day of labour. Hours beyond it are overtime. A project can set its own.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_brand_colour",
			"fieldtype": "Select",
			"label": "Brand Colour",
			"options": "\nGreen\nBlue\nViolet\nAmber\nEmerald\nRose\nCyan\nSlate",
			"insert_after": "custom_letter_head_subtext",
			"description": "The company's pill colour in the BuildSuite top bar and lists. Blank = derived from the company ID.",
			"module": "BuildSuite Core",
		},
	],
	# Marks a Payment Entry as a BuildSuite on-account ADVANCE (from record_advance / linked
	# via the bill's Advance Payments). A fully-consumed advance is otherwise indistinguishable
	# from a plain receipt, so the classification (api.invoice / api.supplier_bill _linked_advances)
	# reads this flag to keep advances out of the Payments/Receipts list.
	"Payment Entry": [
		{
			"fieldname": "custom_is_bs_advance",
			"fieldtype": "Check",
			"label": "BuildSuite Advance",
			"insert_after": "unallocated_amount",
			"read_only": 1,
			"hidden": 1,
			"print_hide": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		{
			# Why a payment in review was rejected (utils.payment_review), set by the reviewer.
			"fieldname": "payment_reject_reason",
			"fieldtype": "Small Text",
			"label": "Reason for Rejection",
			"insert_after": "custom_is_bs_advance",
			"read_only": 1,
			"depends_on": "eval:doc.payment_reject_reason",
			"print_hide": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
	],
	"Project": [
		{
			# Hours in a full day for THIS project; blank = the company's value. Who may set it
			# (System Manager, BuildSuite Administrator, the project's own PM) is checked in
			# utils.full_day.validate_project_full_day_hours — a permlevel can't say "this project's PM".
			"fieldname": "full_day_hours",
			"fieldtype": "Float",
			"label": "Full day hours",
			"insert_after": "expected_end_date",
			"description": "Blank uses the company default.",
			"module": "BuildSuite Core",
		},
		{
			# When material cost is booked (utils.expense_booking). Stamped from BuildSuite Core
			# Settings on a new project; blank (a project from before the setting) = On Consumption.
			"fieldname": "custom_expense_booking",
			"fieldtype": "Select",
			"label": "Book Material Cost",
			"options": "\nOn Consumption\nOn Purchase Invoice",
			"insert_after": "estimated_costing",
			"no_copy": 1,  # a copied project takes the site setting, like any new one
			"description": "On Consumption: when a Material Issue records its use. On Purchase Invoice: when the supplier's bill is submitted, with no consumption entry. Changing it on a running project books the billed material still in its store.",
			"module": "BuildSuite Core",
		},
		{
			# Labour cost in the project's accounts (utils.labour_booking).
			"fieldname": "custom_book_labour_cost",
			"fieldtype": "Check",
			"label": "Book Labour Cost from Attendance",
			"insert_after": "custom_expense_booking",
			"default": "0",
			"no_copy": 1,  # a copied project takes the site setting, like any new one
			"description": "The cost of submitted attendance and timesheets is posted to the project's accounts with a Labour Cost Booking, and wages are paid against it.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_labour_booking_from",
			"fieldtype": "Date",
			"label": "Book Labour From",
			"insert_after": "custom_book_labour_cost",
			"depends_on": "eval:doc.custom_book_labour_cost",
			"no_copy": 1,
			"description": "Work before this date stays as it is: its wages are an ordinary expense.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_project_id",
			"fieldtype": "Data",
			"label": "Project ID",
			"reqd": 0,
			"unique": 1,
			"in_list_view": 1,
			"insert_after": "project_name",
			"module": "BuildSuite Core",
		},
		{
			# The agreed revenue for the job, pre-tax. Set from the won bid's priced total when a
			# project is created from an estimate, else the estimate's own priced total. Distinct
			# from estimated_costing (what the work costs us).
			"fieldname": "contract_value",
			"fieldtype": "Currency",
			"label": "Contract Value",
			"insert_after": "estimated_costing",
			"module": "BuildSuite Core",
		},
		# The won quotation or tender that is this project's contract: the contract value is its
		# price before tax. Set when the project is made from it or it is linked to the project.
		{
			"fieldname": "custom_contract_document_type",
			"fieldtype": "Link",
			"options": "DocType",
			"label": "Contract Document Type",
			"insert_after": "contract_value",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_contract_document",
			"fieldtype": "Dynamic Link",
			"options": "custom_contract_document_type",
			"label": "Won From",
			"insert_after": "custom_contract_document_type",
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		# The agreed payment schedule — carried from the won bid when a project is created from an
		# estimate. Same field names + child doctype as BuildSuite Tenders / Quotation, so the
		# schedule copies across verbatim.
		{
			"fieldname": "payment_milestones_section",
			"fieldtype": "Section Break",
			"label": "Payment Milestones",
			"insert_after": "custom_billing_method",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "payment_term_template",
			"fieldtype": "Link",
			"options": "BuildSuite Payment Term Template",
			"label": "Payment Term Template",
			"insert_after": "payment_milestones_section",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "payment_milestones",
			"fieldtype": "Table",
			"options": "BuildSuite Payment Milestone",
			"label": "Payment Milestones",
			"insert_after": "payment_term_template",
			"module": "BuildSuite Core",
		},
		{
			# How the client is billed: rules in utils.project_billing. Empty on a project from
			# before there was a choice, which is read from what is on it.
			"fieldname": "custom_billing_method",
			"fieldtype": "Select",
			"options": "\nPayment Stages\nProgress Claims\nStages and Claims",
			"label": "Billing Method",
			"insert_after": "custom_contract_document",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "project_status",
			"fieldtype": "Select",
			"label": "Project Status",
			"insert_after": "status",
			"default": "New",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"options": "New\nOngoing\nDelayed\nCompleted",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "location",
			"fieldtype": "Data",
			"label": "Location",
			"insert_after": "project_status",
			"module": "BuildSuite Core",
		},
		{
			# The assigned Project Manager (a real User). Distinct from `owner`,
			# which Frappe forces to the creating user on insert — so PM
			# assignment must live on its own field. Drives the PM section in the
			# Vue project views.
			"fieldname": "project_manager",
			"fieldtype": "Link",
			"label": "Project Manager",
			"options": "User",
			"insert_after": "project_status",
			"in_standard_filter": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "is_group",
			"fieldtype": "Check",
			"label": "Is Group",
			"default": "0",
			"insert_after": "company",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "parent_project",
			"fieldtype": "Link",
			"label": "Parent Project",
			"options": "Project",
			"depends_on": "eval:doc.parent_project",
			"insert_after": "is_group",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_subprojects",
			"fieldtype": "Tab Break",
			"label": "Subprojects",
			"insert_after": "actual_end_date",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_subprojects_html",
			"fieldtype": "HTML",
			"label": "Subprojects HTML",
			"insert_after": "custom_subprojects",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_work_packages",
			"fieldtype": "Tab Break",
			"label": "Work Packages",
			"insert_after": "custom_subprojects_html",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_work_packages_html",
			"fieldtype": "HTML",
			"label": "Work Packages HTML",
			"insert_after": "custom_work_packages",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_tasks",
			"fieldtype": "Tab Break",
			"label": "Tasks",
			"insert_after": "custom_work_packages_html",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_tasks_html",
			"fieldtype": "HTML",
			"label": "Tasks HTML",
			"insert_after": "custom_tasks",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_stage_planning",
			"fieldtype": "Tab Break",
			"label": "Stage Planning",
			"insert_after": "custom_tasks_html",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_stage_planning_html",
			"fieldtype": "HTML",
			"label": "Stage Planning HTML",
			"insert_after": "custom_stage_planning",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_team",
			"fieldtype": "Tab Break",
			"label": "Team",
			"insert_after": "custom_stage_planning_html",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_team_members",
			"fieldtype": "Table",
			"options": "Project Team",
			"label": "Team Members",
			"default": "0",
			"insert_after": "custom_team",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_scope_changes",
			"fieldtype": "Tab Break",
			"label": "Scope Changes",
			"insert_after": "custom_team_members",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_seed_default_stages",
			"fieldtype": "Check",
			"label": "Seed Default Stages",
			"default": "0",
			"hidden": 1,
			"insert_after": "project_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_seed_default_tasks",
			"fieldtype": "Check",
			"label": "Seed Default Tasks",
			"default": "0",
			"hidden": 1,
			"insert_after": "custom_seed_default_stages",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_seed_default_work_packages",
			"fieldtype": "Check",
			"label": "Seed Default Work Packages",
			"default": "0",
			"hidden": 1,
			"insert_after": "custom_seed_default_tasks",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "project_category",
			"fieldtype": "Link",
			"label": "Project Category",
			"options": "Project Category",
			"insert_after": "project_type",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"module": "BuildSuite Core",
		},
		{
			# Sparse per-project override of the Project Settings tab template: one row per tab
			# the project explicitly Shows/Hides; absent = inherit the template. SPA-managed via
			# the project view's "..." menu (buildsuite_core.api.project_settings).
			"fieldname": "custom_tab_overrides",
			"fieldtype": "Table",
			"label": "Tab Overrides",
			"options": "Project Tab Visibility",
			"insert_after": "project_category",
			"module": "BuildSuite Core",
		},
	],
	"Task": [
		{
			"fieldname": "work_package",
			"fieldtype": "Link",
			"label": "Work Package",
			"options": "Work Package",
			"in_list_view": 0,
			"insert_after": "parent_task",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_task_id",
			"fieldtype": "Data",
			"label": "Task ID",
			"reqd": 0,
			"unique": 0,
			"in_list_view": 1,
			"insert_after": "work_package",
			"module": "BuildSuite Core",
		},
		{
			# How the task's progress is measured (utils/progress_measure.py): empty for a
			# percentage, or a unit with the whole task in it. Activity tasks only.
			"fieldname": "progress_uom",
			"fieldtype": "Link",
			"label": "Progress Unit",
			"options": "UOM",
			"insert_after": "progress",
			"depends_on": "eval:doc.type=='Activity'",
			"description": "Leave empty to measure progress in percent. Fixed once progress is recorded.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "progress_total_qty",
			"fieldtype": "Float",
			"label": "Total Quantity",
			"insert_after": "progress_uom",
			"depends_on": "eval:doc.type=='Activity' && doc.progress_uom",
			"non_negative": 1,
			"description": "The whole task, in the progress unit. It can't go below the quantity already done.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "task_progress_details",
			"fieldtype": "Table",
			"label": "Task Progress Details",
			"options": "Task Progress Details",
			"insert_after": "description",
			"module": "BuildSuite Core",
			"read_only": 1,
		},
		{
			"fieldname": "task_status",
			"fieldtype": "Select",
			"insert_after": "status",
			"label": "Task Status",
			"in_list_view": 0,
			"in_standard_filter": 1,
			"default": "Yet To Start",
			"options": "Yet To Start\nIn Progress\nIn Delay\nCompleted\nBlocked",
		},
		{
			# Scheduling type now lives on the native `type` Link (-> Task Type master),
			# so admins can add types from the backend. The custom Select is removed; the
			# migration patch copies task_type -> type before this field's column is dropped.
			"fieldname": "schedule_conflict",
			"fieldtype": "Check",
			"insert_after": "exp_end_date",
			"label": "Schedule Conflict",
			"in_list_view": 0,
			"in_standard_filter": 1,
			"default": "0",
			"read_only": 1,
			"description": "Set by the scheduling engine when this task's dates violate a predecessor constraint.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "conflict_reason",
			"fieldtype": "Small Text",
			"insert_after": "schedule_conflict",
			"label": "Conflict Reason",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	"Task Depends On": [
		{
			"fieldname": "dependency_type",
			"fieldtype": "Select",
			"insert_after": "task",
			"label": "Dependency Type",
			"options": "FS\nSS\nFF",
			"default": "FS",
			"in_list_view": 1,
			"description": "FS = Finish-to-Start, SS = Start-to-Start, FF = Finish-to-Finish",
		},
		{
			"fieldname": "lag_days",
			"fieldtype": "Int",
			"insert_after": "dependency_type",
			"label": "Lag (days)",
			"default": "0",
			"in_list_view": 1,
			"description": "Days after the predecessor's constraint date. Negative = lead (allowed overlap).",
		},
	],
	"Warehouse": [
		{
			"fieldname": "project",
			"fieldtype": "Link",
			"label": "Project",
			"options": "Project",
			"insert_after": "company",
			"module": "BuildSuite Core",
		}
	],
	"User": [
		{
			# A Link to the Persona master (was a hardcoded Select). The Persona's
			# `roles` child table drives which roles a user is granted — see
			# utils.user.sync_persona_roles. Persona records are named after their
			# label, so existing Select values resolve as Link targets unchanged.
			"fieldname": "persona",
			"fieldtype": "Link",
			"label": "Persona",
			"options": "Persona",
			"insert_after": "username",
			"module": "BuildSuite Core",
		},
		{
			# The user's company is the source of truth for project company
			# inference (new projects inherit the creator's company). Made
			# mandatory in utils.user when a persona is assigned (server-side only;
			# the Vue user form never shows it — the API stamps the creator's company).
			"fieldname": "company",
			"fieldtype": "Link",
			"label": "Company",
			"options": "Company",
			"insert_after": "persona",
			"module": "BuildSuite Core",
		},
	],
	"Stock Entry": [
		{
			"fieldname": "custom_section_break_o8nvm",
			"fieldtype": "Section Break",
			"insert_after": "source_stock_entry",
			"is_system_generated": 0,
			"label": None,
			"depends_on": 'eval:doc.stock_entry_type&&doc.purpose!="Material Transfer"',
			"read_only": 0,
		},
		# Which BOQ line a Material Issue is charged to. Same four fields as
		# Subcontractor Work Order Line, so CostCodePicker.vue works unchanged.
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "project",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			# Only an Item pick carries one; a Group pick leaves it empty.
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
		# Material whose cost was booked by the supplier's bill (utils.expense_booking).
		{
			"fieldname": "custom_move_booked",
			"fieldtype": "Check",
			"label": "Move Material Already Booked",
			"insert_after": "to_warehouse",
			"depends_on": 'eval:doc.purpose=="Material Transfer"',
			"description": "For a project that books material cost on the supplier's bill: the material and its cost move to the other project.",
			"module": "BuildSuite Core",
		},
		{
			# The bill (or debit note) that made this entry.
			"fieldname": "custom_source_bill",
			"fieldtype": "Link",
			"label": "Made by Bill",
			"options": "Purchase Invoice",
			"insert_after": "remarks",
			"depends_on": "eval:doc.custom_source_bill",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
		{
			# The project changed to On Purchase Invoice with billed material in its store.
			"fieldname": "custom_booked_at_switch",
			"fieldtype": "Check",
			"label": "Booked When the Project Changed",
			"insert_after": "custom_source_bill",
			"depends_on": "eval:doc.custom_booked_at_switch",
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		{
			# The transfer or receipt that made this entry.
			"fieldname": "custom_source_entry",
			"fieldtype": "Link",
			"label": "Made by Stock Entry",
			"options": "Stock Entry",
			"insert_after": "custom_source_bill",
			"depends_on": "eval:doc.custom_source_entry",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
	],
	"Stock Entry Detail": [
		{
			# On an issue for material that moved before its bill came: the transfer row it moved on.
			"fieldname": "custom_moved_row",
			"fieldtype": "Data",
			"label": "Moved On Row",
			"insert_after": "custom_reversed_row",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
		{
			# On a receipt that takes booked cost back: the issue row it reverses.
			"fieldname": "custom_reversed_row",
			"fieldtype": "Data",
			"label": "Reversed Issue Row",
			"insert_after": "project",
			"hidden": 1,
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
	],
	"Material Request": [
		{
			"fieldname": "project",
			"fieldtype": "Link",
			"insert_after": "naming_series",
			"is_system_generated": 0,
			"label": "Project",
			"options": "Project",
			"in_standard_filter": 1,
			"reqd": 1,
			"read_only": 0,
		}
	],
	"Material Request Item": [
		# The BOQ cost code this request line is for (S384). Same four fields as Purchase Order Item
		# / Stock Entry, so CostCodePicker.vue works unchanged. The code is carried into the PO
		# raised from the request (get_mr_for_po), and the submitted PO feeds the BOQ "Committed"
		# column — the Material Request itself does not touch Committed/Actuals.
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "uom",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	# Request for Quotation (ERPNext's): a request is for ONE project, as a Material Request is, so
	# the project sits on the parent (and anchors the company). `custom_closing_date` is the day
	# suppliers are asked to reply by; ERPNext has only the date the material is required.
	"Request for Quotation": [
		{
			"fieldname": "project",
			"fieldtype": "Link",
			"insert_after": "naming_series",
			"is_system_generated": 0,
			"label": "Project",
			"options": "Project",
			"in_standard_filter": 1,
			"read_only": 0,
			# Required, as on Material Request: the company comes from the project, so a request
			# made in Desk without one would fall back to the default company.
			"reqd": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_closing_date",
			"fieldtype": "Date",
			"label": "Quote By",
			"description": "The closing date suppliers are asked to reply by.",
			"insert_after": "schedule_date",
			"module": "BuildSuite Core",
		},
	],
	# The person the request is addressed to, as typed on the request (the native `contact` Link
	# stays the Supplier's Contact record), and when it was last emailed. Both change after submit:
	# a wrong address is found when the mail is about to go.
	"Request for Quotation Supplier": [
		{
			"fieldname": "custom_contact_person",
			"fieldtype": "Data",
			"label": "Contact Person",
			"insert_after": "contact",
			"allow_on_submit": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_email_sent_at",
			"fieldtype": "Datetime",
			"label": "Email Sent At",
			"insert_after": "email_sent",
			"read_only": 1,
			"allow_on_submit": 1,
			"module": "BuildSuite Core",
		},
	],
	# The BOQ cost code a requested line is for. Same four fields as Material Request Item /
	# Purchase Order Item, so CostCodePicker.vue works unchanged; the code rides from the Material
	# Request through the request and the supplier's quotation into the Purchase Order.
	"Request for Quotation Item": [
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "uom",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	# Supplier Quotation (ERPNext's): the request it answers on the parent (ERPNext keeps it on
	# the lines only), so lists, filters and the comparison can find a request's quotations; and
	# the payment terms and remarks the supplier quoted under, as free text.
	"Supplier Quotation": [
		{
			"fieldname": "custom_request_for_quotation",
			"fieldtype": "Link",
			"label": "Request for Quotation",
			"options": "Request for Quotation",
			"insert_after": "supplier_name",
			"in_standard_filter": 1,
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_payment_terms",
			"fieldtype": "Data",
			"label": "Payment Terms Quoted",
			"insert_after": "quotation_number",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_supplier_notes",
			"fieldtype": "Small Text",
			"label": "Supplier's Notes",
			"insert_after": "custom_payment_terms",
			"module": "BuildSuite Core",
		},
	],
	"Supplier Quotation Item": [
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "uom",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	# Team-scoped workflow notifications (utils.team_workflow_notifications): ticked, BuildSuite
	# notifies the next step's role holders (bell + email) per their persona's "Workflow
	# notifications follow the project team", on the states ticked "Send Email On State"; Frappe's own
	# workflow email for this workflow is switched off (and shown read-only) so nobody is told twice.
	"Workflow": [
		{
			"fieldname": "custom_team_scoped_notifications",
			"fieldtype": "Check",
			"label": "Team-scoped Notifications (bell + email)",
			"insert_after": "send_email_alert",
			"description": "BuildSuite notifies the people who can act next, in the app (bell) and by email, "
			"on the states ticked Send Email On State: people whose persona follows the project team only "
			"for their own team's projects, everyone else as usual. Replaces this workflow's Send Email "
			"Alert, which is switched off. Notification rules (Settings > Notification) are separate.",
			"module": "BuildSuite Core",
		},
	],
	# Team-scoped approvals (utils.team_workflow_approvals): a transition row ticked here can be
	# taken only by a member of the document's project team. Saving the workflow writes the rule
	# into the row's own Condition, so Frappe enforces it in Desk and the SPA alike.
	"Workflow Transition": [
		{
			"fieldname": "custom_project_team_only",
			"fieldtype": "Check",
			"label": "Project team only (BuildSuite)",
			"insert_after": "allowed",
			"in_list_view": 1,
			"columns": 1,
			"description": "Only holders of this role who are on the document's project team can take this "
			"transition. A document with no project, or whose project has no team, is not restricted. "
			"Saving the workflow sets this row's Condition.",
			"module": "BuildSuite Core",
		},
	],
	"Purchase Order": [
		{
			"fieldname": "custom_rate_master_banner",
			"fieldtype": "HTML",
			"label": "Rate Master Preview",
			"insert_after": "items_section",
			"module": "BuildSuite Core",
		},
		{
			# The person on site the supplier coordinates delivery with. Printed on the PO with
			# their mobile (User.mobile_no).
			"fieldname": "custom_site_contact",
			"fieldtype": "Link",
			"label": "Site Contact",
			"options": "User",
			"insert_after": "schedule_date",
			"description": "Printed on the PO with their mobile so the supplier knows who to coordinate delivery with.",
			"module": "BuildSuite Core",
		},
	],
	"Sales Invoice": [
		{
			# The claim to the client this invoice was raised from; the claim reads its invoiced and
			# paid state through it.
			"fieldname": "custom_client_bill",
			"fieldtype": "Link",
			"label": "Client Bill",
			"options": "Client Bill",
			"insert_after": "project",
			"read_only": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
		{
			# The payment stage (a Payment Milestone row of the project) this invoice bills; the
			# stage reads its invoiced and paid state through it.
			"fieldname": "custom_payment_milestone",
			"fieldtype": "Data",
			"label": "Payment Milestone Row",
			"insert_after": "custom_client_bill",
			"read_only": 1,
			"hidden": 1,
			"no_copy": 1,
			"search_index": 1,
			"module": "BuildSuite Core",
		},
	],
	"Purchase Invoice": [
		{
			# Finance's reason for a labour account on a project that books labour from attendance
			# (utils.labour_booking.check_labour_accounts).
			"fieldname": "custom_labour_reason",
			"fieldtype": "Small Text",
			"label": "Reason for Booking Labour Directly",
			"insert_after": "remarks",
			"no_copy": 1,
			"description": "Finance only. Needed when a labour account is used on a project that books labour from attendance.",
			"module": "BuildSuite Core",
		},
		{
			# Back-link to the Subcontractor Bill that generated this PI (idempotency +
			# read-through payment status). Mirrors how India Compliance adds its own
			# custom fields to Purchase Invoice.
			"fieldname": "subcontractor_bill",
			"fieldtype": "Link",
			"label": "Subcontractor Bill",
			"options": "Subcontractor Bill",
			"insert_after": "bill_no",
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
	],
	"Supplier": [
		{
			# What a regular supplier sells (several trades). Drives the trade filter when picking a
			# supplier on an RFQ or a Purchase Order.
			"fieldname": "custom_trades",
			"fieldtype": "Table MultiSelect",
			"label": "Supplier trades",
			"options": "Supplier Trade",
			"insert_after": "supplier_type",
			# A subcontractor has its own single Trade (custom_trade below), so hide this for them.
			"depends_on": "eval:doc.supplier_type!='Subcontractor'",
			"description": "What this supplier sells. Used to filter suppliers when picking one on an order.",
			"module": "BuildSuite Core",
		},
		{
			# Subcontractors are Suppliers of type "Subcontractor" (set via property setter).
			# Their subcontractor trade (a Construction Trade) lives here; shown only for that type.
			"fieldname": "custom_trade",
			"fieldtype": "Link",
			"label": "Subcontractor trade",
			"options": "Construction Trade",
			"insert_after": "supplier_type",
			"depends_on": "eval:doc.supplier_type=='Subcontractor'",
			"module": "BuildSuite Core",
		},
	],
	"Journal Entry": [
		{
			# Links this JE to a Petty Cash Request. The app sets it when disbursing; a Desk
			# user can also set it by hand to disburse a request directly — on submit the
			# request flips to Disbursed and the holder is stamped on the Petty Cash leg
			# (buildsuite_core.utils.petty_cash JE hooks). Editable so the manual path works.
			"fieldname": "petty_cash_request",
			"fieldtype": "Link",
			"label": "Petty Cash Request",
			"options": "Petty Cash Request",
			"insert_after": "voucher_type",
			"no_copy": 1,
			"depends_on": "eval:doc.voucher_type=='Petty Cash Issue'",
			"description": "Disburses the linked Requested petty cash request when this entry is submitted.",
			"module": "BuildSuite Core",
		},
		{
			# Finance's reason for a labour account on a project that books labour from attendance
			# (utils.labour_booking.check_labour_accounts).
			"fieldname": "custom_labour_reason",
			"fieldtype": "Small Text",
			"label": "Reason for Booking Labour Directly",
			"insert_after": "user_remark",
			"no_copy": 1,
			"description": "Finance only. Needed when a labour account is used on a project that books labour from attendance.",
			"module": "BuildSuite Core",
		},
	],
	"Journal Entry Account": [
		# Charge a JV expense line to a BOQ cost code — the same four fields as Stock Entry /
		# Subcontractor Bill Line, so the actuals log (buildsuite_core.api.boq_actuals) folds a
		# Journal Entry debit into BOQ actual by cost code, and CostCodePicker.vue-style logic
		# works unchanged. `project` is native on Journal Entry Account (surfaced in the grid via
		# a property setter). Type + Cost Code show as grid columns so the feature is discoverable
		# without expanding the row.
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "project",
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			# Only an Item pick carries one; a Group pick leaves it empty.
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
	],
	# Timesheet rows (S453/S454): where the hours land on the estimate, the full day the row is costed
	# on, and whether it is overtime. Same four cost-code fields as Purchase Order Item, so
	# CostCodePicker.vue works unchanged. Task stays on the row (hidden) for rows made before cost codes.
	"Timesheet Detail": [
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "project",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "is_overtime",
			"fieldtype": "Check",
			"label": "Overtime",
			"insert_after": "hours",
			"description": "Costed at the worker's overtime rate instead of the daily rate over the full day.",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "full_day_hours",
			"fieldtype": "Float",
			"label": "Full day hours",
			"read_only": 1,
			"no_copy": 1,
			"insert_after": "costing_rate",
			"description": "The full day of this row's project; recalculated while a draft, frozen on submit.",
			"module": "BuildSuite Core",
		},
	],
	"Purchase Order Item": [
		{
			"fieldname": "custom_rate_master",
			"fieldtype": "Link",
			"label": "Rate Master",
			"options": "Construction Rate Master",
			"fetch_from": "item_code.custom_rate_master",
			"insert_after": "item_group",
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_rate_master_name",
			"fieldtype": "Data",
			"label": "RM Name",
			"fetch_from": "custom_rate_master.rate_name",
			"read_only": 1,
			"insert_after": "custom_rate_master",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_rate_master_rate",
			"fieldtype": "Currency",
			"label": "RM Rate",
			"fetch_from": "custom_rate_master.current_rate",
			"read_only": 1,
			"insert_after": "custom_rate_master_name",
			"module": "BuildSuite Core",
		},
		# The BOQ cost code this PO line commits against (S384). Same four fields as Subcontractor
		# Work Order Line / Stock Entry, so CostCodePicker.vue works unchanged; a submitted PO line
		# feeds the BOQ "Committed" column by cost-code group (see po_committed_by_cost_code).
		{
			"fieldname": "custom_cost_code_type",
			"fieldtype": "Select",
			"label": "Cost Code Type",
			"options": "\nGroup\nItem",
			"insert_after": "custom_rate_master_rate",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_group",
			"fieldtype": "Data",
			"label": "Cost Code Group",
			"insert_after": "custom_cost_code_type",
			"depends_on": "eval:doc.custom_cost_code_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_item",
			"fieldtype": "Data",
			"label": "Cost Code Item",
			"insert_after": "custom_cost_code_group",
			"depends_on": 'eval:doc.custom_cost_code_type=="Item"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_cost_code_label",
			"fieldtype": "Data",
			"label": "Cost Code",
			"insert_after": "custom_cost_code_item",
			"depends_on": "eval:doc.custom_cost_code_type",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	# Extend ERPNext's native Project Template: tag it to a Project Category and
	# carry default Work Packages + Stages alongside the native task list.
	"Project Template": [
		{
			"fieldname": "project_category",
			"fieldtype": "Link",
			"label": "Project Category",
			"options": "Project Category",
			"insert_after": "project_type",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_work_packages",
			"fieldtype": "Table",
			"label": "Work Packages",
			"options": "BuildSuite Template Work Package",
			"insert_after": "tasks",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_stages",
			"fieldtype": "Table",
			"label": "Stages",
			"options": "BuildSuite Template Stage",
			"insert_after": "custom_work_packages",
			"module": "BuildSuite Core",
		},
	],
	# Associate a template task with a template Work Package by code (resolved to a
	# real Work Package at project-create time) and with the template Stage it
	# belongs to (so the seeded Stage Planning gets the task in its task list).
	"Project Template Task": [
		{
			"fieldname": "custom_work_package_code",
			"fieldtype": "Data",
			"label": "Work Package Code",
			"insert_after": "subject",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "custom_stage",
			"fieldtype": "Data",
			"label": "Stage",
			"insert_after": "custom_work_package_code",
			"module": "BuildSuite Core",
		},
	],
	"Employee": [
		{
			"fieldname": "is_labour",
			"fieldtype": "Check",
			"insert_after": "reports_to",
			"is_system_generated": 0,
			"label": "Is Labour",
		},
		{
			"fieldname": "custom_trade",
			"fieldtype": "Link",
			"insert_after": "is_labour",
			"is_system_generated": 0,
			"label": "Trade",
			"depends_on": "eval:doc.is_labour==1",
			"options": "Labour Trade",
		},
		{
			"fieldname": "custom_contractor",
			"description": "Leave blank for directly-employed workers",
			"fieldtype": "Link",
			"insert_after": "custom_trade",
			"is_system_generated": 0,
			"label": "Contractor",
			"depends_on": "eval:doc.is_labour==1",
			"options": "Supplier",
			# Labour contractors only — same narrowing the Subcontract Work Order and
			# Bill apply to their Supplier links.
			"link_filters": '[["Supplier","supplier_type","=","Subcontractor"]]',
		},
		{
			"fieldname": "custom_wage",
			"description": "Daily Wage Amount",
			"fieldtype": "Currency",
			"insert_after": "salary_currency",
			"is_system_generated": 0,
			"label": "Wage",
			"depends_on": "eval:doc.is_labour==1",
			"mandatory_depends_on": "eval:doc.is_labour==1",
			"options": "currency",
		},
		{
			"fieldname": "custom_wage_for_overtime",
			"description": "Hourly Wage for Overtime",
			"fieldtype": "Currency",
			"insert_after": "custom_wage",
			"is_system_generated": 0,
			"label": "Wage For Overtime",
			"depends_on": "eval:doc.is_labour==1",
			"options": "currency",
		},
		{
			"fieldname": "project_assignment_section",
			"fieldtype": "Section Break",
			"insert_after": "branch",
			"is_system_generated": 0,
			"label": "Project Assignment",
		},
		{
			"fieldname": "custom_project_assigned",
			"fieldtype": "Table",
			"insert_after": "project_assignment_section",
			"is_system_generated": 0,
			"permleavel": 1,
			"label": "Project Assigned",
			"depends_on": "eval:doc.is_labour==1",
			"options": "Project Assigned",
		},
	],
	# `employee` on GL Entry / Journal Entry Account is now provided by the
	# "Employee" Accounting Dimension (see install.seed_employee_accounting_dimension),
	# not a bespoke custom field — so it groups natively in the standard GL / Financial
	# Statements and is settable on any account (Cash/Bank included).
	"Account": [
		{
			# Opening balance entered on the Bank & Cash Accounts setting (S229). It is posted
			# to the ledger as an Opening Journal Entry (bs_opening_entry, below), so the GL
			# balance and the ERPNext Balance Sheet include it.
			"fieldname": "bs_opening_balance",
			"fieldtype": "Currency",
			"label": "Opening Balance (BuildSuite)",
			"insert_after": "account_number",
			"options": "account_currency",
			"module": "BuildSuite Core",
		},
		{
			# The Opening Journal Entry that posted bs_opening_balance (api.finance_account).
			"fieldname": "bs_opening_entry",
			"fieldtype": "Link",
			"label": "Opening Entry (BuildSuite)",
			"insert_after": "bs_opening_balance",
			"options": "Journal Entry",
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
	],
	# Sales > Leads. What the person asked for, typed once — ERPNext's own Notes are a timeline
	# table (CRM Note), not the one line a salesperson jots down on the first call.
	"Lead": [
		{
			"fieldname": "enquiry_note",
			"fieldtype": "Small Text",
			"label": "First Enquiry",
			"insert_after": "utm_source",
			"module": "BuildSuite Core",
		},
	],
	# Quotation (native ERPNext) — the estimator's priced offer to a customer.
	"Quotation": [
		# When the client accepted the offer. Kept apart from `status`: ERPNext only reaches
		# "Ordered" through a Sales Order (BuildSuite raises projects and invoices, not Sales
		# Orders), and its daily expiry job would turn an accepted offer past its validity into
		# "Expired". The Accepted label and the lead's conversion read this instead.
		{
			"fieldname": "accepted_on",
			"fieldtype": "Datetime",
			"label": "Accepted On",
			"insert_after": "valid_till",
			"read_only": 1,
			"no_copy": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "customer_type",
			"fieldtype": "Select",
			"label": "Customer Type",
			"options": "\nHomebuyer\nPrivate Client\nMain Contractor",
			"insert_after": "party_name",
			"in_standard_filter": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"label": "Project",
			"insert_after": "order_type",
			"module": "BuildSuite Core",
		},
		# The estimate this bid was raised from (and its revision at the time). Lets a project
		# created from the estimate find the won bid and carry its value + payment schedule.
		{
			"fieldname": "source_boq",
			"fieldtype": "Link",
			"options": "BOQ",
			"label": "Source BOQ",
			"insert_after": "project",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "source_boq_revision",
			"fieldtype": "Int",
			"label": "Source BOQ Revision",
			"insert_after": "source_boq",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
		# For whoever picks the quotation up next. print_hide keeps it off the customer's copy.
		{
			"fieldname": "internal_note",
			"fieldtype": "Small Text",
			"label": "Internal Note",
			"insert_after": "terms",
			"print_hide": 1,
			"module": "BuildSuite Core",
		},
		# Payment schedule, copied from a BuildSuite Payment Term Template. Same field names as
		# BuildSuite Tenders. ERPNext's own payment_schedule_section / payment_terms_template /
		# payment_schedule already exist on Quotation (different doctypes), so none of these
		# fieldnames may reuse them.
		{
			"fieldname": "payment_milestones_section",
			"fieldtype": "Section Break",
			"label": "Payment Milestones",
			"insert_after": "internal_note",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "project_category",
			"fieldtype": "Link",
			"options": "Project Category",
			"label": "Project Category",
			"insert_after": "payment_milestones_section",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "payment_term_template",
			"fieldtype": "Link",
			"options": "BuildSuite Payment Term Template",
			"label": "Payment Term Template",
			"insert_after": "project_category",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "payment_milestones",
			"fieldtype": "Table",
			"options": "BuildSuite Payment Milestone",
			"label": "Payment Milestones",
			"insert_after": "payment_term_template",
			"module": "BuildSuite Core",
		},
	],
	# Where the line came from: typed on this quotation, or pulled from the assembly
	# catalogue. Same three fields BuildSuite Tenders Items carries, under the same names.
	"Quotation Item": [
		{
			"fieldname": "source",
			"fieldtype": "Select",
			"label": "Source",
			"options": "Manual\nAssembly\nBOQ",
			"default": "Manual",
			"insert_after": "item_code",
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "code",
			"fieldtype": "Data",
			"label": "Code",
			"description": "The estimator's own code for this line. Free to edit.",
			"insert_after": "source",
			"in_list_view": 1,
			"module": "BuildSuite Core",
		},
		# Read-only and separate from "code" on purpose: this is the trail back to the
		# catalogue, and editing the code above must not break it.
		{
			"fieldname": "source_ref",
			"fieldtype": "Data",
			"label": "Source Ref",
			"description": "The assembly or BOQ line this line was priced from.",
			"insert_after": "code",
			"read_only": 1,
			"module": "BuildSuite Core",
		},
	],
	# Terms & Conditions are segregated in the SPA settings by the document they apply to
	# (Quotation, Purchase Order, …). This Select is that reference — the "category" the Terms
	# settings screen groups clauses under. Native `terms` (Text Editor) stays the rich-text body.
	"Terms and Conditions": [
		{
			"fieldname": "custom_applicable_for",
			"fieldtype": "Select",
			"label": "Applicable For",
			"options": "\nQuotation\nTender\nRequest for Quotation\nPurchase Order\nSubcontractor Work Order\nSubcontractor Bill\nSales Invoice\nPurchase Invoice",
			"insert_after": "title",
			"in_standard_filter": 1,
			"module": "BuildSuite Core",
		},
		{
			# The clause a new document of that kind starts with (one per "Applicable For"); the
			# Terms settings screen's "Offer this one first".
			"fieldname": "custom_is_default",
			"fieldtype": "Check",
			"label": "Offer This One First",
			"insert_after": "custom_applicable_for",
			"default": "0",
			"module": "BuildSuite Core",
		},
	],
	# Resend as an Email Account service (see buildsuite_core.resend). The section shows only for the
	# Resend service; the API key is the account's own Password field.
	"Email Account": [
		{
			"fieldname": "resend_section",
			"fieldtype": "Section Break",
			"label": "Resend",
			"insert_after": "service",
			"depends_on": 'eval: doc.service == "Resend"',
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "resend_help",
			"fieldtype": "HTML",
			"insert_after": "resend_section",
			"depends_on": 'eval: doc.service == "Resend"',
			"options": (
				"<p class='text-muted'>Paste your Resend <b>API key</b> in the Password field below. "
				"The Email Address must belong to a domain verified in your "
				"<a href='https://resend.com/domains' target='_blank'>Resend dashboard</a>. "
				"Add one Email Account per API key / sending domain.</p>"
			),
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "resend_webhook_secret",
			"fieldtype": "Password",
			"label": "Webhook Signing Secret",
			"insert_after": "resend_help",
			"depends_on": 'eval: doc.service == "Resend"',
			"description": "From the webhook you add in Resend (starts with whsec_). Needed to track bounces and complaints.",
			"module": "BuildSuite Core",
		},
	],
	# Filled in by the Resend webhook; read-only so delivery history isn't edited by hand.
	"Email Queue": [
		{
			"fieldname": "resend_section",
			"fieldtype": "Section Break",
			"label": "Resend delivery",
			"insert_after": "error",
			"collapsible": 1,
			"depends_on": "eval: doc.resend_email_id",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "resend_email_id",
			"fieldtype": "Data",
			"label": "Resend Email ID",
			"read_only": 1,
			"insert_after": "resend_section",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "resend_status",
			"fieldtype": "Data",
			"label": "Resend Status",
			"read_only": 1,
			"in_standard_filter": 1,
			"in_list_view": 1,
			"insert_after": "resend_email_id",
			"module": "BuildSuite Core",
		},
		{
			"fieldname": "resend_detail",
			"fieldtype": "Small Text",
			"label": "Resend Detail",
			"read_only": 1,
			"insert_after": "resend_status",
			"module": "BuildSuite Core",
		},
	],
}
