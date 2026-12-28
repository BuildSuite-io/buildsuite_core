"""Estimation workspace: its tiles in one grid, and no Leads tile (Leads stay on Sales).

- The tiles in the shipped "Setup" group move to the main grid (section cleared).
- A Leads tile on Estimation is turned off (enabled = 0), shipped or added by the site. The record
  stays, so an admin can turn it back on from Workspace settings. Nothing is removed."""

import frappe

SHORTCUT = "BuildSuite Workspace Shortcut"


def execute():
	if not frappe.db.exists("DocType", SHORTCUT):
		return
	for name in frappe.get_all(
		SHORTCUT, filters={"workspace": "estimation", "section": "Setup"}, pluck="name"
	):
		frappe.db.set_value(SHORTCUT, name, "section", "")
	for name in frappe.get_all(
		SHORTCUT,
		filters={"workspace": "estimation", "route": ("like", "/leads%"), "enabled": 1},
		pluck="name",
	):
		frappe.db.set_value(SHORTCUT, name, "enabled", 0)
