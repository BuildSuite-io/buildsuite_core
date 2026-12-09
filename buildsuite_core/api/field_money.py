# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field): the person's own money screens (prototype SitePettyCashView and
SiteExpensesView). Money follows the person, not the site, so neither screen is per project.

	get_petty_cash   my cash in hand (the same figure as the home's Money card), what I received
	                 and spent, and my petty cash requests
	get_expenses     my expenses (I am their owner, the beneficiary) and what the New expense form
	                 needs: the projects to file against and which one is mine by default

Saving goes through the desktop's endpoints (api.petty_cash.save_request and
api.expense_entry.save_expense), so every business rule stays in one place."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from buildsuite_core.utils import petty_cash as pc

PETTY = "Petty Cash Request"
EXPENSE = "Expense Entry"
# The newest entries are what the phone lists; older ones are in the full app.
MAX_ROWS = 100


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


def _employee_name(employee):
	return frappe.db.get_value("Employee", employee, "employee_name") if employee else None


@frappe.whitelist()
def get_petty_cash() -> dict:
	"""My petty cash: the balance in hand (api.field._money's figure), received and spent, and my
	requests, newest first."""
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

	requests = frappe.get_list(
		PETTY,
		filters={"requested_by": user},
		fields=[
			"name",
			"amount",
			"purpose",
			"status",
			"request_date",
			"disbursement_date",
			"disbursed_on",
		],
		order_by="request_date desc, creation desc",
		limit_page_length=MAX_ROWS,
	)
	return {
		"employee": employee,
		"holder": _employee_name(employee) or frappe.db.get_value("User", user, "full_name"),
		# Only an employee holds petty cash (Petty Cash Request.validate refuses anyone else).
		"can_request": bool(employee) and frappe.has_permission(PETTY, "create"),
		"currency": currency,
		"balance": _money(balance, currency),
		"received": _money(received, currency),
		"spent": _money(spent, currency),
		"has_ledger": bool(received or spent),
		"requests": [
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
			for r in requests
		],
	}


def _project_options():
	"""Active projects an expense can be filed against (the prototype offers every Ongoing or
	Delayed project), with their company so the form can offer that company's expense accounts."""
	from buildsuite_core.api.field import ACTIVE_PROJECT
	from buildsuite_core.utils.project import company_scope

	filters = {"project_status": ["in", ACTIVE_PROJECT]}
	company = company_scope()
	if company:
		filters["company"] = company
	return frappe.get_list(
		"Project",
		filters=filters,
		fields=["name", "project_name", "customer", "company"],
		order_by="project_name asc",
		limit_page_length=500,
	)


@frappe.whitelist()
def get_expenses() -> dict:
	"""My expenses (owner = the beneficiary, as the home's "awaiting verification" count reads
	them), newest first, and what the New expense form needs."""
	from buildsuite_core.api.field import _my_projects

	_require_read(EXPENSE)
	user = frappe.session.user
	currency = _currency()
	employee = pc.employee_for_user(user)

	entries = frappe.get_list(
		EXPENSE,
		filters={"owner": user},
		fields=["name", "date", "project", "total_amount", "docstatus", "description"],
		order_by="date desc, creation desc",
		limit_page_length=MAX_ROWS,
	)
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

	mine = _my_projects(user)
	return {
		"employee": employee,
		"holder": _employee_name(employee) or frappe.db.get_value("User", user, "full_name"),
		# A petty cash expense needs a holder: the person's own Employee (save_expense).
		"can_log": bool(employee) and frappe.has_permission(EXPENSE, "create"),
		"currency": currency,
		"default_project": mine[0].name if mine else None,
		"projects": _project_options(),
		"expenses": [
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
		],
	}
