# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Work Order's money (Total Value, each line's Rate and Amount) moves to
permission level 1 (client decision, 2026-12-16): the site team (Site Engineer, Foreman) read the
scope and quantities only. On an existing site:

- the level-1 rules are added for the roles that keep the money (permissions/setup.py
  WORK_ORDER_RATE_ROLE_PERMS: read + write for whoever writes work orders, read for the Estimator
  and the Accountant, and System Manager). Add-only: no rule is removed or lowered, and no level-0
  rule is touched. The doctype's own sync has just moved the fields to level 1, so without these
  rules nobody but Administrator would see the money.
- the BuildSuite Work Order print format leaves the money out for someone without that read, but
  only where it is still exactly what the app last seeded: a format an admin edited is theirs.
"""

import hashlib

import frappe

from buildsuite_core.permissions.setup import grant_work_order_rate_permissions

PRINT_FORMAT = "BuildSuite Work Order"
# sha1 of the html the app seeded before this patch (the right-to-left version).
PREVIOUS_HTML_SHA1 = "8b85b7db227219a79a50ddbd5480d78446ad69c7"


def execute():
	grant_work_order_rate_permissions()
	_update_print_format()


def _update_print_format():
	from buildsuite_core.print_formats import _FORMATS

	html = frappe.db.get_value("Print Format", PRINT_FORMAT, "html")
	if html is None or hashlib.sha1(html.encode()).hexdigest() != PREVIOUS_HTML_SHA1:
		return
	seed = next(pf for pf in _FORMATS if pf["name"] == PRINT_FORMAT)
	frappe.db.set_value("Print Format", PRINT_FORMAT, "html", seed["html"])
