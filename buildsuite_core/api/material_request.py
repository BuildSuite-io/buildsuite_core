# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Material Request actions beyond the workflow bridge (api.workflow)."""

import frappe
from frappe import _

from buildsuite_core.api.workflow import apply_action
from buildsuite_core.utils.send_back import record_send_back, require_reason
from buildsuite_core.utils.workflow_review import decision_actions


@frappe.whitelist(methods=["POST"])
def send_back_material_request(name: str, reason: str):
	"""Reject a request waiting for a decision, with a reason. Any step of the site's approval
	chain: the workflow's reject transition from the current state decides who may (role,
	project-team condition, self-approval). The reason goes on the request's timeline and on the
	requester's to-do list."""
	reason = require_reason(reason)
	doc = frappe.get_doc("Material Request", name)
	doc.check_permission("read")
	_approve, reject = decision_actions(doc)
	if not reject:
		frappe.throw(
			_("This request is {0}: there is no send back open to you from it.").format(
				_(doc.get("workflow_state") or doc.status)
			),
			frappe.PermissionError,
		)
	result = apply_action("Material Request", name, reject)
	record_send_back(doc, reason, doc.owner, _("Material request"))
	return result
