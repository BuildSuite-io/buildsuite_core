# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class BuildSuiteCoreSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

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
