# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Finance > Payments — a unified register of party payments over ERPNext Payment
Entries. Every invoice receipt, customer/supplier/subcontractor advance, bill payment and
subcontractor payment IS a Payment Entry; this classifies each by direction (money in/out) and
a friendly movement type, and cancels (reverses) one on request. Petty-cash disbursements are
NOT payments (internal float transfer) — they live under Petty Cash. Single-company for now."""

import frappe
from frappe import _
from frappe.utils import flt, strip_html

from buildsuite_core.utils import payment_review
from buildsuite_core.utils.project import default_company

PE = "Payment Entry"
PI = "Purchase Invoice"
SI = "Sales Invoice"
SUB_BILL = "Subcontractor Bill"
SUPPLIER = "Supplier"


def _subcontractor_suppliers():
	return set(frappe.get_all(SUPPLIER, filters={"supplier_type": "Subcontractor"}, pluck="name"))


def _classify(pe, refs, sub_suppliers):
	"""Derive (movement type, direction, bank/cash account, reference) for a Payment Entry.
	Receive → money in (customer receipt/advance); Pay → money out (bill/advance/subcontractor)."""
	allocated = sum(flt(r.allocated_amount) for r in refs)
	ref_name = refs[0].reference_name if refs else None

	if pe.payment_type == "Receive":
		movement = "Invoice receipt" if allocated > 0.01 else "Customer advance"
		return movement, "in", pe.paid_to, ref_name

	# Pay
	if allocated > 0.01:
		pi_ref = next((r.reference_name for r in refs if r.reference_doctype == PI), None)
		sub_bill = frappe.db.get_value(PI, pi_ref, "subcontractor_bill") if pi_ref else None
		if sub_bill:
			return "Subcontractor payment", "out", pe.paid_from, sub_bill
		return "Bill payment", "out", pe.paid_from, ref_name
	movement = "Subcontractor advance" if pe.party in sub_suppliers else "Supplier advance"
	return movement, "out", pe.paid_from, ref_name


_LIST_FIELDS = [
	"name",
	"payment_type",
	"party_type",
	"party",
	"party_name",
	"posting_date",
	"paid_amount",
	"paid_from",
	"paid_to",
	"mode_of_payment",
	"reference_no",
	"project",
	"owner",
	"creation",
]


def _rows(pes, docstatus):
	"""The register rows of these Payment Entries (type, direction, account, what it pays)."""
	if not pes:
		return []
	refs = frappe.get_all(
		"Payment Entry Reference",
		filters={"parent": ["in", [p.name for p in pes]], "docstatus": docstatus},
		fields=["parent", "reference_doctype", "reference_name", "allocated_amount"],
	)
	refs_by_pe = {}
	for r in refs:
		refs_by_pe.setdefault(r.parent, []).append(r)

	sub_suppliers = _subcontractor_suppliers()
	out = []
	for p in pes:
		movement, direction, account, ref_name = _classify(p, refs_by_pe.get(p.name, []), sub_suppliers)
		out.append(
			{
				"name": p.name,
				"date": str(p.posting_date) if p.posting_date else None,
				"type": movement,
				"party": p.party_name or p.party,
				"account": account,
				"dir": direction,
				"amount": flt(p.paid_amount),
				"mode_of_payment": p.mode_of_payment,
				"reference_no": p.reference_no,
				"ref": ref_name,
				"project": p.project,
			}
		)
	return out


def _party_filters(company):
	return {
		"company": company or default_company(),
		"payment_type": ["in", ["Receive", "Pay"]],
		"party_type": ["in", ["Customer", SUPPLIER]],
	}


@frappe.whitelist()
def list_payments(company: str | None = None):
	"""Every submitted party Payment Entry for the active (default) company, newest first."""
	frappe.has_permission(PE, "read", throw=True)
	pes = frappe.get_all(
		PE,
		filters={"docstatus": 1, **_party_filters(company)},
		fields=_LIST_FIELDS,
		order_by="posting_date desc, creation desc",
	)
	return _rows(pes, 1)


# --------------------------------------------------------------------------- #
# Payment review (utils.payment_review): the In review tab of Project Finance > Payments
# --------------------------------------------------------------------------- #
@frappe.whitelist()
def list_review(company: str | None = None):
	"""Whether the payment approval flow is on, who submits, and the payments waiting in review or
	rejected, oldest first. Nothing is listed while the flow is off: the tab is hidden then."""
	workflow = payment_review.active_workflow()
	if not workflow:
		return {"active": False, "approvers": [], "can_raise": False, "rows": []}
	frappe.has_permission(PE, "read", throw=True)
	state_field = workflow.workflow_state_field
	waiting = payment_review.review_states(workflow)
	pes = frappe.get_all(
		PE,
		filters={
			"docstatus": 0,
			state_field: ["in", [*waiting, payment_review.REJECTED]],
			**_party_filters(company),
		},
		fields=[*_LIST_FIELDS, f"{state_field} as state", "payment_reject_reason"],
		order_by="creation asc",
	)
	rows = _rows(pes, 0)
	for row, p in zip(rows, pes, strict=True):
		steps = payment_review.can_take_steps(workflow, p.state, p.owner)
		row.update(
			{
				"status": "Rejected" if p.state == payment_review.REJECTED else "In Review",
				"raised_by": p.owner,
				"raised_at": str(p.creation),
				"reject_reason": p.payment_reject_reason,
				"can_submit": steps[payment_review.SUBMIT],
				"can_reject": steps[payment_review.REJECT],
			}
		)
	return {
		"active": True,
		"approvers": payment_review.approver_roles(workflow),
		"can_raise": bool(frappe.has_permission(PE, "create")),
		"rows": rows,
	}


@frappe.whitelist(methods=["POST"])
def review_payments(names: str | list, action: str, reason: str | None = None):
	"""Submit (post) or reject payments in review, one or several. Each is taken on its own: one
	that can't be taken is listed with why and the rest go through. Reject needs one reason."""
	names = frappe.parse_json(names) if isinstance(names, str) else names
	if action not in (payment_review.SUBMIT, payment_review.REJECT):
		frappe.throw(_("Unknown action {0}.").format(action))
	if action == payment_review.REJECT and not (reason or "").strip():
		frappe.throw(_("Give a reason for rejecting the payment."))
	done, failed = [], []
	for i, name in enumerate(names or []):
		savepoint = f"payment_review_{i}"
		frappe.db.savepoint(savepoint)
		messages = len(frappe.local.message_log)
		try:
			payment_review.take_step(name, action, reason)
			done.append(name)
		except (frappe.ValidationError, frappe.PermissionError) as e:
			frappe.db.rollback(save_point=savepoint)
			# Report the refusal in the answer, not as a popup per payment.
			del frappe.local.message_log[messages:]
			failed.append({"name": name, "reason": strip_html(str(e)) or _("It could not be taken.")})
	return {"done": done, "failed": failed}


@frappe.whitelist(methods=["POST"])
def withdraw_payment(name: str):
	"""The person who raised a payment takes it back while it waits in review (it is deleted)."""
	workflow = payment_review.active_workflow()
	doc = frappe.get_doc(PE, name)
	waiting = payment_review.review_states(workflow) if workflow else []
	if doc.docstatus != 0 or doc.get("workflow_state") not in waiting:
		frappe.throw(_("{0} is not waiting in review.").format(name))
	if doc.owner != frappe.session.user:
		frappe.throw(
			_("Only the person who raised {0} can withdraw it.").format(name), frappe.PermissionError
		)
	frappe.delete_doc(PE, name)
	return {"name": name, "withdrawn": True}


@frappe.whitelist()
def get_payment(name: str):
	"""One payment for the preview popup: who, how much, the account, the invoice or bill it pays
	with what is outstanding now, what an advance has left, and its review history."""
	doc = frappe.get_doc(PE, name)
	doc.check_permission("read")
	row = _rows([frappe._dict({f: doc.get(f) for f in _LIST_FIELDS})], doc.docstatus)[0]
	workflow = payment_review.active_workflow()
	state = doc.get("workflow_state") if doc.meta.has_field("workflow_state") else None
	if doc.docstatus == 1:
		status = "Submitted"
	elif doc.docstatus == 2:
		status = "Cancelled"
	else:
		status = "Rejected" if state == payment_review.REJECTED else "In Review"
	steps = (
		payment_review.can_take_steps(workflow, state, doc.owner)
		if workflow and doc.docstatus == 0
		else {payment_review.SUBMIT: False, payment_review.REJECT: False}
	)
	row.update(
		{
			"status": status,
			"company": doc.company,
			"raised_by": doc.owner,
			"raised_at": str(doc.creation),
			"reject_reason": doc.get("payment_reject_reason"),
			"can_submit": steps[payment_review.SUBMIT],
			"can_reject": steps[payment_review.REJECT],
			"approvers": payment_review.approver_roles(workflow) if workflow else [],
			"target": _target(doc, row),
			"history": _history(doc),
		}
	)
	if not doc.get("references"):
		row["allocated"] = flt(doc.paid_amount) - flt(doc.unallocated_amount)
	return row


def _target(doc, row):
	"""The invoice or bill the payment is against, with its figures as they stand (when the user
	may read it)."""
	ref = next((r for r in doc.get("references") or [] if flt(r.allocated_amount) > 0), None)
	if not ref or ref.reference_doctype not in (SI, PI):
		return None
	if row["type"] == "Subcontractor payment":
		label, doctype, name, route = (
			"Subcontractor bill",
			SUB_BILL,
			row["ref"],
			f"/subcontractor-bills/{row['ref']}",
		)
	elif ref.reference_doctype == SI:
		label, doctype, name = "Invoice", SI, ref.reference_name
		route = f"/project-finance/invoices/{name}"
	else:
		label, doctype, name = "Supplier bill", PI, ref.reference_name
		route = f"/project-finance/supplier-bills/{name}"
	out = {"label": label, "name": name, "route": None}
	if not frappe.has_permission(doctype, "read", name):
		return out
	values = frappe.db.get_value(
		ref.reference_doctype,
		ref.reference_name,
		["grand_total", "outstanding_amount", "due_date", "project", "bill_no"]
		if ref.reference_doctype == PI
		else ["grand_total", "outstanding_amount", "due_date", "project"],
		as_dict=True,
	)
	out.update(
		{
			"route": route,
			"total": flt(values.grand_total),
			"outstanding": abs(flt(values.outstanding_amount)),
			"due_date": str(values.due_date) if values.due_date else None,
			"project": values.project,
			"supplier_no": values.get("bill_no") if label == "Supplier bill" else None,
		}
	)
	return out


def _history(doc):
	"""Raised, then each review step (the workflow's comments), oldest first."""
	if doc.docstatus == 1 and not doc.get("workflow_state"):
		return []
	steps = frappe.get_all(
		"Comment",
		filters={"reference_doctype": PE, "reference_name": doc.name, "comment_type": "Workflow"},
		fields=["content", "owner", "creation"],
		order_by="creation asc",
	)
	if not steps:
		return []
	history = [{"action": "Raised", "by": doc.owner, "at": str(doc.creation)}]
	for s in steps:
		history.append(
			{
				"action": strip_html(s.content),
				"by": s.owner,
				"at": str(s.creation),
				"comment": doc.get("payment_reject_reason") if strip_html(s.content) == "Rejected" else None,
			}
		)
	return history


@frappe.whitelist(methods=["POST"])
def cancel_payment(name: str):
	"""Cancel (reverse) a Payment Entry. ERPNext discipline: posted transactions are cancelled,
	not edited — the linked invoice/bill outstanding (or the party's unallocated advance)
	recomputes automatically. Record a fresh payment if it was entered wrongly."""
	pe = frappe.get_doc(PE, name)
	pe.check_permission("cancel")
	pe.flags.ignore_permissions = True
	pe.cancel()
	return {"name": name, "cancelled": True}
