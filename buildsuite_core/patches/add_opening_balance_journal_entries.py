# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Opening balances entered on Bank & Cash Accounts are now posted to the ledger. Post the ones
entered before: one Opening Journal Entry per account with an opening balance and no entry yet,
dated the start of the current fiscal year or the account's first movement, whichever is
earlier. An account that can't be posted (e.g. a closed period) is logged and left as it was;
the page flags it, and saving it again posts it. Nothing else changes."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from buildsuite_core.custom_property_list.custom_field import CUSTOM_FIELD


def execute():
	create_custom_fields(
		{"Account": [f for f in CUSTOM_FIELD["Account"] if f["fieldname"] == "bs_opening_entry"]},
		ignore_validate=True,
	)
	from buildsuite_core.api.finance_account import sync_opening_entry

	for name in frappe.get_all(
		"Account",
		filters={"bs_opening_balance": ["!=", 0], "bs_opening_entry": ["is", "not set"], "is_group": 0},
		pluck="name",
	):
		frappe.db.savepoint("opening_entry")
		try:
			sync_opening_entry(frappe.get_doc("Account", name))
		except Exception:
			frappe.db.rollback(save_point="opening_entry")
			frappe.log_error(
				title=f"BuildSuite: could not post the opening balance of {name}"[:140],
				message=frappe.get_traceback(),
			)
