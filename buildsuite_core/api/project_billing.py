# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A project's Billing tab (prototype S538): how the client is billed, the payment stages and where
each one stands, and invoicing a stage. The claims beside them are api.client_bill. Rules:
utils/project_billing. Every write returns the tab as ``get_project_billing`` does."""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, formatdate, getdate, nowdate

from buildsuite_core.permissions.roles import ACCOUNTANT, LEADERSHIP_ROLES, OVERSIGHT_ROLES, QS
from buildsuite_core.utils import client_claim
from buildsuite_core.utils import project_billing as rules
from buildsuite_core.utils.subcon_manpower import project_scope
from buildsuite_core.utils.won_offer import MILESTONE_FIELDS, copy_terms, milestones_of, terms_left_on_offer

# Who reads what the client pays, and who changes the payment terms (OVERSIGHT_ROLES).
BILLING_ROLES = {*LEADERSHIP_ROLES, QS, ACCOUNTANT}
ROW_FIELDS = (
	"payment_milestone",
	"payable",
	"percentage",
	"client_sign_off",
	"stage_planning",
	"due_date",
)
MAX_MONTHS = 60


def _project(name):
	"""The project, for someone who may see what its client pays."""
	if not BILLING_ROLES & set(frappe.get_roles()):
		frappe.throw(_("You are not permitted to read this project's billing."), frappe.PermissionError)
	doc = frappe.get_doc("Project", name)
	doc.check_permission("read")
	return doc


def _may_change_terms(doc) -> bool:
	return bool(OVERSIGHT_ROLES & set(frappe.get_roles())) and bool(doc.has_permission("write"))


def _may_change_method(doc) -> bool:
	"""Whoever raises the claims and may edit the project."""
	return bool(frappe.has_permission(client_claim.BILL, "create")) and bool(doc.has_permission("write"))


def _project_to_change(name):
	doc = _project(name)
	if not _may_change_terms(doc):
		frappe.throw(_("You are not permitted to change this project's billing."), frappe.PermissionError)
	return doc


def _saved(doc):
	"""Save the payment terms, and bring a draft claim in line with them: the stages' share comes off
	it."""
	total = sum(flt(r.percentage) for r in doc.payment_milestones)
	before = doc.get_doc_before_save() or frappe.get_doc("Project", doc.name)
	if total > 100.001 and total > sum(flt(r.percentage) for r in before.payment_milestones) + 0.001:
		frappe.throw(_("The payment stages would come to {0}% of the contract.").format(f"{flt(total, 2):g}"))
	doc.save()
	_refresh_draft_claims(doc.name)
	return get_project_billing(doc.name)


def _refresh_draft_claims(project):
	for name in frappe.get_all(client_claim.BILL, {"project": project, "status": "Draft"}, pluck="name"):
		bill = frappe.get_doc(client_claim.BILL, name)
		if bill.has_permission("write"):
			bill.save()


def _row(doc, name):
	row = next((r for r in doc.payment_milestones if r.name == name), None)
	if not row:
		frappe.throw(_("Payment stage not found."))
	return row


# --- reads --------------------------------------------------------------------------------------


@frappe.whitelist()
def get_project_billing(project: str):
	"""The contract value and the quotation or tender it comes from, how the project is billed, its
	payment stages with where each one stands, the terms still on that offer ("Not now" when the
	project was made), and what the person may do."""
	doc = _project(project)
	left = terms_left_on_offer(doc)
	invoices = rules.invoices_of(doc.payment_milestones)
	amounts = rules.amounts_of(doc, invoices)
	stages = rules.stages_of(project)
	names = _project_names({s.project for s in stages})
	rows = []
	for row in doc.payment_milestones:
		invoice = invoices.get(row.name)
		stage = rules.stage_for(row, stages, project)
		due = rules.due_on(row, doc.expected_start_date)
		rows.append(
			{
				**{f: row.get(f) for f in (*MILESTONE_FIELDS, "due_date", "signed_off_on")},
				"name": row.name,
				"amount": amounts[row.name],
				"due_on": due,
				"stage_planning": stage.name if stage else None,
				"stage_label": _stage_label(stage, project, names) if stage else row.stage,
				"stage_pct": round(flt(stage.mean_progress)) if stage and stage.task_count else None,
				"state": rules.state_of(row, stage, due, invoice),
				"invoice": invoice.name if invoice else None,
			}
		)
	method = rules.method_of(doc)
	return {
		"contract_value": flt(doc.contract_value),
		"offer_type": doc.custom_contract_document_type,
		"offer": doc.custom_contract_document,
		"method": method,
		"uses_stages": rules.uses_stages(method),
		"uses_claims": rules.uses_claims(method),
		"split": rules.split(doc, amounts),
		"claimed": rules.claimed_so_far(project),
		# The claims panel covers sub-projects, so theirs keep it in view.
		"claims_on_project": bool(
			frappe.db.exists(client_claim.BILL, {"project": ("in", project_scope(project))})
		),
		"overlap": _overlap(doc, method),
		"milestones": rows,
		"stages": [{"value": s.name, "label": _stage_label(s, project, names)} for s in stages],
		"start_date": doc.expected_start_date,
		"project_category": doc.get("project_category"),
		"terms_to_add": milestones_of(left) if left else [],
		"can": {
			"change_method": _may_change_method(doc),
			"change_terms": _may_change_terms(doc),
			"invoice": bool(frappe.has_permission("Sales Invoice", "create")) and rules.uses_stages(method),
		},
	}


def _project_names(projects) -> dict:
	return dict(
		frappe.get_all(
			"Project",
			filters={"name": ("in", list(projects) or [""])},
			fields=["name", "project_name"],
			as_list=1,
		)
	)


def _stage_label(stage, project, names) -> str:
	if stage.project == project:
		return stage.stage_name
	return f"{names.get(stage.project)} · {stage.stage_name}"


def _overlap(doc, method) -> list:
	"""The parent and sub-projects billed another way. Right when a block has its own contract, a
	double bill when it has not. Nothing here can tell which, so the tab names them."""
	if not method:
		return []
	out = []
	for other in frappe.get_list(
		"Project",
		or_filters=[["name", "=", doc.get("parent_project") or ""], ["parent_project", "=", doc.name]],
		fields=["name", "project_name"],
		limit_page_length=200,
	):
		theirs = rules.method_of(frappe.get_doc("Project", other.name))
		if theirs and (
			(rules.uses_stages(method) and rules.uses_claims(theirs))
			or (rules.uses_claims(method) and rules.uses_stages(theirs))
		):
			out.append({**other, "method": theirs})
	return out


# --- how it is billed -----------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def set_billing_method(project: str, method: str):
	"""Change how the project is billed. The project's own check refuses a method that leaves out what
	is already billed."""
	doc = _project(project)
	if not _may_change_method(doc):
		frappe.throw(_("You are not permitted to change how this project is billed."), frappe.PermissionError)
	if method not in rules.METHODS:
		frappe.throw(_("Pick how the project is billed."))
	doc.custom_billing_method = method
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def set_contract_value(project: str, contract_value: float):
	"""The agreed price before tax. Payment stages not invoiced yet follow it."""
	doc = _project_to_change(project)
	if flt(contract_value) < 0:
		frappe.throw(_("The contract value cannot be less than zero."))
	doc.contract_value = flt(contract_value, 2)
	return _saved(doc)


# --- the payment stages ---------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def add_offer_terms_to_project(project: str):
	"""Bring in the payment terms that were left on the won offer. The contract value already is the
	offer's price, so it does not change."""
	doc = _project_to_change(project)
	offer = terms_left_on_offer(doc)
	if not offer:
		frappe.throw(_("There are no payment terms left to add."))
	copy_terms(doc, offer)
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def load_payment_template(project: str, template: str):
	"""Start the payment stages from a payment terms template."""
	doc = _project_to_change(project)
	if doc.payment_milestones:
		frappe.throw(_("This project already has payment stages."))
	source = frappe.get_doc("BuildSuite Payment Term Template", template)
	source.check_permission("read")
	doc.payment_term_template = source.name
	for row in source.milestones:
		doc.append("payment_milestones", {f: row.get(f) for f in MILESTONE_FIELDS})
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def save_payment_stage(project: str, values: str | dict, name: str | None = None):
	"""Add a payment stage, or change one that is not invoiced: ``payment_milestone``, ``payable``,
	``percentage``, ``client_sign_off``, and its ``stage_planning`` or ``due_date``."""
	doc = _project_to_change(project)
	values = {k: v for k, v in frappe.parse_json(values).items() if k in ROW_FIELDS}
	row = _row(doc, name) if name else doc.append("payment_milestones", {})
	if name and rules.invoices_of([row]):
		frappe.throw(_("This payment stage is already invoiced."))
	row.update({k: (v if v != "" else None) for k, v in values.items()})
	row.payment_milestone = (row.payment_milestone or "").strip()
	if not row.payment_milestone:
		frappe.throw(_("Give the payment stage a name."))
	if not 0 < flt(row.percentage) <= 100:
		frappe.throw(_("Give the payment stage a share of the contract."))
	if row.stage_planning:
		if row.stage_planning not in {s.name for s in rules.stages_of(project)}:
			frappe.throw(_("Pick a stage of this project."))
		row.stage = frappe.db.get_value("Stage Planning", row.stage_planning, "stage_name")
	if row.due_date:
		row.days_after_project_start = None
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def add_monthly_stages(
	project: str,
	payment_milestone: str,
	first_date: str,
	months: int,
	percentage: float,
	client_sign_off: bool | int = False,
):
	"""A bill that repeats every month (maintenance, a consultancy fee): one dated payment stage a
	month, sharing ``percentage`` of the contract equally."""
	doc = _project_to_change(project)
	title, months, total = (payment_milestone or "").strip(), cint(months), flt(percentage)
	if not title:
		frappe.throw(_("Give the payment stage a name."))
	if not first_date:
		frappe.throw(_("Give the date of the first bill."))
	if not 2 <= months <= MAX_MONTHS:
		frappe.throw(_("Repeat it for 2 to {0} months.").format(MAX_MONTHS))
	left = flt(100 - sum(flt(r.percentage) for r in doc.payment_milestones), 6)
	if left <= 0:
		frappe.throw(_("The payment stages already cover the whole contract. Remove or lower one first."))
	if total <= 0 or total > left + 0.001:
		frappe.throw(
			_("Give a share of the contract, up to the {0}% that has no payment stage yet.").format(
				f"{flt(left, 2):g}"
			)
		)
	each = flt(total / months, 6)
	for i in range(months):
		due = getdate(add_months(getdate(first_date), i))
		doc.append(
			"payment_milestones",
			{
				"payment_milestone": f"{title} · {formatdate(due, 'MMM yyyy')}",
				"payable": "On a date",
				"due_date": due,
				"percentage": each if i < months - 1 else flt(total - each * (months - 1), 6),
				"client_sign_off": cint(client_sign_off),
			},
		)
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def remove_payment_stage(project: str, name: str):
	"""Take a payment stage off the project; one already invoiced stays."""
	doc = _project_to_change(project)
	doc.remove(_row(doc, name))
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def sign_off_payment_stage(project: str, name: str, signed_off: bool | int = True):
	"""The client has signed the stage off, so it can be invoiced; or undo that."""
	doc = _project_to_change(project)
	row = _row(doc, name)
	if not row.client_sign_off:
		frappe.throw(_("This payment stage does not need the client's sign-off."))
	if rules.invoices_of([row]):
		frappe.throw(_("This payment stage is already invoiced."))
	row.signed_off_on = nowdate() if cint(signed_off) else None
	row.signed_off_by = frappe.session.user if cint(signed_off) else None
	return _saved(doc)


@frappe.whitelist(methods=["POST"])
def invoice_payment_stage(project: str, name: str):
	"""A DRAFT Sales Invoice for a payment stage that is ready to bill. Accounts checks and submits it
	as usual. Returns ``{invoice}``."""
	from buildsuite_core.api.invoice import save_invoice

	if not frappe.has_permission("Sales Invoice", "create"):
		frappe.throw(_("You are not permitted to raise invoices."), frappe.PermissionError)
	doc = _project(project)
	# One invoice per payment stage, also when two people press the button together.
	frappe.db.get_value("Project", project, "name", for_update=True)
	row = _row(doc, name)
	if not rules.uses_stages(rules.method_of(doc)):
		frappe.throw(_("This project is billed by progress claims. Change how it is billed first."))
	invoices = rules.invoices_of(doc.payment_milestones)
	if name in invoices:
		frappe.throw(_("Invoice {0} is already raised for this payment stage.").format(invoices[name].name))
	stage = rules.stage_for(row, rules.stages_of(project), project)
	state = rules.state_of(row, stage, rules.due_on(row, doc.expected_start_date), None)
	if state != "Ready to Bill":
		frappe.throw(_("Only a payment stage that is ready to bill can be invoiced."))
	amount = rules.amounts_of(doc, invoices)[name]
	if amount <= 0:
		frappe.throw(_("Set the contract value first: this payment stage comes to nothing."))
	if not doc.customer:
		frappe.throw(_("Set the client on the project first: the invoice needs a customer."))
	invoice = save_invoice(
		frappe.as_json(
			{
				"customer": doc.customer,
				"project": project,
				"date": nowdate(),
				"due_date": add_days(nowdate(), 30),
				"items": [
					{"description": f"{row.payment_milestone} ({doc.project_name})", "qty": 1, "rate": amount}
				],
				"taxes_and_charges": frappe.db.get_value(
					"Sales Taxes and Charges Template",
					{"company": doc.company, "is_default": 1, "disabled": 0},
				),
			}
		)
	)["name"]
	frappe.db.set_value("Sales Invoice", invoice, "custom_payment_milestone", name, update_modified=False)
	return {"invoice": invoice}
