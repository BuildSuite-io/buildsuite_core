# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): the person's own money screens (prototype SitePettyCashView and
SiteExpensesView). Money follows the person, not the site, so neither screen is per project.

	get_petty_cash            my cash in hand (the same figure as the home's Money card), what I
	                          received and spent, and whether I may request
	list_petty_cash_requests  my petty cash requests, a page at a time
	get_expenses              who I am as a holder, whether I may log, and my default project
	list_my_expenses          my expenses (I am their owner, the beneficiary), a page at a time
	search_projects           the projects an expense can be filed against, searched on the server

Lists are a page at a time (utils/field_paging): {rows, has_more, total}. Saving goes through
the desktop's endpoints (api.petty_cash.save_request and api.expense_entry.save_expense), so every
business rule stays in one place."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from buildsuite_core.utils import petty_cash as pc
from buildsuite_core.utils.field_paging import get_page

PETTY = "Petty Cash Request"
EXPENSE = "Expense Entry"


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


@frappe.whitelist()
def list_petty_cash_requests(start: int = 0, page_length: int = 20) -> dict:
	"""My petty cash requests (I am the requester, the holder), newest first, a page at a time."""
	_require_read(PETTY)
	currency = _currency()
	page = get_page(
		PETTY,
		fields=["name", "amount", "purpose", "status", "request_date", "disbursement_date", "disbursed_on"],
		filters={"requested_by": frappe.session.user},
		order_by="request_date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	page["rows"] = [
		{
			"name": r.name,
			"amount": _money(r.amount, currency),
			"purpose": r.purpose,
			"status": r.status,
			"request_date": str(r.request_date) if r.request_date else None,
			# The day it was paid; older records fall back to when it was recorded.
			"paid_on": (
				str(r.disbursement_date)
				if r.disbursement_date
				else (str(r.disbursed_on)[:10] if r.disbursed_on else None)
			)
			if r.status == "Disbursed"
			else None,
		}
		for r in page["rows"]
	]
	return page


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


@frappe.whitelist()
def list_my_expenses(start: int = 0, page_length: int = 20) -> dict:
	"""My expenses (owner = the beneficiary, as the home's "awaiting verification" count reads
	them), newest first, a page at a time."""
	_require_read(EXPENSE)
	currency = _currency()
	page = get_page(
		EXPENSE,
		fields=["name", "date", "project", "total_amount", "docstatus", "description"],
		filters={"owner": frappe.session.user},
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
	status = {0: "Draft", 1: "Submitted", 2: "Cancelled"}
	page["rows"] = [
		{
			"name": e.name,
			"amount": _money(e.total_amount, currency),
			"description": first_line.get(e.name) or e.description or e.name,
			"date": str(e.date) if e.date else None,
			"project": e.project,
			"project_name": project_names.get(e.project) or e.project,
			"status": status.get(e.docstatus, "Draft"),
		}
		for e in entries
	]
	return page
