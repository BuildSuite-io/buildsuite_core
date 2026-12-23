# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

WORK_ORDER = "Subcontractor Work Order"


def previously_billed_by_line(work_order, exclude_bill=None):
	"""Sum of `this_period_qty` already claimed on each SOV line by the WO's other
	SUBMITTED Subcontractor Bills. Used to derive a fresh bill's this-period qty
	(measured-to-date minus what earlier bills already billed)."""
	bills = frappe.get_all(
		"Subcontractor Bill",
		filters={"work_order": work_order, "docstatus": 1},
		pluck="name",
	)
	if exclude_bill and exclude_bill in bills:
		bills.remove(exclude_bill)
	out = {}
	if not bills:
		return out
	rows = frappe.get_all(
		"Subcontractor Bill Line",
		filters={"parent": ["in", bills]},
		fields=["work_order_line", "this_period_qty"],
	)
	for r in rows:
		key = r.work_order_line or ""
		out[key] = out.get(key, 0) + flt(r.this_period_qty)
	return out


def claimed_in_other_drafts(work_order, exclude_bill=None):
	"""What the WO's other DRAFT bills claim on each SOV line, and those drafts' names. A new or
	re-derived draft leaves this out of its own this-period qty, so two drafts don't both claim
	the same measured work (SubcontractorBill._validate_not_billed_twice is what actually stops a
	double claim, on submit). Only drafts raised before `exclude_bill` count: the older draft keeps
	its claim, a newer one gets what is left."""
	filters = {"work_order": work_order, "docstatus": 0}
	if exclude_bill and frappe.db.exists("Subcontractor Bill", exclude_bill):
		filters["name"] = ["!=", exclude_bill]
		filters["creation"] = ["<", frappe.db.get_value("Subcontractor Bill", exclude_bill, "creation")]
	drafts = frappe.get_all("Subcontractor Bill", filters=filters, pluck="name", order_by="creation asc")
	out = {}
	if not drafts:
		return out, []
	for r in frappe.get_all(
		"Subcontractor Bill Line",
		filters={"parent": ["in", drafts]},
		fields=["work_order_line", "this_period_qty"],
	):
		key = r.work_order_line or ""
		out[key] = out.get(key, 0) + flt(r.this_period_qty)
	return out, drafts


class SubcontractorBill(
	Document
):  # nosemgrep: frappe-modifying-but-not-comitting-other-method -- validate() helpers set self.* fields, persisted by the normal save (db_set not appropriate in validate)
	def validate(self):
		self._sync_from_work_order()
		if self.work_order and not self.is_direct:
			self._require_submitted_work_order()
		self._assign_ra_no()
		self._default_expense_account()
		self._validate_account_companies()
		self._resolve_tds_rate()
		self._compute_totals()
		self._sync_status()

	def _default_expense_account(self):
		if self.expense_account or not self.company:
			return
		from buildsuite_core.utils.subcontract_billing import settings_expense_account_for

		self.expense_account = settings_expense_account_for(self.company)

	def _validate_account_companies(self):
		"""The tax template, tax-row accounts and expense account must all belong to the bill's
		company (which is anchored to the project). Caught here with a clear message rather than
		as a cryptic Purchase Invoice error on submit — the generated PI validates the same."""
		if not self.company:
			return

		def _belongs(account, doctype="Account"):
			company = frappe.db.get_value(doctype, account, "company")
			return not company or company == self.company

		if self.taxes_and_charges and not _belongs(
			self.taxes_and_charges, "Purchase Taxes and Charges Template"
		):
			frappe.throw(
				_(
					"Tax template {0} belongs to a different company — pick one for {1} (this project's company)."
				).format(frappe.bold(self.taxes_and_charges), frappe.bold(self.company))
			)
		for t in self.taxes:
			if t.account_head and not _belongs(t.account_head):
				frappe.throw(
					_("Tax row #{0}: account {1} does not belong to company {2}.").format(
						t.idx, frappe.bold(t.account_head), frappe.bold(self.company)
					)
				)
		if self.expense_account and not _belongs(self.expense_account):
			frappe.throw(
				_("Expense account {0} does not belong to company {1}.").format(
					frappe.bold(self.expense_account), frappe.bold(self.company)
				)
			)

	def before_submit(self):
		if not self.lines:
			frappe.throw(_("Add at least one line before submitting."))
		if self.work_order and not self.is_direct:
			self._validate_not_billed_twice()
		if flt(self.gross) <= 0:
			frappe.throw(_("Nothing to bill: this period's value is zero."))
		if not self.subcontractor:
			frappe.throw(_("A subcontractor is required."))

	def on_submit(self):
		from buildsuite_core.utils.subcontract_billing import generate_purchase_invoice

		self.purchase_invoice = generate_purchase_invoice(self)
		self.db_set("purchase_invoice", self.purchase_invoice)
		self._persist_status()

	def before_cancel(self):
		# Cancelling voids the bill and its Purchase Invoice — blocked while payments exist
		# against it (the Payment Entries must be deleted first).
		if self.purchase_invoice:
			pes = frappe.get_all(
				"Payment Entry Reference",
				filters={
					"reference_doctype": "Purchase Invoice",
					"reference_name": self.purchase_invoice,
					"docstatus": 1,
				},
				pluck="parent",
			)
			if pes:
				frappe.throw(
					_("Cannot cancel {0}: delete its payment entries first ({1}).").format(
						self.name, ", ".join(sorted(set(pes)))
					)
				)

	def on_cancel(self):
		self._cancel_purchase_invoice()
		self._persist_status()

	# --- helpers ----------------------------------------------------------

	def _validate_not_billed_twice(self):
		"""A line may claim at most what is measured to date less what the WO's SUBMITTED bills have
		already billed, worked out now, not when the draft was raised: a draft's own figures go stale
		as soon as another bill on the same work order is submitted. The work order is locked so two
		bills submitted at once can't both pass. Measured and previously billed are refreshed on the
		bill so it records what it was checked against."""
		from buildsuite_core.api.subcontract import get_wo_measurements

		frappe.db.get_value(WORK_ORDER, self.work_order, "name", for_update=True)
		measured = get_wo_measurements(self.work_order).get("measured_by_line", {})
		previous = previously_billed_by_line(self.work_order, exclude_bill=self.name)
		over = []
		for row in self.lines:
			m = flt(measured.get(row.work_order_line, 0))
			p = flt(previous.get(row.work_order_line, 0))
			row.measured_qty_to_date = m
			row.previous_qty = p
			left = max(0.0, m - p)
			if flt(row.this_period_qty) > left + 1e-9:
				over.append(
					_("{0}: claims {1}, only {2} is left to bill ({3} measured, {4} already billed)").format(
						row.scope or row.work_order_line, flt(row.this_period_qty), left, m, p
					)
				)
		if over:
			frappe.throw(
				_("This bill claims work already billed on {0}:").format(self.work_order)
				+ "<br>"
				+ "<br>".join(over)
				+ "<br>"
				+ _("Re-open the bill to take the quantities still to bill, or delete it."),
				title=_("Already billed"),
			)

	def _sync_from_work_order(self):
		"""WO bills inherit party/project/retention from the Work Order. Direct bills carry
		their own (subcontractor + project entered on the form)."""
		if self.work_order and not self.is_direct:
			wo = frappe.db.get_value(
				WORK_ORDER,
				self.work_order,
				["subcontractor", "subcontractor_name", "project", "retention_percent"],
				as_dict=True,
			)
			if wo:
				self.subcontractor = wo.subcontractor
				self.subcontractor_name = wo.subcontractor_name
				self.project = wo.project
				if self.retention_percent in (None, ""):
					self.retention_percent = wo.retention_percent
		elif self.subcontractor and not self.subcontractor_name:
			self.subcontractor_name = frappe.db.get_value("Supplier", self.subcontractor, "supplier_name")

		# Company is anchored to the PROJECT (required on every bill) — the accounting
		# dimension the generated PI validates against. Never the Work Order, whose company
		# could have drifted.
		if self.project:
			self.company = frappe.db.get_value("Project", self.project, "company")

	def _require_submitted_work_order(self):
		# The Work Order is natively submittable now — only a SUBMITTED WO is a committed
		# order you can bill progress against (drafts aren't committed; cancelled are void).
		if frappe.db.get_value(WORK_ORDER, self.work_order, "docstatus") != 1:
			frappe.throw(_("A bill can only be raised against a submitted work order."))

	def _assign_ra_no(self):
		if self.ra_no:
			return
		# WO bills sequence per work order; direct bills sequence per subcontractor.
		if self.work_order and not self.is_direct:
			scope = {"work_order": self.work_order}
		else:
			scope = {"subcontractor": self.subcontractor, "is_direct": 1}
		existing = frappe.get_all(
			"Subcontractor Bill",
			filters={**scope, "docstatus": ["<", 2], "name": ["!=", self.name or ""]},
			pluck="ra_no",
		)
		self.ra_no = max([r for r in existing if r] or [0]) + 1

	def _resolve_tds_rate(self):
		"""Best-effort withholding rate for the PREVIEW waterfall, read from the chosen
		Tax Withholding Category. The authoritative TDS is computed by ERPNext on the PI."""
		self.tds_rate = 0
		if not (self.apply_tds and self.tax_withholding_category):
			return
		rows = frappe.get_all(
			"Tax Withholding Rate",
			filters={"parent": self.tax_withholding_category},
			fields=["tax_withholding_rate", "from_date", "to_date"],
		)
		rate = 0
		for r in rows:
			if (
				r.from_date
				and self.date
				and str(r.from_date) <= str(self.date)
				and (not r.to_date or str(self.date) <= str(r.to_date))
			):
				rate = flt(r.tax_withholding_rate)
				break
		if not rate and rows:
			rate = flt(rows[0].tax_withholding_rate)
		self.tds_rate = rate

	def _compute_totals(self):
		"""The prototype waterfall: gross → (net discount) → taxable → +taxes → grand total
		→ (grand discount) → invoice value → minus tds, retention, advance → net payable."""
		gross = 0.0
		for row in self.lines:
			# WO lines carry qty x rate. A direct line carries a typed amount, stored as one unit
			# at that amount so the line reads (and posts) as qty 1, not qty 0.
			if self.is_direct:
				row.this_period_qty = 1
				row.rate = flt(row.this_period_amount)
			elif flt(row.this_period_qty) and flt(row.rate):
				row.this_period_amount = flt(row.this_period_qty) * flt(row.rate)
			gross += flt(row.this_period_amount)
		self.gross = gross

		net_discount = grand_discount = 0.0
		disc_pct = flt(self.additional_discount_percentage)
		disc_amt = flt(self.discount_amount)
		if self.additional_discount_on == "Net Total":
			net_discount = disc_amt or (gross * disc_pct / 100.0)
		elif self.additional_discount_on == "Grand Total":
			grand_discount = disc_amt  # % on grand total resolved below once grand known

		self.taxable_value = max(0.0, gross - net_discount)

		total_taxes = 0.0
		for t in self.taxes:
			t.tax_amount = flt(self.taxable_value) * flt(t.rate) / 100.0
			total_taxes += flt(t.tax_amount)
		self.total_taxes = total_taxes
		self.grand_total = flt(self.taxable_value) + total_taxes

		if self.additional_discount_on == "Grand Total" and not grand_discount:
			grand_discount = flt(self.grand_total) * disc_pct / 100.0
		self.invoice_value = max(0.0, flt(self.grand_total) - grand_discount)

		self.tds_amount = flt(self.taxable_value) * flt(self.tds_rate) / 100.0 if self.apply_tds else 0.0
		self.retention_amount = flt(self.taxable_value) * flt(self.retention_percent) / 100.0
		self.net_payable = max(
			0.0,
			flt(self.invoice_value)
			- flt(self.tds_amount)
			- flt(self.retention_amount)
			- flt(self.advance_recovery),
		)

	def _status_for_docstatus(self):
		return {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def _sync_status(self):
		"""validate: the status follows the docstatus, written by the save that runs validate."""
		self.status = self._status_for_docstatus()

	def _persist_status(self):
		"""on_submit / on_cancel run after Frappe has written the document (and cancel runs no
		validate), so the status is written here, or a cancelled bill would stay "Submitted"."""
		self.db_set("status", self._status_for_docstatus())

	def _cancel_purchase_invoice(self):
		if not self.purchase_invoice:
			return
		pi = frappe.db.exists("Purchase Invoice", self.purchase_invoice)
		if not pi:
			return
		doc = frappe.get_doc("Purchase Invoice", self.purchase_invoice)
		if doc.docstatus == 1:
			paid = flt(doc.grand_total) - flt(doc.outstanding_amount)
			if paid > 0:
				frappe.throw(
					_(
						"This bill's Purchase Invoice has payments against it. Cancel the Payment Entries first."
					)
				)
			doc.flags.ignore_permissions = True
			doc.cancel()

	@frappe.whitelist()
	def fetch_lines(self):
		"""Rebuild the bill lines from the Work Order's schedule of values, deriving
		this-period qty = certified measured-to-date - previously billed - what the WO's other
		drafts already claim, per line.

		A line's cost code starts as the Work Order line's. Once the bill has its own (changed or
		cleared on the Draft), a rebuild keeps it: the bill's code is where its Actual goes, while
		the Work Order keeps its own for Committed."""
		from buildsuite_core.api.subcontract import get_wo_measurements
		from buildsuite_core.utils import cost_code

		if not self.work_order:
			frappe.throw(_("Select a Work Order first."))

		measured = get_wo_measurements(self.work_order).get("measured_by_line", {})
		previous = previously_billed_by_line(self.work_order, exclude_bill=self.name)
		in_drafts, _drafts = claimed_in_other_drafts(self.work_order, exclude_bill=self.name)
		wo = frappe.get_doc(WORK_ORDER, self.work_order)
		own_codes = {r.work_order_line: cost_code.copy(r) for r in self.lines if r.work_order_line}

		self.set("lines", [])
		for row in wo.lines:
			m = flt(measured.get(row.name, 0))
			p = flt(previous.get(row.name, 0))
			tpq = max(0.0, m - p - flt(in_drafts.get(row.name, 0)))
			self.append(
				"lines",
				{
					"work_order_line": row.name,
					"scope": row.scope,
					**own_codes.get(row.name, cost_code.copy(row)),
					"uom": row.uom,
					"rate": row.rate,
					"measured_qty_to_date": m,
					"previous_qty": p,
					"this_period_qty": tpq,
					"this_period_amount": tpq * flt(row.rate),
				},
			)
		self._compute_totals()
		return self.as_dict()
