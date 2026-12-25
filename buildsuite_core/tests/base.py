# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Shared base test case + record builders for BuildSuite Core tests.

IMPORTANT: UnitTestCase does NOT roll back the DB (it's for pure in-memory unit
tests). On its own it let every record these tests create COMMIT and persist —
which silently leaked thousands of test Projects/Users into the site. We register
a per-test frappe.db.rollback() cleanup here so records never persist, without
pulling in IntegrationTestCase's heavy test-record fixtures. Subclass
BuildSuiteTestCase in the per-doctype / per-area test modules.
"""

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import today


def get_default_company():
	# The configured default company (what per-company masters default to on insert), so a
	# test's project/BOQ and the masters it creates share a company. Falls back to any company
	# on a bare site.
	from buildsuite_core.utils.project import default_company

	return default_company() or frappe.db.get_value("Company", {}, "name")


def drop_auto_employee(user):
	"""Remove the Employee a new desk user gets (utils/user_employee), for a test that links its own
	Employee to the user or needs a user with none. Rolled back with the test."""
	frappe.db.delete("Employee", {"user_id": user})


class BuildSuiteTestCase(UnitTestCase):
	def setUp(self):
		# set_user is session state, not DB — a prior test's leaked frappe.set_user()
		# would otherwise bleed into this one (its user may since be rolled back).
		frappe.set_user("Administrator")
		# Roll back everything this test writes when it finishes (LIFO cleanup).
		self.addCleanup(frappe.db.rollback)
		self.company = get_default_company()
		self._n = frappe.generate_hash(length=6)
		self._ensure_shift_types()

	def _ensure_shift_types(self):
		"""The manpower entry's shifts are Shift Type records. Day and Night are made here when the
		site has none (rolled back with the test)."""
		for name, start, end in (("Day", "08:00:00", "17:00:00"), ("Night", "20:00:00", "05:00:00")):
			if not frappe.db.exists("Shift Type", name):
				frappe.get_doc(
					{"doctype": "Shift Type", "name": name, "start_time": start, "end_time": end}
				).insert(ignore_permissions=True)

	# --- record builders -------------------------------------------------
	def _make_project(self, status="Ongoing", parent=None, company=None):
		doc = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"UAT {self._n}",
				"custom_project_id": f"UAT-{self._n}",
				"project_status": status,
				"parent_project": parent,
				"company": company,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def _make_task(self, project, task_status="Yet To Start"):
		doc = frappe.get_doc(
			{
				"doctype": "Task",
				"subject": f"UAT Task {frappe.generate_hash(length=4)}",
				"project": project,
				"task_status": task_status,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def _file_tpe(self, task, pct, blocker=0, blocker_detail=None):
		doc = frappe.get_doc(
			{
				"doctype": "Task Progress Entry",
				"task": task,
				"entry_date": today(),
				"cumulative_progress": pct,
				"blocker": blocker,
				"blocker_detail": blocker_detail,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def _make_customer(self):
		"""Group and territory are mandatory on Customer; any leaf of each will do."""
		doc = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": f"UAT Cust {frappe.generate_hash(length=5)}",
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
				or "All Customer Groups",
				"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def _make_rate_master(self, rate=100, category="Material", uom="Nos"):
		doc = frappe.get_doc(
			{
				"doctype": "Construction Rate Master",
				"rate_code": f"UAT-{frappe.generate_hash(length=5)}",
				"rate_name": "UAT Rate",
				"category": category,
				"uom": uom,
				"current_rate": rate,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc
