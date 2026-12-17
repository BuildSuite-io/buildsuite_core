# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for the four whitelisted endpoints of api.schedule: the Gantt graph and
the Task Detail dependency CRUD (self-dependency, cycles, upsert, removal)."""

import frappe
from frappe.utils import getdate

from buildsuite_core.api import schedule as sc
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestScheduleApi(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.project = self._make_project(company=self.company)
		self.a = self._make_task(self.project.name)
		self.b = self._make_task(self.project.name)

	def _plain_user(self):
		email = f"sc-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Plain", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		return email

	def _other_project_task(self):
		self._n = frappe.generate_hash(length=6)  # a second project needs its own project ID
		other = self._make_project(company=self.company)
		return self._make_task(other.name)

	# --- get_project_schedule -----------------------------------------------------------------
	def test_the_graph_carries_tasks_edges_and_project_meta(self):
		sc.add_task_predecessor(self.b.name, self.a.name, "SS", 2)
		res = sc.get_project_schedule(self.project.name)
		self.assertEqual(res["project"], self.project.name)
		self.assertEqual(res["project_name"], self.project.project_name)
		by_name = {t["name"]: t for t in res["tasks"]}
		self.assertEqual(set(by_name), {self.a.name, self.b.name})
		self.assertEqual(
			by_name[self.b.name]["predecessors"],
			[{"task": self.a.name, "dependency_type": "SS", "lag_days": 2}],
		)
		self.assertEqual(by_name[self.a.name]["predecessors"], [])
		self.assertEqual((res["work_packages"], res["stages"]), ([], []))

	def test_an_edge_to_another_projects_task_is_left_out(self):
		outside = self._other_project_task()
		sc.add_task_predecessor(self.b.name, outside.name)
		tasks = {t["name"]: t for t in sc.get_project_schedule(self.project.name)["tasks"]}
		self.assertEqual(tasks[self.b.name]["predecessors"], [])

	def test_a_project_with_no_tasks_has_an_empty_graph(self):
		self._n = frappe.generate_hash(length=6)
		empty = self._make_project(company=self.company)
		res = sc.get_project_schedule(empty.name)
		self.assertEqual((res["tasks"], res["work_packages"], res["stages"]), ([], [], []))

	def test_a_blank_project_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			sc.get_project_schedule("")

	def test_a_user_without_task_read_is_refused(self):
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			sc.get_project_schedule(self.project.name)

	# --- get_task_dependencies ----------------------------------------------------------------
	def test_dependencies_list_predecessors_and_inferred_successors(self):
		sc.add_task_predecessor(self.b.name, self.a.name)
		of_b = sc.get_task_dependencies(self.b.name)
		self.assertEqual(
			of_b["predecessors"],
			[{"task": self.a.name, "dependency_type": "FS", "lag_days": 0, "subject": self.a.subject}],
		)
		self.assertEqual(of_b["successors"], [])
		of_a = sc.get_task_dependencies(self.a.name)
		self.assertEqual(
			[(r["task"], r["subject"]) for r in of_a["successors"]], [(self.b.name, self.b.subject)]
		)

	def test_a_task_with_no_dependencies_has_empty_lists(self):
		self.assertEqual(sc.get_task_dependencies(self.a.name), {"predecessors": [], "successors": []})

	def test_a_blank_task_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			sc.get_task_dependencies("")

	def test_any_signed_in_user_reads_a_tasks_dependencies(self):
		# documents current behaviour: no permission check (see TODO)
		sc.add_task_predecessor(self.b.name, self.a.name)
		frappe.set_user(self._plain_user())
		self.assertEqual(
			[r["task"] for r in sc.get_task_dependencies(self.b.name)["predecessors"]], [self.a.name]
		)

	# --- add_task_predecessor -----------------------------------------------------------------
	def test_adding_twice_updates_the_edge_in_place(self):
		sc.add_task_predecessor(self.b.name, self.a.name, "FS", 0)
		res = sc.add_task_predecessor(self.b.name, self.a.name, "FF", "3")
		self.assertEqual(
			[(r["task"], r["dependency_type"], r["lag_days"]) for r in res["predecessors"]],
			[(self.a.name, "FF", 3)],
		)
		self.assertEqual(len(frappe.get_doc("Task", self.b.name).depends_on), 1)

	def test_a_blank_dependency_type_is_stored_as_fs(self):
		res = sc.add_task_predecessor(self.b.name, self.a.name, "", 0)
		self.assertEqual(
			(res["predecessors"][0]["dependency_type"], res["predecessors"][0]["lag_days"]), ("FS", 0)
		)

	def test_a_task_cannot_depend_on_itself(self):
		with self.assertRaises(frappe.ValidationError):
			sc.add_task_predecessor(self.a.name, self.a.name)

	def test_missing_arguments_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			sc.add_task_predecessor(self.a.name, "")

	def test_a_circular_dependency_is_refused(self):
		sc.add_task_predecessor(self.b.name, self.a.name)  # A before B
		with self.assertRaises(frappe.ValidationError):
			sc.add_task_predecessor(self.a.name, self.b.name)  # B before A closes the loop
		self.assertEqual(sc.get_task_dependencies(self.a.name)["predecessors"], [])

	def test_a_user_without_task_write_may_not_add(self):
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			sc.add_task_predecessor(self.b.name, self.a.name)
		frappe.set_user("Administrator")
		self.assertEqual(sc.get_task_dependencies(self.b.name)["predecessors"], [])

	# --- remove_task_predecessor --------------------------------------------------------------
	def test_removing_an_edge(self):
		sc.add_task_predecessor(self.b.name, self.a.name)
		self.assertEqual(
			sc.remove_task_predecessor(self.b.name, self.a.name), {"predecessors": [], "successors": []}
		)

	def test_removing_an_edge_that_is_not_there_is_a_no_op(self):
		self.assertEqual(
			sc.remove_task_predecessor(self.b.name, self.a.name), {"predecessors": [], "successors": []}
		)

	def test_a_user_without_task_write_may_not_remove(self):
		sc.add_task_predecessor(self.b.name, self.a.name)
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			sc.remove_task_predecessor(self.b.name, self.a.name)
		frappe.set_user("Administrator")
		self.assertEqual(len(sc.get_task_dependencies(self.b.name)["predecessors"]), 1)

	# --- milestone normalisation (Task hook in the same module) -------------------------------
	def test_a_milestone_collapses_to_one_day(self):
		if not frappe.db.exists("Task Type", "Milestone"):
			self.skipTest("no Milestone Task Type on this site")
		task = self._make_task(self.project.name)
		task.update({"type": "Milestone", "exp_start_date": "2026-01-05", "exp_end_date": "2026-01-09"})
		task.save(ignore_permissions=True)
		task.reload()
		self.assertEqual((task.is_milestone, str(getdate(task.exp_end_date))), (1, "2026-01-05"))
