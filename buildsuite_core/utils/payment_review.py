# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Payment review: one approval flow for every payment, advances included.

The flow is the Workflow on Payment Entry, set in Desk, not per project. BuildSuite ships one,
"Payment Approval" (data/workflows.json), switched off. While no workflow on Payment Entry is
active, the accountant or an admin records a payment and it is posted at once, as before.

While one is active:
- every payment is saved as a draft in the workflow's first state ("In Review"), so balances do not
  move (post_or_review);
- the roles the workflow names on its steps submit it (posting it) or reject it with a reason
  (take_step). The step is their permission: they need read on Payment Entry, which the Workflow
  check (utils.team_workflow_notifications) already asks of every role a workflow names, but not
  write or submit;
- a payment can't be submitted any other way (guard_submit), and the money waiting in review
  against an invoice or bill is held back from what can still be raised against it
  (hold_back_in_review)."""

import frappe
from frappe import _
from frappe.model.workflow import (
	get_transitions,
	get_workflow,
	get_workflow_name,
	has_approval_access,
)
from frappe.utils import flt, fmt_money

PE = "Payment Entry"
REJECTED = "Rejected"
SUBMIT = "submit"
REJECT = "reject"


def active_workflow():
	"""The active Workflow on Payment Entry, or None when no flow is set."""
	return get_workflow(PE) if get_workflow_name(PE) else None


def flow_on() -> bool:
	return bool(get_workflow_name(PE))


def _doc_status(workflow, state) -> str:
	row = next((s for s in workflow.states if s.state == state), None)
	return str(row.doc_status) if row else ""


def review_states(workflow) -> list[str]:
	"""The draft states a payment waits in for a decision (every draft state but Rejected)."""
	return [s.state for s in workflow.states if str(s.doc_status) == "0" and s.state != REJECTED]


def step_kind(workflow, transition) -> str | None:
	"""Whether a transition submits the payment (it leads to a submitted state) or rejects it."""
	if _doc_status(workflow, transition.get("next_state")) == "1":
		return SUBMIT
	if transition.get("next_state") == REJECTED:
		return REJECT
	return None


def approver_roles(workflow) -> list[str]:
	"""The roles that may submit a payment waiting in review, in the workflow's order."""
	waiting = set(review_states(workflow))
	roles = []
	for t in workflow.transitions:
		if t.state in waiting and step_kind(workflow, t) == SUBMIT and t.allowed not in roles:
			roles.append(t.allowed)
	return roles


def can_take_steps(workflow, state, owner, user=None) -> dict:
	"""Which steps the user may take on a payment in `state` raised by `owner`, by role (the step
	itself also checks the transition's condition)."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	out = {SUBMIT: False, REJECT: False}
	for t in workflow.transitions:
		if t.state != state or t.allowed not in roles:
			continue
		kind = step_kind(workflow, t)
		if kind and has_approval_access(user, frappe._dict(owner=owner), t):
			out[kind] = True
	return out


def post_or_review(pe) -> bool:
	"""Save a new payment, then post it; while the flow is on, leave it in review instead.
	Returns True when it went to review."""
	pe.insert()
	if flow_on():
		return True
	pe.submit()
	return False


def review_response(in_review: bool) -> dict:
	"""What the recording endpoints add to their answer, so the page can say where it went."""
	workflow = active_workflow() if in_review else None
	return {"in_review": in_review, "approvers": approver_roles(workflow) if workflow else []}


def take_step(name: str, kind: str, reason: str | None = None):
	"""Submit (post) or reject one payment waiting in review, as the workflow allows the user."""
	workflow = active_workflow()
	if not workflow:
		frappe.throw(_("No payment approval flow is set."))
	doc = frappe.get_doc(PE, name)
	state_field = workflow.workflow_state_field
	if doc.docstatus != 0 or doc.get(state_field) not in review_states(workflow):
		frappe.throw(_("{0} is not waiting in review.").format(name))
	if kind == REJECT:
		reason = (reason or "").strip()
		if not reason:
			frappe.throw(_("Give a reason for rejecting the payment."))

	transition = next(
		(t for t in get_transitions(doc, workflow) if step_kind(workflow, t) == kind),
		None,
	)
	if not transition:
		frappe.throw(
			_("You can't submit {0}.").format(name)
			if kind == SUBMIT
			else _("You can't reject {0}.").format(name),
			frappe.PermissionError,
		)
	if not has_approval_access(frappe.session.user, doc, transition):
		frappe.throw(_("Self approval is not allowed"), frappe.PermissionError)

	doc.set(state_field, transition.next_state)
	if kind == REJECT:
		doc.payment_reject_reason = reason
	# The workflow's step is the permission here: its role may not write or submit Payment Entry
	# (see the module docstring). Frappe still checks the transition on save (validate_workflow).
	doc.flags.ignore_permissions = True
	if kind == SUBMIT:
		doc.submit()
	else:
		doc.save()
	doc.add_comment("Workflow", _(transition.next_state))
	return doc


def guard_submit(doc, method=None):
	"""Payment Entry before_submit: while the flow is on, a payment is posted only by a workflow
	step (which sets a submitted state before submitting), never by a plain submit."""
	workflow = active_workflow()
	if not workflow:
		return
	if _doc_status(workflow, doc.get(workflow.workflow_state_field)) == "1":
		return
	frappe.throw(
		_("Payments need approval. {0} is posted when it is submitted from Payments > In review.").format(
			doc.name or _("This payment")
		),
		title=_("Payment approval"),
	)


def hold_back_in_review(doc, method=None):
	"""Payment Entry validate: money already waiting in review against an invoice or bill is held
	back from what can still be raised against it, so two payments in review can't over-pay it."""
	workflow = active_workflow()
	if not workflow or doc.docstatus != 0:
		return
	state_field = workflow.workflow_state_field
	waiting = review_states(workflow)
	# A new payment has no state yet: Frappe sets the workflow's first one after validate.
	if (doc.get(state_field) or workflow.states[0].state) not in waiting:
		return
	for ref in doc.get("references") or []:
		if flt(ref.allocated_amount) <= 0 or ref.reference_doctype not in (
			"Sales Invoice",
			"Purchase Invoice",
		):
			continue
		held = _held_in_review(ref.reference_doctype, ref.reference_name, doc.name, state_field, waiting)
		if not held:
			continue
		outstanding = flt(
			frappe.db.get_value(ref.reference_doctype, ref.reference_name, "outstanding_amount")
		)
		if held + flt(ref.allocated_amount) > abs(outstanding) + 0.01:
			currency = frappe.get_cached_value("Company", doc.company, "default_currency")
			frappe.throw(
				_("{0} is already waiting in review against {1}, so at most {2} can be raised now.").format(
					fmt_money(held, currency=currency),
					ref.reference_name,
					fmt_money(max(0, abs(outstanding) - held), currency=currency),
				),
				title=_("Payment approval"),
			)


def _held_in_review(ref_doctype, ref_name, exclude, state_field, waiting) -> float:
	pe = frappe.qb.DocType(PE)
	per = frappe.qb.DocType("Payment Entry Reference")
	query = (
		frappe.qb.from_(per)
		.join(pe)
		.on(pe.name == per.parent)
		.select(per.allocated_amount)
		.where(
			(pe.docstatus == 0)
			& (pe[state_field].isin(waiting))
			& (per.reference_doctype == ref_doctype)
			& (per.reference_name == ref_name)
		)
	)
	if exclude:
		query = query.where(pe.name != exclude)
	return sum(flt(r[0]) for r in query.run())
