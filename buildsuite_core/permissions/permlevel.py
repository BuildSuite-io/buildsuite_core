# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Field permission levels: whether a user reads the fields a doctype keeps above level 0 (a work
order's or a subcontractor bill's money sits at level 1)."""

import frappe


def reads_permlevel(doctype: str, permlevel: int, user: str | None = None) -> bool:
	"""Whether `user` has a read rule at `permlevel` on `doctype` for one of their roles.
	Administrator always does."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return any(
		perm.role in roles and perm.get("read") and perm.permlevel == permlevel
		for perm in frappe.get_meta(doctype).get_permissions()
	)
