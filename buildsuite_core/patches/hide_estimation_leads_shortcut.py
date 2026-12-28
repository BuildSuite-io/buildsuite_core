"""Hide the Leads tile on the Estimation workspace. Leads belong to Sales, which keeps its own
Leads tile. Only the tile BuildSuite shipped is turned off (enabled = 0): the record stays, so an
admin can switch it back on from Workspace settings. Nothing is removed."""

import frappe

SHORTCUT = "BuildSuite Workspace Shortcut"


def execute():
	if not frappe.db.exists("DocType", SHORTCUT):
		return
	for name in frappe.get_all(
		SHORTCUT,
		filters={"workspace": "estimation", "route": "/leads", "is_standard": 1, "enabled": 1},
		pluck="name",
	):
		frappe.db.set_value(SHORTCUT, name, "enabled", 0)
