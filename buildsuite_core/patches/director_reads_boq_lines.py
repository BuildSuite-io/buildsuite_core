"""The Director reads a BOQ's lines (BOQ Group, BOQ Item, BOQ Sub Item) but no longer adds, edits or
deletes them; the estimation roles keep editing them. On the Director's level-0 rules for those
three doctypes, write, create and delete are turned off. Read, report, export and print stay, as
do the Director's rights on the BOQ itself. No other role and no other rule is touched."""

import frappe

from buildsuite_core.permissions.roles import DIRECTOR

LINE_DOCTYPES = ("BOQ Group", "BOQ Item", "BOQ Sub Item")
REMOVED = ("write", "create", "delete")


def execute():
	from frappe.core.doctype.custom_docperm.custom_docperm import update_custom_docperm

	for doctype in LINE_DOCTYPES:
		for name in frappe.get_all(
			"Custom DocPerm", filters={"parent": doctype, "role": DIRECTOR, "permlevel": 0}, pluck="name"
		):
			update_custom_docperm(name, {ptype: 0 for ptype in REMOVED})
