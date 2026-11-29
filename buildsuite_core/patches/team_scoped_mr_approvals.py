# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material Request Approval: only a PM on the request's project team may approve or reject it.

Ticks "Project team only (BuildSuite)" on the BuildSuite PM's Approve and Reject rows, only where
the row has no condition of its own (an admin's edit is left alone); saving the workflow writes the
team condition (utils.team_workflow_approvals). Nothing else in the workflow changes."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from buildsuite_core.custom_property_list.custom_field import CUSTOM_FIELD
from buildsuite_core.utils.team_workflow_approvals import FLAG

WORKFLOW = "Material Request Approval"


def execute():
	# post_model_sync runs before after_migrate creates the app's custom fields.
	create_custom_fields({"Workflow Transition": CUSTOM_FIELD["Workflow Transition"]}, ignore_validate=True)
	if not frappe.db.exists("Workflow", WORKFLOW):
		return
	wf = frappe.get_doc("Workflow", WORKFLOW)
	changed = False
	for row in wf.transitions:
		if (
			row.allowed == "BuildSuite PM"
			and row.state == "Pending Approval"
			and row.action in ("Approve", "Reject")
			and not row.get(FLAG)
			and not (row.condition or "").strip()
		):
			row.set(FLAG, 1)
			changed = True
	if changed:
		wf.save(ignore_permissions=True)
