# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe

DOCTYPE = "Subcontractor Work Order"


def execute():
	"""Make existing Subcontractor Work Orders findable in the command palette by their id,
	subcontractor and project. The doctype now shows its name in global search and indexes those
	fields, but its records were never indexed (it had nothing to index), so enrol it where it is
	missing and rebuild its index once, in the background. Adds only; never removes an enrolment."""
	from buildsuite_core.api.search import sync_global_search_doctypes

	# Enrols (and reindexes) whichever app doctypes are missing, this one included.
	added = sync_global_search_doctypes() or []
	if DOCTYPE in added:
		return
	frappe.enqueue(
		"buildsuite_core.api.search.rebuild_global_search", doctypes=[DOCTYPE], queue="long", timeout=1800
	)
