"""Retire the ERPNext workspace group. Sites now shape their own workspaces, so Core no longer
ships the four that linked out to the ERPNext desk (Accounting, Buying, Assets, HR).

Removed: those four workspaces with their shortcuts and Workspace Setting report / record rows,
and the 'Show ERPNext navigation in sidebar' setting. A seeded workspace a site has since pointed
at a page of its own (its route changed) is kept: it is that site's workspace now."""

import frappe

WORKSPACE = "BuildSuite Workspace"
SHORTCUT = "BuildSuite Workspace Shortcut"
# The ERPNext workspaces Core seeded, with the route each was seeded with.
SEEDED = {"accounting": "/accounting", "buying": "/buying", "assets": "/assets", "hr": "/hr"}


def execute():
	frappe.db.delete("Singles", {"doctype": "Workspace Setting", "field": "show_erpnext_nav"})
	if not frappe.db.exists("DocType", WORKSPACE):
		return

	removed = [
		slug for slug, route in SEEDED.items() if frappe.db.get_value(WORKSPACE, slug, "route") == route
	]
	if not removed:
		return
	if frappe.db.exists("DocType", SHORTCUT):
		for name in frappe.get_all(SHORTCUT, filters={"workspace": ("in", removed)}, pluck="name"):
			frappe.delete_doc(SHORTCUT, name, ignore_permissions=True, force=True)
	for child in ("Workspace Report", "Workspace Doctype"):
		frappe.db.delete(child, {"parent": "Workspace Setting", "workspace": ("in", removed)})
	for slug in removed:
		frappe.delete_doc(WORKSPACE, slug, ignore_permissions=True, force=True)
	frappe.clear_cache()
