# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Equipment workspace's two report tiles (Machinery utilisation, Equipment register) were
hard-coded in its page while every other workspace draws them from Workspace Setting. Equipment
now has its tab in Workspace Setting like the rest, so this seeds the same two tiles on existing
sites. Idempotent: it does nothing if Equipment already has a report row."""

import frappe

from buildsuite_core.buildsuite_core.doctype.workspace_setting.seed_workspace_reports import _SEED


def execute():
	settings = frappe.get_single("Workspace Setting")
	if any(r.workspace == "equipment" for r in settings.reports):
		return
	for row in _SEED["equipment"]:
		settings.append("reports", {"workspace": "equipment", **row})
	settings.flags.ignore_permissions = True
	settings.save()
