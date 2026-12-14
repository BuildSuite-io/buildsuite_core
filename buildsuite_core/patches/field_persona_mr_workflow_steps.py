# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material Request Approval, on existing sites:

- the Site Engineer and the Foreman send a draft request for approval (Draft, Submit for Approval,
  Pending Approval), and revise one sent back (Rejected, Revise, Draft), for the project team only;
- the Director approves and rejects a request waiting for approval (Pending Approval, Approve /
  Reject), on any project.

Each row is added only where the workflow (the active Material Request workflow, else Material
Request Approval) has no row for that state, action and role, and has both states. Nothing else in
the workflow changes; saving it writes the team condition (utils.team_workflow_approvals)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from buildsuite_core.custom_property_list.custom_field import CUSTOM_FIELD
from buildsuite_core.utils.team_workflow_approvals import FLAG

MATERIAL_REQUEST = "Material Request"
WORKFLOW = "Material Request Approval"
STEPS = (
	("Draft", "Submit for Approval", "Pending Approval", "BuildSuite Site Engineer", 1),
	("Draft", "Submit for Approval", "Pending Approval", "BuildSuite Foreman", 1),
	("Rejected", "Revise", "Draft", "BuildSuite Site Engineer", 1),
	("Rejected", "Revise", "Draft", "BuildSuite Foreman", 1),
	("Pending Approval", "Approve", "Approved", "BuildSuite Director", 0),
	("Pending Approval", "Reject", "Rejected", "BuildSuite Director", 0),
)


def execute():
	# post_model_sync runs before after_migrate creates the app's custom fields.
	create_custom_fields({"Workflow Transition": CUSTOM_FIELD["Workflow Transition"]}, ignore_validate=True)
	name = frappe.db.get_value("Workflow", {"document_type": MATERIAL_REQUEST, "is_active": 1}, "name")
	name = name or (WORKFLOW if frappe.db.exists("Workflow", WORKFLOW) else None)
	if not name:
		return
	wf = frappe.get_doc("Workflow", name)
	states = {s.state for s in wf.states}
	have = {(t.state, t.action, t.allowed) for t in wf.transitions}
	added = False
	for state, action, next_state, role, team_only in STEPS:
		if (state, action, role) in have or not {state, next_state} <= states:
			continue
		if not frappe.db.exists("Role", role) or not frappe.db.exists("Workflow Action Master", action):
			continue
		wf.append(
			"transitions",
			{
				"state": state,
				"action": action,
				"next_state": next_state,
				"allowed": role,
				"allow_self_approval": 1,
				FLAG: team_only,
			},
		)
		added = True
	if added:
		wf.save(ignore_permissions=True)
