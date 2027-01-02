# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Labour Cost Booking on existing sites: the Director, the Accountant and the BuildSuite Administrator
make and submit them. Only roles with no rule on the DocType are given one; nothing is changed or
removed. Every project stays as it is: booking labour cost is off until someone turns it on."""

import frappe

from buildsuite_core.permissions.setup import grant_missing_labour_cost_booking_permissions


def execute():
	if not frappe.db.exists("DocType", "Labour Cost Booking"):
		return
	grant_missing_labour_cost_booking_permissions()
	frappe.clear_cache(doctype="Labour Cost Booking")
