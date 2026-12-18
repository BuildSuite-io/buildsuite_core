# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Purchase Orders follow the project team for the roles that read them for one project's work.

The PM, the Site Engineer, the Foreman and the Store Keeper (deliveries, receipts) and the QS (what
was ordered, and a Rate Master update from a submitted order, api/rate_master.update_rates_from_po)
read Purchase Orders (permissions/setup.py PURCHASE_ORDER_ROLE_PERMS). That read follows their
persona's Project visibility, as the Project list does (permissions/project.py `_is_scoped`: "All
projects", "All projects until added to a team", "Team projects only"): a scoped user sees the
orders of the projects whose team they are on, and an order with no project is hidden from them
(client decision, 2026-12-16; the QS since #586).

The Procurement Officer, the Accountant, the Director and the admins read every order (company-wide),
and so does any user whose persona's Document visibility is "All projects' documents".
A user is scoped only when ALL of their Purchase Order read comes from the scoped roles: someone who
also holds a role with its own read keeps everything that role gives them. Like every has_permission
hook, this only denies; it never grants beyond the DocPerm.

Code that lists orders for these users reads through frappe.get_list (this hook applies), or narrows
its own query with `scoped_projects` (frappe.get_all and SQL do not see the hook).
"""

import frappe

from buildsuite_core.permissions.project import _is_project_member, _is_scoped, sees_every_projects_documents
from buildsuite_core.permissions.roles import PO_SCOPED_ROLES

PURCHASE_ORDER = "Purchase Order"

# The roles whose Purchase Order read follows the user's projects.
SCOPED_ROLES = PO_SCOPED_ROLES


def reads_only_through_scoped_roles(user: str | None = None) -> bool:
	"""True when `user` reads Purchase Orders through the scoped roles and no other role."""
	from frappe.permissions import get_valid_perms

	user = user or frappe.session.user
	if user == "Administrator":
		return False
	roles = set(frappe.get_roles(user))
	if not roles & SCOPED_ROLES:
		return False
	others = sorted(roles - SCOPED_ROLES)
	if not others:
		return True
	return not any(
		p.get("read") and not p.get("permlevel") and not p.get("if_owner")
		for p in get_valid_perms(PURCHASE_ORDER, user, roles=others)
	)


def is_po_scoped(user: str | None = None) -> bool:
	"""Whether `user` sees only their team projects' Purchase Orders. A persona whose Document
	visibility is "All projects' documents" sees every order, as in the project scope registry."""
	user = user or frappe.session.user
	return (
		reads_only_through_scoped_roles(user) and _is_scoped(user) and not sees_every_projects_documents(user)
	)


def scoped_projects(user: str | None = None) -> list[str] | None:
	"""The projects whose orders `user` may see, or None when they see every order. For code that
	reads orders with frappe.get_all or SQL, which the hooks below do not reach."""
	user = user or frappe.session.user
	if not is_po_scoped(user):
		return None
	return frappe.get_all(
		"Project Team", filters={"user": user, "parenttype": "Project"}, pluck="parent", distinct=True
	)


def get_purchase_order_permission_query(user: str | None = None) -> str:
	"""permission_query_conditions hook: a scoped user sees their team projects' orders only."""
	user = user or frappe.session.user
	if not is_po_scoped(user):
		return ""
	return (
		"(`tabPurchase Order`.`project` IN ("
		"SELECT `parent` FROM `tabProject Team` "
		f"WHERE `user` = {frappe.db.escape(user)} AND `parenttype` = 'Project'"
		"))"
	)


def has_purchase_order_permission(doc, ptype=None, user=None, debug=False) -> bool:
	"""has_permission hook: deny only, never grant. A scoped user opens their projects' orders."""
	user = user or frappe.session.user
	if not is_po_scoped(user):
		return True
	return _is_project_member(user, doc.get("project"))
