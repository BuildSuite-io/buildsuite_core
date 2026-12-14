# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A cancelled Subcontractor Bill was stored with status "Submitted": its on_cancel set the status
after the document had been written. The controller now saves it; this corrects the bills already
cancelled. Only rows whose stored status disagrees with their docstatus are touched."""

import frappe


def execute():
	bill = frappe.qb.DocType("Subcontractor Bill")
	(
		frappe.qb.update(bill)
		.set(bill.status, "Cancelled")
		.where((bill.docstatus == 2) & (bill.status != "Cancelled"))
		.run()
	)
