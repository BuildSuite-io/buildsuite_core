# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Site labour in the accounts: what attendance and timesheets cost, booked to the project, once.

A submitted Field Attendance sheet or Timesheet writes the labour registers (utils.labour_cost), which
the BOQ Actual reads. The project P&L reads the ledger, and nothing posted there. A project with "Book
Labour Cost" on posts it, with a Labour Cost Booking made weekly or monthly:

	daily-wage worker    Dr Site Labour Cost (project)   Cr Labour Payable (project, worker)
	Salaried worker      Dr Site Labour Cost (project)   Cr Salary Allocated to Projects (no project)

Daily wages are owed until they are paid. The payment (an Expense Entry of type Wages) clears Labour
Payable and is never a cost. A Salaried worker is paid by payroll, which books the whole salary as an
expense with NO project; the credit moves the worked part to the project, so the company's total is
still one salary.

Kept to once:
	a register row     is in one submitted booking only (unbooked_rows leaves out the ones that are)
	booked attendance  can't be cancelled until its booking is (validate_attendance_cancel)
	wages              a labour account is refused on an ordinary expense, Journal Entry or bill of such a
	                   project (check_labour_accounts), unless finance gives a reason: a casual worker who
	                   is not in attendance, or work done before the project's start date
	the BOQ Actual     reads the registers, so nothing posted here carries a cost code

Subcontractor labour is not here: the subcontractor's bill books it.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from buildsuite_core.permissions.roles import UNRESTRICTED_EXPENSE_ROLES
from buildsuite_core.utils.labour_cost import LABOUR, OVERTIME, cost_of, labour_cost_rows

SETTINGS = "BuildSuite Core Settings"
SETTINGS_FIELD = "book_labour_cost"
SETTINGS_ACCOUNTS = "labour_expense_accounts"
PROJECT_FIELD = "custom_book_labour_cost"
START_FIELD = "custom_labour_booking_from"
REASON_FIELD = "custom_labour_reason"  # Journal Entry and Purchase Invoice

BOOKING = "Labour Cost Booking"
BOOKING_ROW = "Labour Cost Booking Row"
EXPENSE = "Expense Entry"
WAGES = "Wages"

COST_ACCOUNT = "Site Labour Cost"
PAYABLE_ACCOUNT = "Labour Payable"
SALARY_ACCOUNT = "Salary Allocated to Projects"

# Employee.custom_labour_wage_type, a field of buildsuite_hr. Without that app every worker is daily.
WAGE_TYPE_FIELD = "custom_labour_wage_type"
SALARIED = "Salaried"


# --------------------------------------------------------------------------- #
# The switch
# --------------------------------------------------------------------------- #
def site_default() -> bool:
	"""Whether a new project books labour cost."""
	return bool(cint(frappe.get_cached_doc(SETTINGS).get(SETTINGS_FIELD)))


def project_booking(project: str | None) -> frappe._dict:
	"""{on, start}. `start`: work before this date is not booked here; None = all of it."""
	# has_field: a site mid-upgrade, before the custom fields sync.
	if not project or not frappe.get_meta("Project").has_field(PROJECT_FIELD):
		return frappe._dict(on=False, start=None)
	on, start = frappe.db.get_value("Project", project, [PROJECT_FIELD, START_FIELD]) or (0, None)
	return frappe._dict(on=bool(cint(on)), start=getdate(start) if start else None)


def books_labour(project: str | None) -> bool:
	return project_booking(project).on


def set_on_insert(doc, method=None):
	"""before_insert for Project: on when the site setting is, or when its parent project's is."""
	if not cint(doc.get(PROJECT_FIELD)) and (site_default() or books_labour(doc.get("parent_project"))):
		doc.set(PROJECT_FIELD, 1)


def validate_change(doc, method=None):
	"""validate for Project: who may switch it on a running project, and when it can't be changed."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	if not before:
		return
	was, now = cint(before.get(PROJECT_FIELD)), cint(doc.get(PROJECT_FIELD))
	if now and not was and not doc.get(START_FIELD):
		doc.set(START_FIELD, today())  # never silently the whole history: wages paid for it are booked
	was_from, now_from = before.get(START_FIELD), doc.get(START_FIELD)
	moved = (getdate(was_from) if was_from else None) != (getdate(now_from) if now_from else None)
	if was == now and not moved:
		return

	from buildsuite_core.utils.full_day import can_edit_project_full_day

	if not can_edit_project_full_day(doc):
		frappe.throw(
			_(
				"Only a System Manager, a BuildSuite Administrator or this project's Project Manager can change how its labour cost is booked."
			),
			frappe.PermissionError,
		)
	booked = frappe.db.get_value(BOOKING, {"project": doc.name, "docstatus": 1})
	if booked:
		frappe.throw(
			_(
				"Labour cost is already booked for this project ({0}). Cancel its bookings before changing this."
			).format(booked)
		)


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #
def cost_account(company: str) -> str:
	"""Under Direct Expenses: a worker on site is a direct cost of the job."""
	from buildsuite_core.utils.subcontract_billing import _ensure_account, direct_expenses_hint

	return _ensure_account(company, COST_ACCOUNT, "Expense", "Expense Account", direct_expenses_hint(company))


def payable_account(company: str) -> str:
	"""What daily-wage workers have earned and not been paid. Made with no account type, like Retention
	Payable: the worker is on the `employee` dimension, not a party."""
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	return _ensure_account(company, PAYABLE_ACCOUNT, "Liability", "", "Current Liabilities")


def salary_account(company: str) -> str:
	"""Runs in credit, against the salary expense payroll books."""
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	return _ensure_account(company, SALARY_ACCOUNT, "Expense", "Expense Account", "Indirect Expenses")


def payable_line(account: str, employee: str) -> dict:
	"""The worker on a Labour Payable line: the `employee` dimension, and the party too where the site's
	own account of that name has the type Payable, which ERPNext refuses without one."""
	line = {"account": account, "employee": employee}
	if frappe.get_cached_value("Account", account, "account_type") == "Payable":
		line.update({"party_type": "Employee", "party": employee})
	return line


# --------------------------------------------------------------------------- #
# What is still to book, and what is still to pay
# --------------------------------------------------------------------------- #
def salaried_workers(employees) -> set:
	employees = [e for e in set(employees or []) if e]
	if not employees or not frappe.get_meta("Employee").has_field(WAGE_TYPE_FIELD):
		return set()
	return set(
		frappe.get_all(
			"Employee", filters={"name": ["in", employees], WAGE_TYPE_FIELD: SALARIED}, pluck="name"
		)
	)


def booked_registers(names) -> dict:
	"""{register row: the submitted booking it is in}, for these Labour / Overtime register rows."""
	names = list(set(names or []))
	if not names:
		return {}
	row, booking = frappe.qb.DocType(BOOKING_ROW), frappe.qb.DocType(BOOKING)
	return dict(
		frappe.qb.from_(row)
		.join(booking)
		.on(booking.name == row.parent)
		.select(row.register, row.parent)
		.where((booking.docstatus == 1) & row.register.isin(names))
		.run()
	)


def unbooked_rows(project: str, to_date=None) -> tuple[list, list]:
	"""(rows to book, names of workers whose day came to nothing because they have no wage), for a
	project's labour from its start date up to `to_date`. Attendance that came in late for a period
	already booked is in the next booking."""
	start = project_booking(project).start
	filters = {"project": project}
	if start:
		filters["from"] = start
	if to_date:
		filters["to"] = to_date
	rows = labour_cost_rows(filters)
	booked = booked_registers([r["name"] for r in rows])
	rows = [r for r in rows if r["name"] not in booked]
	no_wage = sorted(
		{r["employee_name"] for r in rows if not cost_of(r) and (r["regular_hours"] or r["ot_hours"])}
	)
	rows = [r for r in rows if cost_of(r)]
	salaried = salaried_workers([r["employee"] for r in rows])
	for r in rows:
		r["amount"] = flt(cost_of(r), 2)
		r["salaried"] = 1 if r["employee"] in salaried else 0
	return rows, no_wage


def wages_due(project: str, exclude_entry: str | None = None) -> list:
	"""What each daily-wage worker is still owed on a project: [{employee, employee_name, earned, paid,
	in_draft, due}]. Earned counts labour not booked yet, so wages can be paid before the booking is
	made; the payment is then an advance that the booking clears. `in_draft`: wage payments waiting for
	approval, already taken off `due`. A negative `due` was paid ahead."""
	company = frappe.db.get_value("Project", project, "company")
	out: dict[str, frappe._dict] = {}

	def worker(employee):
		return out.setdefault(employee, frappe._dict(employee=employee, earned=0.0, paid=0.0, in_draft=0.0))

	gle = frappe.qb.DocType("GL Entry")
	for employee, debit, credit in (
		frappe.qb.from_(gle)
		.select(gle.employee, gle.debit, gle.credit)
		.where((gle.account == payable_account(company)) & (gle.project == project) & (gle.is_cancelled == 0))
		.run()
	):
		if employee:
			worker(employee).earned += flt(credit)
			worker(employee).paid += flt(debit)
	for r in unbooked_rows(project)[0]:
		if not r["salaried"]:
			worker(r["employee"]).earned += r["amount"]

	entry, line = frappe.qb.DocType(EXPENSE), frappe.qb.DocType("Expense Entry Table")
	drafts = (
		frappe.qb.from_(line)
		.join(entry)
		.on(entry.name == line.parent)
		.select(line.employee, line.amount)
		.where((entry.docstatus == 0) & (entry.entry_type == WAGES) & (entry.project == project))
	)
	if exclude_entry:
		drafts = drafts.where(entry.name != exclude_entry)
	for employee, amount in drafts.run():
		if employee:
			worker(employee).in_draft += flt(amount)

	names = dict(
		frappe.get_all(
			"Employee",
			filters={"name": ["in", list(out) or [""]]},
			fields=["name", "employee_name"],
			as_list=True,
		)
	)
	for r in out.values():
		r.employee_name = names.get(r.employee) or r.employee
		r.due = flt(r.earned - r.paid - r.in_draft, 2)
	return sorted(out.values(), key=lambda r: r.employee_name)


# --------------------------------------------------------------------------- #
# Attendance that is booked stays as it is
# --------------------------------------------------------------------------- #
def validate_attendance_cancel(doc, method=None):
	"""before_cancel for Field Attendance, Timesheet and the two registers. On the sheet itself and not
	only its registers: a large sheet cancels those in a background job, too late to refuse."""
	if doc.doctype in (LABOUR, OVERTIME):
		names = [doc.name]
	else:
		link = "timesheet" if doc.doctype == "Timesheet" else "field_attendance"
		names = [
			name
			for register in (LABOUR, OVERTIME)
			for name in frappe.get_all(register, filters={link: doc.name, "docstatus": 1}, pluck="name")
		]
	booked = booked_registers(names)
	if booked:
		frappe.throw(
			_("The labour cost of {0} is booked in {1}. Cancel that booking first.").format(
				doc.name, ", ".join(sorted(set(booked.values())))
			),
			title=_("Labour cost already booked"),
		)


# --------------------------------------------------------------------------- #
# Wages are not entered as a cost
# --------------------------------------------------------------------------- #
def labour_accounts() -> set:
	"""The accounts a labour expense goes to: the ones listed in BuildSuite Core Settings, and every
	company's Site Labour Cost."""
	listed = {r.account for r in frappe.get_cached_doc(SETTINGS).get(SETTINGS_ACCOUNTS) or []}
	return listed | set(frappe.get_all("Account", filters={"account_name": COST_ACCOUNT}, pluck="name"))


def check_labour_accounts(lines, date, reason: str | None = None):
	"""Refuse a labour account on a project that books labour from attendance. `lines`: (row number,
	account, project). Work before the project's start date is not booked from attendance, so an expense
	dated before it passes. With a `reason`, finance may book it."""
	accounts = None
	for idx, account, project in lines:
		booking = project_booking(project)
		if not booking.on or (booking.start and date and getdate(date) < booking.start):
			continue
		if accounts is None:
			accounts = labour_accounts()
		if account not in accounts:
			continue
		if (reason or "").strip():
			if UNRESTRICTED_EXPENSE_ROLES & set(frappe.get_roles()):
				continue
			frappe.throw(
				_("Row #{0}: only finance can book labour to {1} directly.").format(idx, project),
				frappe.PermissionError,
			)
		frappe.throw(
			_(
				"Row #{0}: labour on {1} is booked from attendance and timesheets, so {2} would count it twice. To pay workers, use an Expense Entry of type Wages. For a worker who is not in attendance, or work before the project's start date, finance can give a reason."
			).format(idx, frappe.bold(project), frappe.bold(account)),
			title=_("Labour is booked from attendance"),
		)


def validate_journal_entry(doc, method=None):
	"""validate for Journal Entry. The entries this module and an Expense Entry make are checked where
	they are made; a reversal undoes an entry that was."""
	if doc.flags.labour_checked or doc.get("reversal_of"):
		return
	check_labour_accounts(
		[(r.idx, r.account, r.project) for r in doc.accounts if flt(r.debit_in_account_currency) > 0],
		doc.posting_date,
		doc.get(REASON_FIELD),
	)


def validate_purchase_invoice(doc, method=None):
	"""validate for Purchase Invoice. A debit note only takes cost off."""
	if doc.get("is_return"):
		return
	check_labour_accounts(
		[(r.idx, r.expense_account, r.project or doc.project) for r in doc.items],
		doc.posting_date,
		doc.get(REASON_FIELD),
	)


def validate_expense_entry(doc):
	"""Expense Entry.validate. Type Wages: pays daily-wage workers what attendance says they earned, so
	every row is a worker and posts to Labour Payable with no cost code. Otherwise: no labour account."""
	if doc.get("entry_type") != WAGES:
		check_labour_accounts(
			[(r.idx, r.expense_account, r.project or doc.project) for r in doc.expense_entry_table],
			doc.date,
			doc.get("labour_reason"),
		)
		return

	if not books_labour(doc.project):
		frappe.throw(
			_(
				"{0} does not book labour from attendance, so its wages are an ordinary expense. Turn on Book Labour Cost on the project first."
			).format(frappe.bold(doc.project))
		)
	doc.labour_reason = None
	salaried = salaried_workers([r.employee for r in doc.expense_entry_table])
	account = payable_account(doc.company)
	for idx, row in enumerate(doc.expense_entry_table, start=1):
		if not row.employee:
			frappe.throw(_("Row #{0}: pick the worker who is paid.").format(idx))
		if row.employee in salaried:
			frappe.throw(
				_("Row #{0}: {1} is Salaried and is paid through payroll.").format(
					idx, row.employee_name or row.employee
				)
			)
		if row.project and row.project != doc.project:
			frappe.throw(_("Row #{0}: wages are paid for one project at a time.").format(idx))
		row.project = doc.project
		row.expense_account = account
		row.cost_code_type = row.cost_code_group = row.cost_code_item = row.cost_code_label = None
	_warn_paid_ahead(doc)


def _warn_paid_ahead(doc):
	"""An advance is allowed, so this only says so, and only to finance: what a worker earns is not
	shown to everyone who can raise an expense."""
	if not UNRESTRICTED_EXPENSE_ROLES & set(frappe.get_roles()):
		return
	due = {r.employee: r.due for r in wages_due(doc.project, exclude_entry=doc.name)}
	paying: dict[str, float] = {}
	for row in doc.expense_entry_table:
		paying[row.employee] = paying.get(row.employee, 0) + flt(row.amount)
	ahead = [e for e, amount in paying.items() if amount > max(due.get(e, 0), 0) + 0.005]
	if ahead:
		names = frappe.get_all("Employee", filters={"name": ["in", ahead]}, pluck="employee_name")
		frappe.msgprint(
			_("Paid more than attendance says is owed, so the rest is an advance: {0}").format(
				", ".join(sorted(names))
			),
			indicator="orange",
			alert=True,
		)
