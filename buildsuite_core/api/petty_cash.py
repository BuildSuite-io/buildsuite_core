# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted endpoints for the Petty Cash Request — the live part of the Project Finance
workspace. Request → Disburse (posts a Journal Entry) → optionally reverse. Disbursing is
gated to the finance approver roles."""

import frappe
from frappe import _
from frappe.utils import flt

DOCTYPE = "Petty Cash Request"


def _can_disburse():
	from buildsuite_core.permissions.setup import PETTY_CASH_DISBURSE_ROLES

	return bool(set(frappe.get_roles()) & set(PETTY_CASH_DISBURSE_ROLES))


def _read_scope():
	"""The caller's read scope on Petty Cash Request — "all" | "own" | "none" — mirroring
	api.permission.readScope: an if_owner-only read is "own" (sees only their own records), an
	unrestricted read is "all". Self-service holders are "own", so the balances + statement must
	narrow to their own holder."""
	perms = frappe.permissions.get_role_permissions(DOCTYPE, user=frappe.session.user, is_owner=True)
	ifo = perms.get("if_owner") or {}
	return "own" if ifo.get("read") else ("all" if perms.get("read") else "none")


def _serialize(doc):
	comments = frappe.get_all(
		"Comment",
		filters={"reference_doctype": DOCTYPE, "reference_name": doc.name, "comment_type": "Comment"},
		fields=["owner", "creation", "content"],
		order_by="creation asc",
	)
	return {
		"name": doc.name,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None,
		"requested_by": doc.requested_by,
		"request_date": str(doc.request_date) if doc.request_date else None,
		"amount": doc.amount,
		# What was actually paid, and why it differs from the request (set on disburse).
		"paid_amount": doc.get("paid_amount"),
		"amount_change_reason": doc.get("amount_change_reason"),
		"purpose": doc.purpose,
		"status": doc.status,
		"is_direct": bool(doc.is_direct),
		"company": doc.company,
		"paid_from": doc.paid_from,
		"disbursed_by": doc.disbursed_by,
		"disbursed_on": str(doc.disbursed_on) if doc.disbursed_on else None,
		# The day the cash was paid — the disbursement Journal Entry's posting date.
		"disbursement_date": str(doc.disbursement_date) if doc.get("disbursement_date") else None,
		"journal_entry": doc.journal_entry,
		"can_disburse": _can_disburse(),
		"is_mine": doc.requested_by == frappe.session.user,
		# Visual cue: `owner` is the beneficiary (requested_by); `raised_by` is the real entry-maker.
		# When I'm the owner/beneficiary but someone else entered it, it was raised FOR me.
		"owner": doc.owner,
		"raised_by_name": frappe.db.get_value("User", doc.raised_by or doc.owner, "full_name")
		if (doc.raised_by or doc.owner)
		else None,
		"raised_for_me": doc.owner == frappe.session.user
		and bool(doc.raised_by)
		and doc.raised_by != frappe.session.user,
		"activity": [
			{"by": c.owner, "at": str(c.creation), "text": frappe.utils.strip_html(c.content or "").strip()}
			for c in comments
		],
	}


@frappe.whitelist()
def can_disburse():
	return {"can_disburse": _can_disburse()}


@frappe.whitelist()
def get_request(name: str):
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("read")
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def save_request(payload: str):
	"""Create or edit a Requested petty cash request."""
	data = frappe.parse_json(payload)
	name = data.get("name")
	if name and frappe.db.exists(DOCTYPE, name):
		doc = frappe.get_doc(DOCTYPE, name)
		doc.check_permission("write")
		if doc.status != "Requested":
			frappe.throw(_("Only a Requested petty cash request can be edited."))
	else:
		frappe.has_permission(DOCTYPE, "create", throw=True)
		doc = frappe.new_doc(DOCTYPE)

	doc.project = data.get("project")
	doc.amount = flt(data.get("amount"))
	doc.purpose = data.get("purpose")
	if data.get("request_date"):
		doc.request_date = data.get("request_date")
	if data.get("requested_by") and _can_disburse():
		doc.requested_by = data.get("requested_by")  # an approver may raise on behalf of a holder
	# Saved with the person's own permission (create checked above, write on an edit): the request
	# has no child rows or linked records written with it, so nothing needs more than that.
	doc.save()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def disburse(
	name: str,
	paid_from: str,
	disbursement_date: str | None = None,
	reference: str | None = None,
	paid_amount: float | None = None,
	amount_change_reason: str | None = None,
):
	"""Pay out a request from a cash/bank account, posted on the day the cash was paid
	(`disbursement_date`, today when not given), with an optional cheque or transfer number
	(`reference`, the Journal Entry's reference). `paid_amount` is what was actually paid (the
	requested amount when not given); a different amount needs an `amount_change_reason`.
	The desktop and BuildSuite Field both pay here."""
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("read")
	if not _can_disburse():
		frappe.throw(_("You are not authorised to disburse petty cash."), frappe.PermissionError)
	doc.disburse(paid_from, disbursement_date, reference, paid_amount, amount_change_reason)
	return _serialize(doc)


@frappe.whitelist()
def issue_direct(payload: str):
	"""Issue petty-cash float straight to a holder, with no request behind it (S273). Only
	the finance approvers may do this. It creates the Petty Cash Request already marked as a
	direct issue and disburses it in one step — reusing the same account checks + Journal
	Entry posting (Dr Petty Cash / Cr source) as the request→disburse path. No project: the
	float is handed to a person; project-level spend attaches later on the Expense Entry."""
	if not _can_disburse():
		frappe.throw(_("You are not authorised to issue petty cash."), frappe.PermissionError)
	data = frappe.parse_json(payload)
	holder = data.get("requested_by")
	paid_from = data.get("paid_from")
	if not holder:
		frappe.throw(_("Select who is receiving the float."))
	if not paid_from:
		frappe.throw(_("Select the cash/bank account the float comes from."))

	# The day the cash was paid (today unless given). A direct issue has no request before it,
	# so its request date is that day too.
	from buildsuite_core.utils.petty_cash import disbursement_date_for

	paid_on = disbursement_date_for(data.get("disbursement_date"))

	doc = frappe.new_doc(DOCTYPE)
	doc.requested_by = holder  # the holder; company is derived from their Employee in validate
	doc.amount = flt(data.get("amount"))
	doc.purpose = data.get("purpose")
	doc.is_direct = 1
	doc.request_date = paid_on
	doc.flags.ignore_permissions = True
	doc.insert()  # lands as a Requested record for this holder …
	doc.disburse(paid_from, paid_on)  # … then disburse immediately (posts the JE on that day)
	return _serialize(doc)


@frappe.whitelist()
def undisburse(name: str):
	"""Reverse a disbursement (cancel the JE). A request reverts to Requested and goes back
	to the queue; a DIRECT issue has no request to fall back to, so the record is removed
	entirely (the JE is reversed either way)."""
	doc = frappe.get_doc(DOCTYPE, name)
	if not _can_disburse():
		frappe.throw(_("You are not authorised to reverse a disbursement."), frappe.PermissionError)
	is_direct = bool(doc.is_direct)
	doc.cancel_disbursement()
	if is_direct:
		frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)
		return {"deleted": True, "name": name}
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_request(name: str):
	"""Withdraw a Requested request (mark Cancelled)."""
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("write")
	if doc.status != "Requested":
		frappe.throw(_("Only a Requested request can be cancelled."))
	doc.status = "Cancelled"
	doc.flags.ignore_permissions = True
	doc.save()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def delete_request(name: str):
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("delete")
	if doc.status == "Disbursed":
		frappe.throw(_("Reverse the disbursement before deleting."))
	frappe.delete_doc(DOCTYPE, name)
	return {"ok": True}


@frappe.whitelist()
def list_cash_bank_accounts(company: str | None = None):
	"""Bank/Cash ledger accounts to disburse FROM (the funding source) — excluding the Petty
	Cash account itself, since crediting Petty Cash on a disbursement (Dr Petty Cash / Cr Petty
	Cash) would be a no-op. Scoped to the active (default) company unless one is passed; see the
	single-company seam."""
	from buildsuite_core.utils.petty_cash import get_petty_cash_account
	from buildsuite_core.utils.project import default_company

	company = company or default_company()
	filters = {"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]}
	petty = get_petty_cash_account(company)
	if petty:
		filters["name"] = ["!=", petty]
	return frappe.get_all(
		"Account",
		filters=filters,
		fields=["name", "account_type"],
		order_by="account_type, name",
	)


@frappe.whitelist()
def holder_balances(company: str | None = None):
	"""Reconciled per-holder petty-cash position from the GL: disbursed (float in),
	spent (verified expense out) and the net balance in hand. One view over both the
	Petty Cash Request (disburse) and Expense Entry (spend) legs.

	A self-service (if_owner-scoped) holder sees only their own balance — never the whole org's —
	both here (the Balances tab) and in the report's holder picker, which reads this endpoint."""
	from buildsuite_core.utils.petty_cash import employee_for_user, reconciled_holder_balances

	rows = reconciled_holder_balances(company)
	if _read_scope() != "all":
		own = employee_for_user(frappe.session.user)
		rows = [r for r in rows if own and r["employee"] == own]
	return rows


@frappe.whitelist()
def disbursement_prefill(request: str):
	"""What the Desk Journal Entry form needs to prefill a disbursement from a Petty Cash
	Request: the company, amount, the Petty Cash account to debit, and the holder to stamp on
	that leg. Only a Requested request can be disbursed."""
	from buildsuite_core.utils.petty_cash import employee_for_user, resolve_petty_cash_account

	r = frappe.db.get_value(
		"Petty Cash Request",
		request,
		["name", "status", "company", "amount", "requested_by", "purpose"],
		as_dict=True,
	)
	if not r:
		return None
	if r.status != "Requested":
		frappe.throw(
			_("Petty Cash Request {0} is {1} — only a Requested one can be disbursed.").format(
				request, r.status
			)
		)
	return {
		"company": r.company,
		"amount": flt(r.amount),
		"petty_cash_account": resolve_petty_cash_account(r.company),
		"employee": employee_for_user(r.requested_by),
		"remark": f"Petty cash {r.name}: {r.purpose or ''}"[:140],
	}


@frappe.whitelist()
def statement(employee: str):
	"""A holder's personal petty-cash statement: disbursements in + petty-cash expenses
	out, newest first. Cancelled entries are omitted (no balance impact); drafts are
	included so pending spend is visible. Date/project/account/status filtering is left
	to the caller — the whole ledger is returned so the report can filter interactively.
	"""
	if not employee:
		return []

	# Whitelisted: without this any signed-in user could read another holder's statement.
	if not frappe.has_permission("Employee", doc=employee):
		raise frappe.PermissionError

	# A self-service (if_owner-scoped) holder may only read their OWN statement, regardless of any
	# broader Employee read they hold — the report tab is scoped to them.
	if _read_scope() != "all":
		from buildsuite_core.utils.petty_cash import employee_for_user

		if employee != employee_for_user(frappe.session.user):
			raise frappe.PermissionError

	rows = []

	# Disbursements — money into the holder's float. The holder raised the request
	# (requested_by), so resolve the employee's User to find them.
	user_id = frappe.db.get_value("Employee", employee, "user_id")
	if user_id:
		for d in frappe.get_all(
			DOCTYPE,
			filters={"requested_by": user_id, "status": "Disbursed"},
			fields=[
				"name",
				"project",
				"request_date",
				"disbursement_date",
				"disbursed_on",
				"amount",
				"paid_amount",
				"purpose",
			],
		):
			# The day it was paid; older records fall back to when it was recorded, then requested.
			date = (
				(str(d.disbursement_date) if d.disbursement_date else None)
				or (str(d.disbursed_on)[:10] if d.disbursed_on else None)
				or (str(d.request_date) if d.request_date else None)
			)
			rows.append(
				{
					"key": f"d-{d.name}",
					"date": date,
					"kind": "Disbursement",
					"description": d.purpose or d.name,
					"project": d.project,
					"account": None,
					"status": "Disbursed",
					# What was actually paid (the disbursement Journal Entry's amount), which can differ
					# from the amount requested; older requests have no paid_amount.
					"in": flt(d.paid_amount or d.amount),
					"out": 0.0,
					"ref": d.name,
				}
			)

	# Petty-cash expenses — money out of the float (drafts + submitted, never cancelled).
	entries = frappe.get_all(
		"Expense Entry",
		filters={"employee": employee, "paid_from": "Petty Cash", "docstatus": ["<", 2]},
		fields=["name", "date", "project", "total_amount", "docstatus", "description"],
	)
	first = {}
	if entries:
		for r in frappe.get_all(
			"Expense Entry Table",
			filters={"parent": ["in", [e.name for e in entries]]},
			fields=["parent", "expense_account", "description"],
			order_by="idx asc",
		):
			first.setdefault(r.parent, r)

	status_map = {0: "Draft", 1: "Submitted"}
	for e in entries:
		fr = first.get(e.name) or {}
		rows.append(
			{
				"key": f"e-{e.name}",
				"date": str(e.date) if e.date else None,
				"kind": "Expense",
				"description": fr.get("description") or e.description or e.name,
				"project": e.project,
				"account": fr.get("expense_account"),
				"status": status_map.get(e.docstatus, "Draft"),
				"in": 0.0,
				"out": flt(e.total_amount),
				"ref": e.name,
			}
		)

	# Resolve project titles in one query.
	pids = list({r["project"] for r in rows if r["project"]})
	pnames = (
		{
			p.name: p.project_name
			for p in frappe.get_all(
				"Project", filters={"name": ["in", pids]}, fields=["name", "project_name"]
			)
		}
		if pids
		else {}
	)
	for r in rows:
		r["project_name"] = pnames.get(r["project"]) or r["project"]

	rows.sort(key=lambda r: (r["date"] or ""), reverse=True)
	return rows
