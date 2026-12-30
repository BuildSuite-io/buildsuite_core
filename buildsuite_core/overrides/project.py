# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project naming override.

The Frappe record `name` for a Project is controlled by the BuildSuite Core
Settings "Project Naming" select (the mode):

  - "Project ID"  -> the name IS the entered Project ID (custom_project_id). The
                     field is already required + unique, so the id doubles as the
                     record key.
  - "Name Series" -> the name is generated from the naming series chosen on the New
                     Project form (the project's own `naming_series` field), falling
                     back to the Project doctype's default series.

ERPNext's Project has no autoname() of its own (it relies on the naming_series
autoname rule), so defining one here takes precedence via override_doctype_class.
"""

import frappe
from frappe import _
from frappe.model.naming import set_name_by_naming_series

PROJECT_ID_MODE = "Project ID"
NAME_SERIES_MODE = "Name Series"
SETTINGS = "BuildSuite Core Settings"

# Last-resort naming series: used only when no Project ID was entered and no series is
# configured (neither a per-project pick nor a doctype default). Guarantees a Project can
# always be created without a manual ID — the generated name doubles as the display ID.
FALLBACK_SERIES = "PROJ-.#####"


def project_naming_mode():
	return frappe.db.get_single_value(SETTINGS, "project_naming") or PROJECT_ID_MODE


def default_project_series():
	"""The Project doctype's default naming series (its field default, else the first
	configured option)."""
	field = frappe.get_meta("Project").get_field("naming_series")
	if not field or not field.options:
		return None
	options = [row.strip() for row in field.options.split("\n") if row.strip()]
	return field.default or (options[0] if options else None)


def autoname_project(doc, method=None):
	"""The Project's record name. A Project ID always wins: when one is entered it IS the record name,
	in either naming mode. The ID is optional - with none entered, the name comes from the naming
	series (the per-project pick, else the doctype default).

	Called by the class extension below (hooks.extend_doctype_class), which layers on top of hrms's own
	Project class instead of replacing it. Also wired as the `autoname` doc event, from when a class
	override lost to hrms's; harmless, as a named document returns at once."""
	if doc.name:  # already named (the controller ran first, or an event before this one)
		return
	project_id = (doc.get("custom_project_id") or "").strip()
	if project_id:
		doc.custom_project_id = project_id
		doc.name = project_id
		return

	# No ID entered -> generate from a series. Prefer the per-project pick, then the doctype
	# default, then a last-resort fallback so a Project can ALWAYS be created without a manual ID.
	doc.naming_series = doc.naming_series or default_project_series() or FALLBACK_SERIES
	set_name_by_naming_series(doc)
	# Surface the series-generated name AS the Project ID - otherwise the field stays NULL and the
	# Vue views show a blank ID. The name is the primary key (unique), so this keeps the Frappe id
	# and the display Project ID identical.
	doc.custom_project_id = doc.name


class BuildSuiteProject:
	"""Mixed in ahead of the Project controller (ERPNext's, or hrms's EmployeeProject)."""

	def autoname(self):
		autoname_project(self)

	def set_consumed_material_cost(self):
		"""ERPNext adds up what was issued; less what was taken back when booked material moved to
		another project or was returned (utils.expense_booking)."""
		from buildsuite_core.utils.expense_booking import reversed_cost

		super().set_consumed_material_cost()
		self.total_consumed_material_cost = (self.total_consumed_material_cost or 0) - reversed_cost(
			self.name
		)


def reject_duplicate_project_id(doc, method=None):
	"""When a Project ID is entered it becomes the record name, so a duplicate collides
	on the primary key and would surface as a raw DB error. Reject it up front with a
	clean message (Frappe's own unique-field check can't catch it here, since it
	excludes the row whose name equals the id)."""
	if not doc.is_new():
		return
	project_id = (doc.get("custom_project_id") or "").strip()
	if project_id and frappe.db.exists("Project", project_id):
		frappe.throw(_("A project with ID {0} already exists.").format(project_id))
