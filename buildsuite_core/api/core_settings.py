# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted read/write for BuildSuite Core Settings (a Single doctype), so the
Vue Settings screen can persist org-wide settings server-side."""

import frappe
from frappe import _
from frappe.utils import flt

from buildsuite_core.buildsuite_core.doctype.buildsuite_core_settings.buildsuite_core_settings import (
	REVIEW_THRESHOLD_FIELDS,
)
from buildsuite_core.overrides.project import (
	NAME_SERIES_MODE,
	PROJECT_ID_MODE,
	default_project_series,
	project_naming_mode,
)
from buildsuite_core.permissions.roles import ADMIN_ROLES
from buildsuite_core.utils.client_claim import LABELS, claim_label
from buildsuite_core.utils.expense_booking import MODES as EXPENSE_BOOKING_MODES
from buildsuite_core.utils.expense_booking import site_default as expense_booking_default

SETTINGS = "BuildSuite Core Settings"
NAMING_MODES = [PROJECT_ID_MODE, NAME_SERIES_MODE]


def _require_admin():
	if not (set(frappe.get_roles()) & ADMIN_ROLES):
		frappe.throw(_("Only an administrator can manage settings."), frappe.PermissionError)


def _project_series_options():
	"""Every naming series configured on the Project doctype."""
	field = frappe.get_meta("Project").get_field("naming_series")
	if field and field.options:
		return [row.strip() for row in field.options.split("\n") if row.strip()]
	return []


def _petty_cash_options(company):
	"""Cash / Bank ledger accounts of the default company — the candidates the admin can choose
	as the petty-cash float that petty cash and expenses post to/from."""
	if not company:
		return []
	return frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_type": ["in", ["Cash", "Bank"]]},
		fields=["name", "account_type"],
		order_by="account_type, name",
	)


@frappe.whitelist()
def get_core_settings():
	"""The org-wide settings for the admin Settings screen."""
	_require_admin()
	from buildsuite_core.utils.project import default_company

	settings = frappe.get_single(SETTINGS)
	company = default_company()
	return {
		"project_naming": project_naming_mode(),
		"project_naming_modes": NAMING_MODES,
		# The real default company (Global Defaults), not a seeded placeholder — shown read-only
		# on the settings screen. New records default to it (the single-company seam).
		"default_company": company,
		"client_claim_label": claim_label(),
		"client_claim_labels": list(LABELS),
		"expense_booking": expense_booking_default(),
		"expense_booking_modes": list(EXPENSE_BOOKING_MODES),
		"book_labour_cost": bool(settings.book_labour_cost),
		"labour_expense_accounts": [r.account for r in settings.labour_expense_accounts],
		"petty_cash_account": settings.default_petty_cash_account,
		"petty_cash_options": _petty_cash_options(company),
		"multi_company_enabled": bool(settings.multi_company_enabled),
		"review_thresholds": {f: flt(settings.get(f)) for f in REVIEW_THRESHOLD_FIELDS},
	}


@frappe.whitelist(methods=["POST"])
def set_review_thresholds(
	review_rate_tolerance: float | None = None, review_scope_change_share: float | None = None
):
	"""Set the Review thresholds (%), administrator only. A threshold left out is kept; 0 means
	the 5% default. The doctype's validate checks them, as it does when they are edited in Desk."""
	_require_admin()
	doc = frappe.get_single(SETTINGS)
	if review_rate_tolerance is not None:
		doc.review_rate_tolerance = flt(review_rate_tolerance)
	if review_scope_change_share is not None:
		doc.review_scope_change_share = flt(review_scope_change_share)
	doc.flags.ignore_permissions = True
	doc.save()
	return {"review_thresholds": {f: flt(doc.get(f)) for f in REVIEW_THRESHOLD_FIELDS}}


@frappe.whitelist(methods=["POST"])
def set_multi_company_enabled(enabled: bool | int | str):
	"""Turn company awareness on/off (administrator only). On = the topbar switcher scopes lists,
	pickers and new-record company defaults to the selected company; off keeps the app
	single-company."""
	from frappe.utils import cint

	_require_admin()
	doc = frappe.get_single(SETTINGS)
	doc.multi_company_enabled = cint(enabled)
	doc.flags.ignore_permissions = True
	doc.save()
	return {"multi_company_enabled": bool(doc.multi_company_enabled)}


@frappe.whitelist(methods=["POST"])
def set_client_claim_label(label: str):
	"""Set what a claim to the client is called: Progress Claim, RA Bill or Payment Application."""
	_require_admin()
	if label not in LABELS:
		frappe.throw(_("Pick one of {0}.").format(", ".join(_(x) for x in LABELS)))
	doc = frappe.get_single(SETTINGS)
	doc.client_claim_label = label
	doc.flags.ignore_permissions = True
	doc.save()
	return {"client_claim_label": label}


@frappe.whitelist(methods=["POST"])
def set_expense_booking(mode: str):
	"""Set when a NEW project books material cost: On Consumption or On Purchase Invoice. Projects
	that exist keep the mode they were made with (utils.expense_booking)."""
	_require_admin()
	if mode not in EXPENSE_BOOKING_MODES:
		frappe.throw(_("Pick one of {0}.").format(", ".join(_(x) for x in EXPENSE_BOOKING_MODES)))
	doc = frappe.get_single(SETTINGS)
	doc.project_expense_booking = mode
	doc.flags.ignore_permissions = True
	doc.save()
	return {"expense_booking": mode}


@frappe.whitelist(methods=["POST"])
def set_labour_booking(on: bool | int | str, accounts: str | list | None = None):
	"""Set whether a NEW project books labour cost from attendance, and which accounts count as labour
	(left out = unchanged). Projects that exist keep their own setting (utils.labour_booking)."""
	from frappe.utils import cint

	_require_admin()
	doc = frappe.get_single(SETTINGS)
	doc.book_labour_cost = cint(on)
	if accounts is not None:
		doc.set("labour_expense_accounts", [{"account": a} for a in frappe.parse_json(accounts) or []])
	doc.flags.ignore_permissions = True
	doc.save()
	return {
		"book_labour_cost": bool(doc.book_labour_cost),
		"labour_expense_accounts": [r.account for r in doc.labour_expense_accounts],
	}


@frappe.whitelist(methods=["POST"])
def set_petty_cash_account(account: str | None = None):
	"""Set the configurable Petty Cash Account — the Cash/Bank float petty cash and expenses
	post to/from. Must be a ledger Cash/Bank account of the default company."""
	_require_admin()
	from buildsuite_core.utils.petty_cash import validate_petty_cash_account

	account = (account or "").strip() or None
	if account:
		validate_petty_cash_account(account)
	doc = frappe.get_single(SETTINGS)
	doc.default_petty_cash_account = account
	doc.flags.ignore_permissions = True
	doc.save()
	return {"petty_cash_account": doc.default_petty_cash_account}


@frappe.whitelist(methods=["POST"])
def set_project_naming(project_naming: str):
	"""Set the project naming MODE ('Project ID' | 'Name Series'). The specific series
	is chosen per-project on the New Project form, not here."""
	_require_admin()
	if project_naming not in NAMING_MODES:
		frappe.throw(_("Project naming must be one of {0}.").format(", ".join(NAMING_MODES)))
	doc = frappe.get_single(SETTINGS)
	doc.project_naming = project_naming
	doc.flags.ignore_permissions = True
	doc.save()
	return {"project_naming": project_naming}


@frappe.whitelist()
def get_project_naming():
	"""The naming mode + the series options the New Project form needs. Available to
	any signed-in user (anyone who can create a project), unlike the admin settings."""
	return {
		"project_naming": project_naming_mode(),
		"series_options": _project_series_options(),
		"default_series": default_project_series(),
		"expense_booking": expense_booking_default(),
		"expense_booking_modes": list(EXPENSE_BOOKING_MODES),
	}
