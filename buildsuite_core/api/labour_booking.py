# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Site labour in the accounts: a project's switch, what is waiting to be booked, and what its workers
are owed. The rules are utils/labour_booking.py."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from buildsuite_core.permissions.roles import UNRESTRICTED_EXPENSE_ROLES
from buildsuite_core.utils import labour_booking as lb


@frappe.whitelist()
def get_project_labour_booking(project: str) -> dict:
	"""{on, start, can_change, locked_by}. `locked_by`: a submitted booking, which must be cancelled
	before the switch or its start date can change."""
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	from buildsuite_core.utils.full_day import can_edit_project_full_day

	booking = lb.project_booking(project)
	doc.load_doc_before_save()
	return {
		"on": booking.on,
		"start": str(booking.start) if booking.start else None,
		"can_change": bool(doc.has_permission("write") and can_edit_project_full_day(doc)),
		"locked_by": frappe.db.get_value(lb.BOOKING, {"project": project, "docstatus": 1}),
	}


@frappe.whitelist(methods=["POST"])
def set_project_labour_booking(project: str, on: bool | int | str, start: str | None = None) -> dict:
	"""Turn labour booking on (from a date; today when none is given) or off for a running project."""
	doc = frappe.get_doc("Project", project)
	doc.check_permission("write")
	doc.set(lb.PROJECT_FIELD, cint(on))
	doc.set(lb.START_FIELD, start or None)
	doc.save()
	return get_project_labour_booking(project)


@frappe.whitelist()
def get_unbooked(project: str, to_date: str | None = None) -> dict:
	"""What a Labour Cost Booking made now would post: {total, daily_wages, salaried, workers, no_wage}."""
	frappe.has_permission(lb.BOOKING, "create", throw=True)
	frappe.has_permission("Project", "read", project, throw=True)
	if not lb.books_labour(project):
		frappe.throw(_("{0} does not book labour cost.").format(project))
	rows, no_wage = lb.unbooked_rows(project, to_date)
	salaried = flt(sum(r["amount"] for r in rows if r["salaried"]), 2)
	total = flt(sum(r["amount"] for r in rows), 2)
	return {
		"total": total,
		"daily_wages": flt(total - salaried, 2),
		"salaried": salaried,
		"workers": len({r["employee"] for r in rows}),
		"no_wage": no_wage,
	}


@frappe.whitelist()
def get_wages_due(project: str) -> list:
	"""Each daily-wage worker's earned, paid and due on a project (utils.labour_booking.wages_due). For
	finance: it shows what every worker earns."""
	if not UNRESTRICTED_EXPENSE_ROLES & set(frappe.get_roles()):
		frappe.throw(_("Only finance can see what workers are owed."), frappe.PermissionError)
	frappe.has_permission("Project", "read", project, throw=True)
	if not lb.books_labour(project):
		frappe.throw(_("{0} does not book labour cost.").format(project))
	return lb.wages_due(project)
