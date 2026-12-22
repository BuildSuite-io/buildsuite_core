# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor Manpower Entry: one subcontractor on one project for one day and shift; its rows
are trades with a headcount and overtime hours. Draft -> Submitted -> Cancelled (+ Amend).

Who: the site team files and submits its own; a PM, QS or admin (anyone who may cancel) may also
edit, submit or delete anyone's draft. A submitted entry is evidence for the Measurement Book and
the bill, so it can't be cancelled while a row is in a book. It never posts cost."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime, nowdate

from buildsuite_core.utils.full_day import get_full_day_hours
from buildsuite_core.utils.project import anchor_company_to_project
from buildsuite_core.utils.subcon_manpower import (
	ENTRY,
	WORK_ORDER,
	duplicate_entry,
	entry_issues,
	r2,
	row_man_days,
	value_issues,
)


def is_manpower_manager(user=None) -> bool:
	"""PM, QS and admins: may edit, submit or delete anyone's draft, and cancel a submitted one."""
	return bool(frappe.has_permission(ENTRY, "cancel", user=user))


class SubcontractorManpowerEntry(Document):
	def validate(self):
		self._require_own_or_manager()
		self._default_from_work_order()
		if self.shift and not frappe.db.exists("Shift Type", self.shift):
			frappe.throw(_("{0} is not a Shift Type.").format(self.shift))
		anchor_company_to_project(self)
		self._validate_work_order_matches()
		self._normalise_rows()
		self._compute()
		values = value_issues(self, today=nowdate())
		if values:
			frappe.throw("<br>".join(values), title=_("This entry can't be saved yet"))

	def before_submit(self):
		self._require_own_or_manager()
		wo = frappe.get_doc(WORK_ORDER, self.work_order) if self.work_order else None
		issues = entry_issues(self, wo=wo, today=nowdate())
		dup = duplicate_entry(self)
		if dup:
			issues.append(
				_(
					"{0} already records this subcontractor on {1} ({2} shift). Cancel it first, or correct that one."
				).format(dup, frappe.format(self.date, "Date"), _(self.shift or "Day"))
			)
		if issues:
			frappe.throw("<br>".join(issues), title=_("This entry can't be submitted yet"))
		# Empty trades are noise. The full day is fixed now and never re-resolved.
		self.set("rows", [r for r in self.rows if cint(r.headcount) > 0])
		self.full_day_hours = get_full_day_hours(self.project, self.company)
		self.submitted_on = now_datetime()
		self._compute()
		self.measured_status = "Not yet" if any(r.billable for r in self.rows) else "Info only"

	def before_cancel(self):
		books = sorted({r.measurement_book for r in self.rows if r.measurement_book})
		if books:
			frappe.throw(
				_("Already measured in {0}. Remove it from the Measurement Book first.").format(
					", ".join(books)
				)
			)

	def on_trash(self):
		self._require_own_or_manager()

	def _require_own_or_manager(self):
		if self.is_new() or frappe.flags.in_install or frappe.flags.in_patch:
			return
		if self.owner != frappe.session.user and not is_manpower_manager():
			frappe.throw(
				_("Only the person who filed {0}, or a PM or QS, can change it.").format(self.name),
				frappe.PermissionError,
			)

	def _default_from_work_order(self):
		if not self.work_order:
			return
		wo = frappe.db.get_value(WORK_ORDER, self.work_order, ["project", "subcontractor"], as_dict=True)
		if not wo:
			return
		self.project = self.project or wo.project
		self.subcontractor = self.subcontractor or wo.subcontractor

	def _validate_work_order_matches(self):
		if not self.work_order:
			return
		wo = frappe.db.get_value(WORK_ORDER, self.work_order, ["project", "subcontractor"], as_dict=True)
		if wo and wo.project != self.project:
			frappe.throw(_("Work order {0} belongs to a different project.").format(self.work_order))
		if wo and wo.subcontractor != self.subcontractor:
			frappe.throw(_("Work order {0} belongs to a different subcontractor.").format(self.work_order))

	def _normalise_rows(self):
		for r in self.rows:
			r.trade = (r.trade or "").strip()
			r.headcount = max(0, cint(r.headcount))
			r.overtime_hours = max(0.0, r2(r.overtime_hours))
			r.billable = 1 if r.billable else 0
			if not r.billable:
				r.work_order_line = None

	def _compute(self):
		full_day = self.full_day_hours or get_full_day_hours(self.project, self.company)
		for r in self.rows:
			r.man_days = row_man_days(r.headcount, r.overtime_hours, full_day)
		self.total_headcount = sum(cint(r.headcount) for r in self.rows)
		self.total_man_days = r2(sum(flt(r.man_days) for r in self.rows))
