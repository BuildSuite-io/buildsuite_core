# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A standard role or shortcut a site removes from a BuildSuite workspace stays removed (client
decision, 2026-12-18). The workspace seed now records on each workspace what it has given it and
adds only what it has never given. This records, on every existing workspace, the standard items of
this release (the frozen seeded_baseline, not the live lists), so the seed puts back nothing a site
removed before this release, while a standard item a later release adds still reaches the workspace,
even on a site that skips releases. Nothing is added, changed or removed."""

import frappe


def execute():
	from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
		record_seeded_items,
	)

	frappe.reload_doc("buildsuite_core", "doctype", "buildsuite_workspace")
	record_seeded_items()
