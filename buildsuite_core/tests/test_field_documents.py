# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's Documents screens (api.field_documents), as a site engineer on the team:

- the top level lists the project's own files and a folder per task with files or photos, and
  adds up to the project home's Documents tile;
- a task's folder holds its files and its progress photos;
- the viewer opens only the project's own documents;
- someone off the project's team is refused."""

import io

import frappe
from PIL import Image

from buildsuite_core.api import field_documents as docs
from buildsuite_core.api.field import get_project
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class TestFieldDocuments(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.engineer = self._make_user("Site Engineer")
		self.project = self._make_project()
		self._n = frappe.generate_hash(length=6)
		self.elsewhere = self._make_project()
		doc = frappe.get_doc("Project", self.project.name)
		doc.append("custom_team_members", {"user": self.engineer})
		doc.save(ignore_permissions=True)

		self.task = self._make_task(self.project.name)
		self._make_task(self.project.name)  # no files: no folder
		self.entry = self._file_tpe(self.task.name, 40)

		self.drawing = self._file("drawing.dwg", "Project", self.project.name)
		self.spec = self._file("spec.txt", "Task", self.task.name)
		self.photo = self._file("pour.png", "Task Progress Entry", self.entry.name)
		self.other = self._file("other.dwg", "Project", self.elsewhere.name)

	def _file(self, file_name, doctype, name):
		content = b"bytes"
		if file_name.endswith(".png"):
			buf = io.BytesIO()
			Image.new("RGB", (2, 2)).save(buf, format="PNG")
			content = buf.getvalue()
		return frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{self._n}-{file_name}",
				"content": content,
				"is_private": 1,
				"attached_to_doctype": doctype,
				"attached_to_name": name,
			}
		).insert(ignore_permissions=True)

	def test_the_top_level_lists_the_tiles_files(self):
		frappe.set_user(self.engineer)
		data = docs.get_documents(self.project.name)
		self.assertEqual([f["name"] for f in data["files"]], [self.drawing.name])
		self.assertEqual(
			data["files"][0]["owner_name"], frappe.db.get_value("User", "Administrator", "full_name")
		)
		self.assertEqual(
			[(f["task"], f["files"], f["photos"]) for f in data["task_folders"]],
			[(self.task.name, 1, 1)],
		)
		files = len(data["files"]) + sum(f["files"] for f in data["task_folders"])
		self.assertEqual(files, get_project(self.project.name)["tiles"]["documents"])

	def test_a_tasks_folder_holds_its_files_and_progress_photos(self):
		frappe.set_user(self.engineer)
		data = docs.get_task_documents(self.project.name, self.task.name)
		self.assertEqual([f["name"] for f in data["files"]], [self.spec.name])
		self.assertEqual([p["name"] for p in data["photos"]], [self.photo.name])
		self.assertTrue(data["photos"][0]["is_image"])
		self.assertEqual(data["photos"][0]["progress"], 40)

	def test_a_task_of_another_project_is_not_in_its_folders(self):
		frappe.set_user("Administrator")
		stray = self._make_task(self.elsewhere.name)
		with self.assertRaises(frappe.DoesNotExistError):
			docs.get_task_documents(self.project.name, stray.name)

	def test_the_viewer_opens_only_the_projects_documents(self):
		frappe.set_user(self.engineer)
		for f in (self.drawing, self.spec, self.photo):
			self.assertEqual(docs.get_document(self.project.name, f.name)["name"], f.name)
		self.assertEqual(docs.get_document(self.project.name, self.photo.name)["task"], self.task.name)
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.DoesNotExistError):
			docs.get_document(self.project.name, self.other.name)

	def test_someone_off_the_team_is_refused(self):
		frappe.set_user(self.engineer)
		with self.assertRaises(frappe.PermissionError):
			docs.get_documents(self.elsewhere.name)
		with self.assertRaises(frappe.PermissionError):
			docs.get_document(self.elsewhere.name, self.other.name)
