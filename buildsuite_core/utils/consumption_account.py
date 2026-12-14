# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The account a Material Consumption (Stock Entry, purpose Material Issue) posts its cost to.

Material used on site is a direct cost of the job. Left to itself, ERPNext books a Material Issue
against the item's default expense account, then its item group's, then the company's "Stock
Adjustment" account: on a construction site the last is what nearly every entry got, so site
consumption read as a stock adjustment in the P&L. BuildSuite sets each row's account instead:

	1. an account already on the row, unless it is the company's Stock Adjustment account (ERPNext's
	   last-resort fallback, which BuildSuite never chooses);
	2. the item's (then its item group's) default expense account, where an accountant set one;
	3. the "Material Consumption Account" in BuildSuite Core Settings, when it belongs to the
	   entry's company;
	4. the company's "Material Consumed at Site" ledger, seeded under Direct Expenses.

Stock Entry has no header expense account, so the account is set on each row. Cost center and the
project are not touched: ERPNext fills them as before.
"""

import frappe
from frappe import _

ACCOUNT_NAME = "Material Consumed at Site"
SETTINGS = "BuildSuite Core Settings"
SETTINGS_FIELD = "default_material_consumption_account"


def ensure_account(company: str) -> str:
	"""Find or create the company's "Material Consumed at Site" ledger under Direct Expenses (the
	root Expenses group on a chart without one). Idempotent: an existing account, wherever an
	accountant has moved it, is reused."""
	from buildsuite_core.utils.subcontract_billing import _ensure_account, direct_expenses_hint

	return _ensure_account(company, ACCOUNT_NAME, "Expense", "Expense Account", direct_expenses_hint(company))


def create_account(doc, method=None):
	"""on_update hook for Company: a new company gets its consumption ledger. Logged, never raised:
	it runs inside company setup and the setup wizard."""
	try:
		ensure_account(doc.name)
	except Exception:
		frappe.log_error(
			title=f"BuildSuite: could not create the {ACCOUNT_NAME} account for {doc.name}"[:140],
			message=frappe.get_traceback(),
		)


def consumption_account(company: str) -> str | None:
	"""The site's default consumption account for this company: the setting when it belongs to the
	company, else the company's seeded ledger. A read only: the ledger is created by the seed (install,
	migrate, a new company), not by a user's save."""
	if not company:
		return None
	# .get(): a site mid-upgrade, before the setting's field syncs, reads it as unset.
	chosen = frappe.get_cached_doc(SETTINGS).get(SETTINGS_FIELD)
	if chosen and frappe.db.get_value("Account", chosen, "company") == company:
		return chosen
	return frappe.db.get_value(
		"Account", {"account_name": ACCOUNT_NAME, "company": company, "is_group": 0}, "name"
	)


def validate_consumption_account(account: str) -> None:
	"""A posting account for site consumption: a ledger (not a group) of root type Expense."""
	row = frappe.db.get_value("Account", account, ["is_group", "root_type", "account_type"], as_dict=True)
	if not row:
		frappe.throw(_("Account {0} does not exist.").format(account))
	if row.is_group or row.root_type != "Expense" or row.account_type == "Stock":
		frappe.throw(
			_("The Material Consumption Account must be an Expense ledger, not a group or a Stock account.")
		)


def apply_consumption_account(doc) -> None:
	"""Set each row's expense account on a Material Issue, keeping an account a person chose."""
	if doc.get("purpose") != "Material Issue" or not doc.company:
		return
	fallback = frappe.get_cached_value("Company", doc.company, "stock_adjustment_account")
	default = consumption_account(doc.company)
	for row in doc.get("items"):
		if row.expense_account and row.expense_account != fallback:
			continue  # chosen by a person (e.g. on the Desk form): theirs
		item_account = _item_default(row.item_code, doc.company)
		if item_account == fallback:
			item_account = None
		# No account at all (a seed that failed) leaves ERPNext's own fallback in place.
		row.expense_account = item_account or default or row.expense_account


def _item_default(item_code: str, company: str) -> str | None:
	"""The item's, then its item group's, default expense account for this company (Item Defaults)."""
	if not item_code:
		return None
	try:
		from erpnext.setup.doctype.item_group.item_group import get_item_group_defaults
		from erpnext.stock.doctype.item.item import get_item_defaults
	except ImportError:
		return None
	item = get_item_defaults(item_code, company) or {}
	return item.get("expense_account") or (get_item_group_defaults(item_code, company) or {}).get(
		"expense_account"
	)
