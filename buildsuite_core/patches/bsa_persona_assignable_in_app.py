# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The BuildSuite Administrator persona is offered again in the app's user forms (BuildSuite
Settings > Users), so an admin can name other admins there. Only its backend-only flag is turned
off; System Manager (Admin) stays desk-only and nothing else on the persona changes."""

import frappe

BSA_PERSONA = "BuildSuite Administrator"


def execute():
	if frappe.db.exists("Persona", BSA_PERSONA):
		frappe.db.set_value("Persona", BSA_PERSONA, "backend_only", 0)
