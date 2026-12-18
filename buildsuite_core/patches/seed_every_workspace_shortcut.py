"""Every BuildSuite workspace's shortcut tiles become records (BuildSuite Workspace Shortcut).

Until now only Site Execution read its tiles from the registry; the other workspace pages had them
in code. The pages now all render the records, so this creates the tiles each page showed, with the
same label, icon, route and order, so existing sites look the same. Create-only: a shortcut that
already exists is left as the site has it; rows that match a seeded tile are marked standard."""

import frappe


def execute():
	from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
		seed_workspace_shortcuts,
	)

	frappe.reload_doc("buildsuite_core", "doctype", "buildsuite_workspace_shortcut")
	seed_workspace_shortcuts(mark_existing_standard=True)
