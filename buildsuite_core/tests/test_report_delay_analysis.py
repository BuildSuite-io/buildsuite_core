# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Delay Analysis, the Site Execution report: the three views the page draws (stages, silent
tasks, weekly trend), checked against known dates and progress, the project and sub-project
scope, who may open the report, and whether the endpoint refuses a user it should not serve."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.delay_analysis import delay_analysis
from buildsuite_core.tests.test_project_scope import _ScopeBase

REPORT = "BuildSuite Delay Analysis"
OPEN_TO = (
	"Director / Owner",
	"Project Manager",
	"Quantity Surveyor",
	"Site Engineer",
	"BuildSuite Administrator",
)
REFUSED = ("Foreman / Supervisor", "Accountant", "Procurement Officer", "Store Keeper", "Estimator")


class TestDelayAnalysis(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()

	# --- helpers -------------------------------------------------------------------------
	def _stage(self, project, name, planned_end, tasks=(), depends_on=()):
		return frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"project": project,
				"stage_name": name,
				"planned_start": add_days(self.today, -60),
				"planned_end": planned_end,
				"stage_planning_tasks": [{"task": t} for t in tasks],
				"dependencies": [{"stage": s} for s in depends_on],
			}
		).insert(ignore_permissions=True)

	def _entry(self, task, on, pct):
		return frappe.get_doc(
			{
				"doctype": "Task Progress Entry",
				"task": task,
				"entry_date": on,
				"cumulative_progress": pct,
				"blocker": 0,
			}
		).insert(ignore_permissions=True)

	def _view(self, project, user=None):
		if user:
			frappe.set_user(user)
		try:
			return delay_analysis(project=project)
		finally:
			frappe.set_user("Administrator")

	def _row(self, rows, name):
		return next(r for r in rows if r["name"] == name)

	def _can_open(self, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", REPORT).is_permitted())
		finally:
			frappe.set_user("Administrator")

	# --- the stages view -----------------------------------------------------------------
	def test_no_project_gives_the_empty_payload(self):
		self.assertEqual(delay_analysis(project=None), {"stages": [], "silent_tasks": [], "weekly_trend": []})

	def test_a_late_stage_counts_the_days_past_its_planned_end(self):
		task = self._make_task(self.mine, task_status="In Progress")
		stage = self._stage(self.mine, "Foundations", add_days(self.today, -10), tasks=[task.name])
		row = self._row(self._view(self.mine)["stages"], stage.name)
		self.assertEqual(row["overdue"], 10)
		self.assertEqual(row["task_count"], 1)
		self.assertEqual(row["done_count"], 0)
		# The percentage is the Stage Planning controller's own figure, not a second calculation.
		self.assertEqual(row["pct"], round(stage.mean_progress))

	def test_a_finished_stage_is_not_overdue_even_after_its_end_date(self):
		# A task only takes progress while it is open, so it is completed by its own 100% entry.
		task = self._make_task(self.mine, task_status="In Progress")
		self._entry(task.name, add_days(self.today, -12), 100)
		stage = self._stage(self.mine, "Done early", add_days(self.today, -10), tasks=[task.name])
		row = self._row(self._view(self.mine)["stages"], stage.name)
		self.assertEqual(row["pct"], 100)
		self.assertEqual(row["overdue"], 0)
		self.assertEqual(row["done_count"], 1)

	def test_a_stage_not_yet_at_its_end_date_is_not_overdue(self):
		task = self._make_task(self.mine, task_status="In Progress")
		stage = self._stage(self.mine, "Frame", add_days(self.today, 5), tasks=[task.name])
		self.assertEqual(self._row(self._view(self.mine)["stages"], stage.name)["overdue"], 0)

	def test_a_stage_with_no_tasks_has_no_percentage_but_still_goes_overdue(self):
		stage = self._stage(self.mine, "Placeholder", add_days(self.today, -4))
		row = self._row(self._view(self.mine)["stages"], stage.name)
		self.assertIsNone(row["pct"])
		self.assertEqual(row["task_count"], 0)
		self.assertEqual(row["overdue"], 4)

	def test_the_most_overdue_stage_comes_first(self):
		t1 = self._make_task(self.mine, task_status="In Progress")
		t2 = self._make_task(self.mine, task_status="In Progress")
		t3 = self._make_task(self.mine, task_status="In Progress")
		two_days = self._stage(self.mine, "Two days late", add_days(self.today, -2), tasks=[t1.name])
		nine_days = self._stage(self.mine, "Nine days late", add_days(self.today, -9), tasks=[t2.name])
		on_time = self._stage(self.mine, "On time", add_days(self.today, 9), tasks=[t3.name])
		order = [r["name"] for r in self._view(self.mine)["stages"]]
		self.assertEqual(order, [nine_days.name, two_days.name, on_time.name])

	def test_each_stage_lists_the_stages_that_wait_on_it(self):
		task = self._make_task(self.mine, task_status="In Progress")
		first = self._stage(self.mine, "Excavation", add_days(self.today, 5), tasks=[task.name])
		second = self._stage(self.mine, "Blockwork", add_days(self.today, 15), depends_on=[first.name])
		rows = self._view(self.mine)["stages"]
		self.assertEqual(self._row(rows, first.name)["downstream"], ["Blockwork"])
		self.assertEqual(self._row(rows, second.name)["downstream"], [])
		self.assertEqual(second.stage_name, "Blockwork")

	def test_stages_of_another_project_are_not_listed(self):
		other = self._stage(self.theirs, "Theirs", add_days(self.today, -5))
		mine_names = [r["name"] for r in self._view(self.mine)["stages"]]
		self.assertNotIn(other.name, mine_names)

	# --- the silent tasks view -----------------------------------------------------------
	def test_a_task_is_silent_once_it_has_been_quiet_for_three_days(self):
		never = self._make_task(self.mine, task_status="In Progress")
		today_entry = self._make_task(self.mine, task_status="In Progress")
		two_days = self._make_task(self.mine, task_status="In Progress")
		three_days = self._make_task(self.mine, task_status="In Progress")
		self._entry(today_entry.name, self.today, 10)
		self._entry(two_days.name, add_days(self.today, -2), 10)
		self._entry(three_days.name, add_days(self.today, -3), 10)

		silent = self._view(self.mine)["silent_tasks"]
		by_task = {r["task"]: r for r in silent}
		self.assertIn(never.name, by_task)
		self.assertIsNone(by_task[never.name]["days"])
		self.assertNotIn(today_entry.name, by_task)
		self.assertNotIn(two_days.name, by_task)  # two quiet days is not yet silent
		self.assertEqual(by_task[three_days.name]["days"], 3)  # three is the threshold
		# A task never reported on sorts first, then the longest silences.
		self.assertEqual(silent[0]["task"], never.name)

	def test_finished_and_not_started_tasks_are_never_silent(self):
		done = self._make_task(self.mine, task_status="Completed")
		waiting = self._make_task(self.mine, task_status="Yet To Start")
		tasks = {r["task"] for r in self._view(self.mine)["silent_tasks"]}
		self.assertNotIn(done.name, tasks)
		self.assertNotIn(waiting.name, tasks)

	def test_a_sub_project_task_counts_towards_the_parent_project(self):
		self._n = frappe.generate_hash(length=6)
		child = self._make_project(parent=self.mine, company=self.company).name
		task = self._make_task(child, task_status="In Progress")
		tasks = {r["task"] for r in self._view(self.mine)["silent_tasks"]}
		self.assertIn(task.name, tasks)

	def test_a_task_of_another_project_is_not_silent_here(self):
		task = self._make_task(self.theirs, task_status="In Progress")
		tasks = {r["task"] for r in self._view(self.mine)["silent_tasks"]}
		self.assertNotIn(task.name, tasks)

	# --- the weekly trend view -----------------------------------------------------------
	def test_weekly_trend_has_six_weeks_and_counts_entries_and_completions(self):
		# One task per entry: a 100% entry completes its task, which then takes no more entries.
		this_week = self._make_task(self.mine, task_status="In Progress")
		week_five = self._make_task(self.mine, task_status="In Progress")
		too_old = self._make_task(self.mine, task_status="In Progress")
		self._entry(this_week.name, self.today, 100)  # this week, completed
		self._entry(week_five.name, add_days(self.today, -10), 40)  # not completed
		self._entry(too_old.name, add_days(self.today, -60), 100)  # outside the six weeks

		trend = self._view(self.mine)["weekly_trend"]
		self.assertEqual(len(trend), 6)
		self.assertEqual(trend[-1]["label"], str(add_days(self.today, -6)))
		self.assertEqual((trend[-1]["entries"], trend[-1]["completed"]), (1, 1))
		self.assertEqual((trend[4]["entries"], trend[4]["completed"]), (1, 0))
		self.assertEqual(sum(w["entries"] for w in trend), 2)  # the 60-day-old entry is left out
		self.assertEqual(trend[-1]["pct"], 100)

	def test_weekly_trend_is_all_zero_for_a_project_with_no_tasks(self):
		trend = self._view(self.mine)["weekly_trend"]
		self.assertEqual(len(trend), 6)
		self.assertTrue(all(w["entries"] == 0 and w["pct"] == 0 for w in trend))

	# --- who may open it ---------------------------------------------------------------
	def test_the_report_is_open_to_the_roles_its_tile_names(self):
		if not frappe.db.exists("Report", REPORT):
			self.skipTest(f"Report {REPORT!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(self._user(persona)))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(self._user(persona)))

	def test_a_team_member_reads_their_own_project(self):
		engineer = self._user("Site Engineer", self.mine)
		payload = self._view(self.mine, user=engineer)
		self.assertEqual(set(payload), {"stages", "silent_tasks", "weekly_trend"})

	def test_a_site_engineer_off_the_team_cannot_read_the_project(self):
		# Team projects only: the Site Engineer is not on this project's team.
		engineer = self._user("Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._view(self.mine, user=engineer)

	def test_the_endpoint_refuses_a_role_the_report_refuses(self):
		# The endpoint must enforce the same roles as the tile. Expected to FAIL until it does:
		# delay_analysis() currently has no permission check of its own.
		for persona in REFUSED:
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				with self.assertRaises(frappe.PermissionError):
					self._view(self.mine, user=user)
