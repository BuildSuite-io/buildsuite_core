# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""How a task's progress is measured (prototype S509, S514, S519).

Progress is a percentage by default. An Activity task can instead be measured in a quantity: the
task carries the unit (progress_uom) and the whole task in it (progress_total_qty). Both are set on
the task only, by whoever may edit it, and are typed in (not taken from the estimate).

A progress entry on such a task records the quantity done so far (progress_qty, in the task's
unit) and its percentage (cumulative_progress) is worked out from it. Everything that reads the
percentage (lists, project progress, reports) is unchanged.

The rules, enforced here and in the Task Progress Entry controller, so they hold for the web, the
Field app and any other client alike:
- Percentage or unit can change only while the task's progress is zero (no entry above zero).
- The total can be corrected later, but not below the quantity already done; each entry's
  percentage, and the task's progress, are then worked out again.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, flt

MEASURED_TYPE = "Activity"
ENTRY = "Task Progress Entry"
# cumulative_progress is stored to 2 decimals (its field precision).
PCT_PRECISION = 2


def task_measure(uom, total):
	"""(unit, total) when progress is measured in a quantity, else None (a percentage)."""
	uom = (uom or "").strip()
	total = flt(total)
	return (uom, total) if uom and total > 0 else None


def measure_of(task):
	"""The measure of a Task (a doc, a dict or a name)."""
	if isinstance(task, str):
		task = frappe.db.get_value("Task", task, ["progress_uom", "progress_total_qty"], as_dict=True)
	if not task:
		return None
	return task_measure(task.get("progress_uom"), task.get("progress_total_qty"))


# Units that say "the whole thing": nothing to measure progress in.
_LUMP_UNITS = {"ls", "lumpsum", "lot", "job", "item", "sum", "ps", "provisionalsum"}


def measure_from_boq_line(line):
	"""The measure a task made from a BOQ line takes, as Task fields: the line's unit and planned
	quantity. None for a lump sum or a line with no quantity, whose task stays in percent."""
	uom, total = (line.get("unit") or "").strip(), flt(line.get("planned_qty"))
	if not uom or uom == "%" or total <= 0 or re.sub(r"[^a-z]", "", uom.lower()) in _LUMP_UNITS:
		return None
	return {"progress_uom": uom, "progress_total_qty": total}


def pct_from_qty(qty, total):
	"""The percentage a quantity done stands for. It reaches 100 only when the whole total is done,
	and is above 0 whenever anything is."""
	qty, total = flt(qty), flt(total)
	if total <= 0 or qty <= 0:
		return 0
	if qty >= total:
		return 100
	step = 10**-PCT_PRECISION
	return min(max(flt(qty / total * 100, PCT_PRECISION), step), 100 - step)


def qty_from_pct(pct, total):
	"""The quantity a percentage stands for (for a client that sends only the percentage)."""
	return flt(flt(pct) / 100 * flt(total), 3)


def fmt_qty(value):
	"""A quantity without trailing zeros: 315, 12.5."""
	value = flt(value, 3)
	return str(int(value)) if value == int(value) else f"{value:g}"


def qty_done(task_name, measure=None):
	"""Where a task measured in a quantity stands: the most recorded on its entries, or the whole
	total once the task is at 100%. None for a task measured in percent."""
	task = frappe.db.get_value(
		"Task", task_name, ["progress", "progress_uom", "progress_total_qty"], as_dict=True
	)
	measure = measure or (task and measure_of(task))
	if not measure:
		return None
	if flt(task.progress) >= 100:
		return measure[1]
	return max(
		(flt(q) for q in frappe.get_all(ENTRY, filters={"task": task_name}, pluck="progress_qty")),
		default=0,
	)


def progress_recorded(task_name):
	"""True once any entry on the task records progress above zero: the measure is then fixed."""
	return bool(
		frappe.db.exists(ENTRY, {"task": task_name, "cumulative_progress": (">", 0)})
		or frappe.db.exists(ENTRY, {"task": task_name, "progress_qty": (">", 0)})
	)


def _measure_label(measure):
	return measure[0] if measure else _("percent")


def validate_task_measure(doc, method=None):
	"""Task validate: keep the measure clean and apply the rules in the module docstring.

	Only an Activity task takes a quantity: a Milestone has none and an Inspection passes or fails,
	so any other type is measured in percent."""
	if doc.get("type") != MEASURED_TYPE:
		doc.progress_uom = None
		doc.progress_total_qty = 0
		return

	uom = (doc.get("progress_uom") or "").strip() or None
	total = flt(doc.get("progress_total_qty"))
	if uom and total <= 0:
		frappe.throw(_("Give the total quantity of the task, in {0}.").format(uom))
	if total and not uom:
		frappe.throw(_("Pick the unit the task's progress is measured in."))
	doc.progress_uom, doc.progress_total_qty = uom, total if uom else 0

	if doc.is_new():
		return
	before = doc.get_doc_before_save()
	was = measure_of(before) if before else None
	now = task_measure(uom, total)
	if was == now:
		return

	kind_or_unit_changed = (was and was[0]) != (now and now[0])
	if kind_or_unit_changed and progress_recorded(doc.name):
		frappe.throw(
			_("Progress is already recorded in {0}, so it can't change to {1}.").format(
				_measure_label(was), _measure_label(now)
			)
		)
	if was and now and now[1] < was[1]:
		done = qty_done(doc.name, was) or 0
		if now[1] < done:
			frappe.throw(
				_("{0} {1} is already done, so the total can't be less.").format(fmt_qty(done), now[0])
			)
	_apply_measure_to_entries(doc, now)


def _apply_measure_to_entries(task, measure):
	"""Bring the task's entries in line with its new measure, then its progress. The kind and the
	unit only change while every entry is at zero, so those entries just move to the new unit (or
	drop it, for percent). A new total works each entry's percentage out again from its quantity."""
	entries = frappe.get_all(
		ENTRY,
		filters={"task": task.name},
		fields=["name", "entry_date", "cumulative_progress", "progress_qty", "owner"],
		order_by="entry_date asc, creation asc",
	)
	if not entries:
		return
	for e in entries:
		if measure:
			qty = flt(e.progress_qty)
			e.cumulative_progress = pct_from_qty(qty, measure[1])
			values = {"progress_qty": qty, "progress_uom": measure[0]}
		else:
			values = {"progress_qty": 0, "progress_uom": None}
		values["cumulative_progress"] = e.cumulative_progress
		frappe.db.set_value(ENTRY, e.name, values, update_modified=False)

	task.set("task_progress_details", [])
	for e in entries:
		task.append(
			"task_progress_details",
			{"date": e.entry_date, "cumulative_progress": e.cumulative_progress, "user": e.owner},
		)
	task.progress = max((flt(e.cumulative_progress) for e in entries), default=0)
	if task.progress >= 100:
		task.task_status = "Completed"
	elif task.task_status == "Completed":
		# A bigger total takes a finished task back below 100%. ERPNext forces a Completed task's
		# progress to 100, so the native status leaves Completed too (as on an entry's delete).
		task.task_status = "In Progress"
		if task.status == "Completed":
			task.status = "Working"


def entry_quantity(entry, measure):
	"""On a Task Progress Entry of a task measured in a quantity: settle the quantity done, from
	what the client sent, and work the percentage out from it.

	The web and the Field app send the quantity (progress_qty). A client that sends only the
	percentage (an older app) still works: the quantity is worked out from it."""
	uom, total = measure
	before = None if entry.is_new() else entry.get_doc_before_save()
	qty = entry.get("progress_qty")
	if entry.is_new():
		if qty in (None, ""):
			qty = qty_from_pct(entry.cumulative_progress, total)
	elif (
		before
		and flt(qty) == flt(before.progress_qty)
		and flt(entry.cumulative_progress) != flt(before.cumulative_progress)
	):
		qty = qty_from_pct(entry.cumulative_progress, total)
	qty = flt(qty, 3)
	if qty < 0 or qty > total:
		frappe.throw(
			_("The quantity done must be between 0 and {0} {1}.").format(fmt_qty(total), uom),
			title=_("Quantity done"),
		)
	entry.progress_qty = qty
	entry.progress_uom = uom
	entry.cumulative_progress = pct_from_qty(qty, total)


def entry_measure_fields(task_name):
	"""The keys a client needs to file progress on a task: the unit, the total and where it stands
	(all None on a task measured in percent), and whether the measure is still open to change."""
	task = frappe.db.get_value("Task", task_name, ["progress_uom", "progress_total_qty"], as_dict=True)
	measure = measure_of(task) if task else None
	return {
		"progress_uom": measure[0] if measure else None,
		"progress_total_qty": measure[1] if measure else None,
		"progress_qty": qty_done(task_name, measure) if measure else None,
		"measure_locked": cint(progress_recorded(task_name)),
	}
