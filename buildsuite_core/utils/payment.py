# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Keep the Payment Entry Reference No optional across BuildSuite (SPA + mobile).

ERPNext makes Reference No + Reference Date mandatory for a Bank Mode of Payment. BuildSuite
treats them as optional, so this before_validate hook defaults them when a bank payment/advance
is saved without one — covering every Payment Entry path (advances, receipts, bill payments) in
one place, instead of per-endpoint patches.
"""

import frappe
from frappe import _
from frappe.utils import nowdate


def default_bank_reference(doc, method=None):
	if doc.reference_no and doc.reference_date:
		return
	# Mirror ERPNext's PaymentEntry.validate_transaction_reference: the check keys off the
	# BANK ACCOUNT's account_type (paid_to for Receive, paid_from for Pay), not the mode of
	# payment. Default the reference only when that account is a Bank account.
	bank_account = doc.paid_to if doc.payment_type == "Receive" else doc.paid_from
	if not bank_account:
		return
	if frappe.get_cached_value("Account", bank_account, "account_type") != "Bank":
		return
	if not doc.reference_no:
		doc.reference_no = doc.name or "Payment"
	if not doc.reference_date:
		doc.reference_date = doc.posting_date or nowdate()


def check_can_adjust_advance() -> None:
	"""Refuse linking or unlinking an advance unless the user may create a Payment Entry — the
	same rule the bill and invoice pages use to show Link / Unlink (canCreate('advance')). The
	caller also checks write on the bill or invoice."""
	if not frappe.has_permission("Payment Entry", "create"):
		frappe.throw(_("You are not permitted to link or unlink advances."), frappe.PermissionError)


def check_can_record_advance(party_type: str, party: str) -> None:
	"""Refuse an on-account advance unless the user may create AND submit a Payment Entry and
	may read the party. Same rule the SPA uses to show "Record advance" (Payment Entry create),
	enforced on the server so a direct API call cannot post money the user's role cannot."""
	if not (
		frappe.has_permission("Payment Entry", "create") and frappe.has_permission("Payment Entry", "submit")
	):
		frappe.throw(_("You are not permitted to record advances."), frappe.PermissionError)
	frappe.has_permission(party_type, "read", doc=party, throw=True)


def unreconcile_advance(company: str, payment_entry: str, against_doctype: str, against_name: str) -> None:
	"""Undo one Payment Entry's allocation against a submitted invoice (ERPNext Unreconcile Payment).

	The caller must already have checked write on the invoice. ERPNext inserts the Unreconcile
	Payment under the user's own permissions, which no BuildSuite role holds, so it is created
	here with ignore_permissions — a tracked permission exception, scoped to someone who may edit
	the invoice and read the payment. Only the allocation against this invoice is reversed."""
	frappe.has_permission("Payment Entry", "read", doc=payment_entry, throw=True)
	unrecon = frappe.new_doc("Unreconcile Payment")
	unrecon.company = company
	unrecon.voucher_type = "Payment Entry"
	unrecon.voucher_no = payment_entry
	unrecon.add_references()
	unrecon.allocations = [
		row
		for row in unrecon.allocations
		if row.reference_doctype == against_doctype and row.reference_name == against_name
	]
	if not unrecon.allocations:
		frappe.throw(_("This payment is not linked to {0}.").format(against_name))
	unrecon.flags.ignore_permissions = True
	unrecon.save()
	unrecon.submit()
