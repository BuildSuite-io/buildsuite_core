# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's tasks (api.field_tasks), as the personas who use them:

- My tasks today lists exactly what the home card counts, overdue first;
- a project's tasks list every task on it for the team, assigned to the person or not, with its
  work package;
- the Update progress screen's task says whether the person may file progress, and a site
  engineer can file it the way the phone does (Frappe's insert);
- a project or task off the person's team is refused."""

import frappe
from frappe.utils import add_days

from buildsuite_core.api.field_tasks import get_project_tasks, get_task
from buildsuite_core.tests.test_field_app import _FieldData


class TestFieldTasks(_FieldData):
	def test_a_projects_tasks_are_the_teams_with_their_work_package(self):
		"""Every task on the project, the person's own and a teammate's, not only what is assigned to
		them; a template task is not one of them."""
		engineer = self._make_user("Site Engineer")
		other = self._make_user("Site Engineer")
		project = self._make_project()
		self._team(project, engineer, other)
		wp = frappe.get_doc(
			{"doctype": "Work Package", "project": project.name, "work_package_name": "Substructure"}
		).insert(ignore_permissions=True)
		done = self._task(project, engineer, end=add_days(self.today, -3), status="Completed")
		open_task = self._task(project, engineer, end=add_days(self.today, 4))
		frappe.db.set_value("Task", open_task.name, "work_package", wp.name)
		theirs = self._task(project, other, end=add_days(self.today, 2))  # a teammate's
		unassigned = self._make_task(project.name)
		template = self._make_task(project.name)
		frappe.db.set_value("Task", template.name, "is_template", 1)

		frappe.set_user(engineer)
		page = get_project_tasks(project.name)
		self.assertEqual(page["total"], 4)
		rows = {r["name"]: r for r in page["rows"]}
		self.assertEqual(set(rows), {open_task.name, done.name, theirs.name, unassigned.name})
		self.assertEqual(rows[open_task.name]["work_package_name"], "Substructure")
		self.assertEqual(rows[open_task.name]["work_package_order"], 0)
		self.assertIsNone(rows[done.name]["work_package"])

	def test_project_tasks_page_and_search_the_whole_list(self):
		engineer = self._make_user("Site Engineer")
		project = self._make_project()
		self._team(project, engineer)
		wp = frappe.get_doc(
			{"doctype": "Work Package", "project": project.name, "work_package_name": "Roofing"}
		).insert(ignore_permissions=True)
		tasks = [self._task(project, engineer, end=add_days(self.today, i)) for i in range(3)]
		frappe.db.set_value("Task", tasks[2].name, "work_package", wp.name)

		frappe.set_user(engineer)
		first = get_project_tasks(project.name, start=0, page_length=2)
		second = get_project_tasks(project.name, start=2, page_length=2)
		self.assertEqual((first["total"], first["has_more"]), (3, True))
		self.assertEqual((len(second["rows"]), second["has_more"]), (1, False))
		names = [r["name"] for r in first["rows"] + second["rows"]]
		self.assertEqual(sorted(names), sorted(t.name for t in tasks))

		# A search finds a task that is not on the first page: by subject, and by work package.
		last = tasks[0] if tasks[0].name not in names[:1] else tasks[1]
		found = get_project_tasks(project.name, page_length=1, search=last.subject)
		self.assertEqual([r["name"] for r in found["rows"]], [last.name])
		by_wp = get_project_tasks(project.name, page_length=1, search="roof")
		self.assertEqual(([r["name"] for r in by_wp["rows"]], by_wp["total"]), ([tasks[2].name], 1))

	def test_a_site_engineer_files_progress_on_their_task(self):
		engineer = self._make_user("Site Engineer")
		project = self._make_project()
		self._team(project, engineer)
		task = self._task(project, engineer, end=add_days(self.today, 4))

		frappe.set_user(engineer)
		info = get_task(task.name)
		self.assertTrue(info["can_file"])
		self.assertEqual(info["project_name"], project.project_name)
		entry = frappe.get_doc(
			{
				"doctype": "Task Progress Entry",
				"task": task.name,
				"entry_date": str(self.today),
				"cumulative_progress": 25,
				"narrative": "Footings poured",
			}
		).insert()
		self.assertEqual(entry.company, project.company)
		self.assertEqual(get_task(task.name)["progress"], 25)

	def test_a_team_member_files_progress_on_a_task_not_assigned_to_them(self):
		engineer = self._make_user("Site Engineer")
		foreman = self._make_user("Foreman / Supervisor")
		project = self._make_project()
		self._team(project, engineer, foreman)
		task = self._task(project, engineer, end=add_days(self.today, 4))  # the engineer's

		frappe.set_user(foreman)
		self.assertIn(task.name, [r["name"] for r in get_project_tasks(project.name)["rows"]])
		self.assertTrue(get_task(task.name)["can_file"])
		frappe.get_doc(
			{
				"doctype": "Task Progress Entry",
				"task": task.name,
				"entry_date": str(self.today),
				"cumulative_progress": 30,
				"narrative": "Shuttering done",
			}
		).insert()
		self.assertEqual(get_task(task.name)["progress"], 30)

	def test_a_completed_task_takes_no_progress(self):
		engineer = self._make_user("Site Engineer")
		project = self._make_project()
		self._team(project, engineer)
		task = self._task(project, engineer, status="Completed")
		frappe.set_user(engineer)
		self.assertFalse(get_task(task.name)["can_file"])

	def test_a_project_off_their_team_is_refused(self):
		engineer = self._make_user("Site Engineer")
		elsewhere = self._make_project()
		task = self._make_task(elsewhere.name)
		self._team(self._make_project(), engineer)  # on a team, so scoped to it
		frappe.set_user(engineer)
		with self.assertRaises(frappe.PermissionError):
			get_project_tasks(elsewhere.name)
		with self.assertRaises(frappe.PermissionError):
			get_task(task.name)

	def test_someone_not_signed_in_is_refused(self):
		frappe.set_user("Guest")
		for call in (lambda: get_project_tasks("x"), lambda: get_task("x")):
			with self.assertRaises(frappe.PermissionError):
				call()


class TestFieldReviewPaging(_FieldData):
	"""To review pages the Review inbox's "mine" scope (get_review_queue start / page_length);
	without page_length the inbox answers as it always has."""

	def test_pages_follow_on_without_overlap(self):
		from buildsuite_core.api.review import PAGE_LIMIT, get_review_queue

		whole = get_review_queue("mine")
		self.assertLessEqual(len(whole["items"]), PAGE_LIMIT)
		self.assertEqual(whole["has_more"], whole["total"] > len(whole["items"]))
		if whole["total"] < 2:
			self.skipTest("needs two items waiting on Administrator")
		first = get_review_queue("mine", start=0, page_length=1)
		second = get_review_queue("mine", start=1, page_length=1)
		self.assertEqual((len(first["items"]), first["has_more"]), (1, True))
		self.assertEqual(first["total"], whole["total"])
		self.assertNotEqual(first["items"][0]["key"], second["items"][0]["key"])
		last = get_review_queue("mine", start=whole["total"] - 1, page_length=1)
		self.assertFalse(last["has_more"])

	def test_oldest_first_pages_in_order_through_the_whole_queue(self):
		"""Both orders sort the whole queue before cutting a page: oldest first reads ascending
		across pages, and either order pages through the same items, none twice."""
		from buildsuite_core.api.review import get_review_queue

		total = get_review_queue("mine", page_length=1)["total"]
		if total < 2:
			self.skipTest("needs two items waiting on Administrator")
		size = min(total, 30)

		def walk(order):
			items, start = [], 0
			while start < size:
				page = get_review_queue("mine", start=start, page_length=7, order=order)
				items += page["items"]
				start += 7
			return items[:size]

		oldest = walk("oldest")
		stamps = [i["at"] or "" for i in oldest]
		self.assertEqual(stamps, sorted(stamps))
		self.assertEqual(len({i["key"] for i in oldest}), len(oldest))
		if size == total:
			self.assertEqual({i["key"] for i in oldest}, {i["key"] for i in walk("urgent")})
