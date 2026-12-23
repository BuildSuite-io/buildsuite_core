# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Director's write on Purchase Order and Material Request is for their status steps only.

The matrix (setup.DIRECTOR_STATUS_STEP_PERMS) gives the Director write and submit there, because
Frappe needs both to save a workflow step on a submitted document (Hold / Resume / Close / Re-open,
Stop / Resume: utils.procurement_workflow). This deny-only hook keeps those rights off drafts: a user
whose write on the doctype comes from the Director role alone is refused write and submit on any
document that isn't stored as submitted, so they neither edit nor submit one. A user with another
role that writes the doctype (Administrator, Procurement Officer, PM, ...) is not narrowed.

The SPA's capability payload (api.permission) drops the same write and submit, so it offers no Edit
or Submit to such a user.

One exception: a workflow step the workflow itself gives the Director on a document not yet
submitted (Approve / Reject a Material Request waiting in Pending Approval). Frappe saves (Reject)
or submits (Approve) the draft to take that step, so while the app's workflow bridge
(api.workflow.apply_action) is taking it, the save or submit of THAT document, from the state it
is stored in, to the state a Director transition of that action leads to, is allowed. A plain edit,
a plain submit, or any step the workflow does not give the Director stays refused."""

from contextlib import contextmanager

import frappe

from buildsuite_core.permissions.roles import DIRECTOR

_NARROWED = ("write", "submit")
_FLAG = "buildsuite_workflow_step"


@contextmanager
def workflow_step(doctype: str, name: str, action: str):
	"""Mark the workflow `action` the bridge is taking on (doctype, name) for its duration."""
	previous = frappe.flags.get(_FLAG)
	frappe.flags[_FLAG] = (doctype, name, action)
	try:
		yield
	finally:
		frappe.flags[_FLAG] = previous


def _director_workflow_step(doc) -> bool:
	"""True while the bridge takes, on this very document, a workflow step that a transition lists
	for the Director: from the state the document is stored in, by the action being taken, to the
	state the document is being saved in.

	Frappe 16.6x also checks submit permission on the copy from before the save, which still holds
	the stored state; that copy passes too, since the document being saved is checked as well."""
	step = frappe.flags.get(_FLAG)
	if not step or step[0] != doc.doctype or step[1] != doc.name:
		return False
	from frappe.model.workflow import get_workflow, get_workflow_name

	if not get_workflow_name(doc.doctype):
		return False
	workflow = get_workflow(doc.doctype)
	field = workflow.workflow_state_field
	stored = frappe.db.get_value(doc.doctype, doc.name, field)
	state = doc.get(field)
	return any(
		t.allowed == DIRECTOR
		and t.action == step[2]
		and t.state == stored
		and state in (t.next_state, stored)
		for t in workflow.transitions
	)


def writes_only_as_director(doctype, user=None) -> bool:
	"""True when `user` writes `doctype` through the Director role and no other role."""
	from frappe.permissions import get_valid_perms

	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if DIRECTOR not in roles or user == "Administrator":
		return False
	others = sorted(roles - {DIRECTOR})
	if not others:
		return True
	return not any(
		p.get("write") and not p.get("permlevel") for p in get_valid_perms(doctype, user, roles=others)
	)


def has_status_step_permission(doc, ptype=None, user=None, debug=False) -> bool:
	"""has_permission hook (Purchase Order, Material Request): deny only, never grant."""
	if ptype not in _NARROWED:
		return True
	if not writes_only_as_director(doc.doctype, user):
		return True
	if doc.is_new() or not doc.name:
		return False
	# The stored docstatus: while a draft is being submitted the document already says 1.
	if frappe.db.get_value(doc.doctype, doc.name, "docstatus") == 1:
		return True
	return _director_workflow_step(doc)
