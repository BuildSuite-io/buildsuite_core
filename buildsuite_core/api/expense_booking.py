# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A running project's "Book material cost" dialog: how it books now, what changing it would do, and
the change. The rules are utils/expense_booking.py, which also apply when it is changed in Desk."""

import frappe
from frappe import _
from frappe.utils import flt

from buildsuite_core.utils import expense_booking


@frappe.whitelist()
def get_project_expense_booking(project: str) -> dict:
	"""{mode, modes, can_change, to_book, to_book_value, blocked_by}. `to_book`: the billed material
	still in its store, booked at once on a change to On Purchase Invoice. `blocked_by`: purchase
	orders billed but not received, which must be received before that change."""
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	out = {
		"mode": expense_booking.project_mode(project),
		"modes": list(expense_booking.MODES),
		"can_change": _can_change(doc),
		"to_book": [],
		"to_book_value": 0.0,
		"blocked_by": [],
	}
	# Values and orders are for whoever may make the change.
	if out["can_change"] and out["mode"] != expense_booking.ON_INVOICE:
		rows = expense_booking.billed_stock_on_site(project)
		out["to_book"] = [
			{"item_code": r.item_code, "item_name": r.item_name, "qty": r.qty, "uom": r.uom} for r in rows
		]
		out["to_book_value"] = flt(sum(r.qty * flt(r.rate) for r in rows), 2)
		out["blocked_by"] = expense_booking.billed_not_received(project)
	return out


@frappe.whitelist(methods=["POST"])
def set_project_expense_booking(project: str, mode: str) -> dict:
	"""Change when a project books material cost, from now on."""
	doc = frappe.get_doc("Project", project)
	doc.check_permission("write")
	if mode not in expense_booking.MODES:
		frappe.throw(_("Pick one of {0}.").format(", ".join(_(m) for m in expense_booking.MODES)))
	doc.set(expense_booking.PROJECT_FIELD, mode)
	doc.save()
	return get_project_expense_booking(project)


def _can_change(doc) -> bool:
	if not doc.has_permission("write"):
		return False
	# can_change_mode compares with the stored project, as on save.
	doc.load_doc_before_save()
	return expense_booking.can_change_mode(doc)
