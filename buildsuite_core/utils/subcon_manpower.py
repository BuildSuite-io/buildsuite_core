# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor manpower: the rules in one place.

The site team records, once a day, how many of a subcontractor's people were on site, by trade
(a Subcontractor Manpower Entry). That count is EVIDENCE, never cost:

- On a Man-day work order (labour supply, paid per man-day) the submitted count IS the quantity:
  a Measurement Book is made from it, and the bill is checked against it.
- On a Measured Quantity or Lump Sum work order the count only cross-checks the claimed quantity
  (quantity per man-day). It never enters a book, unless a row is billable daywork against a line.

Cost reaches the estimate the way it always has: certified book -> bill -> cost code on the work
order line. Nothing here posts cost, so it can never be counted twice against Field Attendance (own
labour) or the bill.

A row is "measured" when a Measurement Book entry names it in `source_manpower_rows`. The book keeps
the row's `measurement_book` stamp in step (sync_measurement_book_rows), so deleting the book frees
the row again. Mirrors frontend/src/utils/subconManpower.js.
"""

import json

import frappe
from frappe import _
from frappe.utils import flt, getdate

from buildsuite_core.utils.full_day import DEFAULT_FULL_DAY_HOURS, is_valid_full_day_hours

ENTRY = "Subcontractor Manpower Entry"
ROW = "Subcontractor Manpower Entry Row"
WORK_ORDER = "Subcontractor Work Order"
MEASUREMENT_BOOK = "Measurement Book"
BILL = "Subcontractor Bill"

BILLING_BASES = ("Measured Quantity", "Man-day", "Lump Sum")
DEFAULT_BILLING_BASIS = "Measured Quantity"
MAN_DAY = "Man-day"


def shift_names() -> list[str]:
	"""The shifts an entry can run on: the Shift Type records, by name. The names are config, not a
	person's data, so every user gets the same list."""
	return frappe.get_all("Shift Type", pluck="name", order_by="name asc")


# A bill whose claimed man-days differ from the recorded ones by more than this is flagged. A
# warning, never a block: the QS decides.
MANPOWER_BILL_TOLERANCE_PCT = 5

# An entry filed more than this many days after the day it records is "filed late". Back-dated
# counts are the ones challenged in a dispute.
LATE_FILING_DAYS = 1

# No more than this many overtime hours per person in a day.
MAX_OT_HOURS_PER_PERSON = 12


def r2(n):
	return round(flt(n), 2)


def billing_basis(wo) -> str:
	basis = (wo.get("billing_basis") if isinstance(wo, dict) else getattr(wo, "billing_basis", None)) or ""
	return basis if basis in BILLING_BASES else DEFAULT_BILLING_BASIS


def is_man_day(wo) -> bool:
	return billing_basis(wo) == MAN_DAY


def row_man_days(headcount, overtime_hours, full_day_hours) -> float:
	"""One man-day per person on the shift, plus overtime hours turned into days at the entry's
	full day. 12 people + 18 OT hours at 9 hours a day = 14."""
	full = flt(full_day_hours) if is_valid_full_day_hours(full_day_hours) else DEFAULT_FULL_DAY_HOURS
	return r2(flt(headcount) + flt(overtime_hours) / full)


def days_late(entry_date, submitted_on) -> int:
	if not entry_date or not submitted_on:
		return 0
	return max(0, (getdate(submitted_on) - getdate(entry_date)).days)


def source_rows(value) -> list[str]:
	"""The manpower row names a Measurement Book entry lists (stored as a JSON list)."""
	if not value:
		return []
	if isinstance(value, list | tuple):
		return [str(v) for v in value if v]
	try:
		parsed = json.loads(value)
	except (TypeError, ValueError):
		return [v.strip() for v in str(value).split(",") if v.strip()]
	return [str(v) for v in parsed if v] if isinstance(parsed, list) else []


def project_scope(project) -> list[str]:
	"""A project and every sub-project under it, at any depth."""
	if not project:
		return []
	out = [project]
	i = 0
	while i < len(out):
		for child in frappe.get_all("Project", filters={"parent_project": out[i]}, pluck="name"):
			if child not in out:
				out.append(child)
		i += 1
	return out


def manpower_log(
	work_order=None,
	projects=None,
	subcontractor=None,
	from_date=None,
	to_date=None,
	billable_only=False,
	work_orders=None,
):
	"""Every SUBMITTED row as a flat record, with its man-days and the book it went into. The one
	reader for the report, the book proposal and the bill check. Oldest first."""
	if work_orders is not None and not work_orders:
		return []
	e = frappe.qb.DocType(ENTRY)
	r = frappe.qb.DocType(ROW)
	q = (
		frappe.qb.from_(e)
		.join(r)
		.on((r.parent == e.name) & (r.parenttype == ENTRY))
		.select(
			e.name.as_("entry"),
			e.date,
			e.shift,
			e.project,
			e.work_order,
			e.subcontractor,
			e.full_day_hours,
			r.name.as_("row"),
			r.trade,
			r.headcount,
			r.overtime_hours,
			r.work_order_line,
			r.billable,
			r.man_days,
			r.measurement_book.as_("mb"),
			r.cost_code_type,
			r.cost_code_group,
			r.cost_code_item,
			r.cost_code_label,
		)
		.where(e.docstatus == 1)
		.orderby(e.date)
		.orderby(e.name)
		.orderby(r.idx)
	)
	if work_order:
		q = q.where(e.work_order == work_order)
	if work_orders is not None:
		q = q.where(e.work_order.isin(list(work_orders)))
	if projects:
		q = q.where(e.project.isin(list(projects)))
	if subcontractor:
		q = q.where(e.subcontractor == subcontractor)
	if from_date:
		q = q.where(e.date >= from_date)
	if to_date:
		q = q.where(e.date <= to_date)
	if billable_only:
		q = q.where(r.billable == 1)
	rows = q.run(as_dict=True)
	for row in rows:
		row["date"] = str(row["date"]) if row["date"] else None
		row["billable"] = bool(row["billable"])
		row["man_days"] = flt(row["man_days"])
	return rows


def value_issues(doc, today=None) -> list[str]:
	"""What is wrong with the values an entry holds, checked on every save (a draft too): a date
	after today, and overtime with nobody on the row or more than MAX_OT_HOURS_PER_PERSON per person.
	Each message names the row as the screen does."""
	issues = []
	if doc.date and today and getdate(doc.date) > getdate(today):
		issues.append(_("The date can't be in the future."))
	for i, r in enumerate(doc.get("rows") or [], start=1):
		people = flt(r.headcount)
		overtime = flt(r.overtime_hours)
		if overtime <= 0:
			continue
		if people <= 0:
			issues.append(_("Row {0}: overtime with nobody on site.").format(i))
		elif overtime > people * MAX_OT_HOURS_PER_PERSON:
			issues.append(
				_("Row {0}: more than {1} overtime hours per person.").format(i, MAX_OT_HOURS_PER_PERSON)
			)
	return issues


def entry_issues(doc, wo=None, today=None) -> list[str]:
	"""What stops an entry being submitted. Each message names the row as the screen does. The
	values (date, overtime) are value_issues', checked on every save."""
	issues = []
	if not doc.project:
		issues.append(_("Pick a project."))
	if not doc.subcontractor:
		issues.append(_("Pick a subcontractor."))
	if not doc.date:
		issues.append(_("Pick the date the people were on site."))
	if not doc.shift:
		issues.append(_("Pick the shift."))
	if wo:
		if wo.docstatus != 1:
			issues.append(_("Work order {0} is not submitted.").format(wo.name))
		if doc.project and wo.project != doc.project:
			issues.append(_("Work order {0} belongs to a different project.").format(wo.name))
		if doc.subcontractor and wo.subcontractor != doc.subcontractor:
			issues.append(_("Work order {0} belongs to a different subcontractor.").format(wo.name))
	rows = doc.get("rows") or []
	if not any(flt(r.headcount) > 0 for r in rows):
		issues.append(_("Enter at least one person on site."))
	line_names = {line.name for line in (wo.lines if wo else [])}
	for i, r in enumerate(rows, start=1):
		people = flt(r.headcount)
		if people <= 0 and flt(r.overtime_hours) <= 0:
			continue  # an empty row is dropped on submit
		if not (r.trade or "").strip():
			issues.append(_("Row {0}: enter a trade.").format(i))
		if r.billable:
			if not r.work_order_line:
				issues.append(
					_("Row {0}: a billable row needs the work order line it bills against.").format(i)
				)
			elif wo and r.work_order_line not in line_names:
				issues.append(_("Row {0}: that line is not on work order {1}.").format(i, wo.name))
	return issues


def duplicate_entry(doc):
	"""Another submitted entry for the same work order, day and shift. A subcontractor's crew can
	work two of its work orders on one day, so the work order is part of the key."""
	return frappe.db.get_value(
		ENTRY,
		{
			"name": ["!=", doc.name or ""],
			"docstatus": 1,
			"project": doc.project,
			"subcontractor": doc.subcontractor,
			"work_order": doc.work_order,
			"date": doc.date,
			"shift": doc.shift,
		},
		"name",
	)


def compare_man_days(claimed, recorded, tolerance_pct=MANPOWER_BILL_TOLERANCE_PCT):
	"""A bill line's check: claimed against recorded man-days, and whether it is off."""
	c = flt(claimed)
	r = flt(recorded)
	diff = r2(c - r)
	pct = round(diff / r * 100, 1) if r else (100.0 if c else 0.0)
	return {
		"claimed": r2(c),
		"recorded": r2(r),
		"diff": diff,
		"pct": pct,
		"flagged": abs(pct) > tolerance_pct,
	}


# --------------------------------------------------------------------------- #
# Keeping the rows' book stamp in step with the books
# --------------------------------------------------------------------------- #
def _refresh_measured_status(entries):
	for name in {n for n in entries if n}:
		rows = frappe.get_all(
			ROW, filters={"parent": name, "parenttype": ENTRY}, fields=["billable", "measurement_book"]
		)
		billable = [r for r in rows if r.billable]
		if not billable:
			status = "Info only"
		else:
			n = sum(1 for r in billable if r.measurement_book)
			status = "Not yet" if n == 0 else "In MB" if n == len(billable) else "Part"
		frappe.db.set_value(ENTRY, name, "measured_status", status, update_modified=False)


def sync_measurement_book_rows(book, deleting=False):
	"""Stamp every manpower row a book's entries list with that book, and free the rows it no longer
	lists (or all of them when the book is deleted). A row already in another book is refused."""
	wanted = set()
	if not deleting:
		for entry in book.get("entries") or []:
			wanted.update(source_rows(entry.get("source_manpower_rows")))
	current = set(frappe.get_all(ROW, filters={"measurement_book": book.name}, pluck="name"))
	touched = set()
	if wanted:
		taken = frappe.get_all(
			ROW,
			filters={"name": ["in", list(wanted)], "measurement_book": ["not in", ["", book.name]]},
			fields=["name", "parent", "measurement_book"],
		)
		taken = [t for t in taken if t.measurement_book]
		if taken:
			t = taken[0]
			frappe.throw(
				_(
					"{0} is already measured in {1}. A day's count can go into one Measurement Book only."
				).format(t.parent, t.measurement_book)
			)
		rows = frappe.get_all(
			ROW,
			filters={"name": ["in", list(wanted)]},
			fields=["name", "parent", "billable"],
		)
		missing = wanted - {r.name for r in rows}
		if missing:
			frappe.throw(
				_("A manpower row this book lists no longer exists: {0}.").format(", ".join(sorted(missing)))
			)
		parents = {r.parent for r in rows}
		submitted = set(
			frappe.get_all(ENTRY, filters={"name": ["in", list(parents)], "docstatus": 1}, pluck="name")
		)
		if parents - submitted:
			frappe.throw(
				_("Only a submitted manpower entry can be measured: {0}.").format(
					", ".join(sorted(parents - submitted))
				)
			)
		for r in rows:
			if r.name not in current:
				frappe.db.set_value(ROW, r.name, "measurement_book", book.name, update_modified=False)
				touched.add(r.parent)
	for name in current - wanted:
		parent = frappe.db.get_value(ROW, name, "parent")
		frappe.db.set_value(ROW, name, "measurement_book", None, update_modified=False)
		touched.add(parent)
	_refresh_measured_status(touched)
