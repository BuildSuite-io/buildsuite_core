# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Cost codes: the four stored fields and the picker object, converted one way or the other.

A cost code is stored as four fields on a document or a line: cost_code_type ("Group" | "Item"),
cost_code_group, cost_code_item and cost_code_label. BuildSuite doctypes use them as they are;
ERPNext doctypes carry them as custom fields, so `prefix="custom_"` (Purchase Order Item, Material
Request Item, RFQ / Supplier Quotation Item, Stock Entry, Journal Entry Account, Timesheet Detail).

The SPA and the API speak the picker object {type: "group" | "item", group_code, item_code, label}
(CostCodePicker.vue). These helpers are the one place that turns one into the other. They keep the
differences the readers have always had, through explicit options (see from_fields).

It also holds the project's valid codes (project_codes) and the check that a stored code is on the
project's approved estimate (validate), used by Timesheet, Machinery Usage and Field Attendance."""

import frappe
from frappe import _

FIELDS = ("cost_code_type", "cost_code_group", "cost_code_item", "cost_code_label")


def fields(prefix: str = "") -> tuple:
	"""The four field names, with the prefix ("" or "custom_")."""
	return tuple(prefix + f for f in FIELDS)


def to_fields(code, prefix: str = "") -> dict:
	"""Picker object -> the four stored fields.

	Anything that is not a non-empty dict (None, {}, a string) gives four blanks. Only a lowercase
	"item" type stores "Item"; any other type (or none, or a Title-case "Item") stores "Group". The
	other three are copied as sent, blanks as "". Nothing is checked against the estimate here."""
	if not code or not isinstance(code, dict):
		return dict.fromkeys(fields(prefix), "")
	return {
		f"{prefix}cost_code_type": "Item" if code.get("type") == "item" else "Group",
		f"{prefix}cost_code_group": code.get("group_code") or "",
		f"{prefix}cost_code_item": code.get("item_code") or "",
		f"{prefix}cost_code_label": code.get("label") or "",
	}


def from_fields(row, prefix: str = "", coded_by: str = "label", fallback_prefix: str | None = None):
	"""The four stored fields of `row` -> picker object, or None when the row is uncoded.

	coded_by says what makes a row coded, as each reader has always done:
	  "label" (procurement lines, expense lines, timesheet rows): it has a label, so a label alone
	          reads as a code with an empty group, and codes without a label read as None;
	  "codes" (labour register rows): it has a group or an item code, whatever the label.
	fallback_prefix: when the row's own code is blank, read the code stored on the same row under
	this prefix instead (the labour rows carry their sheet's header code as "fa_cost_code_*").

	The type is lowercased ("" when blank), the group and label are "" when blank and the item is
	None when blank."""
	for p in (prefix,) if fallback_prefix is None else (prefix, fallback_prefix):
		if coded_by == "label":
			coded = row.get(f"{p}cost_code_label")
		else:
			coded = row.get(f"{p}cost_code_group") or row.get(f"{p}cost_code_item")
		if coded:
			return {
				"type": (row.get(f"{p}cost_code_type") or "").lower(),
				"group_code": row.get(f"{p}cost_code_group") or "",
				"item_code": row.get(f"{p}cost_code_item") or None,
				"label": row.get(f"{p}cost_code_label") or "",
			}
	return None


def copy(row, prefix: str = "", to_prefix: str = "") -> dict:
	"""The four stored values of `row` (fields read with `prefix`), keyed with `to_prefix`, each blank
	as "". No row gives four blanks. For copying a code from one document to another (a timesheet row
	or an attendance row into its register) and for flat API reads that blank NULLs."""
	return {to_prefix + f: (row.get(prefix + f) if row else "") or "" for f in FIELDS}


def clear(obj, prefix: str = "") -> None:
	"""Blank the four fields on a document or a row."""
	for f in fields(prefix):
		obj.set(f, "")


def project_codes(project) -> list:
	"""The project's cost codes, with no permission check: for server-side validation of a
	document being saved (a code must be on the estimate), which reads no data back to the user.
	The whitelisted reader is api.subcontract.get_project_cost_codes (Project read).

	Every group then every item of every APPROVED BOQ of the project (a draft or submitted BOQ is
	not costed against): [{type: "Group" | "Item", group_code, item_code, label}], groups sorted by
	code with item_code "", items by code. Labels are "<code> · <group name>" and
	"<code> · <first 50 characters of the description>". Two Approved BOQs list their codes twice."""
	if not project:
		return []
	boqs = frappe.get_all("BOQ", filters={"project": project, "status": "Approved"}, pluck="name")
	if not boqs:
		return []

	# group name by (boq, code) so items can show their group.
	groups = frappe.get_all("BOQ Group", filters={"boq": ["in", boqs]}, fields=["name", "code", "group_name"])
	group_code_by_name = {g.name: g.code for g in groups}

	out = []
	for g in sorted(groups, key=lambda g: g.code or ""):
		out.append(
			{
				"type": "Group",
				"group_code": g.code,
				"item_code": "",
				"label": f"{g.code} · {g.group_name}",
			}
		)
	items = frappe.get_all(
		"BOQ Item",
		filters={"boq": ["in", boqs]},
		fields=["code", "description", "boq_group"],
		order_by="code asc",
	)
	for it in items:
		desc = (it.description or "")[:50]
		out.append(
			{
				"type": "Item",
				"group_code": group_code_by_name.get(it.boq_group, ""),
				"item_code": it.code,
				"label": f"{it.code} · {desc}",
			}
		)
	return out


def find(codes: list, group_code, item_code) -> dict | None:
	"""The entry of `codes` (from project_codes) a stored code matches, or None. A code with an item
	is matched against the items by item code alone (its group is not checked); a code without one
	against the groups by group code. The stored type plays no part."""
	is_item = bool(item_code)
	for c in codes:
		if is_item and c["type"] == "Item" and c["item_code"] == item_code:
			return c
		if not is_item and c["type"] == "Group" and c["group_code"] == group_code:
			return c
	return None


def validate(
	project,
	obj,
	where=None,
	*,
	prefix: str = "",
	codes: list | None = None,
	error=None,
	none_as_blank: bool = False,
) -> dict:
	"""Check that the code stored on `obj` (a coded document or row, fields read with `prefix`) is
	on the approved estimate of `project`, and rewrite its four fields from the estimate: the type
	from whether it has an item, the group and label from the estimate's entry, the item "" for a
	group. A wrong group sent with a valid item is corrected, never refused. Returns the entry.

	The caller decides everything around the check, as each doctype always has: whether an uncoded
	or project-less object gets here, the project-change rule, and whether submit checks again.

	codes: the project's codes when the caller already has them (else read with project_codes).
	error: a callable given the code (item, else group) and returning the message to throw; without
	one the message is "<where>: cost code <code> is not in the approved estimate of this project."
	none_as_blank: write a blank estimate value as "" rather than as read (the Timesheet's rule)."""
	group, item = obj.get(f"{prefix}cost_code_group"), obj.get(f"{prefix}cost_code_item")
	if codes is None:
		codes = project_codes(project)
	match = find(codes, group, item)
	if not match:
		code = item or group
		frappe.throw(
			error(code)
			if error
			else _("{0}: cost code {1} is not in the approved estimate of this project.").format(where, code)
		)
	is_item = bool(item)
	values = {
		"cost_code_type": "Item" if is_item else "Group",
		"cost_code_group": match["group_code"],
		"cost_code_item": match["item_code"] if is_item else "",
		"cost_code_label": match["label"],
	}
	for f, v in values.items():
		obj.set(prefix + f, (v or "") if none_as_blank else v)
	return match
