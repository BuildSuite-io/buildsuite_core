# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Material Trade on existing sites. The role rules are set on install only, and the patch that
brought the master in did not add them, so on an updated site only the System Manager could read the
trades, and the supplier pickers, which load the trades with the suppliers, showed no supplier. Each
role that reads suppliers gets its default rule where it has none; nothing is changed or removed."""

import frappe

from buildsuite_core.permissions.setup import grant_missing_material_trade_permissions


def execute():
	if not frappe.db.exists("DocType", "Material Trade"):
		return
	grant_missing_material_trade_permissions()
	frappe.clear_cache(doctype="Material Trade")
