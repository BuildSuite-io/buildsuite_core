# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The seeded claim print shows what comes off a claim because it is billed as payment stages, on
sites that already have the format. A layout a site edited is left as it is."""

import hashlib

import frappe

PRINT_FORMAT = "BuildSuite Claim to Client"
# sha1 of the html the app seeded before this patch.
PREVIOUS_HTML_SHA1 = "39bf903a9d25f3edc750992034fb59f1c038fe5d"


def execute():
	from buildsuite_core.print_formats import _FORMATS

	html = frappe.db.get_value("Print Format", PRINT_FORMAT, "html")
	if html is None or hashlib.sha1(html.encode()).hexdigest() != PREVIOUS_HTML_SHA1:
		return
	seed = next(pf for pf in _FORMATS if pf["name"] == PRINT_FORMAT)
	frappe.db.set_value("Print Format", PRINT_FORMAT, "html", seed["html"])
	frappe.clear_cache(doctype="Client Bill")
