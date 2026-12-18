# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor Manpower tile, in layers: the figures on an entry, the entry's lifecycle and
actions, the form's pickers, the labour count's filters, and who may do what.

The count arithmetic, one-entry-per-day, measuring and billing are already in
test_subcontractor_manpower.py; these tests cover the rest of the tile."""

import json

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import subcontractor_manpower as api
from buildsuite_core.tests import test_subcontractor_manpower as base
from buildsuite_core.tests.base import BuildSuiteTestCase

ENTRY = "Subcontractor Manpower Entry"


class _ManpowerBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		frappe.db.set_value("Project", self.project, "full_day_hours", 8)
		self.sub = self._subcontractor()

	def _subcontractor(self, label="Labour Sub"):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"{label} {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)

	# The work-order and entry builders are the ones the existing manpower tests use.
	def _work_order(self, sub=None):
		return base.TestSubcontractorManpower._work_order(self, sub=sub)

	def _entry(self, wo, date, rows, submit=True, shift="Day"):
		return base.TestSubcontractorManpower._entry(self, wo, date, rows, submit=submit, shift=shift)

	def _masons(self, wo, people, ot=0, helpers=0):
		return base.TestSubcontractorManpower._masons(self, wo, people, ot=ot, helpers=helpers)

	def _user(self, role, project=None):
		"""A user with one BuildSuite role, optionally on a project's team (the site team reads a
		project's work orders only when they are on its team, permissions/project_scope)."""
		email = f"uat-mp-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		if project:
			proj = frappe.get_doc("Project", project)
			proj.append("custom_team_members", {"user": email})
			proj.save(ignore_permissions=True)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _site_team_can_read_work_orders(self):
		# The site team's work-order read on their own projects, inside this test's transaction.
		from buildsuite_core.permissions.setup import grant_missing_scoped_dependency_permissions

		self.addCleanup(frappe.clear_cache, doctype="Subcontractor Work Order")
		grant_missing_scoped_dependency_permissions()


# --- Layer 1: the figures on an entry ----------------------------------------------------------


class TestManpowerFigures(_ManpowerBase):
	def test_an_entry_filed_more_than_a_day_late_is_flagged(self):
		wo = self._work_order()
		on_time = self._entry(wo, add_days(nowdate(), -1), self._masons(wo, 2))
		late = self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 2), shift="Night")

		self.assertFalse(api.get_entry(on_time.name)["filed_late"])
		self.assertEqual(api.get_entry(on_time.name)["days_late"], 1)
		self.assertTrue(api.get_entry(late.name)["filed_late"])
		self.assertEqual(api.get_entry(late.name)["days_late"], 5)

	def test_the_entry_totals_add_up_its_rows(self):
		wo = self._work_order()
		# Masons: 3 people + 8 overtime hours (1 day at 8 h) = 4. Helpers: 2 people = 2.
		e = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, people=3, ot=8, helpers=2))
		out = api.get_entry(e.name)

		self.assertEqual(out["total_headcount"], 5)
		self.assertEqual(out["total_man_days"], 6)
		self.assertEqual(out["status"], "Submitted")
		self.assertEqual({r["line_label"] for r in out["rows"]}, {"Mason", "Helper"})


# --- Layer 2: the lifecycle and the actions the screen shows ----------------------------------


class TestManpowerLifecycle(_ManpowerBase):
	def test_a_submitted_entry_cannot_be_deleted_or_edited(self):
		wo = self._work_order()
		e = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 2))

		self.assertRaises(frappe.ValidationError, api.delete_entry, e.name)
		payload = {"name": e.name, "rows": self._masons(wo, 9)}
		self.assertRaises(frappe.ValidationError, api.save_entry, json.dumps(payload))
		# Nothing changed: still two people.
		self.assertEqual(frappe.db.get_value(ENTRY, e.name, "total_headcount"), 2)

	def test_a_cancelled_entry_is_amended_into_a_linked_draft(self):
		wo = self._work_order()
		e = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 4))
		cancelled = api.cancel_entry(e.name)
		self.assertEqual(cancelled["status"], "Cancelled")

		fixed = api.amend_entry(e.name)
		self.assertEqual(fixed["status"], "Draft")
		self.assertEqual(fixed["amended_from"], e.name)
		self.assertEqual(fixed["date"], str(e.date))

		# Only a cancelled entry can be amended: the new draft cannot be amended again.
		self.assertRaises(frappe.ValidationError, api.amend_entry, fixed["name"])

	def test_a_draft_can_be_deleted(self):
		wo = self._work_order()
		draft = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 2), submit=False)
		api.delete_entry(draft.name)
		self.assertFalse(frappe.db.exists(ENTRY, draft.name))

	def test_last_entry_is_the_latest_submitted_day_before_the_date(self):
		wo = self._work_order()
		self._entry(wo, add_days(nowdate(), -6), self._masons(wo, 2))
		self._entry(wo, add_days(nowdate(), -4), self._masons(wo, 3))
		# A draft is never "yesterday's count", even when it is the latest.
		self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 9), submit=False)

		latest = api.last_entry(self.project, self.sub.name)
		self.assertEqual(latest["date"], add_days(nowdate(), -4))
		self.assertEqual(latest["rows"][0]["headcount"], 3)

		# "Same as before this day" skips the newer one.
		before = api.last_entry(self.project, self.sub.name, add_days(nowdate(), -4))
		self.assertEqual(before["date"], add_days(nowdate(), -6))

		other = self._subcontractor("Other Sub")
		self.assertIsNone(api.last_entry(self.project, other.name))

	def test_the_screen_actions_follow_the_status_and_the_role(self):
		# Administrator is both the filer and a manager, so every action the status allows shows.
		wo = self._work_order()
		draft = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 2), submit=False)
		d = api.get_entry(draft.name)["actions"]
		self.assertTrue(d["edit"])
		self.assertTrue(d["submit"])
		self.assertTrue(d["delete"])
		self.assertFalse(d["cancel"])
		self.assertFalse(d["amend"])

		submitted = self._entry(wo, add_days(nowdate(), -3), self._masons(wo, 2))
		s = api.get_entry(submitted.name)["actions"]
		self.assertFalse(s["edit"])
		self.assertFalse(s["delete"])
		self.assertTrue(s["cancel"])

		api.cancel_entry(submitted.name)
		c = api.get_entry(submitted.name)["actions"]
		self.assertTrue(c["amend"])
		self.assertTrue(c["delete"])  # a manager may clear a cancelled entry
		self.assertFalse(c["cancel"])


# --- Layer 3: the form's pickers and the labour count's filters -------------------------------


class TestManpowerPickers(_ManpowerBase):
	def test_trade_suggestions_list_each_trade_once_and_include_line_trades(self):
		wo = self._work_order()
		wo.lines[0].db_set("trade", "Bar Bender")
		out = api.trade_suggestions()

		lowered = [t.lower() for t in out]
		self.assertEqual(len(lowered), len(set(lowered)))  # no repeats, whatever the case
		self.assertIn("mason", lowered)
		self.assertIn("bar bender", lowered)  # a trade written on a work order line is offered

	def test_the_project_filter_shows_a_sub_project_under_its_parent(self):
		# _make_project gives every project the same ID as setUp's, so the parent and the
		# sub-project get IDs of their own.
		parent = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"UAT Parent {self._n}",
				"custom_project_id": f"UAT-PAR-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		child = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"UAT Sub {self._n}",
				"custom_project_id": f"UAT-SUB-{self._n}",
				"project_status": "Ongoing",
				"parent_project": parent.name,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		self.project = child.name  # the work order builder files on self.project
		self._work_order()

		out = api.labour_count_filters()
		entry = next(p for p in out["projects"] if p["value"] == child.name)
		# The breadcrumb the screens show: parent, then the chevron, then the sub-project.
		self.assertEqual(entry["label"], f"{parent.project_name} \u203a {child.project_name}")

	def test_the_labour_count_narrows_by_subcontractor_and_by_date(self):
		other = self._subcontractor("Second Sub")
		wo_a = self._work_order()
		wo_b = self._work_order(sub=other)
		self._entry(wo_a, add_days(nowdate(), -10), self._masons(wo_a, 2))
		self._entry(wo_a, add_days(nowdate(), -2), self._masons(wo_a, 3))
		self._entry(wo_b, add_days(nowdate(), -2), self._masons(wo_b, 5))

		only_a = api.labour_count(project=self.project, subcontractor=self.sub.name)
		self.assertEqual([r["subcontractor"] for r in only_a["rows"]], [self.sub.name])

		recent = api.labour_count(
			project=self.project, subcontractor=self.sub.name, from_date=add_days(nowdate(), -5)
		)
		row = recent["rows"][0]
		self.assertEqual(row["period_man_days"], 3)  # the 10-days-ago count is outside the period
		self.assertEqual(row["days"], 1)


# --- Layer 4: who may do what ------------------------------------------------------------------


class TestManpowerAccess(_ManpowerBase):
	def test_an_estimator_cannot_file_an_entry_or_open_the_labour_count(self):
		wo = self._work_order()
		estimator = self._user("BuildSuite Estimator")
		payload = json.dumps(
			{
				"work_order": wo.name,
				"project": self.project,
				"subcontractor": self.sub.name,
				"date": add_days(nowdate(), -1),
				"rows": self._masons(wo, 2),
			}
		)
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.save_entry, payload)
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.form_context)
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.labour_count, self.project)

	def test_a_director_reads_an_entry_but_cannot_submit_or_cancel_it(self):
		wo = self._work_order()
		draft = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 2), submit=False)
		submitted = self._entry(wo, add_days(nowdate(), -3), self._masons(wo, 2))
		director = self._user("BuildSuite Director")

		self.assertEqual(self._as(director, api.get_entry, draft.name)["status"], "Draft")
		self.assertRaises(frappe.PermissionError, self._as, director, api.submit_entry, draft.name)
		self.assertRaises(frappe.PermissionError, self._as, director, api.cancel_entry, submitted.name)

	def test_a_site_engineer_sees_the_labour_count_without_the_money(self):
		self._site_team_can_read_work_orders()
		wo = self._work_order()
		self._entry(wo, add_days(nowdate(), -2), self._masons(wo, 3))
		engineer = self._user("BuildSuite Site Engineer", project=self.project)

		out = self._as(engineer, api.labour_count, self.project)
		row = next(r for r in out["rows"] if r["subcontractor"] == self.sub.name)
		# The man-days are there; what they are worth is not shown to the site team.
		self.assertEqual(row["period_man_days"], 3)
		self.assertIsNone(row["value"])
		self.assertIsNone(row["not_billed"])
