# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime


class PettyCashRequest(Document):
	def validate(self):
		if not self.requested_by:
			self.requested_by = frappe.session.user
		# Only employees hold petty cash — the company is anchored to the requester's
		# Employee (the account the disbursement Journal Entry posts against), never a
		# stale project value or the acting user's default. Petty cash is a general float;
		# project-level spend is tracked separately on Expense Entry.
		employee = frappe.db.get_value(
			"Employee", {"user_id": self.requested_by, "status": "Active"}, ["name", "company"], as_dict=True
		)
		if not employee:
			frappe.throw(
				_("Only employees can request petty cash — no active Employee is linked to {0}.").format(
					self.requested_by
				)
			)
		self.company = employee.company

	def on_trash(self):
		if self.status == "Disbursed":
			frappe.throw(_("A disbursed request can't be deleted — cancel the disbursement first."))

	# --- actions ----------------------------------------------------------
	def disburse(self, paid_from, disbursement_date=None, reference=None):
		"""Record the cash going out to the holder and post the Journal Entry, on the day it was
		paid (`disbursement_date`, today unless given — utils.petty_cash.disbursement_date_for).
		`reference` (optional: a cheque or transfer number) is the Journal Entry's reference."""
		from buildsuite_core.utils.petty_cash import disbursement_date_for, post_disbursement_journal_entry

		if self.status != "Requested":
			frappe.throw(
				_("Only a Requested petty cash request can be disbursed (this is {0}).").format(self.status)
			)
		if not paid_from:
			frappe.throw(_("Select the cash/bank account to pay from."))
		acc = frappe.db.get_value("Account", paid_from, ["company", "account_type", "is_group"], as_dict=True)
		if not acc or acc.is_group:
			frappe.throw(_("Pick a valid ledger account."))
		if acc.company != self.company:
			frappe.throw(_("Account {0} does not belong to company {1}.").format(paid_from, self.company))
		if acc.account_type not in ("Bank", "Cash"):
			frappe.throw(_("Pay from a Bank or Cash account."))
		# Per PF-02 the disbursement is Dr Petty Cash / Cr the funding source — crediting
		# Petty Cash itself would be a no-op, so the source can't be the Petty Cash account.
		from buildsuite_core.utils.petty_cash import get_petty_cash_account

		if paid_from == get_petty_cash_account(self.company):
			frappe.throw(_("Pay from a bank/cash source, not the Petty Cash account itself."))

		self.paid_from = paid_from
		self.disbursement_date = disbursement_date_for(disbursement_date, self.request_date)
		self.disbursed_by = frappe.session.user
		self.disbursed_on = now_datetime()  # when it was recorded; the money moved on disbursement_date
		self.flags.disbursement_reference = (reference or "").strip()[:140] or None
		self.journal_entry = post_disbursement_journal_entry(self)
		self.status = "Disbursed"
		self.save(ignore_permissions=True)
		self.add_comment(
			"Comment",
			_("Disbursed {0} from {1}").format(
				frappe.format(flt(self.amount), {"fieldtype": "Currency"}), paid_from
			),
		)

	def cancel_disbursement(self):
		"""Reverse a disbursement — cancel the Journal Entry and revert to Requested."""
		from buildsuite_core.utils.petty_cash import cancel_disbursement_journal_entry

		if self.status != "Disbursed":
			frappe.throw(_("Only a disbursed request can be reversed."))
		cancel_disbursement_journal_entry(self)
		self.status = "Requested"
		self.paid_from = None
		self.disbursed_by = None
		self.disbursed_on = None
		self.disbursement_date = None
		self.journal_entry = None
		self.save(ignore_permissions=True)
		self.add_comment("Comment", _("Disbursement reversed"))
