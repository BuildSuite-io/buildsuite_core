# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Bank & Cash Accounts setting (S229) — the master of finance accounts that surface
across Project Finance (Overview card, disburse / receive / pay modals, Cash & Bank
statement). Backed by ERPNext `Account` (account_type Bank / Cash, company-scoped);
the designated Petty Cash account is surfaced as its own type.

The opening balance is posted to the ledger: saving it posts an Opening Journal Entry (Dr the
account / Cr the company's Temporary Opening account, as ERPNext's own opening entries do), and
changing it replaces that entry. So the current balance is the account's GL balance, the same
figure the ERPNext Balance Sheet shows. Only the opening balance is editable here.
Single-company for now — routes via default_company(). See the single-company seam."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from buildsuite_core.utils.petty_cash import get_petty_cash_account
from buildsuite_core.utils.project import default_company

# Roles allowed to manage the finance-account master (mirrors the admin-only setting tile).
_MANAGE_ROLES = {
	"System Manager",
	"BuildSuite Administrator",
	"BuildSuite Director",
	"BuildSuite Accountant",
}
# type -> (root_type, account_type, parent group hint) for creating a new ledger account.
_TYPE_MAP = {
	"Bank": ("Asset", "Bank", "Bank Accounts"),
	"Cash": ("Asset", "Cash", "Cash In Hand"),
	"Petty Cash": ("Asset", "Cash", "Cash In Hand"),
}


def _can_manage():
	return bool(_MANAGE_ROLES & set(frappe.get_roles()))


def _guard():
	if not _can_manage():
		frappe.throw(_("You don't have permission to manage finance accounts."), frappe.PermissionError)


def _ledger_balance(account, company):
	from erpnext.accounts.utils import get_balance_on

	return flt(get_balance_on(account=account, company=company))


def _serialize(acc, petty, company):
	"""Shape one Account row for the setting (opening balance + current ledger balance)."""
	opening = flt(acc.bs_opening_balance)
	acc_type = "Petty Cash" if acc.name == petty else acc.account_type
	entry = _posted_opening(acc.get("bs_opening_entry"))
	balance = _ledger_balance(acc.name, company)
	return {
		"id": acc.name,
		"name": acc.account_name,
		"type": acc_type,
		"account_no": acc.account_number or "",
		"opening_balance": opening,
		"opening_date": str(entry.posting_date) if entry else str(default_opening_date(acc.name, company)),
		"opening_entry": entry.name if entry else None,
		# An opening entered before it was posted (patch add_opening_balance_journal_entries could not
		# post it) is still counted, and flagged so the admin can save it again to post it.
		"opening_posted": bool(entry) or not opening,
		"current_balance": balance if entry else opening + balance,
	}


def _posted_opening(name):
	"""The account's submitted Opening Journal Entry, or None."""
	if not name:
		return None
	return frappe.db.get_value(
		"Journal Entry", {"name": name, "docstatus": 1}, ["name", "posting_date"], as_dict=True
	)


def default_opening_date(account, company):
	"""The day an opening balance is posted on: the start of the current fiscal year, or the
	account's first movement when that is earlier, so the opening comes before every movement."""
	from erpnext.accounts.utils import FiscalYearError, get_fiscal_year

	try:
		day = getdate(get_fiscal_year(nowdate(), company=company)[1])
	except FiscalYearError:
		frappe.clear_last_message()
		day = getdate(nowdate())
	opening_entry = frappe.db.get_value("Account", account, "bs_opening_entry") if account else None
	first = frappe.get_all(
		"GL Entry",
		filters={
			"account": account,
			"is_cancelled": 0,
			"voucher_no": ["!=", opening_entry or ""],
		},
		fields=["posting_date"],
		order_by="posting_date asc",
		limit=1,
	)
	if first and getdate(first[0].posting_date) < day:
		day = getdate(first[0].posting_date)
	return day


def _temporary_opening_account(company):
	"""The company's Temporary Opening account (ERPNext's offset for opening entries)."""
	account = frappe.db.get_value(
		"Account", {"company": company, "account_type": "Temporary", "is_group": 0}, "name"
	)
	if account:
		return account
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	return _ensure_account(company, "Temporary Opening", "Asset", "Temporary", "Temporary Accounts")


def _posted_amount(entry, account):
	"""What an opening entry put on `account` (debit less credit)."""
	rows = frappe.get_all(
		"Journal Entry Account",
		filters={"parent": entry, "parenttype": "Journal Entry", "account": account},
		fields=["debit_in_account_currency", "credit_in_account_currency"],
	)
	return sum(flt(r.debit_in_account_currency) - flt(r.credit_in_account_currency) for r in rows)


def sync_opening_entry(doc, opening_date=None):
	"""Post the account's opening balance (`bs_opening_balance`) to the ledger as an Opening Journal
	Entry on `opening_date`: Dr the account / Cr Temporary Opening (the reverse for an overdrawn
	opening). The entry posted before is cancelled when the amount or the date changed; an opening
	of 0 leaves none. Returns the entry now posted, or None."""
	amount = flt(doc.bs_opening_balance, doc.precision("bs_opening_balance"))
	posted = _posted_opening(doc.get("bs_opening_entry"))
	if opening_date:
		day = getdate(opening_date)
	elif posted:
		day = getdate(posted.posting_date)
	else:
		day = default_opening_date(doc.name, doc.company)
	if day > getdate(nowdate()):
		frappe.throw(_("The opening date cannot be in the future."))

	if posted:
		if amount and getdate(posted.posting_date) == day and _posted_amount(posted.name, doc.name) == amount:
			return posted.name
		old = frappe.get_doc("Journal Entry", posted.name)
		old.flags.ignore_permissions = True
		old.cancel()

	entry = None
	if amount:
		je = frappe.new_doc("Journal Entry")
		je.voucher_type = "Opening Entry"
		je.is_opening = "Yes"
		je.company = doc.company
		je.posting_date = day
		je.user_remark = _("Opening balance of {0}").format(doc.account_name)
		side = "debit_in_account_currency" if amount > 0 else "credit_in_account_currency"
		other = "credit_in_account_currency" if amount > 0 else "debit_in_account_currency"
		je.append("accounts", {"account": doc.name, side: abs(amount)})
		je.append("accounts", {"account": _temporary_opening_account(doc.company), other: abs(amount)})
		je.flags.ignore_permissions = True
		je.insert()
		je.submit()
		entry = je.name
	doc.db_set("bs_opening_entry", entry)
	return entry


@frappe.whitelist()
def list_finance_accounts(company: str | None = None):
	company = company or default_company()
	if not company:
		return []
	petty = get_petty_cash_account(company)
	accounts = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
		fields=[
			"name",
			"account_name",
			"account_type",
			"account_number",
			"bs_opening_balance",
			"bs_opening_entry",
		],
		order_by="account_type, account_name",
	)
	return [_serialize(a, petty, company) for a in accounts]


@frappe.whitelist(methods=["POST"])
def save_finance_account(
	name: str,
	type: str,
	account_no: str | None = None,
	opening_balance: float = 0,
	account: str | None = None,
	opening_date: str | None = None,
):
	"""Create or edit a finance account. `account` is the Account id when editing. The opening
	balance is posted to the ledger on `opening_date` (default: see default_opening_date)."""
	_guard()
	company = default_company()
	if not company:
		frappe.throw(_("No default company is configured."))
	name = (name or "").strip()
	if not name:
		frappe.throw(_("Account name is required."))
	if type not in _TYPE_MAP:
		frappe.throw(_("Invalid account type."))

	if account:
		doc = frappe.get_doc("Account", account)
		if doc.company != company:
			frappe.throw(_("That account belongs to another company."))
		doc.account_name = name
		doc.account_number = account_no or None
		doc.bs_opening_balance = flt(opening_balance)
		doc.flags.ignore_permissions = True
		doc.save()
		sync_opening_entry(doc, opening_date)
		return _serialize(doc, get_petty_cash_account(company), company)

	# --- create ---
	if frappe.db.exists("Account", {"account_name": name, "company": company}):
		frappe.throw(_("An account named {0} already exists.").format(name))
	root_type, account_type, parent_hint = _TYPE_MAP[type]
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	acc_name = _ensure_account(company, name, root_type, account_type, parent_hint)
	doc = frappe.get_doc("Account", acc_name)
	doc.account_number = account_no or None
	doc.bs_opening_balance = flt(opening_balance)
	doc.flags.ignore_permissions = True
	doc.save()
	sync_opening_entry(doc, opening_date)
	if type == "Petty Cash":
		# "Petty Cash" is the designated float, not a kind of account: make this one the Petty Cash
		# Account that petty cash issue, expenses and the statement post to/from.
		_set_petty_cash_account(doc.name, company)
	return _serialize(doc, get_petty_cash_account(company), company)


def _set_petty_cash_account(account, company):
	from buildsuite_core.utils.petty_cash import validate_petty_cash_account

	validate_petty_cash_account(account, company)
	settings = frappe.get_single("BuildSuite Core Settings")
	settings.default_petty_cash_account = account
	settings.flags.ignore_permissions = True
	settings.save()


@frappe.whitelist(methods=["POST"])
def delete_finance_account(account: str):
	"""Delete a finance account. Refused if it has any posted GL movement."""
	_guard()
	company = default_company()
	if frappe.db.get_value("Account", account, "company") != company:
		frappe.throw(_("That account belongs to another company."))
	if frappe.db.exists("GL Entry", {"account": account, "is_cancelled": 0}):
		frappe.throw(_("Accounts with recorded movements or an opening balance can't be deleted."))
	frappe.delete_doc("Account", account, ignore_permissions=True)
	return {"ok": True}
