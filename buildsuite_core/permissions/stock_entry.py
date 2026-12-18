"""Who may record and see each kind of stock movement (Stock workspace).

The Stock Entry DocPerm matrix (setup.py STOCK_ENTRY_ROLE_PERMS) is the union over purposes: every
role that may create any purpose can create a Stock Entry. These hooks narrow it per purpose:

	Material Issue     what the site used. The site team records it; the QS reads it to reconcile
	                   actuals against the BOQ cost codes.
	Material Transfer  project to project. Stores, procurement and the PM.
	Material Receipt   stock coming in with no purchase order (opening stock, free-issue material).
	                   Stores and procurement.

Any other purpose (Manufacture, Repack, ...) is left to the DocPerm matrix. A user holding an
ERPNext stock role or System Manager is never narrowed here.
"""

import frappe

from buildsuite_core.permissions.roles import (
	ACCOUNTANT,
	FOREMAN,
	PM,
	QS,
	SITE_ENGINEER,
	STOCK_ENTRY_OWNER_ROLES,
	STOCK_UNRESTRICTED_ROLES,
)

_OWNERS = STOCK_ENTRY_OWNER_ROLES

# purpose -> {"create": roles, "read": roles}. Create (and edit, submit, cancel, delete, within what
# the DocPerm allows) needs a "create" role; read needs a "read" role.
STOCK_ENTRY_PURPOSE_ROLES = {
	"Material Issue": {
		"create": (*_OWNERS, PM, SITE_ENGINEER, FOREMAN),
		"read": (*_OWNERS, PM, SITE_ENGINEER, FOREMAN, ACCOUNTANT, QS),
	},
	"Material Transfer": {
		"create": (*_OWNERS, PM),
		"read": (*_OWNERS, PM, SITE_ENGINEER, ACCOUNTANT),
	},
	"Material Receipt": {
		"create": _OWNERS,
		"read": (*_OWNERS, PM, ACCOUNTANT),
	},
}
STOCK_ENTRY_PURPOSES = tuple(STOCK_ENTRY_PURPOSE_ROLES)

# Roles that see and record every purpose, as ERPNext ships them.
_UNRESTRICTED_ROLES = STOCK_UNRESTRICTED_ROLES


def _unrestricted(user, roles):
	return user == "Administrator" or bool(roles & _UNRESTRICTED_ROLES)


def purpose_access(user: str | None = None) -> dict:
	"""The purposes `user` may create and read: {"create": [...], "read": [...]} (the SPA's gate)."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if _unrestricted(user, roles):
		return {"create": list(STOCK_ENTRY_PURPOSES), "read": list(STOCK_ENTRY_PURPOSES)}
	return {
		action: [p for p, by in STOCK_ENTRY_PURPOSE_ROLES.items() if roles & set(by[action])]
		for action in ("create", "read")
	}


def get_stock_entry_permission_query(user):
	"""Lists: leave out the purposes the user may not read."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if _unrestricted(user, roles):
		return ""
	hidden = [p for p, by in STOCK_ENTRY_PURPOSE_ROLES.items() if not roles & set(by["read"])]
	if not hidden:
		return ""
	return "(`tabStock Entry`.purpose not in ({}))".format(", ".join(frappe.db.escape(p) for p in hidden))


def has_stock_entry_permission(doc, ptype="read", user=None):
	"""One record: reading needs a read role for its purpose; anything else needs a create role."""
	user = user or frappe.session.user
	purpose = doc.get("purpose") if doc else None
	if purpose not in STOCK_ENTRY_PURPOSE_ROLES:
		return True
	roles = set(frappe.get_roles(user))
	if _unrestricted(user, roles):
		return True
	action = (
		"read" if ptype in ("read", "print", "email", "export", "report", "select", "share") else "create"
	)
	return bool(roles & set(STOCK_ENTRY_PURPOSE_ROLES[purpose][action]))
