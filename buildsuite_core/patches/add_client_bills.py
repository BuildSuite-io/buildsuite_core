# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Claims to the client (Client Bill) on existing sites: the Director, PM, QS and BuildSuite
Administrator keep them, the Accountant reads them. Only roles with no rule on the DocType are given
one; nothing is changed or removed. The Project Finance tile comes with the workspace seed, which
adds a standard shortcut a site has never been given."""

import frappe

from buildsuite_core.permissions.setup import grant_missing_client_bill_permissions


def execute():
	if not frappe.db.exists("DocType", "Client Bill"):
		return
	grant_missing_client_bill_permissions()
	frappe.clear_cache(doctype="Client Bill")
