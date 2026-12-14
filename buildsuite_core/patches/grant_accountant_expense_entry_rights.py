# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Expense Entry: the BuildSuite Accountant gets select, read, write, create, delete, submit, cancel,
amend, print, email, report, import, export and share (not "Only If Creator", no mask). Each right
is turned on where the Accountant's rule lacks it; nothing is turned off and no other role changes."""

from buildsuite_core.permissions.setup import grant_accountant_expense_entry_rights


def execute():
	grant_accountant_expense_entry_rights()
