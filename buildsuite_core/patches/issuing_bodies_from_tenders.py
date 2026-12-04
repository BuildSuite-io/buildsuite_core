# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A tender's Issuing body is now a link to BuildSuite Issuing Body: every body the existing tenders
name becomes a record, so they keep pointing at it. A value with stray spaces is trimmed on the
tender to match its record; nothing else on a tender changes."""

import frappe

from buildsuite_core.buildsuite_core.doctype.buildsuite_issuing_body.buildsuite_issuing_body import (
	ensure_issuing_body,
)


def execute():
	for name in frappe.get_all(
		"BuildSuite Tenders", filters={"issuing_body": ("is", "set")}, pluck="issuing_body", distinct=True
	):
		body = ensure_issuing_body(name)
		if body and body != name:
			for tender in frappe.get_all("BuildSuite Tenders", filters={"issuing_body": name}, pluck="name"):
				frappe.db.set_value("BuildSuite Tenders", tender, "issuing_body", body, update_modified=False)
