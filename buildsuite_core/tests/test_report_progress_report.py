# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Progress Report: the figures in each period (daily, weekly, monthly), the task counts
and overdue tasks, progress made inside the window, labour and blockers, sub-project activity, and
who may open a project's report. test_progress_report.py already covers the shape of the payload,
the invalid-input defaults, the missing-project error and the letterhead."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import progress_report as pr
from buildsuite_core.tests.test_project_scope import _ScopeBase


class TestProgressReportFigures(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()

	# --- builders ------------------------------------------------------------------------
	def _task(self, project, status="In Progress", exp_end=None):
		return frappe.get_doc(
			{
				"doctype": "Task",
				"subject": f"UAT Task {frappe.generate_hash(length=4)}",
				"project": project,
				"task_status": status,
				"exp_end_date": exp_end,
			}
		).insert(ignore_permissions=True)

	def _entry(self, task, on, pct, skilled=0, unskilled=0, blocker=0, detail=None):
		return frappe.get_doc(
			{
				"doctype": "Task Progress Entry",
				"task": task,
				"entry_date": on,
				"cumulative_progress": pct,
				"skilled": skilled,
				"unskilled": unskilled,
				"blocker": blocker,
				"blocker_detail": detail,
			}
		).insert(ignore_permissions=True)

	def _report(self, project, period="weekly", user=None):
		if user:
			frappe.set_user(user)
		try:
			return pr.get_progress_report(project, period=period, date=self.today)
		finally:
			frappe.set_user("Administrator")

	# --- the window ----------------------------------------------------------------------
	def test_each_period_has_its_own_window_ending_on_the_date(self):
		expected = {"daily": 0, "weekly": 6, "monthly": 29}
		for period, back in expected.items():
			with self.subTest(period=period):
				window = self._report(self.mine, period=period)["window"]
				self.assertEqual(window["end"], self.today)
				self.assertEqual(window["start"], add_days(self.today, -back))

	# --- task counts ---------------------------------------------------------------------
	def test_task_statuses_are_counted_once_each(self):
		self._task(self.mine, "Completed")
		self._task(self.mine, "In Progress")
		self._task(self.mine, "Yet To Start")
		self._task(self.mine, "In Delay")
		self._task(self.mine, "Blocked")
		stats = self._report(self.mine)["task_stats"]
		self.assertEqual(stats["total"], 5)
		for key in ("completed", "in_progress", "yet_to_start", "delayed", "blocked"):
			self.assertEqual(stats[key], 1, key)

	def test_an_open_task_past_its_end_date_is_overdue(self):
		self._task(self.mine, "In Progress", exp_end=add_days(self.today, -3))
		self._task(self.mine, "Completed", exp_end=add_days(self.today, -3))  # finished: not overdue
		self._task(self.mine, "In Progress", exp_end=add_days(self.today, 3))  # still time
		self.assertEqual(self._report(self.mine)["task_stats"]["overdue"], 1)

	# --- what happened in the window -----------------------------------------------------
	def test_entries_and_labour_are_counted_only_inside_the_window(self):
		task = self._task(self.mine)
		# Progress is cumulative, so the older entry is filed first.
		self._entry(task.name, add_days(self.today, -40), 10, skilled=9, unskilled=9)
		self._entry(task.name, self.today, 30, skilled=3, unskilled=2)
		kpis = self._report(self.mine, period="weekly")["kpis"]
		self.assertEqual(kpis["entries"], 1)
		self.assertEqual(kpis["labour"], {"skilled": 3, "unskilled": 2, "total": 5})

	def test_a_blocker_in_the_window_is_listed_with_its_note(self):
		task = self._task(self.mine)
		self._entry(task.name, self.today, 20, blocker=1, detail="Rain stopped the pour")
		report = self._report(self.mine)
		self.assertEqual(report["kpis"]["blockers"], 1)
		self.assertIn("Rain stopped the pour", [b["note"] for b in report["blockers"]])

	def test_progress_made_in_the_window_is_the_change_in_percent(self):
		task = self._task(self.mine)
		self._entry(task.name, add_days(self.today, -10), 20)  # before the weekly window
		self._entry(task.name, self.today, 50)  # inside it
		activity = {r["id"]: r for r in self._report(self.mine)["task_activity"]}
		self.assertEqual(activity[task.name]["delta"], 30)

	def test_a_task_with_no_entry_in_the_window_is_not_listed_as_active(self):
		task = self._task(self.mine)
		self._entry(task.name, add_days(self.today, -30), 40)
		ids = [r["id"] for r in self._report(self.mine)["task_activity"]]
		self.assertNotIn(task.name, ids)

	def test_a_task_completed_in_the_window_is_counted(self):
		task = self._task(self.mine)
		self._entry(task.name, self.today, 100)  # a 100% entry completes the task
		self.assertEqual(self._report(self.mine)["kpis"]["tasks_completed"], 1)

	# --- scope ---------------------------------------------------------------------------
	def test_sub_project_activity_counts_towards_the_parent(self):
		self._n = frappe.generate_hash(length=6)
		child = self._make_project(parent=self.mine, company=self.company).name
		task = self._task(child)
		self._entry(task.name, self.today, 25)
		self.assertEqual(self._report(self.mine)["kpis"]["entries"], 1)

	def test_another_projects_activity_is_not_counted(self):
		task = self._task(self.theirs)
		self._entry(task.name, self.today, 25, skilled=4)
		kpis = self._report(self.mine)["kpis"]
		self.assertEqual(kpis["entries"], 0)
		self.assertEqual(kpis["labour"]["total"], 0)

	# --- who may read it ----------------------------------------------------------------
	def test_a_team_member_reads_their_project(self):
		engineer = self._user("Site Engineer", self.mine)
		self.assertEqual(self._report(self.mine, user=engineer)["project"]["id"], self.mine)

	def test_a_site_engineer_off_the_team_cannot_read_the_project(self):
		# Expected to FAIL until the report checks the project permission, as the other reports do.
		engineer = self._user("Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._report(self.mine, user=engineer)
