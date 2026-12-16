# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Quantity Surveyor reads Purchase Orders on their own projects only.

The QS's read on Purchase Order (permissions/setup.py PURCHASE_ORDER_ROLE_PERMS) is there so they
can check what was ordered and update a Rate Master from a submitted order
(api/rate_master.update_rates_from_po). It follows the QS's project visibility, as the Project
list does (permissions/project.py: the persona's "Project visibility", by default "All projects
until added to a team"): once the QS is on a project team, they see the orders of those projects
only. An order with no project is then hidden from them.

The narrowing applies only to a user who reads Purchase Orders through the QS role and no other.
Someone who also holds a role with its own read (PM, Procurement Officer, Accountant, ...) keeps
what that role gives them, so no other persona's access changes. Like every has_permission hook,
this only denies; it never grants beyond the DocPerm.
"""

import frappe

from buildsuite_core.permissions.project import _is_project_member, _is_scoped

QS = "BuildSuite QS"
PURCHASE_ORDER = "Purchase Order"


def reads_only_as_qs(user=None) -> bool:
	"""True when `user` reads Purchase Orders through the QS role and no other."""
	from frappe.permissions import get_valid_perms

	user = user or frappe.session.user
	if user == "Administrator":
		return False
	roles = set(frappe.get_roles(user))
	if QS not in roles:
		return False
	others = sorted(roles - {QS})
	if not others:
		return True
	return not any(
		p.get("read") and not p.get("permlevel") and not p.get("if_owner")
		for p in get_valid_perms(PURCHASE_ORDER, user, roles=others)
	)


def _qs_scoped(user) -> bool:
	return reads_only_as_qs(user) and _is_scoped(user)


def get_purchase_order_permission_query(user=None) -> str:
	"""permission_query_conditions hook: a team-scoped QS sees their projects' orders only."""
	user = user or frappe.session.user
	if not _qs_scoped(user):
		return ""
	return (
		"(`tabPurchase Order`.`project` IN ("
		"SELECT `parent` FROM `tabProject Team` "
		f"WHERE `user` = {frappe.db.escape(user)} AND `parenttype` = 'Project'"
		"))"
	)


def has_purchase_order_permission(doc, ptype=None, user=None, debug=False) -> bool:
	"""has_permission hook: deny only, never grant. A team-scoped QS opens their projects' orders."""
	user = user or frappe.session.user
	if not _qs_scoped(user):
		return True
	return _is_project_member(user, doc.get("project"))
