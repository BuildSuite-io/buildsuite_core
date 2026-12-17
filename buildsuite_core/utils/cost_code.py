# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Cost codes: the four stored fields and the picker object, converted one way or the other.

A cost code is stored as four fields on a document or a line: cost_code_type ("Group" | "Item"),
cost_code_group, cost_code_item and cost_code_label. BuildSuite doctypes use them as they are;
ERPNext doctypes carry them as custom fields, so `prefix="custom_"` (Purchase Order Item, Material
Request Item, RFQ / Supplier Quotation Item, Stock Entry, Journal Entry Account, Timesheet Detail).

The SPA and the API speak the picker object {type: "group" | "item", group_code, item_code, label}
(CostCodePicker.vue). These helpers are the one place that turns one into the other. They keep the
differences the readers have always had, through explicit options (see from_fields)."""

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
