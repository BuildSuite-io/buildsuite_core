"""Units of measure."""

import frappe


def whole_number_uoms(uoms) -> set:
	"""The UOMs among these marked "Must be Whole Number" (a quantity in them cannot be a fraction;
	ERPNext refuses one on save). The Field app's steppers step by one and round in them."""
	uoms = list({u for u in uoms if u})
	if not uoms:
		return set()
	return set(frappe.get_all("UOM", filters={"name": ["in", uoms], "must_be_whole_number": 1}, pluck="name"))
