# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): the person's own money screens (prototype SitePettyCashView and
SiteExpensesView). Money follows the person, not the site, so neither screen is per project.

	get_petty_cash            my cash in hand (the same figure as the home's Money card), what I
	                          received and spent, and whether I may request
	list_petty_cash_requests  my petty cash requests, a page at a time, searched and filtered by status;
	                          a disbursed one carries paid_amount (what was paid) beside amount
	get_petty_cash_request    one request, in full, for its record screen
	get_expenses              who I am as a holder, whether I may log, and my default project
	list_my_expenses          my expenses (I am their owner, the beneficiary), a page at a time,
	                          searched and filtered by status
	get_my_expense            one expense, in full (lines, receipts), for its record screen
	search_projects           the projects an expense can be filed against, searched on the server

Lists are a page at a time (utils/field_paging): {rows, has_more, total}. Reading one record and
saving go through the desktop's endpoints (api.petty_cash.get_request / save_request and
api.expense_entry.get_expense / save_expense), so every business rule stays in one place. What the
person may do with a record (edit, cancel, delete, verify) is api.field_records'."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, strip_html

from buildsuite_core.utils import petty_cash as pc
from buildsuite_core.utils.field_paging import get_page, search_term

PETTY = "Petty Cash Request"
EXPENSE = "Expense Entry"
PETTY_STATUSES = ("Requested", "Disbursed", "Cancelled")
# An expense's state, by docstatus: a draft is awaiting verification; finance verifies (submits) it.
EXPENSE_STATUS = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def _money(amount, currency):
	return fmt_money(flt(amount), currency=currency)


def _currency():
	"""The currency the home's Money card shows the balance in, so the two figures read alike."""
	from buildsuite_core.utils.project import default_company

	company = default_company()
	return frappe.get_cached_value("Company", company, "default_currency") if company else None


def _require_read(doctype):
	if not frappe.has_permission(doctype, "read"):
		frappe.throw(_("Not permitted to read {0}.").format(_(doctype)), frappe.PermissionError)


def _holder(user, employee):
	name = frappe.db.get_value("Employee", employee, "employee_name") if employee else None
	return name or frappe.db.get_value("User", user, "full_name")


def _user_name(user):
	return (frappe.db.get_value("User", user, "full_name") or user) if user else None


def _sent_back(doctype, name):
	"""The latest reason the record was sent back with (utils.send_back keeps it as a "Sent back:"
	comment), or None."""
	from buildsuite_core.utils.send_back import PREFIX

	rows = frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": doctype,
			"reference_name": name,
			"comment_type": "Comment",
			"content": ["like", f"{PREFIX}%"],
		},
		fields=["content", "owner", "creation"],
		order_by="creation desc",
		limit_page_length=1,
	)
	if not rows:
		return None
	c = rows[0]
	return {
		"reason": strip_html(c.content or "")[len(PREFIX) :].strip(),
		"by_name": _user_name(c.owner),
		"on": str(c.creation)[:10],
	}


def _paid_on(r):
	"""The day a disbursed request was paid; older records fall back to when it was recorded."""
	if r.status != "Disbursed":
		return None
	if r.disbursement_date:
		return str(r.disbursement_date)
	return str(r.disbursed_on)[:10] if r.disbursed_on else None


@frappe.whitelist()
def get_petty_cash() -> dict:
	"""My petty cash: the balance in hand (api.field._money's figure), received and spent."""
	_require_read(PETTY)
	user = frappe.session.user
	currency = _currency()
	employee = pc.employee_for_user(user)

	balance = received = spent = 0.0
	if employee:
		balance = flt(pc.get_balance_amount_approved(employee))
		company = frappe.db.get_value("Employee", employee, "company")
		row = next(
			(r for r in pc.reconciled_holder_balances(company) if r["employee"] == employee),
			None,
		)
		if row:
			received, spent = flt(row["disbursed"]), flt(row["spent"])

	return {
		"employee": employee,
		"holder": _holder(user, employee),
		# Only an employee holds petty cash (Petty Cash Request.validate refuses anyone else).
		"can_request": bool(employee) and frappe.has_permission(PETTY, "create"),
		"currency": currency,
		"balance": _money(balance, currency),
		"received": _money(received, currency),
		"spent": _money(spent, currency),
		"has_ledger": bool(received or spent),
	}


def _paid_amount(request, currency):
	"""What was paid on a disbursed request, formatted: it can differ from the amount requested.
	None until it is paid. A request disbursed before Amount Paid existed has none, so its amount."""
	if request.status != "Disbursed":
		return None
	return _money(request.paid_amount or request.amount, currency)


@frappe.whitelist()
def list_petty_cash_requests(
	start: int = 0, page_length: int = 20, search: str | None = None, status: str | None = None
) -> dict:
	"""My petty cash requests (I am the requester, the holder), newest first, a page at a time,
	searched by reason or ID and filtered by status (Requested, Disbursed, Cancelled)."""
	_require_read(PETTY)
	currency = _currency()
	filters = {"requested_by": frappe.session.user}
	if status in PETTY_STATUSES:
		filters["status"] = status
	page = get_page(
		PETTY,
		fields=[
			"name",
			"amount",
			"paid_amount",
			"purpose",
			"status",
			"request_date",
			"disbursement_date",
			"disbursed_on",
		],
		filters=filters,
		search=search,
		search_fields=("purpose", "name"),
		order_by="request_date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	page["rows"] = [
		{
			"name": r.name,
			"amount": _money(r.amount, currency),
			"paid_amount": _paid_amount(r, currency),
			"purpose": r.purpose,
			"status": r.status,
			"request_date": str(r.request_date) if r.request_date else None,
			"paid_on": _paid_on(r),
		}
		for r in page["rows"]
	]
	return page


@frappe.whitelist()
def get_petty_cash_request(name: str) -> dict:
	"""One petty cash request, for its record screen: the desktop's own read
	(api.petty_cash.get_request, which checks the read permission), plus the amount formatted, who
	paid it, its attachments and the reason it was sent back, if it was."""
	from buildsuite_core.api.petty_cash import get_request

	data = get_request(name)
	currency = _currency()
	data["amount_value"] = flt(data["amount"])
	data["amount"] = _money(data["amount"], currency)
	data["paid_on"] = _paid_on(frappe._dict(data))
	data["holder"] = _holder(data["requested_by"], pc.employee_for_user(data["requested_by"]))
	data["disbursed_by_name"] = _user_name(data.get("disbursed_by"))
	data["sent_back"] = _sent_back(PETTY, name)
	data["attachments"] = frappe.get_all(
		"File",
		filters={"attached_to_doctype": PETTY, "attached_to_name": name},
		fields=["file_name", "file_url"],
		order_by="creation asc",
	)
	return data


def _project_filters():
	from buildsuite_core.api.field import ACTIVE_PROJECT
	from buildsuite_core.utils.project import company_scope

	filters = {"project_status": ["in", ACTIVE_PROJECT]}
	company = company_scope()
	if company:
		filters["company"] = company
	return filters


def _project_page(search=None, start=0, page_length=20):
	return get_page(
		"Project",
		fields=["name", "project_name", "customer", "company"],
		filters=_project_filters(),
		search=search,
		search_fields=("project_name", "name", "customer"),
		order_by="project_name asc",
		start=start,
		page_length=page_length,
	)


@frappe.whitelist()
def search_projects(search: str | None = None, start: int = 0, page_length: int = 20) -> dict:
	"""The active projects an expense can be filed against (the ones the person sees on the web),
	searched by name, ID or client, a page at a time; each with its company, so the form offers
	that company's expense accounts."""
	if not frappe.has_permission("Project", "read"):
		return {"rows": [], "has_more": False, "total": 0}
	return _project_page(search, start, page_length)


@frappe.whitelist()
def get_expenses() -> dict:
	"""Who logs (the holder), whether they may, and the project the form starts on: theirs when
	they see exactly one active project. Someone who sees many (an admin sees every project)
	picks one, as a default among them would be a guess."""
	_require_read(EXPENSE)
	user = frappe.session.user
	employee = pc.employee_for_user(user)
	default = None
	if frappe.has_permission("Project", "read"):
		first = _project_page(page_length=1)
		if first["total"] == 1:
			p = first["rows"][0]
			default = {"name": p.name, "project_name": p.project_name or p.name, "company": p.company}
	return {
		"employee": employee,
		"holder": _holder(user, employee),
		# A petty cash expense needs a holder: the person's own Employee (save_expense).
		"can_log": bool(employee) and frappe.has_permission(EXPENSE, "create"),
		"currency": _currency(),
		"default_project": default,
	}


def _my_expenses_matching(term, filters):
	"""Names of my expenses (`filters`) matching the search: by ID, project (ID or name), or what
	the person typed, which is on the lines (the header's description is built by the system)."""
	pattern = f"%{term}%"
	projects = frappe.get_list(
		"Project", filters={"project_name": ["like", pattern]}, pluck="name", limit_page_length=200
	)
	or_filters = [["name", "like", pattern], ["project", "like", pattern]]
	if projects:
		or_filters.append(["project", "in", projects])
	names = set(frappe.get_list(EXPENSE, filters=filters, or_filters=or_filters, pluck="name"))
	entry, line = frappe.qb.DocType(EXPENSE), frappe.qb.DocType("Expense Entry Table")
	names.update(
		r[0]
		for r in frappe.qb.from_(line)
		.join(entry)
		.on(entry.name == line.parent)
		.select(line.parent)
		.distinct()
		.where(
			(line.parenttype == EXPENSE)
			& (entry.owner == frappe.session.user)
			& (line.description.like(pattern))
		)
		.run()
	)
	return list(names)


@frappe.whitelist()
def list_my_expenses(
	start: int = 0, page_length: int = 20, search: str | None = None, status: str | None = None
) -> dict:
	"""My expenses (owner = the beneficiary, as the home's "awaiting verification" count reads
	them), newest first, a page at a time, searched by description, ID or project and filtered by
	status (Draft = awaiting verification, Submitted = verified, Cancelled). A draft sent back and
	not edited since says so (`sent_back`)."""
	from buildsuite_core.utils.send_back import held_since_send_back

	_require_read(EXPENSE)
	currency = _currency()
	filters = {"owner": frappe.session.user}
	docstatus = {v: k for k, v in EXPENSE_STATUS.items()}.get(status)
	if docstatus is not None:
		filters["docstatus"] = docstatus
	if search_term(search):
		filters["name"] = ["in", _my_expenses_matching(search_term(search), filters) or [""]]
	page = get_page(
		EXPENSE,
		fields=["name", "date", "project", "total_amount", "docstatus", "description", "modified"],
		filters=filters,
		order_by="date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	entries = page["rows"]
	names = [e.name for e in entries]
	# The line's own description is what the person typed (the header's is built from it).
	first_line = {}
	if names:
		for r in frappe.get_all(
			"Expense Entry Table",
			filters={"parent": ["in", names]},
			fields=["parent", "description"],
			order_by="idx asc",
		):
			first_line.setdefault(r.parent, r.description)
	pids = list({e.project for e in entries if e.project})
	project_names = (
		dict(
			frappe.get_all(
				"Project", filters={"name": ["in", pids]}, fields=["name", "project_name"], as_list=True
			)
		)
		if pids
		else {}
	)
	sent_back = held_since_send_back(EXPENSE, [e for e in entries if e.docstatus == 0])
	page["rows"] = [
		{
			"name": e.name,
			"amount": _money(e.total_amount, currency),
			"description": first_line.get(e.name) or e.description or e.name,
			"date": str(e.date) if e.date else None,
			"project": e.project,
			"project_name": project_names.get(e.project) or e.project,
			"status": EXPENSE_STATUS.get(e.docstatus, "Draft"),
			"sent_back": e.name in sent_back,
		}
		for e in entries
	]
	return page


@frappe.whitelist()
def get_my_expense(name: str) -> dict:
	"""One expense, for its record screen: the desktop's own read (api.expense_entry.get_expense,
	which checks the read permission: lines, receipts, who raised it), plus the amounts formatted,
	the project's name, its state and the reason it was sent back, if it was."""
	from buildsuite_core.api.expense_entry import get_expense

	data = get_expense(name)
	currency = _currency()
	data["total"] = _money(data["total_amount"], currency)
	for r in data["rows"]:
		r["amount_value"] = flt(r["amount"])
		r["amount"] = _money(r["amount"], currency)
	data["project_name"] = (
		frappe.db.get_value("Project", data["project"], "project_name") if data.get("project") else None
	) or data.get("project")
	data["status"] = EXPENSE_STATUS.get(data["docstatus"], "Draft")
	data["sent_back"] = _sent_back(EXPENSE, name) if data["docstatus"] == 0 else None
	# A receipt may be removed by whoever added it or may change the expense, while it is a draft
	# (api.field_documents.remove_file); a legacy per-line receipt (no File) is not removable here.
	from buildsuite_core.api.field_documents import _removable

	may = _removable([])
	for a in data.get("attachments") or []:
		a["can_remove"] = bool(a.get("name")) and may(
			frappe._dict(
				attached_to_doctype=EXPENSE,
				attached_to_name=name,
				owner=frappe.db.get_value("File", a["name"], "owner") if a.get("name") else None,
			)
		)
	return data
