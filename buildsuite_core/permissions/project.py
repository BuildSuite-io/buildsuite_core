"""Team-membership scoping for the Project doctype.

Base CRUD comes from role DocPerms (see buildsuite_core.permissions.setup). These
hooks only narrow the record set a user can see/touch based on Project Team
membership. has_permission is a Frappe DENY gate — returning True never grants
beyond DocPerm, it only declines to object.
"""

import frappe

from buildsuite_core.permissions.roles import (
	ALWAYS_ALL_ROLES,
	COMPANY_WIDE_DOCUMENT_ROLES,
	FLIP_ROLES,
	OVERSIGHT_ROLES,
	SITE_TEAM_ROLES,
)

# Persona.project_visibility — how much of the project tree a persona's users see. Set per persona
# (Settings > Personas, or the Persona form in the desk), so a site can scope a persona differently
# without a code change.
ALL_PROJECTS = "All projects"  # every project their role permissions allow
UNTIL_TEAMED = "All projects until added to a team"  # then only the projects whose team they're on
TEAM_ONLY = "Team projects only"  # only the projects whose team they're on

# Persona.document_visibility — which projects' documents (the project scope registry's orders,
# receipts, requests, work orders, bills and invoices) a persona's users see. Separate from project
# visibility: the Accountant pays every project's bills and the Procurement Officer runs every
# project's orders, even once they are on one project's team.
FOLLOW_PROJECTS = "Follow project visibility"  # the documents of the projects they see
ALL_DOCUMENTS = "All projects' documents"  # every project's documents, whatever their projects

# System Manager is the platform administrator: never scoped, whatever their persona says
# (ALWAYS_ALL_ROLES).

# --------------------------------------------------------------------------------------------- #
# The role-based rule this replaced. Still used, but only for a user who has NO persona (one who
# predates personas, or was given BuildSuite roles by hand) and to seed each existing custom
# persona's setting from its roles when the field arrived (patches/set_persona_project_visibility).
# --------------------------------------------------------------------------------------------- #
EXEMPT_ROLES = OVERSIGHT_ROLES
TEAM_ONLY_ROLES = SITE_TEAM_ROLES


def visibility_from_roles(roles):
	"""The project visibility the role-based rule gives a set of roles: the widest any role allows.
	Anyone without a BuildSuite role was team-scoped."""
	roles = set(roles)
	if roles & EXEMPT_ROLES:
		return ALL_PROJECTS
	if roles & FLIP_ROLES:
		return UNTIL_TEAMED
	return TEAM_ONLY


def project_visibility(user):
	"""How much of the project tree this user sees: their persona's setting, else (no persona) the
	role-based rule. Administrator and System Manager always see everything."""
	if user == "Administrator":
		return ALL_PROJECTS
	roles = set(frappe.get_roles(user))
	if roles & ALWAYS_ALL_ROLES:
		return ALL_PROJECTS
	persona = frappe.get_cached_value("User", user, "persona")
	if persona:
		visibility = frappe.get_cached_value("Persona", persona, "project_visibility")
		if visibility:
			return visibility
	return visibility_from_roles(roles)


def document_visibility_from_roles(roles):
	"""The document visibility the role-based rule gives a set of roles: every project's documents
	for a company-wide role (COMPANY_WIDE_DOCUMENT_ROLES), else the user's projects'. Used for a user
	with no persona, and to seed each existing persona from its roles."""
	return ALL_DOCUMENTS if set(roles) & set(COMPANY_WIDE_DOCUMENT_ROLES) else FOLLOW_PROJECTS


def document_visibility(user):
	"""Which projects' documents this user sees: their persona's setting, else (no persona, or a
	persona not yet given one) the role-based rule. Administrator and System Manager see all.

	A company-wide role given to the user on top of their persona (one the persona does not grant)
	still shows every project's documents: the persona decides for the roles it grants, not for a
	role an admin added to one user."""
	if user == "Administrator":
		return ALL_DOCUMENTS
	roles = set(frappe.get_roles(user))
	if roles & ALWAYS_ALL_ROLES:
		return ALL_DOCUMENTS
	persona = frappe.get_cached_value("User", user, "persona")
	# The field arrives with a migrate: until then every user follows the role-based rule.
	if persona and frappe.get_meta("Persona").has_field("document_visibility"):
		doc = frappe.get_cached_doc("Persona", persona)
		if doc.get("document_visibility"):
			if doc.document_visibility == ALL_DOCUMENTS:
				return ALL_DOCUMENTS
			return document_visibility_from_roles(roles - {r.role for r in doc.roles})
	return document_visibility_from_roles(roles)


def sees_every_projects_documents(user):
	"""Whether `user` sees every project's documents, whatever their project visibility."""
	return document_visibility(user) == ALL_DOCUMENTS


def _has_any_membership(user):
	return bool(frappe.db.exists("Project Team", {"user": user, "parenttype": "Project"}))


def _is_project_member(user, project):
	"""Shared by Task / Work Package / Task Progress Entry / Stage Planning scoping."""
	if not project:
		return False
	return bool(
		frappe.db.exists(
			"Project Team",
			{
				"parent": project,
				"parenttype": "Project",
				"user": user,
			},
		)
	)


def _is_scoped(user):
	"""Whether this user's project visibility should be restricted to team membership."""
	visibility = project_visibility(user)
	if visibility == ALL_PROJECTS:
		return False
	if visibility == UNTIL_TEAMED:
		return _has_any_membership(user)
	# Team projects only — and any value this code does not know, the safe side.
	return True


def get_project_permission_query(user):
	if not user:
		user = frappe.session.user
	if not _is_scoped(user):
		return ""

	return (
		"(`tabProject`.name IN ("
		"SELECT `parent` FROM `tabProject Team` "
		f"WHERE `user` = {frappe.db.escape(user)} AND `parenttype` = 'Project'"
		"))"
	)


def has_project_permission(doc, ptype="read", user=None):
	if not user:
		user = frappe.session.user
	if not _is_scoped(user):
		return True

	# Creating a new project isn't gated by team membership (the project doesn't
	# exist yet) — let the role DocPerm decide.
	if ptype == "create" or not getattr(doc, "name", None):
		return True

	return bool(
		frappe.db.exists(
			"Project Team",
			{
				"parent": doc.name,
				"parenttype": "Project",
				"user": user,
			},
		)
	)
