# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Which workflow states are "waiting for a decision", read from the doctype's active workflow, so
Review follows whatever approval chain a site has configured (the seeded one-step "Pending
Approval", or e.g. a 3-step PM -> Site Planner -> Procurement chain) instead of a hard-coded state.

A review state is a state with a reject transition out of it (an action or a next state that says
reject / send back / return / decline). From it, the other transitions (not to a cancelled state)
are the approvals. Draft (only "Submit"), Rejected (only "Revise") and Approved (only "Cancel")
are not review states. Who may act on a given record is still Frappe's get_transitions (role,
condition such as project-team-only, self-approval).
"""

import frappe
from frappe.model.workflow import get_transitions, get_workflow, get_workflow_name

_REJECT_WORDS = ("reject", "send back", "sent back", "return", "decline")


def _is_reject(t):
	text = f"{t.action or ''} {t.next_state or ''}".lower()
	return any(w in text for w in _REJECT_WORDS)


def review_states(doctype):
	"""{state: {"roles": set, "approve": [action], "reject": [action]}} for the active workflow,
	or {} when none is active. Cached for the request."""
	cache = getattr(frappe.local, "_bs_review_states", None)
	if cache is None:
		cache = frappe.local._bs_review_states = {}
	if doctype in cache:
		return cache[doctype]
	out = {}
	if get_workflow_name(doctype):
		wf = get_workflow(doctype)
		cancelled = {s.state for s in wf.states if str(s.doc_status) == "2"}
		for t in wf.transitions:
			if t.state not in out:
				out[t.state] = {"roles": set(), "approve": [], "reject": []}
			entry = out[t.state]
			entry["roles"].add(t.allowed)
			if _is_reject(t):
				if t.action not in entry["reject"]:
					entry["reject"].append(t.action)
			elif (
				t.next_state not in cancelled and t.next_state != t.state and t.action not in entry["approve"]
			):
				entry["approve"].append(t.action)
		out = {s: e for s, e in out.items() if e["reject"] and e["approve"]}
	cache[doctype] = out
	return out


def state_field(doctype):
	return get_workflow(doctype).workflow_state_field if get_workflow_name(doctype) else None


def my_review_states(doctype, roles=None):
	"""The review states at least one of the user's roles may act on (a pre-filter: the record's
	own conditions are checked by decision_actions)."""
	roles = set(roles or frappe.get_roles())
	return [s for s, e in review_states(doctype).items() if e["roles"] & roles]


def decision_actions(doc):
	"""(approve_action, reject_action) open to the user on `doc` now, either may be None."""
	entry = review_states(doc.doctype).get(doc.get(state_field(doc.doctype)))
	if not entry:
		return None, None
	try:
		open_actions = [t.get("action") for t in get_transitions(doc)]
	except Exception:
		return None, None
	approve = next((a for a in open_actions if a in entry["approve"]), None)
	reject = next((a for a in open_actions if a in entry["reject"]), None)
	return approve, reject
