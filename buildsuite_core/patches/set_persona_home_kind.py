# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Persona.home_kind: fill in the built-in personas' kind (what My Work shows them), the one each
had when it was written in code. Only where the field is empty; a value a site set is kept."""

import frappe

from buildsuite_core.utils.persona import DEFAULT_HOME_KIND


def execute():
	frappe.reload_doc("buildsuite_core", "doctype", "persona")
	for slug, kind in DEFAULT_HOME_KIND.items():
		for name in frappe.get_all("Persona", filters={"slug": slug}, pluck="name"):
			if not frappe.db.get_value("Persona", name, "home_kind"):
				frappe.db.set_value("Persona", name, "home_kind", kind, update_modified=False)
