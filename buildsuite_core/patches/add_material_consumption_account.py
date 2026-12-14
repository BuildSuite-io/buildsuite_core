# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Each company gets a "Material Consumed at Site" expense account (under Direct Expenses), where
a Material Consumption's cost now posts instead of ERPNext's Stock Adjustment fallback.

Add-only: an existing account of that name is kept wherever it sits. Entries already submitted are
not re-posted or changed; their cost stays where it was booked. A company whose chart can't take
the account is logged and skipped."""

import frappe

from buildsuite_core.utils.consumption_account import ACCOUNT_NAME, ensure_account


def execute():
	for company in frappe.get_all("Company", pluck="name"):
		try:
			ensure_account(company)
		except Exception:
			frappe.log_error(
				title=f"BuildSuite: could not create the {ACCOUNT_NAME} account for {company}"[:140],
				message=frappe.get_traceback(),
			)
