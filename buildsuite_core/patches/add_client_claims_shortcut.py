# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Client Claims tile on Project Finance, on existing sites. The workspace seed runs on install
only, so a tile added to SHORTCUTS needs a patch to reach a site that is already set up. Only tiles
never given to a workspace before are added: one a site removed or edited stays as it is."""

import frappe


def execute():
	from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
		seed_workspace_shortcuts,
	)

	seed_workspace_shortcuts()
	frappe.clear_cache()
