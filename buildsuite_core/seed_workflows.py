# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Seed the shipped Workflows (Stage Planning, Scope Change Order, Material Request, Purchase Order).

They used to be fixtures, which Frappe re-imports over the site's copy on every migrate, silently
discarding an admin's edits. They are now created only when missing: a workflow that already exists
is never touched, so changes made in Desk survive. Delivering a changed definition to existing sites
is a patch's job. The definitions live in data/workflows.json."""

import json
from pathlib import Path

import frappe

_DATA = Path(__file__).parent / "data" / "workflows.json"


def _roles_of(definition) -> set[str]:
	"""Every role a workflow definition names: who may act on a transition, who may edit in a state."""
	roles = {t.get("allowed") for t in definition.get("transitions", [])}
	roles |= {s.get("allow_edit") for s in definition.get("states", [])}
	return {r for r in roles if r}


def definitions() -> list[dict]:
	return json.loads(_DATA.read_text())


def definition(workflow_name: str) -> dict | None:
	"""The shipped definition of one workflow, or None."""
	return next((d for d in definitions() if d["workflow_name"] == workflow_name), None)


def ensure_masters(states=(), actions=()):
	"""The Workflow State and Workflow Action Master records a workflow links to (each row's state,
	next state and action is a link that Frappe checks on save), created when missing."""
	for state in sorted({s for s in states if s}):
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state}).insert(
				ignore_permissions=True
			)
	for action in sorted({a for a in actions if a}):
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)


def create_workflow(definition):
	"""Insert one shipped workflow: its roles and its state / action masters first."""
	from buildsuite_core.permissions.setup import _ensure_role

	# A workflow row links to a Role and Frappe checks the link on insert. On a fresh install this
	# runs before the BuildSuite roles are created (permissions.setup does that, later in
	# after_install), so create any role the definition needs first; that setup finds them in place.
	for role in sorted(_roles_of(definition)):
		_ensure_role(role)
	ensure_masters(
		[s.get("state") for s in definition.get("states", [])],
		[t.get("action") for t in definition.get("transitions", [])],
	)
	workflow = frappe.get_doc(definition)
	# Its roles get their permissions later in after_install, so the approver read check
	# (utils.team_workflow_notifications) is skipped here; the shipped definitions are tested.
	workflow.flags.skip_role_read_check = True
	workflow.insert(ignore_permissions=True)
	return workflow


# Purchase Order had an opt-in approval workflow before (default_workflows): any workflow already
# there, active or not, is the site's, and the patch add_procurement_status_workflows extends it.
_ONLY_IF_NO_WORKFLOW = {"Purchase Order"}


def seed_workflows():
	for item in definitions():
		doctype = item["document_type"]
		if frappe.db.exists("Workflow", item["workflow_name"]):
			continue
		if not frappe.db.exists("DocType", doctype):
			continue
		# Never displace the workflow a site already runs for the document type (saving an active
		# workflow switches every other one for it off).
		existing = {"document_type": doctype}
		if doctype not in _ONLY_IF_NO_WORKFLOW:
			existing["is_active"] = 1
		if frappe.db.exists("Workflow", existing):
			continue
		create_workflow(item)
