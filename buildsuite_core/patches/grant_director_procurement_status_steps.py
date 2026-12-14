# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Director takes the Purchase Order and Material Request workflow status steps (Hold / Resume /
Close / Re-open, Stop / Resume): write and submit on both doctypes, turned on where missing. Nothing
is lowered or removed; permissions.procurement_status keeps the Director off drafts."""

from buildsuite_core.permissions.setup import grant_missing_director_status_step_permissions


def execute():
	grant_missing_director_status_step_permissions()
