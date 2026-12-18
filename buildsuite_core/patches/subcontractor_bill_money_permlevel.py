# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Bill's money (the line Rate and This Period Amount, each tax row's Amount, and
the totals waterfall from Gross to Net Payable with the discount and advance recovery) moves to
permission level 1 (client decision, 2026-12-18), as the work order's did: the Site Engineer reads
a bill's quantities, dates and status only.

On an existing site the level-1 rules are added for the roles that keep the money
(permissions/setup.py SUBCONTRACT_BILL_MONEY_ROLE_PERMS: read + write for whoever writes bills,
read for the Director, and System Manager). Add-only: no rule is removed or lowered, and no level-0
rule is touched. The doctype's own sync has just moved the fields to level 1, so without these rules
nobody but Administrator would see the money.
"""

from buildsuite_core.permissions.setup import grant_subcontractor_bill_money_permissions


def execute():
	grant_subcontractor_bill_money_permissions()
