# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for api.project_template: an administrator reads and upserts the
Project Template behind a Project Category (work packages, stages, template tasks)."""

import frappe

from buildsuite_core.api import project_template as pt
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

WPS = [{"code": "WP1", "work_package_name": "Civil", "budget": 1000, "sort_order": 1}]
STAGES = [{"stage_name": "Ground", "offset_start_days": 0, "offset_end_days": 10}]
TASKS = [
	{"subject": "Excavate", "priority": "High", "hours": 16, "work_package_code": "WP1", "stage": "Ground"}
]


class TestProjectTemplateApi(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.category = (
			frappe.get_doc({"doctype": "Project Category", "category_name": f"UAT Cat {self._n}"})
			.insert(ignore_permissions=True)
			.name
		)

	def _save(self, wps=WPS, stages=STAGES, tasks=TASKS):
		return pt.save_project_template(
			self.category, frappe.as_json(wps), frappe.as_json(stages), frappe.as_json(tasks)
		)

	def test_a_category_without_a_template_says_so(self):
		self.assertEqual(pt.get_project_template(self.category), {"exists": False, "category": self.category})

	def test_an_unknown_category_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			pt.get_project_template(f"No Such Category {self._n}")
		with self.assertRaises(frappe.ValidationError):
			pt.save_project_template(f"No Such Category {self._n}")

	def test_saving_creates_the_template_and_reads_back(self):
		res = self._save()
		self.assertTrue(res["exists"])
		self.assertEqual(res["category"], self.category)
		self.assertEqual(
			frappe.db.get_value("Project Template", {"project_category": self.category}), self.category
		)
		self.assertEqual(res["work_packages"][0]["code"], "WP1")
		self.assertEqual(res["work_packages"][0]["budget"], 1000)
		self.assertEqual(res["stages"][0]["planned_completion_pct"], 100)  # defaults to 100
		self.assertEqual(
			res["tasks"],
			[
				{
					"subject": "Excavate",
					"priority": "High",
					"hours": 16,
					"work_package_code": "WP1",
					"stage": "Ground",
				}
			],
		)
		self.assertEqual(pt.get_project_template(self.category), res)

	def test_re_saving_replaces_rows_and_prunes_old_template_tasks(self):
		self._save()
		old = frappe.get_doc("Project Template", self.category).tasks[0].task
		res = self._save(wps=[], stages=[], tasks=[{"subject": "Pour"}])
		self.assertEqual((res["work_packages"], res["stages"]), ([], []))
		self.assertEqual([t["subject"] for t in res["tasks"]], ["Pour"])
		self.assertEqual(res["tasks"][0]["priority"], "Medium")  # default priority
		self.assertFalse(frappe.db.exists("Task", old))  # no orphaned template task
		new = frappe.get_doc("Project Template", self.category).tasks[0].task
		self.assertEqual(frappe.db.get_value("Task", new, "is_template"), 1)

	def test_saving_with_no_tasks_is_refused(self):
		# Today the template's native task table is mandatory, so an empty payload fails on save.
		with self.assertRaises(frappe.MandatoryError):
			pt.save_project_template(self.category)
		self.assertFalse(frappe.db.exists("Project Template", {"project_category": self.category}))

	def test_a_project_manager_may_not_read_or_save_templates(self):
		frappe.set_user(self._make_user("Project Manager"))
		with self.assertRaises(frappe.PermissionError):
			pt.get_project_template(self.category)
		with self.assertRaises(frappe.PermissionError):
			self._save()
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("Project Template", {"project_category": self.category}))
