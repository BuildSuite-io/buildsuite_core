# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Persona.document_visibility is new. Give every persona the document visibility its users had
while that was decided by role (project_scope.COMPANY_WIDE_ROLES), so nobody's view changes on
migrate: the default personas take their seeded value, and any other persona the value its roles
give it (all projects' documents when it holds a company-wide role). From here on an admin sets it
per persona.

Safe on a live site: it writes this one new field and nothing else — no DocPerm, role, user or
workspace record is touched — and the value it writes is what each persona's users already saw, so
nothing changes. It runs once, right after the field arrives (before any admin could set it);
seeding never overwrites the field later."""

import frappe

from buildsuite_core.buildsuite_core.doctype.persona.seed_personas import DEFAULT_DOCUMENT_VISIBILITY
from buildsuite_core.permissions.project import document_visibility_from_roles


def execute():
	if not frappe.db.has_column("Persona", "document_visibility"):
		return
	for persona in frappe.get_all("Persona", pluck="name"):
		visibility = DEFAULT_DOCUMENT_VISIBILITY.get(persona) or document_visibility_from_roles(
			frappe.get_all("Persona Role", filters={"parent": persona}, pluck="role")
		)
		frappe.db.set_value("Persona", persona, "document_visibility", visibility, update_modified=False)
