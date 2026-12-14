# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Company scope for the SPA. Single-company for now — see the single-company seam."""

import frappe
from frappe import _
from frappe.utils import flt

from buildsuite_core.utils.project import default_company, is_multi_company_enabled

# Org-wide branding is an administrator concern (mirrors api.core_settings.ADMIN_ROLES).
ADMIN_ROLES = {"System Manager", "BuildSuite Administrator"}
# The brand-colour choices (the Company.custom_brand_colour Select); the SPA maps each to a pill colour.
BRAND_COLOURS = {"Green", "Blue", "Violet", "Amber", "Emerald", "Rose", "Cyan", "Slate"}


def _require_admin():
	if not (set(frappe.get_roles()) & ADMIN_ROLES):
		frappe.throw(_("Only an administrator can manage company branding."), frappe.PermissionError)


@frappe.whitelist()
def active_company():
	"""The company finance transactions (and their pickers) are scoped to right now.

	Same resolver the server-side company guards use, so the frontend picker filters agree
	with them. `window.sysdefaults.company` is not reliably present (e.g. the standalone Vite
	dev server), so the SPA fetches this instead.
	"""
	return default_company()


@frappe.whitelist()
def exchange_rate(from_currency: str, to_currency: str, date: str | None = None):
	"""The exchange rate ERPNext would apply converting `from_currency` → `to_currency` on `date`
	(buying side — these feed supplier/purchase documents). A thin, forgiving wrapper over
	ERPNext's own Currency Exchange lookup so the SPA can pre-fill a foreign bill's rate; returns
	1.0 for same-currency or when no rate is configured (the user can still type one)."""
	if not from_currency or from_currency == to_currency:
		return 1.0
	try:
		from erpnext.setup.utils import get_exchange_rate

		return flt(get_exchange_rate(from_currency, to_currency, date, "for_buying")) or 1.0
	except Exception:
		return 1.0


@frappe.whitelist()
def company_context():
	"""Working company + whether company awareness is enabled — for every signed-in user. The SPA
	gates the topbar switcher and all list/picker company-scoping on `multi_company_enabled`."""
	company = default_company()
	return {
		"company": company,
		"multi_company_enabled": is_multi_company_enabled(),
		# The working company's currency — the SPA renders all amounts in it (single-currency per
		# company; no multicurrency). Sent here too so the first paint has it before the list loads.
		"default_currency": frappe.db.get_value("Company", company, "default_currency") if company else None,
	}


@frappe.whitelist()
def company_branding(company: str | None = None) -> dict:
	"""A company's branding — logo + letter-head subtext — for the Settings page and for
	confirming what its Letter Head is built from. Defaults to the working (default) company."""
	from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
		letter_head_name,
	)

	company = company or default_company()
	if not company or not frappe.db.exists("Company", company):
		return {}
	if not frappe.has_permission("Company", ptype="read", doc=company):
		frappe.throw(_("You do not have access to company {0}.").format(company), frappe.PermissionError)
	meta = frappe.get_meta("Company")
	return {
		"company": company,
		"company_name": frappe.db.get_value("Company", company, "company_name") or company,
		"logo": frappe.db.get_value("Company", company, "custom_company_logo")
		if meta.has_field("custom_company_logo")
		else None,
		"letter_head_subtext": frappe.db.get_value("Company", company, "custom_letter_head_subtext")
		if meta.has_field("custom_letter_head_subtext")
		else None,
		"brand_colour": frappe.db.get_value("Company", company, "custom_brand_colour")
		if meta.has_field("custom_brand_colour")
		else None,
		"letter_head": letter_head_name(company),
	}


@frappe.whitelist(methods=["POST"])
def update_company_branding(
	logo: str | None = None,
	letter_head_subtext: str | None = None,
	company: str | None = None,
	brand_colour: str | None = None,
) -> dict:
	"""Set a company's logo / letter-head subtext / brand colour (administrator only); defaults to
	the working (default) company. Saving the Company fires Company.on_update → rebuild_letter_head,
	so that company's letter head (and any print of its documents) immediately reflects the new
	branding. Pass a field to change it; omit it to leave it unchanged (an empty string clears it;
	for the colour that means "derive it from the company ID again")."""
	_require_admin()
	company = company or default_company()
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("No such company."))

	doc = frappe.get_doc("Company", company)
	if logo is not None:
		doc.custom_company_logo = logo or None
	if letter_head_subtext is not None:
		doc.custom_letter_head_subtext = letter_head_subtext or None
	if brand_colour is not None:
		if brand_colour and brand_colour not in BRAND_COLOURS:
			frappe.throw(_("Unknown brand colour {0}.").format(brand_colour))
		doc.custom_brand_colour = brand_colour or None
	doc.save(ignore_permissions=True)
	return company_branding(company)


@frappe.whitelist(methods=["POST"])
def rename_company(company: str, new_name: str) -> dict:
	"""Rename a company (administrator only). A Company is named after its `company_name`, so the
	name can't be edited in place: Frappe's rename re-points every link to it, ERPNext's
	after_rename keeps `company_name` in step, and our after_rename hook rebuilds the Letter Head
	under the new name. Returns the new company id."""
	_require_admin()
	new_name = (new_name or "").strip()
	if not new_name:
		frappe.throw(_("The company name can't be empty."))
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("No such company."))
	if new_name == company:
		return {"company": company}
	if frappe.db.exists("Company", new_name):
		frappe.throw(_("A company named {0} already exists.").format(new_name))
	return {"company": frappe.rename_doc("Company", company, new_name, force=True)}


@frappe.whitelist(methods=["POST"])
def set_full_day_hours(company: str, hours: float) -> dict:
	"""Set a company's full day hours (administrator only). The SPA's Company page uses this rather
	than the generic record save, since a BuildSuite Administrator edits company settings through
	the app without holding Company write at the Desk. Goes through doc.save, so the same (0, 24]
	validation applies."""
	_require_admin()
	if not frappe.db.exists("Company", company):
		frappe.throw(_("No such company."))
	doc = frappe.get_doc("Company", company)
	doc.full_day_hours = hours
	doc.save(ignore_permissions=True)
	return {"company": company, "hours": doc.full_day_hours}


@frappe.whitelist()
def company_projects(company: str, limit: int = 20) -> dict:
	"""Projects that belong to a company — the total count plus a capped sample — for the Company
	detail page's linked-projects list. A company can own thousands of projects, so the page shows
	a sample and the total rather than rendering every row. Respects project permissions on the rows."""
	from frappe.utils import cint

	if not company or not frappe.db.exists("Company", company):
		return {"total": 0, "rows": []}
	total = frappe.db.count("Project", {"company": company})
	rows = frappe.get_all(
		"Project",
		filters={"company": company},
		fields=["name", "project_name", "custom_project_id", "status"],
		order_by="project_name asc",
		limit=cint(limit) or 20,
	)
	return {
		"total": total,
		"rows": [
			{
				"id": r.name,
				"name": r.project_name or r.name,
				"code": r.custom_project_id or r.name,
				"status": r.status or "",
			}
			for r in rows
		],
	}


@frappe.whitelist()
def list_companies() -> list:
	"""All companies for the SPA list + topbar switcher, mapped to the store's shape. The SPA
	derives shortName/colour from these; `is_default` marks the resolved working company."""
	fields = ["name", "company_name", "abbr", "custom_company_logo", "default_currency"]
	# Requested only once the field exists, so this boot-critical call can't fail between a code
	# deploy and `bench migrate` creating it.
	if frappe.get_meta("Company").has_field("custom_brand_colour"):
		fields.append("custom_brand_colour")
	if frappe.get_meta("Company").has_field("full_day_hours"):
		fields.append("full_day_hours")
	rows = frappe.get_all("Company", fields=fields, order_by="company_name asc")
	default = default_company()
	return [
		{
			"id": r.name,
			"name": r.company_name or r.name,
			"abbr": r.abbr or "",
			"logo": r.get("custom_company_logo") or "",
			"colour": r.get("custom_brand_colour") or "",
			"full_day_hours": r.get("full_day_hours") or None,
			"currency": r.default_currency or "",
			"is_default": r.name == default,
			"project_count": frappe.db.count("Project", {"company": r.name}),
		}
		for r in rows
	]


@frappe.whitelist()
def full_day_hours(project: str | None = None, company: str | None = None) -> dict:
	"""The hours in a full day for a project (its own value, else its company's, else the default)
	plus the company's own — what the project form shows as "Uses company default". Read through the
	helper, so a user who can't read the permlevel-protected Company field still gets the number."""
	from buildsuite_core.utils.full_day import get_full_day_hours

	if project and not frappe.has_permission("Project", ptype="read", doc=project):
		frappe.throw(_("You do not have access to project {0}.").format(project), frappe.PermissionError)
	company = company or (frappe.db.get_value("Project", project, "company") if project else None)
	if company and not frappe.has_permission("Company", ptype="read", doc=company):
		frappe.throw(_("You do not have access to company {0}.").format(company), frappe.PermissionError)
	return {
		"hours": get_full_day_hours(project, company),
		"company_hours": get_full_day_hours(company=company),
	}


@frappe.whitelist(methods=["POST"])
def set_active_company(company: str) -> str:
	"""Set the working company for the session (the topbar switcher). Persists it as the user's
	default Company so the server-side `default_company()` resolver — and every company-scoped
	guard/picker — follows the switcher. Read permission on the company is required."""
	if not frappe.db.exists("Company", company):
		frappe.throw(_("Company {0} does not exist.").format(company))
	if not frappe.has_permission("Company", ptype="read", doc=company):
		frappe.throw(_("You do not have access to company {0}.").format(company), frappe.PermissionError)
	frappe.defaults.set_user_default("Company", company)
	return company
