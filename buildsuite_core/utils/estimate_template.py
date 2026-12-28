# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""How an Estimate Template is measured, and what importing it adds to a BOQ (prototype S533).

``measure_by``:

- ``Fixed``: a package that does not change with size (a modular kitchen);
- ``Size``: grows with a size, ``base_size`` in ``size_uom`` (4,000 sq ft);
- ``Unit``: one of something that repeats, ``repeat_unit`` (Floor, Flat); a size for one of them is
  optional.

The quantities on the rows are for the base size. A row grows with the size unless ``scales`` is off
(the main door of a house stays one door).

``plan_import`` is the one place an import is worked out: the window shows the plan and
``api.boq.import_template`` writes exactly that plan."""

import math
import re

import frappe
from frappe import _
from frappe.utils import cint, flt

MEASURES = ("Fixed", "Size", "Unit")
MAX_COPIES = 100
MAX_IMPORT_LINES = 1000
DEFAULT_GROUP = "General"

# Counted things come whole: 1.3 x 8 doors is 11 doors, not 10.4.
_COUNTED = {
	"nos",
	"no",
	"each",
	"ea",
	"pc",
	"pcs",
	"piece",
	"pair",
	"set",
	"unit",
	"point",
	"points",
}


def is_counted(uom) -> bool:
	return re.sub(r"[^a-z]", "", (uom or "").lower()) in _COUNTED


def measure_of(tpl) -> frappe._dict:
	"""The template's measure, cleaned. A template that says nothing is Fixed."""
	by = tpl.get("measure_by") if tpl.get("measure_by") in MEASURES else "Fixed"
	size, uom = flt(tpl.get("base_size")), (tpl.get("size_uom") or "").strip()
	sized = by != "Fixed" and size > 0 and bool(uom)
	return frappe._dict(
		by=by,
		unit=((tpl.get("repeat_unit") or "").strip() or "Unit") if by == "Unit" else "",
		sized=sized,
		size=size if sized else 0,
		uom=uom if sized else "",
	)


def validate_measure(doc):
	"""Refuse a measure that cannot be used, and clear the fields that do not apply to it."""
	doc.measure_by = doc.measure_by if doc.measure_by in MEASURES else "Fixed"
	doc.repeat_unit = (doc.repeat_unit or "").strip() if doc.measure_by == "Unit" else ""
	doc.size_uom = (doc.size_uom or "").strip()
	if doc.measure_by == "Unit" and not doc.repeat_unit:
		frappe.throw(_("Say what repeats, such as Floor."))
	if flt(doc.base_size) < 0:
		frappe.throw(_("The base size cannot be negative."))
	if doc.measure_by == "Size" and not flt(doc.base_size):
		frappe.throw(_("Give the base size the quantities are for."))
	if doc.measure_by != "Fixed" and flt(doc.base_size) and not doc.size_uom:
		frappe.throw(_("Give the unit of the size, such as sq ft."))
	if doc.measure_by == "Fixed" or not flt(doc.base_size):
		doc.base_size = 0
		doc.size_uom = ""


def template_rows(tpl) -> list:
	"""The template's rows with what an import would use: the unit and the current rate of the
	assembly or rate, and whether it still exists."""
	assemblies = _current(
		"Assembly", [r.assembly for r in tpl.rows], ["assembly_name", "uom", "rate_per_unit"]
	)
	rates = _current(
		"Construction Rate Master", [r.resource for r in tpl.rows], ["rate_name", "uom", "current_rate"]
	)
	out = []
	for row in tpl.rows:
		is_assembly = row.line_type == "Assembly"
		ref = row.assembly if is_assembly else row.resource
		label, uom, rate = (assemblies if is_assembly else rates).get(ref) or (None, None, None)
		out.append(
			frappe._dict(
				line_type=row.line_type,
				assembly=row.assembly if is_assembly else None,
				resource=None if is_assembly else row.resource,
				found=rate is not None,
				description=row.description or label or ref or "",
				group_name=(row.group_name or "").strip() or DEFAULT_GROUP,
				unit=uom or row.uom or "Nos",
				rate=flt(rate),
				qty=flt(row.placeholder_qty),
				scales=cint(row.scales),
				cost_head=row.cost_head or "",
			)
		)
	return out


def _current(doctype, names, fields) -> dict:
	names = list({n for n in names if n})
	if not names:
		return {}
	rows = frappe.get_all(
		doctype, filters={"name": ("in", names)}, fields=["name", *fields], limit=len(names)
	)
	return {r.name: (r[fields[0]], r[fields[1]], flt(r[fields[2]])) for r in rows}


def scaled_qty(row, factor) -> float:
	if not row.scales or factor == 1:
		return row.qty
	qty = flt(row.qty * factor, 2)
	return float(math.ceil(qty)) if is_counted(row.unit) else qty


def _whole(value):
	"""A whole number, or None when blank. Anything else is refused by the caller (False)."""
	if value in (None, ""):
		return None
	number = flt(value)
	return cint(number) if number == int(number) else False


def _copy_names(options, default_unit):
	"""(names, range, issue). "Floor 3", "Floor 4"; one copy with no numbers is just the name."""
	base = (options.get("unit_name") if options.get("unit_name") is not None else default_unit).strip()
	if not base:
		return [], "", _("Say what each copy is called, such as Floor.")
	first = _whole(options.get("from_no", 1))
	last = _whole(options.get("to_no", options.get("from_no", 1)))
	if first is False or last is False:
		return [], "", _("Use whole numbers for from and to.")
	if first is None and last is None:
		return [base], base, None
	first = last if first is None else first
	last = first if last is None else last
	if last < first:
		return [], "", _('"To" is before "from".')
	if last - first + 1 > MAX_COPIES:
		return [], "", _("At most {0} copies at a time.").format(MAX_COPIES)
	names = [f"{base} {n}" for n in range(first, last + 1)]
	return names, names[0] if first == last else _("{0} {1} to {2}").format(base, first, last), None


def plan_import(tpl, options=None, existing=()) -> frappe._dict:
	"""What an import would add. ``options``: ``name`` (goes in front of every group), ``size``,
	``unit_name`` / ``from_no`` / ``to_no`` (the copies) and ``mode`` (``separate`` / ``combined``).
	``existing`` is the group names already on the BOQ.

	``groups`` is ``[{name, lines}]``; ``per_copy`` the cost of one, ``total`` of all; ``per_size``
	the cost for one unit of size; ``issue`` why it cannot be imported; ``note`` something to know."""
	options = frappe._dict(options or {})
	rows = template_rows(tpl)
	measure = measure_of(tpl)
	plan = frappe._dict(
		groups=[],
		copies=0,
		lines=0,
		per_copy=0,
		total=0,
		per_size=None,
		issue=None,
		note=None,
		measure=measure,
	)
	if not rows:
		plan.issue = _("This template has no lines yet.")
		return plan

	factor, size = 1, measure.size
	if measure.sized:
		if options.get("size") is not None:
			size = flt(options.size)
		if size <= 0:
			plan.issue = _("Give the size in {0}.").format(measure.uom)
			return plan
		factor = size / measure.size
	names, span = [""], ""
	if measure.by == "Unit":
		names, span, plan.issue = _copy_names(options, measure.unit)
		if plan.issue:
			return plan

	one = [_line(r, scaled_qty(r, factor)) for r in rows]
	plan.copies = len(names)
	plan.per_copy = sum(line.amount for line in one)
	plan.total = plan.per_copy * len(names)
	if measure.sized:
		plan.per_size = plan.per_copy / size

	prefix = (options.get("name") or "").strip()
	if measure.by == "Unit" and options.get("mode") != "combined":
		# One group per copy, so each floor can be a work package of its own.
		plan.groups = [{"name": _joined(prefix, n), "lines": one} for n in names]
	else:
		groups = {}
		for line in one:
			group = groups.setdefault(
				line.group_name.lower(), {"name": _joined(prefix, span, line.group_name), "lines": []}
			)
			group["lines"].append(_line(line, flt(line.qty * len(names), 2)))
		plan.groups = list(groups.values())
	plan.lines = sum(len(g["lines"]) for g in plan.groups)
	_check_plan(plan, rows, existing, named=bool(prefix) or measure.by == "Unit")
	return plan


def _line(row, qty) -> frappe._dict:
	return frappe._dict(row, qty=qty, amount=qty * row.rate)


def _joined(*parts) -> str:
	return " · ".join(p for p in parts if p)


def _check_plan(plan, rows, existing, named):
	missing = [r.description for r in rows if not r.found]
	taken = {(n or "").strip().lower() for n in existing}
	clash = [g["name"] for g in plan.groups if g["name"].lower() in taken]
	if missing:
		plan.issue = _(
			"These lines point to an assembly or rate that no longer exists: {0}. Fix the template first."
		).format(", ".join(missing[:5]))
	elif plan.lines > MAX_IMPORT_LINES:
		plan.issue = _(
			"That is {0} lines, and at most {1} go in at a time. Import fewer copies, or combine them."
		).format(plan.lines, MAX_IMPORT_LINES)
	elif clash and named:
		plan.issue = _("Already in this BOQ: {0}. Use another name or other numbers.").format(
			", ".join(clash[:5])
		)
	elif clash:
		plan.note = _(
			"This BOQ already has {0}, so the new lines join what is there. Give a name to keep them apart."
		).format(", ".join(clash[:5]))


def next_group_code(used) -> str:
	"""The next free BOQ group code: A to Z, AA, AB..."""
	taken = {(c or "").upper() for c in used}
	number = 0
	while True:
		number += 1
		code, n = "", number
		while n > 0:
			n, letter = divmod(n - 1, 26)
			code = chr(65 + letter) + code
		if code not in taken:
			return code


def item_code_allocator(used):
	"""Gives each new BOQ line a code no other line in the BOQ has: the one asked for when it is
	free, else the next free number."""
	taken = {(c or "").lower() for c in used if c}
	counter = 0

	def allocate(code=None):
		nonlocal counter
		code = (code or "").strip()
		if not code or code.lower() in taken:
			counter += 1
			while str(counter) in taken:
				counter += 1
			code = str(counter)
		taken.add(code.lower())
		return code

	return allocate
