# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

WORKSPACE = "BuildSuite Workspace"


class BuildSuiteWorkspace(Document):
	def on_update(self):
		if self.has_value_changed("sort_order"):
			make_room(self.name, self.sort_order)


def make_room(name, sort_order):
	"""Giving a workspace a Sort Order another one already has pushes that one, and every workspace
	after it, down by one, so no two share a place in the sidebar. A free slot moves nothing."""
	sort_order = int(sort_order or 0)
	if not frappe.db.exists(WORKSPACE, {"sort_order": sort_order, "name": ("!=", name)}):
		return
	for other in frappe.get_all(
		WORKSPACE,
		filters={"sort_order": (">=", sort_order), "name": ("!=", name)},
		fields=["name", "sort_order"],
		order_by="sort_order desc",
	):
		frappe.db.set_value(
			WORKSPACE, other.name, "sort_order", int(other.sort_order) + 1, update_modified=False
		)


def resolve_duplicate_sort_orders():
	"""Untangle workspaces that share a Sort Order (left by edits made before make_room): walking the
	sidebar order, each takes its own value or the one after the previous, whichever is larger. Of two
	sharing a value, the one changed most recently keeps it; gaps an admin left are kept."""
	previous = None
	for ws in frappe.get_all(
		WORKSPACE, fields=["name", "sort_order"], order_by="sort_order asc, modified desc"
	):
		value = int(ws.sort_order or 0)
		if previous is not None and value <= previous:
			value = previous + 1
			frappe.db.set_value(WORKSPACE, ws.name, "sort_order", value, update_modified=False)
		previous = value
