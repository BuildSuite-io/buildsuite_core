# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Remove the duplicate "Only If Creator" permission rules the role matrix left behind.

Frappe's add_permission looks only for a rule with if_owner off, so every run of the matrix gave a
BuildSuite role whose rule is if_owner (Petty Cash Request, Expense Entry) another copy of it.
permissions.setup now finds the role's rule whatever its if_owner. Here, for each BuildSuite role,
doctype, permission level and if_owner with more than one rule, the oldest is kept with every
permission any of the copies had (the union), and the other copies are deleted. A role with a single
rule, and every other role, is untouched."""

import frappe

from buildsuite_core.permissions.setup import BUILDSUITE_ROLES


def execute():
	flags = [
		f.fieldname
		for f in frappe.get_meta("Custom DocPerm").fields
		if f.fieldtype == "Check" and f.fieldname != "if_owner"
	]
	rows = frappe.get_all(
		"Custom DocPerm",
		filters={"role": ["in", list(BUILDSUITE_ROLES)]},
		fields=["name", "parent", "role", "permlevel", "if_owner", *flags],
		order_by="creation asc, name asc",
	)
	groups: dict[tuple, list] = {}
	for row in rows:
		groups.setdefault((row.parent, row.role, row.permlevel, row.if_owner), []).append(row)

	touched = set()
	for (doctype, *_rest), copies in groups.items():
		if len(copies) < 2:
			continue
		keep, extra = copies[0], copies[1:]
		union = {f: 1 for f in flags if any(c.get(f) for c in copies) and not keep.get(f)}
		if union:
			frappe.db.set_value("Custom DocPerm", keep.name, union, update_modified=False)
		frappe.db.delete("Custom DocPerm", {"name": ["in", [c.name for c in extra]]})
		touched.add(doctype)
	for doctype in touched:
		frappe.clear_cache(doctype=doctype)
