# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Scope Settings: site rules for the project scope registry, set in the Desk.

- the Document Type picker lists doctypes whose own `project` field (standard or custom) links to
  Project, and leaves out child tables, the code registry's doctypes and doctypes another permission
  hook already narrows; the save refuses the same;
- Subcontractor Bill ships as a standard rule: a team-scoped Site Engineer sees their projects'
  bills (lists, records and the Payables list), an "All projects' documents" persona sees every
  bill; a standard rule can be disabled but not removed, and the seed never re-adds or re-enables it;
- an added rule (Measurement Book) narrows at once and switching it off restores the list, with no
  restart; "Records without a project" Hidden / Visible;
- the wildcard hooks leave a doctype with no rule alone and don't filter a built-in doctype twice."""

import frappe

from buildsuite_core.buildsuite_core.doctype.project_scope_settings import project_scope_settings as settings
from buildsuite_core.permissions import project_scope
from buildsuite_core.permissions.setup import (
	grant_subcontractor_bill_money_permissions,
	grant_work_order_rate_permissions,
)
from buildsuite_core.tests import test_subcontractor_bill_money as bill_tests
from buildsuite_core.tests.test_project_scope import _ScopeBase

SETTINGS = project_scope.SETTINGS_DOCTYPE
BILL = "Subcontractor Bill"
MB = "Measurement Book"


def _clear_rules():
	"""No rows at all (a site before the patch). Straight to the table: the settings themselves
	refuse to drop a standard row."""
	frappe.db.delete(project_scope.RULE_DOCTYPE, {"parent": SETTINGS, "parenttype": SETTINGS})
	frappe.clear_document_cache(SETTINGS, SETTINGS)
	project_scope.clear_site_rules_cache()


class TestProjectScopeSettings(_ScopeBase):
	def setUp(self):
		super().setUp()
		grant_work_order_rate_permissions()
		grant_subcontractor_bill_money_permissions()
		self.addCleanup(project_scope.clear_site_rules_cache)
		# Start every test from the shipped settings: the standard Subcontractor Bill rule only.
		_clear_rules()
		settings.seed_standard_rules()
		project_scope.clear_site_rules_cache()
		self.sub = self._supplier("sub").name

	# --- builders ------------------------------------------------------------------------------
	_work_order = bill_tests.TestSubcontractorBillMoney._work_order
	_bill = bill_tests.TestSubcontractorBillMoney._bill

	def _submitted_bill(self, project):
		bill = self._bill(self._work_order(project, self.sub))
		bill.submit()
		return bill

	def _rules(self, **changes):
		"""Save the settings with each {doctype: dict(values)} applied (None removes the row)."""
		doc = frappe.get_single(SETTINGS)
		for doctype, values in changes.items():
			doctype = doctype.replace("_", " ")
			row = next((r for r in doc.rules if r.document_type == doctype), None)
			if values is None:
				doc.rules.remove(row)
			elif row:
				row.update(values)
			else:
				doc.append("rules", {"document_type": doctype, **values})
		doc.save(ignore_permissions=True)
		return doc

	# --- the picker and the save ---------------------------------------------------------------
	def test_the_picker_lists_only_doctypes_a_rule_can_scope(self):
		picked = {r[0] for r in settings.search_doctypes("DocType", "", "name", 0, 500, {})}
		self.assertIn(MB, picked)  # its own project field, no rule yet
		self.assertNotIn(BILL, picked)  # already a rule
		self.assertNotIn("Subcontractor Work Order", picked)  # built in
		self.assertNotIn("Purchase Order", picked)  # built in
		self.assertNotIn("Task", picked)  # has its own permission hook
		self.assertNotIn("Project Team", picked)  # child table
		self.assertNotIn("Supplier", picked)  # no project field

	def test_the_picker_sees_a_custom_project_field(self):
		# BuildSuite adds `project` to Request for Quotation as a Custom Field (property_field.py).
		rfq = "Request for Quotation"
		self.assertTrue(frappe.db.exists("Custom Field", {"dt": rfq, "fieldname": "project"}))
		self.assertIsNone(settings.rule_problem(rfq))
		picked = {r[0] for r in settings.search_doctypes("DocType", "quotation", "name", 0, 50, {})}
		self.assertIn(rfq, picked)

	def test_the_save_refuses_what_a_rule_cannot_scope(self):
		for doctype in ("Supplier", "Subcontractor Work Order", "Task", "Project Team"):
			with self.subTest(doctype=doctype), self.assertRaises(frappe.ValidationError):
				self._rules(**{doctype: {"enabled": 1}})
		with self.assertRaises(frappe.ValidationError):
			doc = frappe.get_single(SETTINGS)
			doc.append("rules", {"document_type": BILL})
			doc.save(ignore_permissions=True)

	def test_only_an_administrator_uses_the_picker(self):
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		try:
			with self.assertRaises(frappe.PermissionError):
				settings.search_doctypes("DocType", "", "name", 0, 20, {})
		finally:
			frappe.set_user("Administrator")

	# --- Subcontractor Bill, the standard rule ---------------------------------------------------
	def test_a_site_engineer_sees_only_their_projects_bills(self):
		ours = self._bill(self._work_order(self.mine, self.sub)).name
		theirs = self._bill(self._work_order(self.theirs, self.sub)).name
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, BILL, [ours], [theirs])
		for persona in ("Accountant", "Procurement Officer"):
			with self.subTest(persona=persona):
				self._assert_sees(self._user(persona, self.mine), BILL, [ours, theirs], [])
		pm = self._user("Project Manager", self.mine)
		self._assert_sees(pm, BILL, [ours], [theirs])

	def test_the_payables_list_follows_the_scope(self):
		from buildsuite_core.api.supplier_bill import list_payables, payables_summary

		ours = self._submitted_bill(self.mine)
		theirs = self._submitted_bill(self.theirs)
		pm = self._user("Project Manager", self.mine)
		frappe.set_user(pm)
		try:
			listed = {r["name"] for r in list_payables() if r["kind"] == "subcontractor"}
			summary = payables_summary()
		finally:
			frappe.set_user("Administrator")
		self.assertIn(ours.name, listed)
		self.assertNotIn(theirs.name, listed)
		self.assertAlmostEqual(
			summary["retention"],
			sum(
				r["retention"]
				for r in list_payables()
				if r["name"] in listed and r["kind"] == "subcontractor" and r.get("bill_type") != "Final"
			),
		)

	def test_a_user_who_may_not_read_bills_gets_none_and_no_error(self):
		from buildsuite_core.api.supplier_bill import list_payables

		self._submitted_bill(self.mine)
		foreman = self._user("Foreman / Supervisor", self.mine)
		frappe.set_user(foreman)
		try:
			rows = list_payables()
		finally:
			frappe.set_user("Administrator")
		self.assertFalse([r for r in rows if r["kind"] == "subcontractor"])

	def test_a_standard_rule_can_be_disabled_but_not_removed(self):
		ours = self._bill(self._work_order(self.mine, self.sub)).name
		theirs = self._bill(self._work_order(self.theirs, self.sub)).name
		engineer = self._user("Site Engineer", self.mine)

		self._rules(Subcontractor_Bill={"enabled": 0})
		self._assert_sees(engineer, BILL, [ours, theirs], [])
		with self.assertRaises(frappe.ValidationError):
			self._rules(Subcontractor_Bill=None)
		with self.assertRaises(frappe.ValidationError):
			self._rules(Subcontractor_Bill={"document_type": MB})

		# The seed sees the disabled row and leaves it alone.
		self.assertEqual(settings.seed_standard_rules(), [])
		row = next(r for r in frappe.get_single(SETTINGS).rules if r.document_type == BILL)
		self.assertEqual((row.enabled, row.is_standard), (0, 1))

	def test_only_the_seed_marks_a_row_standard(self):
		doc = self._rules(Measurement_Book={"enabled": 1, "is_standard": 1})
		row = next(r for r in doc.rules if r.document_type == MB)
		self.assertEqual(row.is_standard, 0)
		self._rules(Measurement_Book=None)  # an ordinary row can be removed

	def test_the_patch_adds_the_bill_rule_once(self):
		from buildsuite_core.patches import seed_project_scope_rules

		_clear_rules()
		seed_project_scope_rules.execute()
		seed_project_scope_rules.execute()
		rows = [r for r in frappe.get_single(SETTINGS).rules if r.document_type == BILL]
		self.assertEqual(len(rows), 1)
		self.assertEqual((rows[0].enabled, rows[0].is_standard), (1, 1))

	# --- an added rule ---------------------------------------------------------------------------
	def test_an_added_rule_narrows_at_once_and_switching_it_off_restores_the_list(self):
		ours = self._bill(self._work_order(self.mine, self.sub))
		theirs = self._bill(self._work_order(self.theirs, self.sub))
		mine_mb = frappe.get_all(MB, filters={"work_order": ours.work_order}, pluck="name")
		their_mb = frappe.get_all(MB, filters={"work_order": theirs.work_order}, pluck="name")
		engineer = self._user("Site Engineer", self.mine)

		self._assert_sees(engineer, MB, [*mine_mb, *their_mb], [])
		self._rules(Measurement_Book={"enabled": 1})
		self.assertIn(MB, project_scope.site_rules())
		self._assert_sees(engineer, MB, mine_mb, their_mb)
		self._assert_sees(self._user("Accountant", self.mine), MB, [*mine_mb, *their_mb], [])

		self._rules(Measurement_Book={"enabled": 0})
		self.assertNotIn(MB, project_scope.site_rules())
		self._assert_sees(engineer, MB, [*mine_mb, *their_mb], [])

	def test_records_without_a_project_hidden_or_visible(self):
		self._rules(Measurement_Book={"enabled": 1, "records_without_project": "Hidden"})
		self.assertEqual(project_scope.site_rules()[MB], project_scope.HIDDEN)
		self._rules(Measurement_Book={"records_without_project": "Visible"})
		self.assertEqual(project_scope.site_rules()[MB], project_scope.VISIBLE)
		engineer = self._user("Site Engineer", self.mine)
		sql = project_scope.scope_query_conditions(engineer, doctype=MB)
		self.assertIn("IS NULL", sql.upper())

	# --- the wildcard hooks ----------------------------------------------------------------------
	def test_the_wildcard_hooks_are_wired(self):
		self.assertIn(
			project_scope.SITE_RULE_QUERY_HOOK, frappe.get_hooks("permission_query_conditions")["*"]
		)
		self.assertIn(project_scope.SITE_RULE_HAS_PERMISSION_HOOK, frappe.get_hooks("has_permission")["*"])

	def test_the_wildcard_hooks_leave_other_doctypes_alone(self):
		engineer = self._user("Site Engineer", self.mine)
		self.assertEqual(project_scope.site_rule_query_conditions(engineer, doctype="ToDo"), "")
		# A built-in doctype is filtered by its own hook, not twice.
		self.assertEqual(project_scope.site_rule_query_conditions(engineer, doctype="Purchase Order"), "")
		self.assertNotEqual(project_scope.site_rule_query_conditions(engineer, doctype=BILL), "")

	def test_the_settings_page_lists_the_built_in_doctypes(self):
		built_in = {r["doctype"]: r["reason"] for r in settings.built_in_scoped_doctypes()}
		self.assertEqual(set(built_in), set(project_scope.REGISTRY))
		self.assertIn("other scoping passes through it", built_in["Subcontractor Work Order"])
		self.assertIn("item rows", built_in["Purchase Order"])
