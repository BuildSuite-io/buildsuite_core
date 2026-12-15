# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Send a document's email from the Email Account mapped to its document type.

BuildSuite Core Settings > Email by Doctype maps a document type (Purchase Order, Sales Invoice)
to an Email Account. The v16 email composer has no From field, so every mail would otherwise leave
from the default outgoing account. This before_insert hook on Communication sets the sender of a
sent mail to the mapped account's Email ID. Frappe's send step already picks the outgoing account
by that address, so the mail goes out from it.

Anything else keeps Frappe's behaviour: received mail, system mail (password reset and the like),
document types without a mapping, mappings whose account is missing or not outgoing, and a sender
that is already a valid outgoing address (a sender the user picked on purpose).
"""

from email.utils import parseaddr

import frappe

SETTINGS_DOCTYPE = "BuildSuite Core Settings"


def set_sender_by_doctype(doc, method=None):
	if doc.communication_type != "Communication" or doc.sent_or_received != "Sent":
		return
	if not doc.reference_doctype:
		return

	account = _mapped_outgoing_account(doc.reference_doctype)
	if not account:
		return
	if _is_outgoing_address(doc.sender):
		return

	doc.sender = account.email_id
	doc.email_account = account.name


def _mapped_outgoing_account(doctype):
	"""The Email Account mapped to this document type, if it exists and can send."""
	settings = frappe.get_single(SETTINGS_DOCTYPE)
	for row in settings.get("email_account_by_doctype") or []:
		if row.reference_doctype != doctype or not row.email_account:
			continue
		account = frappe.db.get_value(
			"Email Account",
			row.email_account,
			["name", "email_id", "enable_outgoing"],
			as_dict=True,
		)
		if account and account.enable_outgoing and account.email_id:
			return account
		return None
	return None


def _is_outgoing_address(sender):
	address = parseaddr(sender or "")[1]
	return bool(address) and bool(
		frappe.db.exists("Email Account", {"email_id": address, "enable_outgoing": 1})
	)
