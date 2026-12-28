# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from buildsuite_core.utils import client_claim
from buildsuite_core.utils.project import anchor_company_to_project
from buildsuite_core.utils.project_billing import claim_stage_share


class ClientBill(Document):
	"""A claim to the client for work done to date (Progress Claim, RA Bill or Payment Application:
	the site picks the name). Draft, Submitted (with the client), Certified; whether it is invoiced
	or paid is read from its invoice (utils.client_claim.claim_status).

	The status moves only through api.client_bill, and only a draft can be edited. Every figure and
	price is worked out here from the quantities and margins, whoever saves it."""

	def validate(self):
		self._guard_lifecycle()
		anchor_company_to_project(self)
		if self.status == "Draft":
			self._validate_draft()
		client_claim.recompute(self)

	def _guard_lifecycle(self):
		if self.flags.claim_step:
			return
		if self.is_new():
			self.status = "Draft"
			return
		before = self.get_doc_before_save()
		if before and (before.status != "Draft" or self.status != before.status):
			frappe.throw(_("Only a draft claim can be changed, and its status moves through its actions."))

	def _validate_draft(self):
		if self.period_from and getdate(self.period_from) > getdate(self.period_to):
			frappe.throw(_("The period must end on or after the day it starts."))
		self.retention_percent = min(max(self.retention_percent or 0, 0), 100)
		self.margin_percent = client_claim.clean_margin(self.margin_percent)
		self.customer = frappe.db.get_value("Project", self.project, "customer")
		self.customer_name = frappe.db.get_value("Customer", self.customer, "customer_name")
		self.stage_share_percent = claim_stage_share(self.project)
		client_claim.refresh_lines(self)

	def on_trash(self):
		if self.status != "Draft":
			frappe.throw(_("Only a draft can be deleted: the client has seen this claim."))
