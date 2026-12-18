# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""ERPNext's own statuses as workflow states: a Purchase Order's On Hold and Closed, a Material
Request's Stopped.

Each is a submitted (doc_status 1) state of the doctype's workflow, entered and left by transitions
(Hold / Resume / Close / Re-open, Stop / Resume) that Frappe offers by role and project team like
any other. The two stay in step both ways:

- workflow to ERPNext: when a save moves `workflow_state` into or out of one of these states
  (on_update_after_submit), ERPNext's own status method runs on the document (Purchase Order /
  Material Request update_status), so ordered, requested and received quantities and the Bin
  projections follow, exactly as ERPNext's desk buttons do;
- ERPNext to workflow: when ERPNext's status changes by itself (its desk Status buttons, which call
  update_status, store the status with db_set and so run on_change), `workflow_state` is set to
  match with db_set, which runs no save and so never comes back here.

A hold needs a reason (ERPNext's desk asks for it too): the SPA passes it through
api.workflow.apply_action (hold_reason), which keeps it as ERPNext's "Reason for hold" timeline
comment. A hold through the Desk's workflow menu, which can't ask, is refused and pointed at
Status > Hold.

Every step is Frappe's own apply_workflow, with its permission checks: a save of a submitted
document needs write and submit. The Director has both on these doctypes for these steps only
(permissions.procurement_status refuses it any draft)."""

import frappe
from frappe import _
from frappe.utils import escape_html, flt

from buildsuite_core.permissions.roles import PLAIN_STATUS_ROLES, PM, PROCUREMENT_OFFICER

PURCHASE_ORDER = "Purchase Order"
MATERIAL_REQUEST = "Material Request"

# ERPNext's desk keeps the reason for a hold as a timeline comment with this prefix
# (purchase_order.js hold_purchase_order); BuildSuite writes and reads the same one.
HOLD_REASON_PREFIX = "Reason for hold: "

# The status states of each doctype: ERPNext status == workflow state name.
STATUS_STATES = {
	PURCHASE_ORDER: ("On Hold", "Closed"),
	MATERIAL_REQUEST: ("Stopped",),
}

# Who takes the status steps: these plainly, the team roles only on the document's project team.
_PLAIN_ROLES = PLAIN_STATUS_ROLES
_SUBMITTED = None  # stands for the workflow's own submitted state (Submitted, Approved, ...)

# The states and transitions each doctype's workflow needs for its status steps; the patch
# add_procurement_status_workflows adds what an existing workflow lacks, data/workflows.json ships
# them on new sites. (state, send_email); (from, action, to).
STATUS_STEPS = {
	PURCHASE_ORDER: {
		"states": [("On Hold", 1), ("Closed", 0)],
		"transitions": [
			(_SUBMITTED, "Hold", "On Hold"),
			("On Hold", "Resume", _SUBMITTED),
			(_SUBMITTED, "Close", "Closed"),
			("On Hold", "Close", "Closed"),
			("Closed", "Re-open", _SUBMITTED),
		],
		"plain": _PLAIN_ROLES,
		"team": (PROCUREMENT_OFFICER,),
	},
	MATERIAL_REQUEST: {
		"states": [("Stopped", 0)],
		"transitions": [(_SUBMITTED, "Stop", "Stopped"), ("Stopped", "Resume", _SUBMITTED)],
		"plain": _PLAIN_ROLES,
		"team": (PM,),
	},
}


def active_workflow(doctype):
	"""The active Workflow governing `doctype`, or None."""
	from frappe.model.workflow import get_workflow, get_workflow_name

	return get_workflow(doctype) if get_workflow_name(doctype) else None


def submitted_state(workflow, doctype):
	"""The workflow's ordinary submitted state: its first doc_status 1 state that isn't a status
	state (Submitted for the shipped Purchase Order workflow, Approved for Material Request)."""
	status_states = STATUS_STATES.get(doctype, ())
	for row in workflow.states:
		if str(row.doc_status) == "1" and row.state not in status_states:
			return row.state
	return None


def governs_status(doctype) -> bool:
	"""True when the active workflow of `doctype` has its status states: its actions then hold,
	close and stop the document, and BuildSuite's own status endpoints step aside."""
	workflow = active_workflow(doctype)
	if not workflow:
		return False
	names = {row.state for row in workflow.states}
	return any(state in names for state in STATUS_STATES.get(doctype, ()))


def _states(doc):
	"""(workflow, state before this save, state now) when the save moves the workflow state."""
	workflow = active_workflow(doc.doctype)
	if not workflow:
		return None, None, None
	field = workflow.workflow_state_field
	before = doc.get_doc_before_save()
	old = before.get(field) if before else None
	new = doc.get(field)
	if old == new:
		return None, None, None
	return workflow, old, new


def _open_quantity(doc):
	return flt(doc.per_received) < 100 or flt(doc.per_billed) < 100


def before_update_after_submit(doc, method=None):
	"""Purchase Order / Material Request: ERPNext's rules for each status step, before it's saved."""
	workflow, _old, new = _states(doc)
	if not workflow:
		return
	if doc.doctype == PURCHASE_ORDER:
		if new in ("On Hold", "Closed") and not _open_quantity(doc):
			frappe.throw(
				_("{0} is fully received and billed: there is nothing to hold or close.").format(doc.name)
			)
		if new == "On Hold" and not hold_reason(doc):
			frappe.throw(
				_("Say why the order is on hold: put it on hold from BuildSuite, or with Status > Hold."),
				title=_("Reason for hold"),
			)
	elif doc.doctype == MATERIAL_REQUEST:
		if new == "Stopped" and flt(doc.per_received) >= 100:
			frappe.throw(_("{0} is fully received: there is nothing to stop.").format(doc.name))


def on_update_after_submit(doc, method=None):
	"""Workflow to ERPNext: a move into or out of a status state runs ERPNext's own status method."""
	workflow, old, new = _states(doc)
	if not workflow:
		return
	status_states = STATUS_STATES.get(doc.doctype, ())
	if new not in status_states and old not in status_states:
		return
	doc.flags.in_status_sync = True
	try:
		if doc.doctype == PURCHASE_ORDER:
			if new == "On Hold":
				doc.add_comment("Comment", HOLD_REASON_PREFIX + escape_html(hold_reason(doc)))
				doc.update_status("On Hold")
			elif new == "Closed":
				doc.update_status("Closed")
			else:
				# Resume and Re-open: ERPNext's desk passes "Draft", and the status is worked out again.
				doc.update_status("Draft")
			doc.update_delivered_qty_in_sales_order()
		elif doc.doctype == MATERIAL_REQUEST:
			# ERPNext's desk re-opens a stopped request with "Submitted".
			doc.update_status("Stopped" if new == "Stopped" else "Submitted")
	finally:
		doc.flags.in_status_sync = False


def on_change(doc, method=None):
	"""ERPNext to workflow: after ERPNext changes a submitted document's status, its workflow state
	follows (On Hold, Closed, Stopped, and back to the submitted state)."""
	if doc.docstatus != 1:
		return
	status_states = STATUS_STATES.get(doc.doctype, ())
	workflow = active_workflow(doc.doctype)
	if not workflow or not status_states:
		return
	field = workflow.workflow_state_field
	names = {row.state for row in workflow.states}
	current = doc.get(field)
	if doc.status in status_states and doc.status in names:
		target = doc.status
	elif current in status_states:
		target = submitted_state(workflow, doc.doctype)
	else:
		return
	if target and target != current:
		doc.db_set(field, target, update_modified=False)


def hold_reason(doc):
	"""The reason for a hold: from the SPA's apply_action (for this request), or set on the doc."""
	return (doc.flags.hold_reason or frappe.flags.get("workflow_hold_reason") or "").strip()
