# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""How a project's client is billed (prototype S538): the rules, in one place.

``Project.custom_billing_method`` is one of:

- ``Payment Stages``: an agreed price paid in parts (``payment_milestones``), each invoiced when its
  stage completes, on its date or on signing;
- ``Progress Claims``: the client pays for the work done, claim by claim (Client Bill);
- ``Stages and Claims``: part in stages, such as an advance, and the rest by claims. The stages'
  share comes off every claim, so the same work is not billed twice.

Billing every month is not a method: each month is a payment stage with a date.

A project from before there was a choice has none stored; ``method_of`` reads it from what is on the
project. ``validate_project`` (Project's validate hook) holds the rules, whoever saves it."""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from buildsuite_core.utils import client_claim
from buildsuite_core.utils.payment_terms import clear_unused_timing

STAGES = "Payment Stages"
CLAIMS = "Progress Claims"
BOTH = "Stages and Claims"
METHODS = (STAGES, CLAIMS, BOTH)
RUNNING = "Running bills"
SHARE_PRECISION = 4
# What may not change on a payment stage once it is invoiced.
FIXED_ONCE_INVOICED = ("payment_milestone", "payable", "percentage")


def uses_stages(method) -> bool:
	return method in (STAGES, BOTH)


def uses_claims(method) -> bool:
	return method in (CLAIMS, BOTH)


def method_for(milestones) -> str:
	"""What payment terms say: running bills among them mean claims as well as stages."""
	if not milestones:
		return CLAIMS
	return BOTH if any(m.get("payable") == RUNNING for m in milestones) else STAGES


def has_claims(project) -> bool:
	return bool(project and frappe.db.exists(client_claim.BILL, {"project": project}))


def method_of(doc) -> str | None:
	"""How ``doc`` (a Project) is billed; None when nothing says yet."""
	if doc.get("custom_billing_method"):
		return doc.custom_billing_method
	rows = doc.get("payment_milestones")
	claims = has_claims(doc.name)
	if rows:
		return BOTH if claims else method_for(rows)
	return CLAIMS if claims else None


def invoices_of(rows) -> dict:
	"""{payment stage: its live Sales Invoice}. A cancelled one does not count: the stage can be
	invoiced again."""
	names = [r.name for r in rows or [] if r.name]
	if not names:
		return {}
	return {
		i.custom_payment_milestone: i
		for i in frappe.get_all(
			"Sales Invoice",
			filters={"custom_payment_milestone": ("in", names), "docstatus": ("<", 2)},
			fields=[
				"name",
				"custom_payment_milestone",
				"docstatus",
				"due_date",
				"base_net_total",
				"grand_total",
				"rounded_total",
				"outstanding_amount",
			],
		)
	}


def amounts_of(doc, invoices) -> dict:
	"""{payment stage: its amount before tax}: its share of the contract value, to the cent, or what
	was invoiced. Shares that make 100% make the whole contract: the last one not invoiced takes the
	difference."""
	rows = doc.get("payment_milestones") or []
	contract = flt(doc.contract_value)
	out = {
		r.name: flt(invoices[r.name].base_net_total)
		if r.name in invoices
		else flt(contract * flt(r.percentage) / 100, 2)
		for r in rows
	}
	free = [r for r in rows if r.name not in invoices]
	if free and contract and abs(sum(flt(r.percentage) for r in rows) - 100) < 0.01:
		out[free[-1].name] = max(0, flt(out[free[-1].name] + contract - sum(out.values()), 2))
	return out


def split(doc, amounts=None) -> dict:
	"""How the contract divides: ``stages``, ``claims`` (the rest) and ``percent``, the stages' share."""
	contract = flt(doc.contract_value)
	if amounts is None:
		amounts = amounts_of(doc, invoices_of(doc.get("payment_milestones")))
	stages = sum(amounts[r.name] for r in doc.get("payment_milestones") or [] if r.payable != RUNNING)
	return {
		"stages": flt(stages, 2),
		"claims": max(0, flt(contract - stages, 2)),
		"percent": min(100, flt(stages / contract * 100, SHARE_PRECISION)) if contract > 0 else 0,
	}


def claim_stage_share(project) -> float:
	"""The percent that comes off the next claim because the client pays it as payment stages.
	Normally the stages' share of the contract. When earlier claims went out at another share (the
	method changed part way), the work left carries the difference, so the total still comes to the
	contract."""
	doc = frappe.get_doc("Project", project)
	if method_of(doc) != BOTH:
		return 0
	parts = split(doc)
	if not parts["percent"]:
		return 0
	left, still_to_claim = flt(doc.contract_value), parts["claims"]
	for bill in _claims_sent(project):
		value = client_claim.claim_value(bill)
		left -= value
		still_to_claim -= value * (1 - flt(bill.stage_share_percent) / 100)
	if left <= 0:
		return parts["percent"]
	share = flt(min(100, max(0, (1 - still_to_claim / left) * 100)), SHARE_PRECISION)
	return parts["percent"] if abs(share - parts["percent"]) < 0.05 else share


def _claims_sent(project) -> list:
	return frappe.get_all(
		client_claim.BILL,
		filters={"project": project, "status": ("!=", "Draft")},
		fields=["status", "gross", "certified_gross", "stage_share_percent"],
	)


def claimed_so_far(project) -> float:
	"""What the claims themselves bill, once the stages' share is off."""
	return sum(
		client_claim.claim_value(b) * (1 - flt(b.stage_share_percent) / 100) for b in _claims_sent(project)
	)


def claims_refused(project) -> str | None:
	"""Why this project's method leaves no room for a claim, or None."""
	doc = frappe.get_doc("Project", project)
	method = method_of(doc)
	if method == STAGES:
		return _("This project is billed by payment stages.")
	if method == BOTH and split(doc)["percent"] >= 100:
		return _("The payment stages cover the whole contract, so nothing is left to claim.")
	return None


# --- where a payment stage stands ----------------------------------------------------------------


def stages_of(project) -> list:
	"""The Stage Planning records a payment stage can wait for: the project's own first, then its
	sub-projects'."""
	from buildsuite_core.utils.subcon_manpower import project_scope

	scope = project_scope(project)
	rows = frappe.get_all(
		"Stage Planning",
		filters={"project": ("in", scope)},
		fields=["name", "stage_name", "project", "mean_progress", "task_count"],
		order_by="planned_start asc, creation asc",
	)
	return sorted(rows, key=lambda r: scope.index(r.project))


def stage_for(row, stages, project):
	"""The Stage Planning record ``row`` waits for: the one picked, else the project's own stage of
	that name (payment terms name stages before the project has any)."""
	picked = next((s for s in stages if s.name == row.stage_planning), None)
	if picked or not row.stage:
		return picked
	name = row.stage.strip().lower()
	return next((s for s in stages if s.project == project and (s.stage_name or "").lower() == name), None)


def due_on(row, start):
	"""The day a dated payment stage falls due."""
	if row.payable != "On a date":
		return None
	if row.due_date:
		return getdate(row.due_date)
	return getdate(add_days(start, row.days_after_project_start or 0)) if start else None


def state_of(row, stage, due, invoice) -> str:
	"""Read from the stage, the date, the client's sign-off and the invoice; never stored."""
	if invoice:
		if not invoice.docstatus:
			return "Invoice Drafted"
		if flt(invoice.outstanding_amount) <= 0.01:
			return "Paid"
		if invoice.due_date and getdate(invoice.due_date) < getdate(nowdate()):
			return "Overdue"
		if client_claim.invoice_total(invoice) - flt(invoice.outstanding_amount) > 0.01:
			return "Partly Paid"
		return "Invoiced"
	if row.payable == RUNNING:
		return RUNNING
	if row.payable == "Stage completes":
		if not stage:
			return "Needs a Stage"
		ready = bool(stage.task_count) and flt(stage.mean_progress) >= 100
	else:
		ready = row.payable == "On signing" or bool(due and due <= getdate(nowdate()))
	if not ready:
		return "Pending"
	return "Awaiting Sign-off" if row.client_sign_off and not row.signed_off_on else "Ready to Bill"


# --- saving a project ----------------------------------------------------------------------------


def validate_project(doc, method=None):
	"""Project's validate hook. An invoiced payment stage stays as it was billed; a method that leaves
	out what is already billed is refused; and the method follows payment terms it no longer fits."""
	before = doc.get_doc_before_save()
	rows = doc.get("payment_milestones") or []
	old_rows = (before.get("payment_milestones") or []) if before else []
	clear_unused_timing(rows)
	_keep_invoiced_rows(rows, old_rows)
	old_method = before.get("custom_billing_method") if before else None
	if old_method and not doc.custom_billing_method:
		doc.custom_billing_method = old_method  # chosen once, it changes but does not go away
	if doc.custom_billing_method and doc.custom_billing_method != old_method and before:
		_refuse_leaving_out_what_is_billed(doc)
	_follow_payment_terms(doc, rows, len(rows) > len(old_rows))


def _keep_invoiced_rows(rows, old_rows):
	invoices = invoices_of(old_rows)
	if not invoices:
		return
	now = {r.name: r for r in rows}
	for old in old_rows:
		if old.name not in invoices:
			continue
		row = now.get(old.name)
		if not row or any((row.get(f) or 0) != (old.get(f) or 0) for f in FIXED_ONCE_INVOICED):
			frappe.throw(
				_("{0} is already invoiced ({1}), so it cannot be changed or removed.").format(
					old.payment_milestone, invoices[old.name].name
				)
			)


def _refuse_leaving_out_what_is_billed(doc):
	method, rows = doc.custom_billing_method, doc.get("payment_milestones")
	reason = None
	if not uses_stages(method) and invoices_of(rows):
		reason = _("A payment stage is already invoiced on this project.")
	elif not uses_claims(method) and has_claims(doc.name):
		reason = _("There is already a claim to the client on this project.")
	elif not uses_claims(method) and any(r.payable == RUNNING for r in rows):
		reason = _("The payment terms have running bills.")
	if reason:
		frappe.throw(_("{0} Choose Stages and claims to keep both.").format(reason))


def _follow_payment_terms(doc, rows, added):
	running = any(r.payable == RUNNING for r in rows)
	if doc.custom_billing_method == STAGES and running:
		doc.custom_billing_method = BOTH
	elif doc.custom_billing_method == CLAIMS and added:
		doc.custom_billing_method = BOTH if running or has_claims(doc.name) else STAGES
