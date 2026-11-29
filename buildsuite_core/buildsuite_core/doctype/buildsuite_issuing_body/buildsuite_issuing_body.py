# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

ISSUING_BODY = "BuildSuite Issuing Body"


class BuildSuiteIssuingBody(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		disabled: DF.Check
		issuing_body_name: DF.Data
	# end: auto-generated types

	def validate(self):
		self.issuing_body_name = (self.issuing_body_name or "").strip()


def ensure_issuing_body(name):
	"""The Issuing Body record called `name`, created if missing (by code that names a body itself,
	e.g. a tender raised from an estimate). Returns its name, or None for a blank one."""
	name = (name or "").strip()
	if not name:
		return None
	if not frappe.db.exists(ISSUING_BODY, name):
		frappe.get_doc({"doctype": ISSUING_BODY, "issuing_body_name": name}).insert(ignore_permissions=True)
	return name
