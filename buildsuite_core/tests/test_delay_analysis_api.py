# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for api.delay_analysis: pin today's payload (stages with slip and
downstream, silent tasks, a six-week trend), the empty cases, and today's lack of a permission
check."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import delay_analysis as da
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestDelayAnalysisApi(BuildSuiteTestCase):
	def _stage(self, project, name, start, end, tasks=(), depends_on=()):
		return frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"project": project,
				"stage_name": name,
				"planned_start": start,
				"planned_end": end,
				"stage_planning_tasks": [{"task": t} for t in tasks],
				"dependencies": [{"stage": s} for s in depends_on],
			}
		).insert(ignore_permissions=True)

	def _plain_user(self):
		email = f"da-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Plain", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		return email

	def _fixture(self):
		project = self._make_project(company=self.company)
		self._n = frappe.generate_hash(length=6)  # the sub-project needs its own project ID
		sub = self._make_project(parent=project.name, company=self.company)
		quiet = self._make_task(project.name, task_status="In Progress")
		on_sub = self._make_task(sub.name, task_status="In Progress")
		busy = self._make_task(project.name, task_status="In Progress")
		self._make_task(project.name, task_status="Yet To Start")  # not active: never silent
		self._file_tpe(busy.name, 40)
		late = self._stage(
			project.name, "Foundations", add_days(nowdate(), -20), add_days(nowdate(), -4), [quiet.name]
		)
		later = self._stage(
			project.name,
			"Frame",
			add_days(nowdate(), -3),
			add_days(nowdate(), 30),
			[busy.name],
			depends_on=[late.name],
		)
		return project, late, later, quiet, on_sub, busy

	def test_no_project_returns_the_empty_payload(self):
		self.assertEqual(da.delay_analysis(), {"stages": [], "silent_tasks": [], "weekly_trend": []})
		self.assertEqual(da.delay_analysis(""), {"stages": [], "silent_tasks": [], "weekly_trend": []})

	def test_a_project_with_nothing_on_it_has_six_empty_weeks(self):
		project = self._make_project(company=self.company)
		res = da.delay_analysis(project.name)
		self.assertEqual(res["stages"], [])
		self.assertEqual(res["silent_tasks"], [])
		self.assertEqual(len(res["weekly_trend"]), da.TREND_WEEKS)
		self.assertEqual(da.TREND_WEEKS, 6)
		self.assertTrue(all(w["entries"] == 0 and w["completed"] == 0 for w in res["weekly_trend"]))
		self.assertTrue(all(w["pct"] == 0 for w in res["weekly_trend"]))

	def test_stages_carry_slip_and_downstream_overdue_first(self):
		project, late, later, *_ = self._fixture()
		stages = da.delay_analysis(project.name)["stages"]
		self.assertEqual([s["name"] for s in stages], [late.name, later.name])
		first = stages[0]
		self.assertEqual(first["overdue"], 4)  # planned end 4 days ago, not complete
		self.assertEqual(first["downstream"], ["Frame"])  # Frame waits on Foundations
		self.assertEqual(first["task_count"], 1)
		self.assertEqual(stages[1]["overdue"], 0)
		self.assertEqual(stages[1]["downstream"], [])
		self.assertEqual(
			set(first),
			{
				"name",
				"stage_name",
				"planned_start",
				"planned_end",
				"pct",
				"task_count",
				"done_count",
				"overdue",
				"downstream",
			},
		)

	def test_silent_tasks_are_active_tasks_with_no_recent_entry_including_sub_projects(self):
		project, _late, _later, quiet, on_sub, busy = self._fixture()
		silent = da.delay_analysis(project.name)["silent_tasks"]
		names = {s["task"] for s in silent}
		self.assertEqual(da.SILENT_DAYS, 3)
		self.assertIn(quiet.name, names)  # never updated
		self.assertIn(on_sub.name, names)  # a sub-project's task counts
		self.assertNotIn(busy.name, names)  # updated today
		row = next(s for s in silent if s["task"] == quiet.name)
		self.assertEqual((row["last"], row["days"], row["status"]), (None, None, "In Progress"))

	def test_an_entry_three_days_old_is_silent(self):
		project = self._make_project(company=self.company)
		task = self._make_task(project.name, task_status="In Progress")
		tpe = self._file_tpe(task.name, 10)
		frappe.db.set_value("Task Progress Entry", tpe.name, "entry_date", add_days(nowdate(), -3))
		silent = da.delay_analysis(project.name)["silent_tasks"]
		self.assertEqual([(s["task"], s["days"]) for s in silent], [(task.name, 3)])

	def test_the_trend_counts_this_weeks_entries(self):
		project, *_ = self._fixture()
		weeks = da.delay_analysis(project.name)["weekly_trend"]
		self.assertEqual(len(weeks), 6)
		self.assertEqual(weeks[-1]["entries"], 1)  # the busy task's entry, filed today
		self.assertEqual(weeks[-1]["pct"], 100)
		self.assertEqual(weeks[-1]["label"], str(add_days(nowdate(), -6)))

	def test_any_signed_in_user_can_read_any_project(self):
		# documents current behaviour: no permission check (see TODO)
		project, late, *_ = self._fixture()
		frappe.set_user(self._plain_user())
		res = da.delay_analysis(project.name)
		self.assertEqual(res["stages"][0]["name"], late.name)
