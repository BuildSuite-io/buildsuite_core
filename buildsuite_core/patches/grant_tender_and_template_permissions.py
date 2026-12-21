"""Sales > Tenders and Payment terms templates on existing sites: the Director, Estimator, QS and
BuildSuite Administrator keep them (and move and award tenders); the PM reads them (the Quotation
rules, see SALES_PERMS).

Raise only (permissions.setup._raise_missing_role_perms): a role with no rule gets its default one,
and a role that has one (on templates, every BuildSuite role already has a select-only rule for
the link picker) gets the permissions above turned on. Nothing is turned off and no rule is
deleted, so a site's own grants stay.
"""

import frappe

DOCTYPES = ("BuildSuite Tenders", "BuildSuite Payment Term Template")


def execute():
	from buildsuite_core.permissions.setup import SALES_PERMS, _raise_missing_role_perms

	for doctype in DOCTYPES:
		if not frappe.db.exists("DocType", doctype):
			continue
		role_perms, ptypes = SALES_PERMS[doctype]
		_raise_missing_role_perms(doctype, role_perms, ptypes)
		frappe.clear_cache(doctype=doctype)
