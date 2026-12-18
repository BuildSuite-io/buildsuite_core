# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Real-data backends for the two bespoke Project Finance report views (Receivables & Payables
aged, Financial Position). These mirror what the prototype's mock store returned, so the Vue
views render the prototype layout against live data. Finance is single-company for now, so both
default to the site's default company."""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import flt

from buildsuite_core.permissions.roles import FINANCE_OVERVIEW_ROLES, PM
from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.utils.project import default_company

BUCKETS = ["Current", "0-30", "31-60", "61-90", "90+"]
PNL_ROUTE = "/project-finance/report/pnl"
AGED_ROUTE = "/project-finance/report/aged"
POSITION_ROUTE = "/project-finance/report/position"
CASHBANK_ROUTE = "/project-finance/report/cashbank"
# The Finance Overview panel and the Project Finance workspace's cash tile read the receivables and
# the financial position too: the company-wide money is for the Director, the Accountant and the
# admins only (client decision, 2026-12-16). A role that merely reads invoices, bills or payments
# (QS, Estimator, Procurement Officer, Store Keeper, ...) keeps reading those documents, not these
# totals (FINANCE_OVERVIEW_ROLES). The PM sees the money of their own projects only (client
# decision, 2026-12-18): the Receivables and Payables and Financial Position reports (their
# anchors' roles, report_access) and the Home money tiles narrow to the projects the PM may see.
# Company money with no project (bank, cash, petty cash, advances) is not shown to them.


def reads_finance_overview(user: str | None = None) -> bool:
	"""Whether `user` sees the Finance Overview's company-wide figures."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(FINANCE_OVERVIEW_ROLES & set(frappe.get_roles(user)))


def _reads_finance_overview():
	return reads_finance_overview()


def visible_projects(user: str | None = None) -> list[str]:
	"""The projects `user` may see: the Project list's own rule (their persona's Project
	visibility, permissions/project), as Home and the Purchase Order scope read it."""
	return frappe.get_list("Project", pluck="name", limit_page_length=0, user=user or frappe.session.user)


def finance_scope(user: str | None = None) -> list[str] | None:
	"""Whose money `user` sees: None for the company-wide figures (the Finance Overview's roles),
	the PM's projects for a PM, and no project at all ([]) for anyone else."""
	user = user or frappe.session.user
	if reads_finance_overview(user):
		return None
	if PM in frappe.get_roles(user):
		return visible_projects(user)
	return []


def _report_scope(route: str, message: str) -> list[str] | None:
	"""The scope for a report that feeds the Finance Overview: company-wide for the overview's
	roles, the projects they may see for anyone else who may open the report (the PM), else
	refused."""
	if _reads_finance_overview():
		return None
	if not is_route_permitted(route):
		frappe.throw(message, frappe.PermissionError)
	return visible_projects()


def _bucket(days):
	days = int(days or 0)
	if days <= 0:
		return "Current"
	if days <= 30:
		return "0-30"
	if days <= 60:
		return "31-60"
	if days <= 90:
		return "61-90"
	return "90+"


@frappe.whitelist()
def receivables_and_payables(company: str | None = None):
	"""Aged open receivables (Sales Invoices) and payables (Purchase Invoices), each row bucketed
	by days overdue. Payables carry a supplier/subcontractor kind + any retention withheld.

	Scoped like the Supplier Bills and Payments lists (company_scope): every company while
	multi-company is off, the working company while it is on. A bill follows its project's company,
	so pinning this to the default company dropped the bills of projects under any other company."""
	from buildsuite_core.utils.project import company_scope

	# The Finance Overview's roles see the whole company; anyone else who may open the report (its
	# anchor's roles: the PM) sees the invoices and bills of their own projects only.
	projects = _report_scope(
		AGED_ROUTE, _("You are not permitted to open the Receivables and Payables report.")
	)
	company = company or company_scope()
	if projects is not None and not projects:
		return {"receivables": [], "payables": [], "buckets": BUCKETS, "scope": "projects"}
	# An empty tuple is never sent: `projects` is None (no filter) or non-empty here.
	params = {"company": company, "scoped": int(projects is not None), "projects": tuple(projects or [""])}
	receivables = frappe.db.sql(
		"""SELECT name AS id, customer_name AS party, due_date AS due,
			outstanding_amount AS outstanding, GREATEST(DATEDIFF(CURDATE(), due_date), 0) AS days_overdue
		FROM `tabSales Invoice`
		WHERE docstatus = 1 AND outstanding_amount > 0 AND (%(company)s IS NULL OR company = %(company)s)
			AND (%(scoped)s = 0 OR project IN %(projects)s)
		ORDER BY due_date""",
		params,
		as_dict=True,
	)
	payables = frappe.db.sql(
		"""SELECT pi.name AS id, pi.supplier_name AS party, pi.due_date AS due,
			pi.outstanding_amount AS outstanding, GREATEST(DATEDIFF(CURDATE(), pi.due_date), 0) AS days_overdue,
			IFNULL((SELECT SUM(sb.retention_amount) FROM `tabSubcontractor Bill` sb
				WHERE sb.purchase_invoice = pi.name AND sb.docstatus = 1), 0) AS retention,
			pi.subcontractor_bill AS subcontractor_bill
		FROM `tabPurchase Invoice` pi
		WHERE pi.docstatus = 1 AND pi.outstanding_amount > 0
			AND (%(company)s IS NULL OR pi.company = %(company)s)
			AND (%(scoped)s = 0 OR pi.project IN %(projects)s)
		ORDER BY pi.due_date""",
		params,
		as_dict=True,
	)
	for r in receivables:
		r["bucket"] = _bucket(r["days_overdue"])
		r["due"] = str(r["due"]) if r.get("due") else None
	for r in payables:
		r["bucket"] = _bucket(r["days_overdue"])
		r["due"] = str(r["due"]) if r.get("due") else None
		# A payable is a subcontractor bill when it is a Subcontractor Bill's generated invoice, the
		# same rule as the Bills and Supplier Bills lists. Not the supplier's group: a site whose
		# only (or default) supplier group is "Subcontractor" put ordinary suppliers in it, and
		# their bills then read as subcontractor rows, as if the supplier bills were missing.
		r["kind"] = "subcontractor" if r.pop("subcontractor_bill", None) else "supplier"
	return {
		"receivables": receivables,
		"payables": payables,
		"buckets": BUCKETS,
		"scope": "company" if projects is None else "projects",
	}


def _account_names(company, account_type, contains=None, excludes=None):
	names = frappe.get_all(
		"Account", filters={"company": company, "account_type": account_type, "is_group": 0}, pluck="name"
	)
	if contains:
		names = [n for n in names if contains in n]
	if excludes:
		names = [n for n in names if not any(x in n for x in excludes)]
	return names


def _gl_balance(company, accounts):
	if not accounts:
		return 0.0
	return flt(
		frappe.db.sql(
			"""SELECT IFNULL(SUM(debit - credit), 0) FROM `tabGL Entry`
			WHERE is_cancelled = 0 AND company = %s AND account IN %s""",
			(company, tuple(accounts)),
		)[0][0]
	)


def _petty_split(company):
	"""Petty cash split by holder (the `employee` GL dimension): holders in credit hold cash
	(an asset — "petty cash with holders"), holders who overspent their float are owed the
	excess (a liability — "to reimburse"). Falls back to the net account balance if the holder
	dimension isn't present."""
	accounts = _account_names(company, "Cash", contains="Petty")
	if not accounts:
		return 0.0, 0.0
	if not frappe.db.has_column("GL Entry", "employee"):
		bal = _gl_balance(company, accounts)
		return (bal if bal > 0 else 0.0), (-bal if bal < 0 else 0.0)
	rows = frappe.db.sql(
		"""SELECT IFNULL(SUM(debit - credit), 0) AS bal FROM `tabGL Entry`
		WHERE is_cancelled = 0 AND company = %s AND account IN %s GROUP BY employee""",
		(company, tuple(accounts)),
		as_dict=True,
	)
	held = flt(sum(r.bal for r in rows if r.bal > 0))
	reimburse = flt(sum(-r.bal for r in rows if r.bal < 0))
	return held, reimburse


@frappe.whitelist()
def financial_position(company: str | None = None):
	"""What we have (bank, cash, petty cash out with holders, customers owe) vs what we owe
	(suppliers, subcontractors, retention held), and the net. Balances from the GL and open
	documents. Supplier/customer advances and own-pocket reimbursements aren't broken out yet."""
	# The Finance Overview's roles see the whole company. Anyone else who may open the report (its
	# anchor's roles: the PM) sees what their own projects are owed and owe; the company's own money
	# (bank, cash, petty cash, advances, reimbursements) belongs to no project and reads 0 for them.
	projects = _report_scope(
		POSITION_ROUTE, _("You are not permitted to open the Financial Position report.")
	)
	company = company or default_company()
	scoped = projects is not None
	# An empty tuple is never sent: ("",) matches no project.
	params = {"company": company, "scoped": int(scoped), "projects": tuple(projects or [""])}
	project_cond = " AND (%(scoped)s = 0 OR project IN %(projects)s)"

	def doc_sum(doctype, field):
		return flt(
			frappe.db.sql(
				# field/doctype are server-controlled identifiers (called with hardcoded values);
				# the values are parameterized. Concatenated to avoid an f-string in SQL.
				"SELECT IFNULL(SUM(`"
				+ field
				+ "`), 0) FROM `tab"
				+ doctype
				+ "` WHERE docstatus = 1 AND company = %(company)s"
				+ project_cond,
				params,
			)[0][0]
		)

	customers_owe = doc_sum("Sales Invoice", "outstanding_amount")
	retention = doc_sum("Subcontractor Bill", "retention_amount")
	if scoped:
		bank = cash = petty_out = to_reimburse = advances_paid = advances_received = 0.0
	else:
		bank = _gl_balance(company, _account_names(company, "Bank"))
		cash = _gl_balance(company, _account_names(company, "Cash", excludes=["Petty"]))
		petty_out, to_reimburse = _petty_split(company)

		# Advances = the still-unallocated portion of a party's advance Payment Entries: money we
		# paid suppliers ahead (an asset) / customers paid us ahead (a liability), not yet drawn
		# down against an invoice.
		advances_paid = flt(
			frappe.db.sql(
				"""SELECT IFNULL(SUM(unallocated_amount), 0) FROM `tabPayment Entry`
				WHERE docstatus = 1 AND payment_type = 'Pay' AND party_type = 'Supplier' AND company = %s""",
				(company,),
			)[0][0]
		)
		advances_received = flt(
			frappe.db.sql(
				"""SELECT IFNULL(SUM(unallocated_amount), 0) FROM `tabPayment Entry`
				WHERE docstatus = 1 AND payment_type = 'Receive' AND party_type = 'Customer' AND company = %s""",
				(company,),
			)[0][0]
		)

	# Split open payables into supplier vs subcontractor by where the bill came from (a Subcontractor
	# Bill's generated invoice), the same rule as the Receivables and Payables report. Not the
	# supplier's group: a site that put ordinary suppliers in a "Subcontractor" group read their
	# bills as subcontractor money.
	pay_rows = frappe.db.sql(
		"""SELECT pi.outstanding_amount AS amt, pi.subcontractor_bill AS subcontractor_bill
		FROM `tabPurchase Invoice` pi
		WHERE pi.docstatus = 1 AND pi.company = %(company)s AND pi.outstanding_amount > 0
			AND (%(scoped)s = 0 OR pi.project IN %(projects)s)""",
		params,
		as_dict=True,
	)
	subcontractors = flt(sum(r.amt for r in pay_rows if r.subcontractor_bill))
	suppliers = flt(sum(r.amt for r in pay_rows if not r.subcontractor_bill))

	have = {
		"bank": bank,
		"cash": cash,
		"pettyCashOut": petty_out,
		"customersOwe": customers_owe,
		"advancesPaid": advances_paid,
	}
	owe = {
		"suppliers": suppliers,
		"subcontractors": subcontractors,
		"retention": retention,
		"advancesReceived": advances_received,
		"toReimburse": to_reimburse,
	}
	return {
		"have": have,
		"owe": owe,
		"net": sum(have.values()) - sum(owe.values()),
		"scope": "projects" if scoped else "company",
	}


def _direct_expense_range(company):
	"""lft/rgt of the standard `Direct Expenses` group, used to split expense leaves into
	cost-of-sales (Direct) vs overhead (Indirect) the way ERPNext's P&L does. Returns None
	when the CoA has no such group — then everything falls under Indirect."""
	row = frappe.db.get_value(
		"Account",
		{"company": company, "account_name": "Direct Expenses", "is_group": 1},
		["lft", "rgt"],
		as_dict=True,
	)
	return (row.lft, row.rgt) if row else None


@frappe.whitelist()
def profit_and_loss(
	project: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	company: str | None = None,
):
	"""Our own account-tree Profit & Loss for the Project Finance workspace — computed from the
	posted GL so it's a real P&L, but ours (labels + layout), not the stock ERPNext financial
	statement. Income and expense ledger accounts, scoped to an optional project + period, with
	the ERPNext Direct/Indirect (cost-of-sales vs overhead) split and per-account vouchers for
	drill-down. Single-company (finance seam)."""
	# Whoever may open the report (its anchor's roles): not the PM or the QS.
	if not is_route_permitted(PNL_ROUTE):
		frappe.throw(_("You are not permitted to open the Profit and Loss report."), frappe.PermissionError)
	company = company or default_company()

	conds = "gle.is_cancelled = 0 AND gle.company = %s AND acc.root_type IN ('Income', 'Expense')"
	params = [company]
	if project:
		conds += " AND gle.project = %s"
		params.append(project)
	if from_date:
		conds += " AND gle.posting_date >= %s"
		params.append(from_date)
	if to_date:
		conds += " AND gle.posting_date <= %s"
		params.append(to_date)

	rows = frappe.db.sql(
		"""SELECT gle.account, acc.root_type, acc.lft,
			gle.voucher_type, gle.voucher_no, gle.party, gle.against, gle.posting_date,
			gle.debit, gle.credit
		FROM `tabGL Entry` gle JOIN `tabAccount` acc ON acc.name = gle.account
		WHERE """
		+ conds  # server-built from hardcoded fragments; values are in `params`
		+ """
		ORDER BY gle.posting_date, gle.creation""",
		params,
		as_dict=True,
	)

	drng = _direct_expense_range(company)
	# account -> {root_type, lft, amount, docs[]}. Income is credit-positive, expense debit-positive.
	accounts = {}
	for r in rows:
		income = r.root_type == "Income"
		amt = flt(r.credit - r.debit) if income else flt(r.debit - r.credit)
		a = accounts.setdefault(
			r.account, {"root_type": r.root_type, "lft": r.lft, "amount": 0.0, "docs": []}
		)
		a["amount"] += amt
		who = r.party or r.against or r.voucher_type
		a["docs"].append(
			{
				"label": who,
				"sub": f"{r.voucher_no} · {r.posting_date}",
				"amount": amt,
			}
		)

	def is_direct(meta):
		return bool(drng) and drng[0] <= meta["lft"] <= drng[1]

	def pack(items):
		out = [
			{"name": name, "amount": flt(m["amount"]), "docs": m["docs"]}
			for name, m in items
			if abs(flt(m["amount"])) > 0.005
		]
		return sorted(out, key=lambda x: x["amount"], reverse=True)

	income = pack((n, m) for n, m in accounts.items() if m["root_type"] == "Income")
	direct = pack((n, m) for n, m in accounts.items() if m["root_type"] == "Expense" and is_direct(m))
	indirect = pack((n, m) for n, m in accounts.items() if m["root_type"] == "Expense" and not is_direct(m))

	income_total = flt(sum(a["amount"] for a in income))
	direct_total = flt(sum(a["amount"] for a in direct))
	indirect_total = flt(sum(a["amount"] for a in indirect))
	expense_total = flt(direct_total + indirect_total)
	return {
		"income": income,
		"directExpenses": direct,
		"indirectExpenses": indirect,
		"totals": {
			"income": income_total,
			"direct": direct_total,
			"indirect": indirect_total,
			"expense": expense_total,
			"profit": flt(income_total - expense_total),
		},
	}


def ledger_project_expense(projects, company=None):
	"""Expense booked on the given project(s) in the posted ledger: Expense-account GL entries
	tagged to them, cancelled entries excluded. The one reader behind every project-level
	"actual" (project page tile, project dashboard) so they reconcile with the P&L."""
	projects = [p for p in (projects or []) if p]
	if not projects:
		return 0.0
	company = company or default_company()
	gle, acc = frappe.qb.DocType("GL Entry"), frappe.qb.DocType("Account")
	total = (
		frappe.qb.from_(gle)
		.join(acc)
		.on(acc.name == gle.account)
		.select(Sum(gle.debit - gle.credit))
		.where((gle.is_cancelled == 0) & (gle.company == company))
		.where((acc.root_type == "Expense") & (gle.project.isin(projects)))
	).run()[0][0]
	return flt(total)


@frappe.whitelist()
def project_actual_expense(project: str, company: str | None = None):
	"""Actual expense booked on one project, read from the posted ledger so it reconciles with
	the Project Finance P&L and expense reports. Backs the Actual vs Planned tile on the project
	page. Returns only the aggregate; gated on read access to the Project so site personas
	without ledger rights still see the figure. Single-company (finance seam)."""
	frappe.has_permission("Project", "read", project, throw=True)
	return {"actual": ledger_project_expense([project], company)}


def _cash_bank_accounts(company):
	"""Bank, Cash and Petty Cash accounts a statement can be drawn for (matching the prototype's
	account picker). Petty Cash accounts are Cash accounts with "Petty" in the name; the statement
	runs off raw GL entries, so it handles them the same as any other cash/bank account. Ordered
	Bank first, then by name."""
	return frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
		fields=["name", "account_name", "account_type"],
		order_by="account_type, account_name",
	)


def _check_cash_bank_access():
	"""Whoever may open the Cash & Bank Statement (its anchor's roles). Only the report reads it."""
	if not is_route_permitted(CASHBANK_ROUTE):
		frappe.throw(_("You are not permitted to open the Cash and Bank Statement."), frappe.PermissionError)


@frappe.whitelist()
def cash_bank_accounts(company: str | None = None):
	"""The Bank/Cash accounts the Cash & Bank statement picker offers (single-company seam)."""
	_check_cash_bank_access()
	company = company or default_company()
	return _cash_bank_accounts(company)


@frappe.whitelist()
def cash_bank_statement(
	account: str | None = None,
	from_date: str | None = None,
	to_date: str | None = None,
	company: str | None = None,
):
	"""A running-balance statement for one Bank/Cash account, from its GL. Cash/Bank are asset
	accounts, so a debit is money in and a credit is money out. The opening balance folds in
	everything posted before `from_date` (0 when no period is set — the statement runs from the
	beginning of the ledger), so the running balance is always correct even when rows are
	clipped to a period."""
	_check_cash_bank_access()
	company = company or default_company()
	if not account:
		accts = _cash_bank_accounts(company)
		account = accts[0]["name"] if accts else None
	if not account:
		return {"account": None, "opening": 0, "movements": [], "totalIn": 0, "totalOut": 0, "closing": 0}

	acc = frappe.db.get_value("Account", account, ["name", "account_name", "account_type"], as_dict=True)

	opening = 0.0
	if from_date:
		opening = flt(
			frappe.db.sql(
				"""SELECT IFNULL(SUM(debit - credit), 0) FROM `tabGL Entry`
				WHERE is_cancelled = 0 AND company = %s AND account = %s AND posting_date < %s""",
				(company, account, from_date),
			)[0][0]
		)

	conds = "is_cancelled = 0 AND company = %s AND account = %s"
	params = [company, account]
	if from_date:
		conds += " AND posting_date >= %s"
		params.append(from_date)
	if to_date:
		conds += " AND posting_date <= %s"
		params.append(to_date)
	rows = frappe.db.sql(
		"""SELECT posting_date, voucher_type, voucher_no, against, debit, credit, party_type, party, remarks
		FROM `tabGL Entry` WHERE """
		+ conds  # server-built from hardcoded fragments; values are in `params`
		+ """
		ORDER BY posting_date, creation""",
		params,
		as_dict=True,
	)

	movements = []
	bal = opening
	total_in = total_out = 0.0
	for r in rows:
		money_in = flt(r.debit)
		money_out = flt(r.credit)
		bal += money_in - money_out
		total_in += money_in
		total_out += money_out
		who = r.party or r.against
		movements.append(
			{
				"date": str(r.posting_date),
				"label": f"{r.voucher_type} · {who}" if who else r.voucher_type,
				"ref": r.voucher_no,
				"voucher_type": r.voucher_type,
				"in": money_in,
				"out": money_out,
				"balance": flt(bal),
			}
		)

	return {
		"account": acc,
		"opening": flt(opening),
		"movements": movements,
		"totalIn": flt(total_in),
		"totalOut": flt(total_out),
		"closing": flt(bal),
	}
