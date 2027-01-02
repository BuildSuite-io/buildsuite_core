# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Posts a project's labour, from submitted attendance and timesheets, to its accounts. The rules are
utils/labour_booking.py."""

import frappe
from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import get_accounting_dimensions
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, getdate, today

from buildsuite_core.utils import labour_booking as lb


class LabourCostBooking(Document):
	def validate(self):
		if not lb.books_labour(self.project):
			frappe.throw(
				_("{0} does not book labour cost. Turn on Book Labour Cost on the project first.").format(
					frappe.bold(self.project)
				)
			)
		self.company = frappe.db.get_value("Project", self.project, "company")
		if getdate(self.to_date) > getdate(today()):
			frappe.throw(_("Book Up To cannot be after today."))
		self.posting_date = self.posting_date or self.to_date
		if getdate(self.posting_date) < getdate(self.to_date):
			frappe.throw(_("Posting Date cannot be before Book Up To."))
		if self.docstatus == 0:
			self.set_rows()

	def set_rows(self):
		"""What there is to book, read again on every save of the draft."""
		rows, no_wage = lb.unbooked_rows(self.project, self.to_date)
		self.set("rows", [])
		for r in rows:
			self.append(
				"rows",
				{
					"date": r["date"],
					"employee": r["employee"],
					"employee_name": r["employee_name"],
					"salaried": r["salaried"],
					"regular_hours": r["regular_hours"],
					"ot_hours": r["ot_hours"],
					"amount": r["amount"],
					"source": r["source"],
					"source_name": r["timesheet"] or r["field_attendance"],
					"register_type": r["doctype"],
					"register": r["name"],
				},
			)
		self.salaried_total = flt(sum(r.amount for r in self.rows if r.salaried), 2)
		self.daily_wage_total = flt(sum(r.amount for r in self.rows if not r.salaried), 2)
		self.total_cost = flt(self.salaried_total + self.daily_wage_total, 2)
		if no_wage:
			frappe.msgprint(
				_("Worked but cost nothing, because they had no wage when it was submitted: {0}").format(
					", ".join(no_wage)
				),
				indicator="orange",
				title=_("Workers with no wage"),
			)

	def before_submit(self):
		# One booking of a project at a time: a second one waits here, then finds the rows taken.
		frappe.db.get_value("Project", self.project, "name", for_update=True)
		if not self.rows:
			frappe.throw(
				_("There is no labour to book for {0} up to {1}.").format(
					frappe.bold(self.project), formatdate(self.to_date)
				)
			)
		now = {
			(r["name"], r["amount"], r["salaried"]) for r in lb.unbooked_rows(self.project, self.to_date)[0]
		}
		if now != {(r.register, flt(r.amount, 2), int(r.salaried or 0)) for r in self.rows}:
			frappe.throw(
				_(
					"Attendance or timesheets changed since this was prepared. Save it again, check it, then submit."
				)
			)

	def on_submit(self):
		self.db_set("journal_entry", self.make_journal_entry())

	def on_cancel(self):
		self.ignore_linked_doctypes = ("GL Entry",)
		if self.journal_entry and frappe.db.get_value("Journal Entry", self.journal_entry, "docstatus") == 1:
			je = frappe.get_doc("Journal Entry", self.journal_entry)
			je.flags.ignore_permissions = True
			# This booking still names it: the link is the audit trail, not a reason to refuse.
			je.flags.ignore_links = True
			je.cancel()

	def make_journal_entry(self) -> str:
		cost_center = frappe.get_cached_value("Company", self.company, "cost_center")
		lines = [
			{
				"account": lb.cost_account(self.company),
				"debit_in_account_currency": self.total_cost,
				"project": self.project,
			}
		]
		if self.daily_wage_total:
			payable = lb.payable_account(self.company)
			owed: dict[str, float] = {}
			for r in self.rows:
				if not r.salaried:
					owed[r.employee] = owed.get(r.employee, 0) + flt(r.amount)
			lines += [
				{
					**lb.payable_line(payable, employee),
					"credit_in_account_currency": flt(amount, 2),
					"project": self.project,
				}
				for employee, amount in owed.items()
			]
		if self.salaried_total:
			# No project: this takes the amount out of the company's salary cost.
			lines.append(
				{
					"account": lb.salary_account(self.company),
					"credit_in_account_currency": self.salaried_total,
				}
			)
		if "employee" not in (get_accounting_dimensions() or []):
			for line in lines:
				line.pop("employee", None)

		remark = _("Labour on {0} up to {1}, from attendance and timesheets ({2})").format(
			self.project_name or self.project, formatdate(self.to_date), self.name
		)
		je = frappe.new_doc("Journal Entry")
		je.update(
			{
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": self.posting_date,
				"user_remark": remark,
			}
		)
		for line in lines:
			je.append("accounts", {**line, "cost_center": cost_center, "user_remark": remark})
		je.flags.ignore_permissions = True
		je.flags.labour_checked = True
		je.insert()
		je.submit()
		return je.name
