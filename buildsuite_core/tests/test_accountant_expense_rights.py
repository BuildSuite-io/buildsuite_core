# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Expense Entry: the BuildSuite Accountant's rule is the full one the business set (select, read,
write, create, delete, submit, cancel, amend, print, email, report, import, export, share; not
"Only If Creator"; no mask), and granting it never changes another role's rule."""

import frappe

from buildsuite_core.permissions.setup import grant_accountant_expense_entry_rights
from buildsuite_core.tests.base import BuildSuiteTestCase

DOCTYPE = "Expense Entry"
ROLE = "BuildSuite Accountant"
ON = (
	"select", "read", "write", "create", "delete", "submit", "cancel",
	"amend", "print", "email", "report", "import", "export", "share",
)  # fmt: skip


def _rules(role):
	return frappe.get_all(
		"Custom DocPerm",
		filters={"parent": DOCTYPE, "role": role, "permlevel": 0},
		fields=[*ON, "mask", "if_owner"],
	)


class TestAccountantExpenseRights(BuildSuiteTestCase):
	def test_accountant_has_the_full_rule(self):
		grant_accountant_expense_entry_rights()
		rules = _rules(ROLE)
		self.assertEqual(len(rules), 1)
		rule = rules[0]
		for ptype in ON:
			self.assertTrue(rule[ptype], ptype)
		self.assertFalse(rule["mask"])
		self.assertFalse(rule["if_owner"])

	def test_granting_is_add_only_and_leaves_other_roles_alone(self):
		other = "BuildSuite Site Engineer"
		before = _rules(other)
		grant_accountant_expense_entry_rights()
		grant_accountant_expense_entry_rights()  # twice: still one rule, nothing else changed
		self.assertEqual(len(_rules(ROLE)), 1)
		self.assertEqual(_rules(other), before)

	def test_accountant_can_do_it_on_a_record(self):
		grant_accountant_expense_entry_rights()
		frappe.clear_cache()
		user = frappe.get_value("Has Role", {"role": ROLE, "parenttype": "User"}, "parent")
		if not user or user == "Administrator":
			self.skipTest("no Accountant user on this site")
		for ptype in ("read", "write", "create", "submit", "cancel", "delete", "email", "share", "import"):
			self.assertTrue(frappe.has_permission(DOCTYPE, ptype, user=user), ptype)
