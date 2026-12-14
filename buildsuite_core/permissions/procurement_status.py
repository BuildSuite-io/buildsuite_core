# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Director's write on Purchase Order and Material Request is for their status steps only.

The matrix (setup.DIRECTOR_STATUS_STEP_PERMS) gives the Director write and submit there, because
Frappe needs both to save a workflow step on a submitted document (Hold / Resume / Close / Re-open,
Stop / Resume: utils.procurement_workflow). This deny-only hook keeps those rights off drafts: a user
whose write on the doctype comes from the Director role alone is refused write and submit on any
document that isn't stored as submitted, so they neither edit nor submit one. A user with another
role that writes the doctype (Administrator, Procurement Officer, PM, ...) is not narrowed.

The SPA's capability payload (api.permission) drops the same write and submit, so it offers no Edit
or Submit to such a user."""

import frappe

DIRECTOR = "BuildSuite Director"
_NARROWED = ("write", "submit")


def writes_only_as_director(doctype, user=None) -> bool:
	"""True when `user` writes `doctype` through the Director role and no other role."""
	from frappe.permissions import get_valid_perms

	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if DIRECTOR not in roles or user == "Administrator":
		return False
	others = sorted(roles - {DIRECTOR})
	if not others:
		return True
	return not any(
		p.get("write") and not p.get("permlevel") for p in get_valid_perms(doctype, user, roles=others)
	)


def has_status_step_permission(doc, ptype=None, user=None, debug=False) -> bool:
	"""has_permission hook (Purchase Order, Material Request): deny only, never grant."""
	if ptype not in _NARROWED:
		return True
	if not writes_only_as_director(doc.doctype, user):
		return True
	if doc.is_new() or not doc.name:
		return False
	# The stored docstatus: while a draft is being submitted the document already says 1.
	return frappe.db.get_value(doc.doctype, doc.name, "docstatus") == 1
