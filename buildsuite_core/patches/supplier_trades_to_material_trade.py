# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""Supplier trades now link to the Material Trade master. Seed the standard material trades,
	then create a Material Trade for every trade already on a supplier that is not in the master,
	so no supplier loses its trade. Only adds rows; idempotent."""
	from buildsuite_core.buildsuite_core.doctype.material_trade.seed_material_trades import (
		seed_material_trades,
	)

	seed_material_trades()

	used = frappe.get_all(
		"Supplier Trade",
		filters={"parenttype": "Supplier", "parentfield": "custom_trades"},
		pluck="trade",
		distinct=True,
	)
	for name in used:
		if not name or frappe.db.exists("Material Trade", name):
			continue
		frappe.get_doc({"doctype": "Material Trade", "trade_name": name, "enabled": 1}).insert(
			ignore_permissions=True
		)
