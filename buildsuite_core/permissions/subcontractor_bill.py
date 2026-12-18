# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Bill's money is for the office, not the site team, as on the work order.

The line Rate and This Period Amount, each tax row's Amount and the bill's totals waterfall
(gross down to net payable, with the discount and advance recovery) sit at permission level 1 on
the doctypes (client decision, 2026-12-18). The roles with a level-1 rule (permissions/setup.py
SUBCONTRACT_BILL_MONEY_ROLE_PERMS: every bill reader but the Site Engineer) read them; the Site
Engineer reads a bill's quantities, dates and status only. Frappe leaves level-1 fields out of the
desk form, blanks them in apply_fieldlevel_read_permissions and refuses them in frappe.get_list.
The endpoints that build a bill's payload by hand (api/subcontractor_bill, the labour count in
api/subcontractor_manpower, api/subcontract) blank them here, keeping each key (null) so the
payload keeps its shape.

The amounts read through the bill's Purchase Invoice (invoiced, paid, outstanding, the payments and
the advances adjusted) are the bill's money too, so they follow the same read; the payment status
(Unpaid / Partly Paid / Paid) stays.
"""

from buildsuite_core.permissions.permlevel import reads_permlevel

BILL = "Subcontractor Bill"
BILL_LINE = "Subcontractor Bill Line"
BILL_TAX = "Subcontractor Bill Tax"
MONEY_PERMLEVEL = 1

# The money fields, per doctype (the level-1 fields of each, kept in step by a test).
MONEY_FIELDS = {
	BILL: (
		"discount_amount",
		"advance_recovery",
		"gross",
		"taxable_value",
		"total_taxes",
		"grand_total",
		"tds_amount",
		"retention_amount",
		"invoice_value",
		"net_payable",
	),
	BILL_LINE: ("rate", "this_period_amount"),
	BILL_TAX: ("tax_amount",),
}


def can_read_bill_money(user: str | None = None) -> bool:
	"""Whether `user` reads a subcontractor bill's money: a level-1 read rule on Subcontractor Bill
	for one of their roles. Administrator always does."""
	return reads_permlevel(BILL, MONEY_PERMLEVEL, user)


def blank_bill_money(row: dict, doctype: str = BILL, visible: bool | None = None) -> dict:
	"""`row` with its money fields set to None when the user may not read them (the keys stay).
	Pass `visible` (can_read_bill_money()) when blanking many rows."""
	if visible is None:
		visible = can_read_bill_money()
	if not visible:
		for fieldname in MONEY_FIELDS.get(doctype, ()):
			if fieldname in row:
				row[fieldname] = None
	return row
