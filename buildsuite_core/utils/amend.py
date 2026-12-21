# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Amending a cancelled document, as Desk does it."""

import frappe
from frappe.model.workflow import get_workflow_name


def amended_copy(src):
	"""A new draft copy of the cancelled `src`, linked to it by `amended_from` (not inserted).

	Its workflow state starts again at the workflow's first draft state, as Desk's amend does
	(frappe.ui.form.States.set_default_state). A copy keeps the original's "Cancelled", and Frappe
	refuses a new document in that state ("Workflow State transition not allowed from Draft to
	Cancelled")."""
	amended = frappe.copy_doc(src)
	amended.amended_from = src.name
	amended.docstatus = 0
	# The copy also keeps the original's status ("Cancelled"), and not every doctype recomputes it
	# on save (a Supplier Quotation doesn't): start it again at the field's default, else Draft.
	status = amended.meta.get_field("status")
	if status and amended.get("status") == "Cancelled":
		options = (status.options or "").split("\n")
		amended.status = status.default or ("Draft" if "Draft" in options else None)
	workflow = get_workflow_name(src.doctype)
	if workflow:
		wf = frappe.get_cached_doc("Workflow", workflow)
		first_draft = next((s.state for s in wf.states if str(s.doc_status) == "0"), None)
		amended.set(wf.workflow_state_field or "workflow_state", first_draft)
	return amended
