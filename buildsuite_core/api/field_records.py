# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): what the signed-in person may do with one of their records, and
doing it. Every Field record screen opens a record in view mode with one action bar
(FieldRecordActions.vue): Edit while it is a draft they may change, then either the workflow's
actions (when a Frappe Workflow governs the document type) or Submit / Cancel, and Delete for a
draft.

Nothing here adds a rule. Each action is the document's own, run as the person: Frappe checks the
submit, cancel and delete permissions (and BuildSuite's permission hooks, such as the Stock Entry
purpose gate) and the controller validates as on the desktop. A workflow action goes through the
same bridge the desktop uses (api.workflow.apply_action). Only the Field's record types are served.
"""

import frappe
from frappe import _

from buildsuite_core.api.workflow import apply_action, get_workflow_info

# The record types the Field app opens.
FIELD_DOCTYPES = (
	"Material Request",
	"Field Attendance",
	"Stock Entry",
	"Subcontractor Manpower Entry",
	"Petty Cash Request",
	"Expense Entry",
	"Purchase Receipt",
)
ACTIONS = ("submit", "cancel", "delete")
PETTY_CASH = "Petty Cash Request"
EXPENSE = "Expense Entry"
MANPOWER = "Subcontractor Manpower Entry"


def _load(doctype, name):
	if doctype not in FIELD_DOCTYPES:
		frappe.throw(_("{0} cannot be opened here.").format(_(doctype)), frappe.PermissionError)
	if not name or not isinstance(name, str):
		frappe.throw(_("Which record?"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return doc


def _editable_in_state(doc, info):
	"""Under a workflow a draft is editable only by the role its current state names (Allow Edit)."""
	if not info["active"]:
		return True
	workflow = frappe.get_cached_doc("Workflow", info["workflow"])
	state = doc.get(info["state_field"]) or (workflow.states[0].state if workflow.states else None)
	row = next((s for s in workflow.states if s.state == state), None)
	return bool(row and row.allow_edit in frappe.get_roles())


def actions_of(doc) -> dict:
	"""What the person may do with `doc` now."""
	info = get_workflow_info(doc.doctype, doc.name)
	draft = doc.docstatus == 0
	may = lambda ptype: bool(frappe.has_permission(doc.doctype, ptype, doc=doc))  # noqa: E731
	is_submittable = bool(frappe.get_meta(doc.doctype).is_submittable)
	seen = set()
	transitions = []
	for t in info["transitions"]:
		if t["action"] not in seen:
			seen.add(t["action"])
			transitions.append({"action": t["action"], "next_state": t["next_state"]})
	out = {
		"doctype": doc.doctype,
		"name": doc.name,
		"docstatus": doc.docstatus,
		"workflow": info["active"],
		"state": info["state"],
		"transitions": transitions,
		"can_edit": draft and may("write") and _editable_in_state(doc, info),
		# A workflow drives docstatus itself; Submit and Cancel are its actions then.
		"can_submit": is_submittable and draft and not info["active"] and may("submit"),
		"can_cancel": is_submittable and doc.docstatus == 1 and not info["active"] and may("cancel"),
		"can_delete": draft and may("delete"),
	}
	if doc.doctype == PETTY_CASH and not is_submittable:
		# No submitted state: the status says where it is. While Requested (waiting to be paid) it
		# may be edited, withdrawn (Cancel) or deleted, as on the desktop; once paid, only finance's
		# reversal in the full app changes it.
		requested = doc.status == "Requested"
		out["can_edit"] = requested and may("write")
		out["can_cancel"] = requested and may("write")
		out["can_delete"] = doc.status != "Disbursed" and may("delete")
	elif doc.doctype == EXPENSE:
		# Submitting a draft expense is finance verifying it (api.expense_entry.submit_expense),
		# held by the same roles as on the desktop; so is cancelling a verified one.
		from buildsuite_core.api.expense_entry import _can_submit

		finance = _can_submit()
		out["can_submit"] = out["can_submit"] and finance
		out["can_cancel"] = out["can_cancel"] and finance
	elif doc.doctype == MANPOWER and doc.owner != frappe.session.user:
		# Only the person who filed a headcount, or a PM or QS, may change it
		# (SubcontractorManpowerEntry._require_own_or_manager): don't offer what it would refuse.
		from buildsuite_core.buildsuite_core.doctype.subcontractor_manpower_entry.subcontractor_manpower_entry import (
			is_manpower_manager,
		)

		if not is_manpower_manager():
			for key in ("can_edit", "can_submit", "can_cancel", "can_delete"):
				out[key] = False
	return out


@frappe.whitelist()
def get_record_actions(doctype: str, name: str) -> dict:
	"""What the signed-in person may do with this record: edit, submit, cancel, delete, or the
	workflow's actions."""
	return actions_of(_load(doctype, name))


@frappe.whitelist(methods=["POST"])
def run_record_action(doctype: str, name: str, action: str, reason: str | None = None) -> dict:
	"""Submit, cancel or delete the record as the person, or take a workflow action (any other
	`action`). A reason given with a workflow action (Reject, Send back) is kept on the record as a
	"Sent back" comment, as the desktop's send back keeps it. Returns the record's new actions, or
	{"deleted": true}."""
	doc = _load(doctype, name)
	if action == "delete":
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft can be deleted."))
		frappe.delete_doc(doctype, name)  # checks the delete permission
		return {"deleted": True}
	if doctype == PETTY_CASH and action == "cancel" and not doc.meta.is_submittable:
		# Withdrawing a request is the desktop's own endpoint (checks write, Requested only).
		from buildsuite_core.api.petty_cash import cancel_request

		cancel_request(name)
		return actions_of(frappe.get_doc(doctype, name))
	if doctype == EXPENSE and action in ("submit", "cancel") and not get_workflow_info(doctype)["active"]:
		# Verifying (submit) and cancelling go through the desktop's endpoints, gated as there.
		from buildsuite_core.api.expense_entry import cancel_expense, submit_expense

		if action == "submit":
			submit_expense(name)
		else:
			if doc.docstatus != 1:
				frappe.throw(_("Only a submitted record can be cancelled."))
			cancel_expense(name)
		return actions_of(frappe.get_doc(doctype, name))
	if action in ("submit", "cancel"):
		if get_workflow_info(doctype)["active"]:
			frappe.throw(_("{0} follows an approval workflow: use its actions.").format(_(doctype)))
		if action == "submit":
			if doc.docstatus != 0:
				frappe.throw(_("Only a draft can be submitted."))
			doc.submit()  # checks the submit permission
		else:
			if doc.docstatus != 1:
				frappe.throw(_("Only a submitted record can be cancelled."))
			doc.cancel()  # checks the cancel permission
		return actions_of(doc)

	apply_action(doctype, name, action)  # Frappe checks the transition's role and condition
	doc = frappe.get_doc(doctype, name)
	reason = (reason or "").strip()
	if reason:
		from buildsuite_core.utils.send_back import record_send_back

		record_send_back(doc, reason)
	return actions_of(doc)
