# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material Issue: the PM cancels a wrong stock entry, and the QS reads Material Issues to reconcile
them against the BOQ cost codes. Turned on where missing (the QS gets its read rule where it has none,
with read on the entry's child tables); nothing is lowered or removed."""

from buildsuite_core.permissions.setup import grant_missing_material_issue_permissions


def execute():
	grant_missing_material_issue_permissions()
