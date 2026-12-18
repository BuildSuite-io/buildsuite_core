# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Approval kinds from installed apps in Review (SDK 1.15): hook buildsuite_review_kinds.

The app kind here is Work Package (no Core kind) under a test workflow on its status: Planned is the
review state, the PM approves it to In Progress or rejects it to On Hold."""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.workflow.doctype.workflow.workflow import Workflow

from buildsuite_core.api import field, my_work, review
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.send_back import PREFIX

PM = "Project Manager"
SITE = "Site Engineer"
KEY = "wpk"


def kinds():
	return [
		{
			"key": KEY,
			"doctype": "Work Package",
			"label": "Work packages",
			"one": "Work package",
			"fields": ["budget"],
			"title_field": "work_package_name",
			"route": "/work-packages/{name}",
			"checks": f"{__name__}.wp_checks",
		}
	]


def wp_checks(doc):
	return [
		{"ok": doc.budget > 0, "text": "Has a budget"},
		{"ok": False, "text": "Starts before its stage"},
		"not a check",
	]


def bad_kinds():
	return [
		{"key": "mr", "doctype": "Work Package"},  # Core's key
		{"key": "ghost", "doctype": "No Such Doctype"},
		{"key": "plain", "doctype": "Machinery"},  # no workflow
		{"key": "again", "doctype": "Material Request"},  # Core's document type
		{"key": "a:b", "doctype": "Work Package"},  # a colon breaks "<kind>:<name>"
		"not a dict",
	]


def kinds_with_failing_checks():
	return [{**kinds()[0], "checks": f"{__name__}.checks_that_fail"}]


def kinds_with_an_odd_route():
	return [{**kinds()[0], "route": "/work-packages/{id}"}]


def broken_kinds():
	raise ValueError("the app's hook is broken")


def checks_that_fail(doc):
	raise ValueError("the app's checks are broken")


def _forget():
	"""The per-request caches a test's hooks and workflow would otherwise leak into the next."""
	cache = getattr(frappe.local, "request_cache", None)
	if cache is not None:
		cache.pop(review._app_specs, None)
	frappe.local._bs_review_states = None
	frappe.local._bs_review_roles = None


@contextmanager
def hooked(*paths):
	"""Run with the given functions under buildsuite_review_kinds (as an app's hooks.py would)."""
	original = frappe.get_hooks

	def get_hooks(hook=None, *args, **kwargs):
		if hook == review.APP_KINDS_HOOK:
			return list(paths)
		return original(hook, *args, **kwargs)

	_forget()
	try:
		with patch.object(frappe, "get_hooks", get_hooks):
			yield
	finally:
		_forget()


class TestReviewAppKinds(_PersonaBase):
	def setUp(self):
		# Registered before the base class's rollback, so it runs after it: the workflow cache
		# must not outlive the rolled-back workflow.
		self.addCleanup(frappe.clear_cache, doctype="Work Package")
		self.addCleanup(_forget)
		super().setUp()
		frappe.cache.delete_value(review._count_key())
		self._workflow()
		self.pm = self._make_user(PM)
		self.site = self._make_user(SITE)
		self.project = self._make_project()
		# Both on the team: each sees the project's work packages.
		self.project.set("custom_team_members", [{"user": self.pm}, {"user": self.site}])
		self.project.save(ignore_permissions=True)
		self.wp = self._wp(owner=self.site)

	def _workflow(self):
		for state in ("Planned", "In Progress", "On Hold"):
			if not frappe.db.exists("Workflow State", state):
				frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state}).insert(
					ignore_permissions=True
				)
		for action in ("Approve", "Reject"):
			if not frappe.db.exists("Workflow Action Master", action):
				frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
					ignore_permissions=True
				)
		# Not stamping a state on every existing Work Package: a site-wide UPDATE this test needn't.
		with patch.object(Workflow, "update_default_workflow_status"):
			self._insert_workflow()
		frappe.clear_cache(doctype="Work Package")
		_forget()

	def _insert_workflow(self):
		frappe.get_doc(
			{
				"doctype": "Workflow",
				"workflow_name": f"WP Review {self._n}",
				"document_type": "Work Package",
				"workflow_state_field": "status",
				"is_active": 1,
				"send_email_alert": 0,
				"states": [
					{"state": "Planned", "doc_status": "0", "allow_edit": "BuildSuite PM"},
					{"state": "In Progress", "doc_status": "0", "allow_edit": "BuildSuite PM"},
					{"state": "On Hold", "doc_status": "0", "allow_edit": "BuildSuite PM"},
				],
				"transitions": [
					{
						"state": "Planned",
						"action": "Approve",
						"next_state": "In Progress",
						"allowed": "BuildSuite PM",
						"allow_self_approval": 1,
					},
					{
						"state": "Planned",
						"action": "Reject",
						"next_state": "On Hold",
						"allowed": "BuildSuite PM",
						"allow_self_approval": 1,
					},
				],
			}
		).insert(ignore_permissions=True)

	def _wp(self, owner=None, budget=500):
		wp = frappe.get_doc(
			{
				"doctype": "Work Package",
				"project": self.project.name,
				"work_package_name": f"Foundations {frappe.generate_hash(length=4)}",
				"status": "Planned",
				"budget": budget,
			}
		).insert(ignore_permissions=True)
		if owner:
			wp.db_set("owner", owner)
		return wp

	def _as(self, user):
		frappe.set_user(user)
		_forget()
		self.addCleanup(frappe.set_user, "Administrator")

	def _keys(self, scope="mine"):
		return {i["key"] for i in review.get_review_queue(scope)["items"]}

	@property
	def key(self):
		return f"{KEY}:{self.wp.name}"

	# --- listing ---------------------------------------------------------------------------- #

	def test_a_waiting_record_waits_on_the_pm_and_counts(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.pm)
			out = review.get_review_queue("mine")
			self.assertIn(self.key, {i["key"] for i in out["items"]})
			chip = next(k for k in out["kinds"] if k["kind"] == KEY)
			self.assertEqual(chip["label"], "Work packages")
			self.assertGreaterEqual(chip["count"], 1)
			frappe.cache.delete_value(review._count_key())
			self.assertGreaterEqual(review.get_review_count(), 1)
			item = next(i for i in out["items"] if i["key"] == self.key)
			self.assertEqual(item["kind_label"], "Work package")
			self.assertEqual(item["title"], self.wp.work_package_name)
			self.assertEqual(item["state"], "Planned")
			self.assertEqual(item["route"], f"/work-packages/{self.wp.name}")
			self.assertEqual(item["actions"]["approve_action"], "Approve")
			self.assertEqual(item["actions"]["send_back_action"], "Reject")

	def test_it_does_not_wait_on_someone_the_workflow_does_not_let_act(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.site)  # reads Work Packages, has no transition
			self.assertNotIn(self.key, self._keys())
			self.assertFalse(review.get_review_item(KEY, self.wp.name)["actions"]["approve"])
			with self.assertRaises(frappe.PermissionError):
				review.decide(KEY, self.wp.name, "approve")

	def test_a_user_who_cannot_read_the_doctype_gets_nothing_of_it(self):
		nobody = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"rv-nobody-{self._n}@example.com",
				"first_name": "Nobody",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		with hooked(f"{__name__}.kinds"):
			self._as(nobody.name)
			self.assertEqual(review._mine(KEY), [])

	def test_the_requester_sees_it_waiting_on_others(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.site)
			self.assertIn(self.key, self._keys("others"))

	def test_my_work_and_the_field_summary_carry_it(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.pm)
			needs = {r["key"] for r in my_work.get_my_work("today")["needs"]}
			self.assertIn(f"review:{self.key}", needs)
			row = next(k for k in field._review()["kinds"] if k["kind"] == KEY)
			one, many = "Work package", "Work packages"
			self.assertEqual(row["label"], f"{row['count']} {one if row['count'] == 1 else many}")

	# --- deciding --------------------------------------------------------------------------- #

	def test_approve_runs_the_workflow_transition(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.pm)
			review.decide(KEY, self.wp.name, "approve")
			self.assertEqual(frappe.db.get_value("Work Package", self.wp.name, "status"), "In Progress")
			_forget()
			self.assertNotIn(self.key, self._keys())
			done = self._keys("done")
			self.assertIn(self.key, done)

	def test_send_back_runs_the_reject_transition_and_tells_the_requester(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.pm)
			with self.assertRaises(frappe.ValidationError):
				review.decide(KEY, self.wp.name, "send_back")  # a reason is required
			review.decide(KEY, self.wp.name, "send_back", reason="Budget is off")
			frappe.set_user("Administrator")
			self.assertEqual(frappe.db.get_value("Work Package", self.wp.name, "status"), "On Hold")
			self.assertTrue(
				frappe.db.exists(
					"Comment",
					{
						"reference_doctype": "Work Package",
						"reference_name": self.wp.name,
						"content": ["like", f"{PREFIX}%Budget is off%"],
					},
				)
			)
			self.assertTrue(
				frappe.db.exists(
					"ToDo",
					{
						"allocated_to": self.site,
						"reference_type": "Work Package",
						"reference_name": self.wp.name,
					},
				)
			)

	def test_the_apps_checks_show_and_count_as_to_decide(self):
		with hooked(f"{__name__}.kinds"):
			self._as(self.pm)
			item = review.get_review_item(KEY, self.wp.name)
			self.assertEqual(
				item["checks"],
				[{"ok": True, "text": "Has a budget"}, {"ok": False, "text": "Starts before its stage"}],
			)
			self.assertEqual(item["to_decide"], 1)
			self.assertFalse(item["clean"])
			self.assertTrue(item["waiting"])

	def test_checks_that_fail_leave_the_item_without_checks(self):
		with hooked(f"{__name__}.kinds_with_failing_checks"):
			self._as(self.pm)
			item = review.get_review_item(KEY, self.wp.name)
			self.assertEqual(item["checks"], [])
			self.assertIn(self.key, self._keys())

	# --- what is refused, and Core ---------------------------------------------------------- #

	def test_unusable_kinds_are_skipped_and_review_still_works(self):
		with hooked(f"{__name__}.broken_kinds", f"{__name__}.bad_kinds", f"{__name__}.kinds"):
			self.assertEqual(review.review_kinds(), (*review.KINDS, KEY))
			self.assertIs(review.kind_spec("mr"), review.SPEC["mr"])
			self._as(self.pm)
			self.assertIn(self.key, self._keys())
			with self.assertRaises(frappe.ValidationError):
				review.get_review_item("ghost", self.wp.name)

	def test_a_broken_hook_is_logged_once_not_on_every_request(self):
		path = f"{__name__}.broken_kinds"
		frappe.cache.delete_value(f"bs_review_kinds_error:{path}")
		self.addCleanup(frappe.cache.delete_value, f"bs_review_kinds_error:{path}")
		with patch.object(frappe, "log_error") as log_error:
			for _request in range(3):
				with hooked(path):
					review.review_kinds()
		self.assertEqual(log_error.call_count, 1)

	def test_a_route_without_name_falls_back_to_the_record_view(self):
		with hooked(f"{__name__}.kinds_with_an_odd_route"):
			self._as(self.pm)
			item = review.get_review_item(KEY, self.wp.name)
			self.assertEqual(item["route"], f"/records/Work%20Package/{self.wp.name}")

	def test_without_the_hook_review_has_cores_kinds_only(self):
		with hooked():
			self.assertEqual(review.review_kinds(), review.KINDS)
			self._as(self.pm)
			self.assertNotIn(self.key, self._keys())
			with self.assertRaises(frappe.ValidationError):
				review.get_review_queue("mine", kind=KEY)
