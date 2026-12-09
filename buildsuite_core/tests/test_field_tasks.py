# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's tasks (api.field_tasks), as the personas who use them:

- My tasks today lists exactly what the home card counts, overdue first;
- a project's My tasks lists the person's tasks there (open first) with their work package;
- the Update progress screen's task says whether the person may file progress, and a site
  engineer can file it the way the phone does (Frappe's insert);
- a project or task off the person's team is refused."""

import frappe
from frappe.utils import add_days

from buildsuite_core.api.field import get_home
from buildsuite_core.api.field_tasks import get_my_tasks_today, get_project_tasks, get_task
from buildsuite_core.tests.test_field_app import _FieldData


class TestFieldTasks(_FieldData):
	def test_my_tasks_today_agree_with_the_home_card(self):
		engineer = self._make_user("Site Engineer")
		mine = self._make_project()
		self._team(mine, engineer)
		yesterday, tomorrow = add_days(self.today, -1), add_days(self.today, 1)
		late = self._task(mine, engineer, start=add_days(self.today, -5), end=yesterday)
		due = self._task(mine, engineer, start=add_days(self.today, -2), end=self.today)
		undated = self._task(mine, engineer, end=add_days(self.today, 5))
		self._task(mine, engineer, start=tomorrow, end=add_days(self.today, 9))  # not started
		self._task(mine, engineer, start=yesterday, end=yesterday, status="Completed")

		frappe.set_user(engineer)
		rows = get_my_tasks_today()
		self.assertEqual(len(rows), get_home()["tasks"]["count"])
		self.assertEqual([r["name"] for r in rows], [late.name, due.name, undated.name])
		self.assertTrue(rows[0]["overdue"])
		self.assertTrue(rows[1]["due_today"])
		self.assertEqual(rows[0]["project_name"], mine.project_name)

	def test_a_projects_tasks_are_mine_open_first_with_their_work_package(self):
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
		self._task(project, other, end=add_days(self.today, 2))  # someone else's

		frappe.set_user(engineer)
		rows = get_project_tasks(project.name)
		self.assertEqual([r["name"] for r in rows], [open_task.name, done.name])
		self.assertEqual(rows[0]["work_package_name"], "Substructure")
		self.assertEqual(rows[0]["work_package_order"], 0)
		self.assertIsNone(rows[1]["work_package"])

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
		for call in (get_my_tasks_today, lambda: get_project_tasks("x"), lambda: get_task("x")):
			with self.assertRaises(frappe.PermissionError):
				call()
