# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the default BuildSuite Personas and their role mappings.

Replaces the hardcoded PERSONA_TO_ROLE dict: each persona is now a Persona record
whose `roles` child table drives which roles a user with that persona is granted
(the User.validate hook reads it). Idempotent — run from install.after_install /
after_migrate, after the roles themselves are ensured. Re-running only fills in a
missing persona; it never overwrites an admin's later edits to an existing one.
"""

import frappe

from buildsuite_core.permissions.roles import (
	ACCOUNTANT,
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	ESTIMATOR,
	FOREMAN,
	HR_MANAGER,
	PM,
	PROCUREMENT_OFFICER,
	QS,
	SITE_ENGINEER,
	STORE_KEEPER,
	SYSTEM_MANAGER,
)
from buildsuite_core.utils.persona import DEFAULT_HOME_KIND

# (persona_name, slug, sort_order, (roles…), backend_only)
# persona_name doubles as the record name (autoname field:persona_name), so existing
# User.persona string values resolve straight to these Link targets — no data migration.
# backend_only=1 personas are assignable only from the Frappe desk, never the app's
# user forms: System Manager (Admin), which grants platform-admin access. BuildSuite
# Administrator is assignable from the app, so an admin can name other admins there.
PERSONAS = (
	("Director / Owner", "director", 1, (DIRECTOR,), 0),
	("Project Manager", "pm", 2, (PM,), 0),
	("Estimator", "estimator", 3, (ESTIMATOR,), 0),
	("Quantity Surveyor", "qs", 4, (QS,), 0),
	("Site Engineer", "site-engineer", 5, (SITE_ENGINEER,), 0),
	("Foreman / Supervisor", "foreman", 6, (FOREMAN,), 0),
	("Procurement Officer", "procurement", 7, (PROCUREMENT_OFFICER,), 0),
	("Store Keeper", "store-keeper", 8, (STORE_KEEPER,), 0),
	("Accountant", "accountant", 9, (ACCOUNTANT,), 0),
	("HR Manager", "hr-manager", 10, (HR_MANAGER,), 0),
	("System Manager (Admin)", "admin", 11, (SYSTEM_MANAGER,), 1),
	("BuildSuite Administrator", "bsa", 12, (BUILDSUITE_ADMINISTRATOR,), 0),
)


# Persona.project_visibility for the defaults — the team scoping each had when it was hard-coded
# per role in permissions/project.py. A seed value only: an admin may change it per persona.
ALL_PROJECTS = "All projects"
UNTIL_TEAMED = "All projects until added to a team"
TEAM_ONLY = "Team projects only"
DEFAULT_PROJECT_VISIBILITY = {
	"Director / Owner": ALL_PROJECTS,
	"System Manager (Admin)": ALL_PROJECTS,
	"BuildSuite Administrator": ALL_PROJECTS,
	"Project Manager": UNTIL_TEAMED,
	"Estimator": UNTIL_TEAMED,
	"Quantity Surveyor": UNTIL_TEAMED,
	"Procurement Officer": UNTIL_TEAMED,
	"Store Keeper": UNTIL_TEAMED,
	"Accountant": UNTIL_TEAMED,
	"HR Manager": UNTIL_TEAMED,
	"Site Engineer": TEAM_ONLY,
	"Foreman / Supervisor": TEAM_ONLY,
}


# Persona.document_visibility for the defaults: the personas the project scope registry exempted by
# role (COMPANY_WIDE_DOCUMENT_ROLES) see every project's documents; the rest follow their projects.
# A seed value only: an admin may change it per persona.
FOLLOW_PROJECTS = "Follow project visibility"
ALL_DOCUMENTS = "All projects' documents"
DEFAULT_DOCUMENT_VISIBILITY = {
	"Director / Owner": ALL_DOCUMENTS,
	"System Manager (Admin)": ALL_DOCUMENTS,
	"BuildSuite Administrator": ALL_DOCUMENTS,
	"Procurement Officer": ALL_DOCUMENTS,
	"Accountant": ALL_DOCUMENTS,
}


def default_team_scoped_notifications(visibility):
	"""The persona's "Workflow notifications follow the project team" seed: on for a persona scoped
	to its teams' projects, off for one that sees all projects. A seed only: editable per persona."""
	return 0 if visibility == ALL_PROJECTS else 1


def seed_personas():
	"""Create any missing default persona. Idempotent; leaves existing personas
	(and any admin edits to them) untouched."""
	created = []
	for persona_name, slug, order, roles, backend_only in PERSONAS:
		if frappe.db.exists("Persona", persona_name):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": persona_name,
				"slug": slug,
				"sort_order": order,
				"enabled": 1,
				"is_default": 1,
				"backend_only": backend_only,
				"home_kind": DEFAULT_HOME_KIND.get(slug),
				"project_visibility": DEFAULT_PROJECT_VISIBILITY.get(persona_name, TEAM_ONLY),
				"document_visibility": DEFAULT_DOCUMENT_VISIBILITY.get(persona_name, FOLLOW_PROJECTS),
				"team_scoped_notifications": default_team_scoped_notifications(
					DEFAULT_PROJECT_VISIBILITY.get(persona_name, TEAM_ONLY)
				),
			}
		)
		for role in roles:
			# Guard so a not-yet-seeded role can't block persona creation.
			if frappe.db.exists("Role", role):
				doc.append("roles", {"role": role})
		doc.insert(ignore_permissions=True)
		created.append(persona_name)
	return created


def _add_missing_roles(doc, roles):
	"""Append any default role the persona is missing (existing role rows kept)."""
	have = {r.role for r in doc.roles}
	added = False
	for role in roles:
		if role not in have and frappe.db.exists("Role", role):
			doc.append("roles", {"role": role})
			added = True
	return added


def _repair_existing(persona_name, slug, roles, backend_only):
	"""Re-enable a default persona, restore its default roles and enforce its
	backend-only flag. Returns True if it changed. Never removes an admin's extra
	roles."""
	doc = frappe.get_doc("Persona", persona_name)
	changed = False
	if not doc.enabled:
		doc.enabled = 1
		changed = True
	if not doc.is_default:
		doc.is_default = 1
		changed = True
	if not (doc.slug or "").strip():
		doc.slug = slug
		changed = True
	if int(doc.backend_only or 0) != backend_only:
		doc.backend_only = backend_only
		changed = True
	changed = _add_missing_roles(doc, roles) or changed
	if changed:
		doc.flags.ignore_permissions = True
		doc.save()
	return changed


def repair_default_personas():
	"""Restore the default personas to a working state: create any that are missing,
	re-enable any that were left disabled, add back any default role rows that went
	missing, and enforce the admin personas' backend-only flag. Recovers sites where
	the two admin personas ended up disabled (dropping them from the user-form picker
	and locking admins out of Settings).

	Only ever creates, enables, adds roles and fixes the backend-only flag — never
	removes an admin's extra roles or personas — so it's safe to re-run."""
	repaired = []
	for persona_name, slug, order, roles, backend_only in PERSONAS:
		if frappe.db.exists("Persona", persona_name):
			if _repair_existing(persona_name, slug, roles, backend_only):
				repaired.append(persona_name)
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": persona_name,
				"slug": slug,
				"sort_order": order,
				"enabled": 1,
				"is_default": 1,
				"backend_only": backend_only,
				"home_kind": DEFAULT_HOME_KIND.get(slug),
				"project_visibility": DEFAULT_PROJECT_VISIBILITY.get(persona_name, TEAM_ONLY),
				"document_visibility": DEFAULT_DOCUMENT_VISIBILITY.get(persona_name, FOLLOW_PROJECTS),
				"team_scoped_notifications": default_team_scoped_notifications(
					DEFAULT_PROJECT_VISIBILITY.get(persona_name, TEAM_ONLY)
				),
			}
		)
		for role in roles:
			if frappe.db.exists("Role", role):
				doc.append("roles", {"role": role})
		doc.insert(ignore_permissions=True)
		repaired.append(persona_name)
	return repaired
