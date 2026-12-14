# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field persona access, on existing sites (the role matrix runs on install only):

1. The Site Engineer and the Foreman delete their OWN draft Material Requests: an "Only If Creator"
   rule with read + delete is added where the role has no if_owner rule there; where it has one,
   read and delete are turned on if off.
2. The roles that raise their own petty cash requests and expenses (setup._RAISE_OWN: Store Keeper,
   Procurement Officer, Estimator, HR Manager, and the QS on expenses) edit and delete them: write
   and delete are turned on, only on the role's "Only If Creator" rule (a site that changed that rule
   to cover everyone's records is left alone, so nobody gains other people's records).
3. The PM only READS Purchase Receipts and Field Attendance (an approved removal): write, create,
   submit, cancel and delete are turned off on the BuildSuite PM's rules there, with amend and
   import, which Frappe refuses without write and create. Read, report, export and print stay.

Nothing else is changed."""

import frappe

from buildsuite_core.permissions.setup import (
	_RAISE_OWN,
	_SUBMIT_PTYPES,
	EXPENSE_ENTRY_ROLE_PERMS,
	MATERIAL_REQUEST_OWN_RULES,
	PETTY_CASH_ROLE_PERMS,
	_apply_own_rules,
	_role_rule,
	_set_rule,
)

PM = "BuildSuite PM"
PM_READ_ONLY = ("Purchase Receipt", "Field Attendance")
PM_REMOVED = ("write", "create", "submit", "cancel", "amend", "delete", "import")


def execute():
	_own_material_request_delete()
	_raise_own_edit_delete()
	_pm_reads_receipts_and_attendance()


def _turn_on(name, ptypes):
	rule = frappe.db.get_value("Custom DocPerm", name, list(ptypes), as_dict=True)
	missing = {p: 1 for p in ptypes if not rule.get(p)}
	if missing:
		_set_rule(name, missing)


def _own_material_request_delete():
	doctype = "Material Request"
	if not frappe.db.exists("DocType", doctype):
		return
	for role, perms in MATERIAL_REQUEST_OWN_RULES.items():
		if not frappe.db.exists("Role", role):
			continue
		name = _role_rule(doctype, role, 1, strict=True)
		if name:
			_turn_on(name, [p for p in _SUBMIT_PTYPES if perms.get(p)])
		else:
			_apply_own_rules(doctype, {role: perms}, _SUBMIT_PTYPES)


def _raise_own_edit_delete():
	for doctype, matrix in (
		("Petty Cash Request", PETTY_CASH_ROLE_PERMS),
		("Expense Entry", EXPENSE_ENTRY_ROLE_PERMS),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		for role, perms in matrix.items():
			if perms is not _RAISE_OWN:
				continue
			name = _role_rule(doctype, role, 1, strict=True)
			if name:
				_turn_on(name, ("write", "delete"))


def _pm_reads_receipts_and_attendance():
	for doctype in PM_READ_ONLY:
		for rule in frappe.get_all(
			"Custom DocPerm", filters={"parent": doctype, "role": PM}, fields=["name", *PM_REMOVED]
		):
			off = {p: 0 for p in PM_REMOVED if rule.get(p)}
			if off:
				_set_rule(rule.name, off)
