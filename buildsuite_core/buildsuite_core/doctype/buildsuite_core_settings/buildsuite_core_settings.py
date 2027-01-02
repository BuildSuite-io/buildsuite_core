# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

# The Review thresholds (api/review.py review_threshold), edited in Desk and in the app's settings
# screen (api/core_settings.set_review_thresholds); both save through validate below.
REVIEW_THRESHOLD_FIELDS = ("review_rate_tolerance", "review_scope_change_share")


class BuildSuiteCoreSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		project_expense_booking: DF.Literal["On Consumption", "On Purchase Invoice"]
		project_naming: DF.Literal["Project ID", "Name Series"]
		rate_master_update_threshold: DF.Percent
		review_rate_tolerance: DF.Percent
		review_scope_change_share: DF.Percent
	# end: auto-generated types

	def validate(self):
		if self.default_petty_cash_account and self.has_value_changed("default_petty_cash_account"):
			from buildsuite_core.utils.petty_cash import validate_petty_cash_account

			validate_petty_cash_account(self.default_petty_cash_account)
		self.validate_email_account_by_doctype()
		self.validate_review_thresholds()
		self.validate_labour_expense_accounts()

	def validate_review_thresholds(self):
		# A negative tolerance would flag every line; empty or 0 falls back to 5% in review_threshold.
		for fieldname in REVIEW_THRESHOLD_FIELDS:
			if (self.get(fieldname) or 0) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(fieldname))))

	def validate_labour_expense_accounts(self):
		for row in self.get("labour_expense_accounts") or []:
			account = frappe.db.get_value("Account", row.account, ["is_group", "root_type"], as_dict=True)
			if account and (account.is_group or account.root_type != "Expense"):
				frappe.throw(
					_("Labour Expense Accounts: {0} is not an expense ledger.").format(
						frappe.bold(row.account)
					)
				)

	def validate_email_account_by_doctype(self):
		# One mapping per document type; two rows for the same type would make the sender ambiguous.
		seen = set()
		for row in self.get("email_account_by_doctype") or []:
			if row.reference_doctype in seen:
				frappe.throw(
					_("{0} is mapped to an Email Account more than once").format(
						frappe.bold(row.reference_doctype)
					)
				)
			seen.add(row.reference_doctype)

		consumption = self.get("default_material_consumption_account")
		if consumption and self.has_value_changed("default_material_consumption_account"):
			from buildsuite_core.utils.consumption_account import validate_consumption_account

			validate_consumption_account(consumption)
