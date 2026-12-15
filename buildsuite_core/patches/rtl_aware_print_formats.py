# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Arabic and other right-to-left prints: BuildSuite's own print formats (Tax Invoice, Work Order,
Quotation, Tender, Request for Quotation, Purchase Order) take dir="rtl" when the print language is
right-to-left, align with start/end, use an Arabic font, and translate their labels.

The seeds only create a format when it is missing, so a site that already has these keeps the old
layout. Replace each here, but only when it is still exactly what the app last seeded (its html and,
where the seed sets one, its css): a format an admin has edited in Desk is theirs and is left alone.
Running it again changes nothing: a replaced format no longer matches the previous seed."""

import hashlib

import frappe

# sha1 of the html and css the app seeded before this patch. None: the seed sets no css.
PREVIOUS_SEEDS = {
	"BuildSuite Request for Quotation": (
		"08049e09604bc8ecc74ddbf8d721d594175fb87b",
		"8f7aa05702ac2fd43f57ef5e2e9d5b59f246890a",
	),
	"BuildSuite Tax Invoice": (
		"0ce0c8664f88b6804c22b2b23d1eededd43ad7ca",
		"f2465854a9c5b901f86a373e9697c7d8bdb82ef7",
	),
	"BuildSuite Work Order": (
		"7e3f9c29c0ff3b6041486b3aaf93f5c7bef06ca4",
		"bab42a38b3b332443327a3ea961daf1d3c5d7936",
	),
	"BuildSuite Quotation": (
		"aae67ccf98dc9ae59cb39d675c420ddfb9353944",
		"fcfafca744da539ee9f68be68271e4d67c09643f",
	),
	"BuildSuite Tender": (
		"e5192a8060e7cb1ff74b45340ea9c610e7a07296",
		"fcfafca744da539ee9f68be68271e4d67c09643f",
	),
	"Purchase Order": ("0bb7588192c74635765299f2ca2b1206f8948244", None),
}


def _sha1(text: str | None) -> str:
	return hashlib.sha1((text or "").encode()).hexdigest()


def current_seeds() -> dict:
	"""{format name: (html, css or None)} as the app seeds them now."""
	from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
		_PO_PRINT_HTML,
		PO_PRINT_FORMAT,
	)
	from buildsuite_core.print_formats import _FORMATS

	seeds = {pf["name"]: (pf["html"], pf["css"]) for pf in _FORMATS}
	seeds[PO_PRINT_FORMAT] = (_PO_PRINT_HTML, None)
	return seeds


def execute():
	for name, (html, css) in current_seeds().items():
		previous = PREVIOUS_SEEDS.get(name)
		if not previous:
			continue
		row = frappe.db.get_value("Print Format", name, ["html", "css"], as_dict=True)
		if not row:
			continue
		previous_html, previous_css = previous
		if _sha1(row.html) != previous_html:
			continue
		if previous_css is not None and _sha1(row.css) != previous_css:
			continue
		values = {"html": html}
		if css is not None:
			values["css"] = css
		frappe.db.set_value("Print Format", name, values)
