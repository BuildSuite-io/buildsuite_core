# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontract > Subcontractor Manpower and the Subcontractor Labour Count, on existing sites.

Gives the manpower roles their default permissions on the new Subcontractor Manpower Entry (only
where a role has no rule there yet), creates the Labour Count report's access anchor, and adds its
tile to a Subcontract workspace that already has report tiles (after "Subcontractor Bill Register"
where that is still there, else at the end). A workspace with no tiles yet gets the whole default
set, tile included. Work orders keep their billing basis empty until edited, which reads as
Measured Quantity, so nothing about existing orders or bills changes.

Additive and idempotent: a permission or tile a site already has, shipped or edited, is left exactly
as it is.
"""

import frappe

from buildsuite_core.buildsuite_core.doctype.workspace_setting.seed_workspace_reports import (
	LABOUR_COUNT_TILE,
	seed_workspace_reports,
)
from buildsuite_core.permissions.setup import grant_missing_manpower_permissions
from buildsuite_core.report_access import seed_report_anchors

_AFTER_REPORT = "Subcontractor Bill Register"


def execute():
	if not frappe.db.exists("DocType", "Subcontractor Manpower Entry"):
		return
	grant_missing_manpower_permissions()
	seed_report_anchors()
	_add_labour_count_tile()
	frappe.clear_cache(doctype="Subcontractor Manpower Entry")


def _add_labour_count_tile():
	settings = frappe.get_single("Workspace Setting")
	tile = LABOUR_COUNT_TILE
	mine = [r for r in settings.reports if r.workspace == "subcontract"]
	if not mine:
		seed_workspace_reports()  # no Subcontract tiles yet: the default set carries this one
		return
	if any((r.route or "").strip() == tile["route"] for r in mine):
		return
	rows = [r.as_dict(no_default_fields=True) for r in settings.reports]
	at = next(
		(
			i + 1
			for i, r in enumerate(rows)
			if r.get("workspace") == "subcontract" and (r.get("report") or "") == _AFTER_REPORT
		),
		None,
	)
	if at is None:
		at = max(i for i, r in enumerate(rows) if r.get("workspace") == "subcontract") + 1
	rows.insert(at, {**tile, "workspace": "subcontract"})
	settings.set("reports", [])
	for r in rows:
		settings.append("reports", r)
	settings.flags.ignore_permissions = True
	settings.save()
