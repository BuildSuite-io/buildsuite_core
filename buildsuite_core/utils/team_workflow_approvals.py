# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Team-scoped workflow approvals.

A transition row of a Workflow ticked "Project team only (BuildSuite)" (Workflow Transition.
custom_project_team_only) can be taken only by a holder of its role who is on the document's
project team. Saving the workflow writes that rule into the row's own Frappe `condition`, so Frappe
enforces it everywhere a transition is offered or applied: the Desk and SPA action buttons
(get_transitions), apply_workflow, a save that changes the workflow state, and bulk actions.

The rule, evaluated as the user acting:
- a document with no project is not team-scoped: anyone holding the role may act;
- nor is one whose project has no team yet (nobody could act otherwise);
- otherwise only a member of the project's team (Project > Team) may act. A persona that sees
  every project does not change that.

The project is the document's own `project`, else the first line that names one (a Material
Request carries it on its lines), as in team_workflow_notifications._project_of."""

import frappe

FLAG = "custom_project_team_only"

# Frappe evaluates a transition condition with frappe.safe_eval and a few globals only
# (frappe.db.get_value / get_list, frappe.session): no `next`, no frappe.db.exists, no app code.
_PROJECT = (
	'(doc.get("project") or ([i.get("project") for i in (doc.get("items") or []) '
	'if i.get("project")] + [None])[0])'
)
TEAM_CONDITION = (
	f"not {_PROJECT}"
	f' or not frappe.db.get_value("Project Team", {{"parenttype": "Project", "parent": {_PROJECT}}}, "name")'
	f' or frappe.db.get_value("Project Team", {{"parenttype": "Project", "parent": {_PROJECT},'
	' "user": frappe.session.user}, "name")'
)


def is_team_only(transition) -> bool:
	return bool(transition.get(FLAG))


def workflow_validate(doc, method=None):
	"""Workflow validate: a ticked row gets the team condition; a row unticked again loses it (only
	if it is still ours, so a condition an admin typed is never cleared)."""
	for row in doc.transitions or []:
		if is_team_only(row):
			row.condition = TEAM_CONDITION
		elif (row.condition or "").strip() == TEAM_CONDITION:
			row.condition = ""
