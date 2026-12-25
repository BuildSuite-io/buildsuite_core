# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class BuildSuiteTendersItems(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		amount: DF.Currency
		code: DF.Data | None
		description: DF.SmallText
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		photo: DF.AttachImage | None
		qty: DF.Float
		rate: DF.Currency
		sell_rate: DF.Currency
		source: DF.Literal["Manual", "BOQ", "Assembly", "Item"]
		source_ref: DF.Data | None
		unit: DF.Link | None
	# end: auto-generated types

	pass
