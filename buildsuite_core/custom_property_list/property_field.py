def _email_service_options():
	"""Frappe's own Email Account services plus Resend. Built from the doctype's stock options (not
	the property-setter-applied meta) so a service Frappe adds later still shows up."""
	import frappe

	stock = (
		frappe.db.get_value("DocField", {"parent": "Email Account", "fieldname": "service"}, "options") or ""
	)
	options = [o for o in stock.split("\n")]
	if "Resend" not in options:
		options.append("Resend")
	return "\n".join(options)


# ERPNext doctypes whose `project` column the project scope registry filters on and ERPNext leaves
# unindexed (Sales Invoice and the invoice item tables already index it).
PROJECT_SCOPE_INDEXED_DOCTYPES = (
	"Purchase Order",
	"Purchase Order Item",
	"Purchase Receipt",
	"Purchase Receipt Item",
	"Material Request",
	"Material Request Item",
	"Purchase Invoice",
)


def get_property_setters():
	return [
		# Team-scoped workflow notifications (utils.team_workflow_notifications) replace Frappe's own
		# workflow email: while they are ticked, Send Email Alert is read-only (it is switched off on
		# save), and its description says so, so it never looks like a setting that will not stick.
		{
			"doctype_or_field": "DocField",
			"doctype": "Workflow",
			"fieldname": "send_email_alert",
			"property": "read_only_depends_on",
			"value": "eval:doc.custom_team_scoped_notifications",
			"property_type": "Code",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Workflow",
			"fieldname": "send_email_alert",
			"property": "description",
			"value": "Emails will be sent with next possible workflow actions, to everyone with the role, "
			"on the states ticked Send Email On State. Off and locked while Team-scoped Notifications is "
			"ticked: BuildSuite then emails the project team instead.",
			"property_type": "Small Text",
		},
		{
			# Keep a request's history: its supplier contacts / emails are corrected after submit,
			# and who changed an address the request went to must be traceable.
			"doctype_or_field": "DocType",
			"doctype": "Request for Quotation",
			"fieldname": None,
			"property": "track_changes",
			"value": "1",
			"property_type": "Check",
		},
		{
			# A request's supplier email is corrected after submit (a wrong address is found when
			# the mail is about to go); ERPNext allows its contact on submit but not its email.
			"doctype_or_field": "DocField",
			"doctype": "Request for Quotation Supplier",
			"fieldname": "email_id",
			"property": "allow_on_submit",
			"value": "1",
			"property_type": "Check",
		},
		{
			# A supplier row's email is fetched from its Contact (contact.email_id). Without
			# fetch_if_empty every save re-fetches it, so an address typed on the row for this
			# request (a different one, or one the Contact lacks) is replaced on save.
			"doctype_or_field": "DocField",
			"doctype": "Request for Quotation Supplier",
			"fieldname": "email_id",
			"property": "fetch_if_empty",
			"value": "1",
			"property_type": "Check",
		},
		{
			# Add "Petty Cash" as a Journal Entry Entry Type. The petty-cash disbursement JE
			# uses it, and the Petty Cash Request link field shows only for this type.
			"doctype_or_field": "DocField",
			"doctype": "Journal Entry",
			"fieldname": "voucher_type",
			"property": "options",
			"value": (
				"Journal Entry\nInter Company Journal Entry\nBank Entry\nCash Entry\n"
				"Credit Card Entry\nDebit Note\nCredit Note\nContra Entry\nExcise Entry\n"
				"Write Off Entry\nOpening Entry\nDepreciation Entry\nAsset Disposal\n"
				"Periodic Accounting Entry\nExchange Rate Revaluation\nExchange Gain Or Loss\n"
				"Deferred Revenue\nDeferred Expense\nPetty Cash Issue"
			),
			"property_type": "Text",
		},
		{
			# Subcontractors are modelled as Suppliers tagged with this type. Extend the
			# native supplier_type options so "Subcontractor" is selectable.
			"doctype_or_field": "DocField",
			"doctype": "Supplier",
			"fieldname": "supplier_type",
			"property": "options",
			"value": "Company\nIndividual\nPartnership\nSubcontractor",
			"property_type": "Text",
		},
		{
			# Show the (native) per-line Project in the Journal Entry accounts grid, so a JV
			# expense line can be charged to a project + BOQ cost code inline — set Project, then
			# pick a Cost Code Type (journal_entry.js opens the code picker). Feeds BOQ actual.
			"doctype_or_field": "DocField",
			"doctype": "Journal Entry Account",
			"fieldname": "project",
			"property": "in_list_view",
			"value": "1",
			"property_type": "Check",
		},
		{
			"name": "Project-status-options",
			"doctype_or_field": "DocField",
			"doctype": "Project",
			"fieldname": "status",
			"property": "options",
			"value": "Open\nWorking\nCompleted\nOn Hold\nCancelled",
			"property_type": "Text",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Task",
			"fieldname": "status",
			"property": "hidden",
			"value": "1",
			"property_type": "Check",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Task",
			"fieldname": "status",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Task",
			"fieldname": "status",
			"property": "in_standard_filter",
			"value": "0",
			"property_type": "Check",
		},
		# Scheduling type now lives on the native `type` Link (-> Task Type). Default it
		# to "Activity" and surface it as a standard filter (parity with the removed
		# custom task_type Select).
		{
			"doctype_or_field": "DocField",
			"doctype": "Task",
			"fieldname": "type",
			"property": "default",
			"value": "Activity",
			"property_type": "Text",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Task",
			"fieldname": "type",
			"property": "in_standard_filter",
			"value": "1",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "project",
			"property": "reqd",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype_or_field": "DocType",
			"doctype": "Stock Entry",
			"fieldname": None,
			"property": "field_order",
			"property_type": "Data",
			"value": '["stock_entry_details_tab", "company", "naming_series", "stock_entry_type", "purpose", "col2", "set_posting_time", "posting_date", "posting_time", "reference_section", "add_to_transit", "apply_putaway_rule", "inspection_required", "column_break_jabv", "work_order", "subcontracting_order", "outgoing_stock_entry", "source_stock_entry", "custom_section_break_o8nvm", "project", "bom_info_section", "from_bom", "use_multi_level_bom", "bom_no", "cb1", "fg_completed_qty", "get_items", "section_break_7qsm", "process_loss_percentage", "column_break_e92r", "process_loss_qty", "section_break_jwgn", "from_warehouse", "source_warehouse_address", "source_address_display", "cb0", "to_warehouse", "target_warehouse_address", "target_address_display", "sb0", "scan_barcode", "column_break_menu", "last_scanned_warehouse", "items_section", "items", "get_stock_and_rate", "section_break_19", "total_outgoing_value", "column_break_22", "total_incoming_value", "value_difference", "additional_costs_section", "additional_costs", "total_additional_costs", "supplier_info_tab", "contact_section", "supplier", "supplier_name", "supplier_address", "address_display", "accounting_dimensions_section", "column_break_wgvc", "cost_center", "other_info_tab", "printing_settings", "select_print_heading", "print_settings_col_break", "letter_head", "reference_details_section", "delivery_note_no", "sales_invoice_no", "job_card", "pick_list", "column_break_qpvo", "asset_repair", "purchase_receipt_no", "purchase_order", "subcontracting_inward_order", "is_additional_transfer_entry", "more_info", "is_opening", "remarks", "col5", "per_transferred", "total_amount", "amended_from", "credit_note", "is_return", "tab_connections"]',
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "bom_info_section",
			"property": "depends_on",
			"property_type": "Data",
			"value": 'eval:doc.stock_entry_type&&doc.purpose== "Material Receipt"',
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "section_break_jwgn",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "additional_costs_section",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "sb0",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "more_info",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "printing_settings",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "section_break_19",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "items_section",
			"property": "depends_on",
			"property_type": "Data",
			"value": "eval:doc.stock_entry_type",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "accounting_dimensions_section",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "scan_barcode",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "add_to_transit",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "apply_putaway_rule",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Stock Entry Detail",
			"fieldname": "uom",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Stock Entry Detail",
			"fieldname": "t_warehouse",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Stock Entry Detail",
			"fieldname": "s_warehouse",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Material Request",
			"fieldname": "naming_series",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		# Sales > Leads are numbered LEAD-2026-0001, as the prototype shows them. ERPNext's own
		# CRM-LEAD- series stays selectable so leads made under it keep a valid series.
		{
			"doctype_or_field": "DocField",
			"doctype": "Lead",
			"fieldname": "naming_series",
			"property": "options",
			"property_type": "Text",
			"value": "LEAD-.YYYY.-.####\nCRM-LEAD-.YYYY.-",
		},
		{
			"doctype_or_field": "DocField",
			"doctype": "Lead",
			"fieldname": "naming_series",
			"property": "default",
			"property_type": "Text",
			"value": "LEAD-.YYYY.-.####",
		},
		{
			"doctype": "Material Request",
			"fieldname": "naming_series",
			"property": "reqd",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Material Request",
			"fieldname": "set_from_warehouse",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Material Request",
			"fieldname": "set_warehouse",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Material Request",
			"fieldname": "set_warehouse",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Material Request",
			"fieldname": "scan_barcode",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Material Request Item",
			"fieldname": "description",
			"property": "reqd",
			"property_type": "Check",
			"value": 0,
		},
		{
			"doctype": "Material Request Item",
			"fieldname": "description",
			"property": "in_list_view",
			"property_type": "Check",
			"value": 1,
		},
		{
			"doctype_or_field": "DocType",
			"doctype": "Purchase Order",
			"fieldname": None,
			"property": "field_order",
			"property_type": "Data",
			"value": '["supplier_section", "company", "naming_series", "supplier", "project", "supplier_name", "order_confirmation_no", "order_confirmation_date", "column_break_7", "transaction_date", "transaction_time", "schedule_date", "column_break1", "is_subcontracted", "has_unit_price_items", "supplier_warehouse", "accounting_dimensions_section", "cost_center", "dimension_col_break", "currency_and_price_list", "currency", "conversion_rate", "cb_price_list", "buying_price_list", "price_list_currency", "plc_conversion_rate", "ignore_pricing_rule", "before_items_section", "scan_barcode", "last_scanned_warehouse", "items_col_break", "set_from_warehouse", "set_warehouse", "items_section", "custom_rate_master_banner", "items", "sb_last_purchase", "total_qty", "total_net_weight", "column_break_40", "base_total", "base_net_total", "column_break_26", "total", "net_total", "section_break_48", "pricing_rules", "set_reserve_warehouse", "taxes_section", "tax_category", "taxes_and_charges", "column_break_53", "shipping_rule", "column_break_50", "incoterm", "named_place", "section_break_52", "taxes", "totals", "base_taxes_and_charges_added", "base_taxes_and_charges_deducted", "base_total_taxes_and_charges", "column_break_39", "taxes_and_charges_added", "taxes_and_charges_deducted", "total_taxes_and_charges", "totals_section", "grand_total", "in_words", "column_break4", "disable_rounded_total", "rounding_adjustment", "rounded_total", "base_totals_section", "base_grand_total", "base_in_words", "column_break_jkoz", "base_rounding_adjustment", "base_rounded_total", "section_break_tnkm", "advance_paid", "discount_section", "apply_discount_on", "base_discount_amount", "column_break_45", "additional_discount_percentage", "discount_amount", "sec_tax_breakup", "other_charges_calculation", "item_wise_tax_details", "address_and_contact_tab", "section_addresses", "supplier_address", "address_display", "supplier_group", "col_break_address", "contact_person", "contact_display", "contact_mobile", "contact_email", "shipping_address_section", "dispatch_address", "dispatch_address_display", "column_break_99", "shipping_address", "shipping_address_display", "company_billing_address_section", "billing_address", "column_break_103", "billing_address_display", "drop_ship", "customer", "customer_name", "column_break_19", "customer_contact_person", "customer_contact_display", "customer_contact_mobile", "customer_contact_email", "terms_tab", "payment_schedule_section", "payment_terms_template", "payment_schedule", "terms_section_break", "tc_name", "terms", "more_info_tab", "tracking_section", "status", "advance_payment_status", "column_break_75", "per_billed", "per_received", "column_break5", "letter_head", "group_same_items", "column_break_86", "select_print_heading", "language", "auto_repeat_section", "from_date", "to_date", "column_break_97", "auto_repeat", "update_auto_repeat_reference", "additional_info_section", "title", "party_account_currency", "represents_company", "ref_sq", "amended_from", "column_break_74", "mps", "is_internal_supplier", "inter_company_order_reference", "connections_tab"]',
		},
		{
			"doctype": "Purchase Order",
			"fieldname": "project",
			"property": "reqd",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Order",
			"fieldname": "naming_series",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Order",
			"fieldname": "naming_series",
			"property": "reqd",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Purchase Order",
			"fieldname": "currency_and_price_list",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "naming_series",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			# Hiding a mandatory field with no default trips Frappe's
			# HiddenAndMandatoryWithoutDefaultError whenever the doctype's fields are
			# re-validated (e.g. when a Workflow adds its workflow_state custom field).
			# Match the sibling doctypes (Material Request / Purchase Order / Receipt):
			# drop the mandatory flag since the series auto-generates the name anyway.
			"doctype": "Purchase Invoice",
			"fieldname": "naming_series",
			"property": "reqd",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "incoterm",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "shipping_rule",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "update_stock",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "currency_and_price_list",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Invoice",
			"fieldname": "scan_barcode",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype_or_field": "DocType",
			"doctype": "Purchase Invoice",
			"fieldname": None,
			"property": "field_order",
			"property_type": "Data",
			"value": '["naming_series", "supplier", "supplier_name", "tax_id", "company", "column_break_6", "posting_date", "posting_time", "set_posting_time", "due_date", "column_break1", "is_paid", "is_return", "return_against", "update_outstanding_for_self", "update_billed_amount_in_purchase_order", "update_billed_amount_in_purchase_receipt", "apply_tds", "amended_from", "supplier_invoice_details", "bill_no", "column_break_15", "bill_date", "accounting_dimensions_section", "cost_center", "dimension_col_break", "currency_and_price_list", "currency", "conversion_rate", "use_transaction_date_exchange_rate", "column_break2", "buying_price_list", "price_list_currency", "plc_conversion_rate", "ignore_pricing_rule", "sec_warehouse", "project", "scan_barcode", "last_scanned_warehouse", "col_break_warehouse", "update_stock", "set_warehouse", "set_from_warehouse", "is_subcontracted", "rejected_warehouse", "supplier_warehouse", "items_section", "items", "section_break_26", "total_qty", "total_net_weight", "column_break_50", "base_total", "base_net_total", "claimed_landed_cost_amount", "column_break_28", "total", "net_total", "taxes_section", "tax_category", "taxes_and_charges", "column_break_58", "shipping_rule", "column_break_49", "incoterm", "named_place", "section_break_51", "taxes", "totals", "base_taxes_and_charges_added", "base_taxes_and_charges_deducted", "base_total_taxes_and_charges", "column_break_40", "taxes_and_charges_added", "taxes_and_charges_deducted", "total_taxes_and_charges", "totals_section", "use_company_roundoff_cost_center", "grand_total", "in_words", "column_break8", "disable_rounded_total", "rounding_adjustment", "rounded_total", "base_totals_section", "base_grand_total", "base_in_words", "column_break_hcca", "base_rounding_adjustment", "base_rounded_total", "section_break_ttrv", "total_advance", "column_break_peap", "outstanding_amount", "section_tax_withholding_entry", "tax_withholding_group", "ignore_tax_withholding_threshold", "override_tax_withholding_entries", "tax_withholding_entries", "section_break_44", "apply_discount_on", "base_discount_amount", "column_break_46", "additional_discount_percentage", "discount_amount", "sec_tax_breakup", "other_charges_calculation", "item_wise_tax_details", "pricing_rule_details", "pricing_rules", "raw_materials_supplied", "supplied_items", "payments_tab", "payments_section", "mode_of_payment", "base_paid_amount", "clearance_date", "col_br_payments", "cash_bank_account", "paid_amount", "advances_section", "allocate_advances_automatically", "only_include_allocated_payments", "get_advances", "advances", "write_off", "write_off_amount", "base_write_off_amount", "column_break_61", "write_off_account", "write_off_cost_center", "address_and_contact_tab", "section_addresses", "supplier_address", "address_display", "col_break_address", "contact_person", "contact_display", "contact_mobile", "contact_email", "company_shipping_address_section", "dispatch_address", "dispatch_address_display", "column_break_126", "shipping_address", "shipping_address_display", "company_billing_address_section", "billing_address", "column_break_130", "billing_address_display", "terms_tab", "payment_schedule_section", "payment_terms_template", "ignore_default_payment_terms_template", "payment_schedule", "terms_section_break", "tc_name", "terms", "more_info_tab", "status_section", "status", "column_break_177", "per_received", "accounting_details_section", "credit_to", "party_account_currency", "is_opening", "against_expense_account", "column_break_63", "unrealized_profit_loss_account", "subscription_section", "subscription", "column_break_114", "from_date", "to_date", "automation_section", "auto_repeat", "update_auto_repeat_reference", "printing_settings", "letter_head", "group_same_items", "column_break_112", "select_print_heading", "language", "sb_14", "on_hold", "release_date", "cb_17", "hold_comment", "additional_info_section", "is_internal_supplier", "title", "represents_company", "supplier_group", "sender", "column_break_147", "inter_company_invoice_reference", "remarks", "connections_tab"]',
		},
		{
			"doctype": "Purchase Invoice Item",
			"fieldname": "uom",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "project",
			"property": "reqd",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "naming_series",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "naming_series",
			"property": "reqd",
			"property_type": "Check",
			"value": "0",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "incoterm",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "shipping_rule",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "currency_and_price_list",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "apply_putaway_rule",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype": "Purchase Receipt",
			"fieldname": "scan_barcode",
			"property": "hidden",
			"property_type": "Check",
			"value": "1",
		},
		{
			"doctype_or_field": "DocType",
			"doctype": "Purchase Receipt",
			"fieldname": None,
			"property": "field_order",
			"property_type": "Data",
			"value": '["supplier_section", "column_break0", "naming_series", "supplier", "supplier_name", "supplier_delivery_note", "subcontracting_receipt", "column_break1", "posting_date", "posting_time", "set_posting_time", "column_break_12", "company", "apply_putaway_rule", "is_return", "return_against", "accounting_dimensions_section", "cost_center", "dimension_col_break", "currency_and_price_list", "currency", "conversion_rate", "column_break2", "buying_price_list", "price_list_currency", "plc_conversion_rate", "ignore_pricing_rule", "sec_warehouse", "project", "scan_barcode", "last_scanned_warehouse", "column_break_31", "set_warehouse", "set_from_warehouse", "col_break_warehouse", "rejected_warehouse", "is_subcontracted", "supplier_warehouse", "items_section", "items", "section_break0", "total_qty", "total_net_weight", "column_break_43", "base_total", "base_net_total", "column_break_27", "total", "net_total", "taxes_charges_section", "tax_category", "taxes_and_charges", "shipping_col", "shipping_rule", "column_break_53", "incoterm", "named_place", "taxes_section", "taxes", "totals", "base_taxes_and_charges_added", "base_taxes_and_charges_deducted", "base_total_taxes_and_charges", "column_break3", "taxes_and_charges_added", "taxes_and_charges_deducted", "total_taxes_and_charges", "totals_section", "grand_total", "in_words", "column_break_50", "disable_rounded_total", "rounding_adjustment", "rounded_total", "base_totals_section", "base_grand_total", "base_in_words", "column_break_ugyv", "base_rounding_adjustment", "base_rounded_total", "section_break_42", "apply_discount_on", "base_discount_amount", "column_break_44", "additional_discount_percentage", "discount_amount", "sec_tax_breakup", "other_charges_calculation", "item_wise_tax_details", "pricing_rule_details", "pricing_rules", "raw_material_details", "get_current_stock", "supplied_items", "address_and_contact_tab", "section_addresses", "supplier_address", "address_display", "col_break_address", "contact_person", "contact_display", "contact_mobile", "contact_email", "section_break_98", "dispatch_address", "dispatch_address_display", "column_break_100", "shipping_address", "shipping_address_display", "billing_address_section", "billing_address", "column_break_104", "billing_address_display", "terms_tab", "tc_name", "terms", "more_info_tab", "status_section", "status", "column_break4", "per_billed", "per_returned", "subscription_detail", "auto_repeat", "printing_settings", "letter_head", "group_same_items", "column_break_97", "select_print_heading", "language", "transporter_info", "transporter_name", "column_break5", "lr_no", "lr_date", "additional_info_section", "instructions", "is_internal_supplier", "represents_company", "title", "inter_company_reference", "column_break_131", "remarks", "range", "amended_from", "other_details", "connections_tab"]',
		},
		{
			"doctype": "Purchase Receipt Item",
			"fieldname": "uom",
			"property": "in_list_view",
			"property_type": "Check",
			"value": "1",
		},
		{
			# Resend as an Email Account service (see buildsuite_core.resend).
			"doctype_or_field": "DocField",
			"doctype": "Email Account",
			"fieldname": "service",
			"property": "options",
			"value": _email_service_options(),
			"property_type": "Text",
		},
		# The project scope registry (permissions/project_scope) narrows these lists by project: an
		# index on each `project` lets a team-scoped list start from the user's projects instead of
		# reading every row (install.ensure_project_scope_indexes adds the index itself).
		*(
			{
				"doctype_or_field": "DocField",
				"doctype": doctype,
				"fieldname": "project",
				"property": "search_index",
				"value": "1",
				"property_type": "Check",
			}
			for doctype in PROJECT_SCOPE_INDEXED_DOCTYPES
		),
		{
			# A timesheet row is placed by its project and cost code, not a task. Task stays on the
			# row, hidden, so rows made before cost codes keep it.
			"doctype_or_field": "DocField",
			"doctype": "Timesheet Detail",
			"fieldname": "task",
			"property": "hidden",
			"value": "1",
			"property_type": "Check",
		},
	]
