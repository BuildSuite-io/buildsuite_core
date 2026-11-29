# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The site's only company can't be deleted: every project, account and document belongs to it,
and BuildSuite runs on that one company (see the single-company seam)."""

import frappe
from frappe import _


def prevent_deleting_last_company(doc, method=None):
	"""on_trash hook for Company."""
	if not frappe.db.exists("Company", {"name": ["!=", doc.name]}):
		frappe.throw(
			_("{0} is the only company, so it can't be deleted.").format(frappe.bold(doc.name)),
			title=_("Can't delete the company"),
		)
