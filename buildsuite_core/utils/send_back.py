# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Send back: an approver returns a record to the person who raised it, with a reason.

The reason is kept as a Comment on the record ("Sent back: <reason>", so it shows on the record's
timeline and Review can tell the record is with its owner again), and the owner gets a high-priority
to-do on the record. The per-kind endpoints (api.boq.send_back_boq, api.material_request,
api.subcontract.send_back_measurement_book, api.expense_entry.send_back_expense) check who may
send back and move the state; this module only records it.
"""

import frappe
from frappe import _
from frappe.utils import nowdate

PREFIX = "Sent back:"


def require_reason(reason):
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Say why you are sending it back."))
	return reason


def todo_for(user, doc, text):
	"""A high-priority to-do on `user`'s list about `doc` (never on your own or a system user's)."""
	if not user or user == frappe.session.user or user in ("Administrator", "Guest"):
		return None
	todo = frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": user,
			"assigned_by": frappe.session.user,
			"description": text,
			"reference_type": doc.doctype,
			"reference_name": doc.name,
			"priority": "High",
			"date": nowdate(),
		}
	)
	# A to-do on someone else's list: the caller has already checked the right to act on `doc`.
	todo.insert(ignore_permissions=True)
	return todo.name


def record_send_back(doc, reason, to_user=None, what=None, comment=True):
	"""Comment the reason on `doc` and put a to-do on `to_user`'s list. comment=False when the
	kind already keeps the reason itself (Stage Planning's reject_reason, the SCO's rejection)."""
	if comment:
		doc.add_comment("Comment", f"{PREFIX} {reason}")
	label = what or _(doc.doctype)
	return todo_for(
		to_user or doc.owner, doc, _("{0} {1} was sent back: {2}").format(label, doc.name, reason)
	)


def held_since_send_back(doctype, rows):
	"""Names among `rows` (with name + modified) sent back and not edited since. For records with
	no submitted state (measurement books, expenses), which stay Draft when sent back."""
	if not rows:
		return set()
	latest = {}
	for c in frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": doctype,
			"reference_name": ["in", [r.name for r in rows]],
			"comment_type": "Comment",
			"content": ["like", f"{PREFIX}%"],
		},
		fields=["reference_name", "creation"],
	):
		if c.reference_name not in latest or c.creation > latest[c.reference_name]:
			latest[c.reference_name] = c.creation
	return {r.name for r in rows if r.name in latest and latest[r.name] >= r.modified}
