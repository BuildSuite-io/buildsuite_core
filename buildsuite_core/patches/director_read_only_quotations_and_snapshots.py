# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Director only reads Requests for Quotation and Supplier Quotations, and only reads and deletes
Schedule Snapshots (an approved removal): write, create, delete, submit, cancel, amend, email and
import are turned off on the Director's quotation rules, write, create and import on its snapshot
rule. Read, select, report, export and print stay; no other role or doctype is touched."""

from buildsuite_core.permissions.setup import remove_director_write_rights


def execute():
	remove_director_write_rights()
