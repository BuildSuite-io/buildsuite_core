# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the Material Trade master: what a supplier sells (aggregate, cement, steel...). It is
separate from Construction Trade, which lists a subcontractor's work trade. Idempotent."""

import frappe

MATERIAL_TRADES = (
	"Aggregate",
	"Bricks & blocks",
	"Cement",
	"Electrical",
	"Equipment hire",
	"Flooring",
	"Fuel",
	"Gypsum & false ceiling",
	"Hardware",
	"Labour supply",
	"Paints",
	"Plumbing",
	"Plywood & timber",
	"Sand",
	"Steel",
)


def seed_material_trades():
	created = []
	for trade in MATERIAL_TRADES:
		if not frappe.db.exists("Material Trade", trade):
			frappe.get_doc({"doctype": "Material Trade", "trade_name": trade, "enabled": 1}).insert(
				ignore_permissions=True
			)
			created.append(trade)
	return created
