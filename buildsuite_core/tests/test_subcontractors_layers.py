# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontract "Subcontractors" tile, in layers: the rules for a subcontractor record, what the list
and the detail show, and who may add, change or remove one.

Creating, updating, the status flag, the contact and the list's scope are already in
test_subcontractor.py; these tests cover the rest of the tile."""

import frappe

from buildsuite_core.api import subcontract as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class _SubcontractorBase(BuildSuiteTestCase):
	def _user(self, role):
		email = f"uat-subs-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _trade(self):
		"""A Construction Trade record (the trade field links to it)."""
		name = f"UAT Trade {self._n} {frappe.generate_hash(length=4)}"
		return (
			frappe.get_doc({"doctype": "Construction Trade", "trade_name": name, "enabled": 1})
			.insert(ignore_permissions=True)
			.name
		)

	def _new_name(self, label="Sub"):
		return f"{label} {self._n} {frappe.generate_hash(length=5)}"


# --- Layer 1: the rules for a subcontractor record ---------------------------------------------


class TestSubcontractorRules(_SubcontractorBase):
	def test_the_name_is_saved_trimmed(self):
		name = self._new_name()
		trade = self._trade()
		out = api.create_subcontractor(subcontractor_name=f"   {name}   ", trade=trade)
		self.assertEqual(out["subcontractor_name"], name)
		self.assertEqual(out["trade"], trade)

	def test_a_subcontractor_needs_a_name(self):
		self.assertRaises(frappe.ValidationError, api.create_subcontractor, subcontractor_name="   ")

	def test_two_subcontractors_cannot_share_a_name(self):
		name = self._new_name("Twin")
		api.create_subcontractor(subcontractor_name=name)
		self.assertRaises(frappe.DuplicateEntryError, api.create_subcontractor, subcontractor_name=name)

	def test_a_new_subcontractor_is_active_unless_set_inactive(self):
		active = api.create_subcontractor(subcontractor_name=self._new_name("Live"))
		idle = api.create_subcontractor(subcontractor_name=self._new_name("Idle"), status="Inactive")
		self.assertEqual(active["status"], "Active")
		self.assertEqual(idle["status"], "Inactive")

	def test_the_list_shows_the_same_row_as_the_detail(self):
		out = api.create_subcontractor(
			subcontractor_name=self._new_name("Row"),
			trade=self._trade(),
			tax_id="TX-42",
			contact_person="Ali",
			phone="0500",
			email="ali@example.com",
		)
		listed = next(r for r in api.list_subcontractors() if r["name"] == out["name"])
		self.assertEqual(listed, api.get_subcontractor(out["name"]))
		self.assertEqual(listed["tax_id"], "TX-42")
		self.assertEqual(listed["phone"], "0500")


# --- Layer 2: who may add, change or remove one ------------------------------------------------


class TestSubcontractorAccess(_SubcontractorBase):
	def test_an_estimator_reads_subcontractors_but_cannot_add_one(self):
		estimator = self._user("BuildSuite Estimator")
		existing = api.create_subcontractor(subcontractor_name=self._new_name("Seen"))
		self.assertEqual(
			self._as(estimator, api.get_subcontractor, existing["name"])["name"], existing["name"]
		)
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			estimator,
			api.create_subcontractor,
			subcontractor_name=self._new_name("Nope"),
		)

	def test_a_project_manager_edits_but_does_not_delete(self):
		pm = self._user("BuildSuite PM")
		painter = self._trade()
		made = api.create_subcontractor(subcontractor_name=self._new_name("Edit"))
		out = self._as(pm, api.update_subcontractor, name=made["name"], trade=painter, status="Inactive")
		self.assertEqual(out["trade"], painter)
		self.assertEqual(out["status"], "Inactive")

		frappe.set_user(pm)
		try:
			self.assertRaises(frappe.PermissionError, frappe.delete_doc, "Supplier", made["name"])
		finally:
			frappe.set_user("Administrator")

	def test_an_accountant_maintains_subcontractors_fully(self):
		accountant = self._user("BuildSuite Accountant")
		made = self._as(accountant, api.create_subcontractor, subcontractor_name=self._new_name("Acct"))
		self.assertEqual(made["status"], "Active")
		self._as(accountant, api.update_subcontractor, name=made["name"], tax_id="VAT-9")
		self.assertEqual(frappe.db.get_value("Supplier", made["name"], "tax_id"), "VAT-9")

	def test_a_foreman_is_refused_the_subcontractor_list(self):
		# The Foreman has no Supplier right in the matrix, and the list is not gated on it: this
		# test expects the refusal the rule gives. A list that comes back is a gap (see the report).
		foreman = self._user("BuildSuite Foreman")
		api.create_subcontractor(subcontractor_name=self._new_name("Hidden"))
		self.assertRaises(frappe.PermissionError, self._as, foreman, api.list_subcontractors)
