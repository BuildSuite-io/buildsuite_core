# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class BuildSuiteCoreSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		project_naming: DF.Literal["Project ID", "Name Series"]
		rate_master_update_threshold: DF.Percent
	# end: auto-generated types

	def validate(self):
		if self.default_petty_cash_account and self.has_value_changed("default_petty_cash_account"):
			from buildsuite_core.utils.petty_cash import validate_petty_cash_account

			validate_petty_cash_account(self.default_petty_cash_account)

		consumption = self.get("default_material_consumption_account")
		if consumption and self.has_value_changed("default_material_consumption_account"):
			from buildsuite_core.utils.consumption_account import validate_consumption_account

			validate_consumption_account(consumption)
