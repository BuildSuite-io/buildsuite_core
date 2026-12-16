# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Work Order's money is for the office, not the site team.

The line Rate and Amount and the order's Total Value sit at permission level 1 on the doctype
(client decision, 2026-12-16). The roles with a level-1 rule (permissions/setup.py
WORK_ORDER_RATE_ROLE_PERMS: PM, QS, Procurement Officer, Accountant, Estimator, Director and the
admins) read them; the Site Engineer and the Foreman read the scope and the quantities only. Frappe
already leaves level-1 fields out of the desk form, blanks them in apply_fieldlevel_read_permissions
and refuses them in frappe.get_list. The endpoints that build a work order's payload by hand
(api/subcontract, api/subcontractor_manpower, the field headcount API) blank them here, keeping
each key (null) so a client reading the payload, the BuildSuite Field mobile app included, keeps
its shape.
"""

import frappe

WORK_ORDER = "Subcontractor Work Order"
WORK_ORDER_LINE = "Subcontractor Work Order Line"
RATE_PERMLEVEL = 1

# The money fields, per doctype (the level-1 fields of each, kept in step by a test).
RATE_FIELDS = {
	WORK_ORDER: ("total_value",),
	WORK_ORDER_LINE: ("rate", "amount"),
}


def can_read_rates(user: str | None = None) -> bool:
	"""Whether `user` reads a work order's money: a level-1 read rule on Subcontractor Work Order
	for one of their roles. Administrator always does."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	return any(
		perm.role in roles and perm.get("read") and perm.permlevel == RATE_PERMLEVEL
		for perm in frappe.get_meta(WORK_ORDER).get_permissions()
	)


def blank_rates(row: dict, doctype: str = WORK_ORDER_LINE, visible: bool | None = None) -> dict:
	"""`row` with its money fields set to None when the user may not read them (the keys stay).
	Pass `visible` (can_read_rates()) when blanking many rows."""
	if visible is None:
		visible = can_read_rates()
	if not visible:
		for fieldname in RATE_FIELDS.get(doctype, ()):
			if fieldname in row:
				row[fieldname] = None
	return row
