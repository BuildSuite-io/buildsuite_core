"""The roles a site gives other apps' standard reports, kept across migrate.

BuildSuite adds its personas to some ERPNext reports (Lost Quotations for the sales personas, General
Ledger and Profit and Loss Statement for the finance ones). When ERPNext changes a report's file,
migrate imports it again and its roles go back to ERPNext's own, so those personas lose the report.

before_migrate remembers each report's roles and after_migrate puts back any that went missing. Only
rows the site had are put back: a role an admin took off stays off.
"""

import frappe

_remembered: dict[str, set[str]] | None = None


def standard_reports() -> tuple[str, ...]:
	from buildsuite_core.permissions.setup import _PF_ERPNEXT_REPORTS, SALES_REPORTS

	return (*SALES_REPORTS, *_PF_ERPNEXT_REPORTS)


def report_roles(report: str) -> set[str]:
	return set(frappe.get_all("Has Role", filters={"parenttype": "Report", "parent": report}, pluck="role"))


def remember_report_roles() -> None:
	"""before_migrate: note each report's roles."""
	global _remembered
	_remembered = {
		report: report_roles(report) for report in standard_reports() if frappe.db.exists("Report", report)
	}


def restore_report_roles() -> None:
	"""after_migrate: put back the roles a report had before migrate and lost in it."""
	global _remembered
	remembered, _remembered = _remembered, None
	for report, roles in (remembered or {}).items():
		if not frappe.db.exists("Report", report):
			continue
		missing = sorted(role for role in roles - report_roles(report) if frappe.db.exists("Role", role))
		for role in missing:
			add_report_role(report, role)
		if missing:
			frappe.clear_document_cache("Report", report)


def add_report_role(report: str, role: str) -> None:
	"""A Has Role row of its own: a standard report can't be saved outside developer mode, and a save
	re-validates every role the report already has."""
	frappe.get_doc(
		{
			"doctype": "Has Role",
			"parenttype": "Report",
			"parentfield": "roles",
			"parent": report,
			"role": role,
		}
	).insert(ignore_permissions=True)
