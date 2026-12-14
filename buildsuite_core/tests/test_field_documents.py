# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's Documents screens (api.field_documents), as a site engineer on the team:

- the top level lists the project's own files and a folder per task with files or photos, and
  adds up to the project home's Documents tile;
- a task's folder holds its files and its progress photos;
- the viewer opens only the project's own documents;
- someone off the project's team is refused;
- a file is removed (remove_file) by the person who added it or who may change its record, and
  each listed file says whether the person may (can_remove); a file elsewhere is refused."""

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

	def test_the_top_level_counts_add_up_to_the_tile(self):
		frappe.set_user(self.engineer)
		data = docs.get_documents(self.project.name)
		self.assertEqual(
			(data["project_files"], data["task_files"], data["task_photos"], data["task_folders"]),
			(1, 1, 1, 1),
		)
		self.assertEqual(
			data["project_files"] + data["task_files"],
			get_project(self.project.name)["tiles"]["documents"],
		)

	def test_the_projects_files_and_task_folders(self):
		frappe.set_user(self.engineer)
		files = docs.list_project_files(self.project.name)
		self.assertEqual([f["name"] for f in files["rows"]], [self.drawing.name])
		self.assertEqual((files["total"], files["has_more"]), (1, False))
		self.assertEqual(
			files["rows"][0]["owner_name"], frappe.db.get_value("User", "Administrator", "full_name")
		)
		folders = docs.list_task_folders(self.project.name)
		self.assertEqual(
			[(f["task"], f["files"], f["photos"]) for f in folders["rows"]],
			[(self.task.name, 1, 1)],
		)

	def test_project_files_page_without_overlap_and_search_finds_any_page(self):
		frappe.set_user("Administrator")
		extra = [self._file(f"sheet-{i}.dwg", "Project", self.project.name) for i in range(2)]
		frappe.set_user(self.engineer)
		first = docs.list_project_files(self.project.name, start=0, page_length=2)
		second = docs.list_project_files(self.project.name, start=2, page_length=2)
		self.assertEqual((first["total"], first["has_more"]), (3, True))
		self.assertEqual((len(second["rows"]), second["has_more"]), (1, False))
		names = [f["name"] for f in first["rows"] + second["rows"]]
		self.assertEqual(sorted(names), sorted([self.drawing.name] + [f.name for f in extra]))
		# The oldest file is on the last page; a search finds it from the first.
		found = docs.list_project_files(self.project.name, page_length=1, search="drawing")
		self.assertNotIn(self.drawing.name, [f["name"] for f in first["rows"][:1]])
		self.assertEqual([f["name"] for f in found["rows"]], [self.drawing.name])
		self.assertEqual(found["total"], 1)

	def test_task_folders_and_a_tasks_files_page(self):
		frappe.set_user("Administrator")
		second_task = self._make_task(self.project.name)
		self._file("note.txt", "Task", second_task.name)
		self._file("spec-2.txt", "Task", self.task.name)
		frappe.set_user(self.engineer)
		first = docs.list_task_folders(self.project.name, page_length=1)
		rest = docs.list_task_folders(self.project.name, start=1, page_length=1)
		self.assertEqual((first["total"], first["has_more"], rest["has_more"]), (2, True, False))
		self.assertNotEqual(first["rows"][0]["task"], rest["rows"][0]["task"])
		self.assertEqual(docs.get_documents(self.project.name)["task_folders"], 2)

		files = docs.list_task_files(self.project.name, self.task.name, page_length=1)
		more = docs.list_task_files(self.project.name, self.task.name, start=1, page_length=1)
		self.assertEqual((files["total"], files["has_more"], more["has_more"]), (2, True, False))
		self.assertNotEqual(files["rows"][0]["name"], more["rows"][0]["name"])
		self.assertEqual(docs.get_task_documents(self.project.name, self.task.name)["files"], 2)

	def test_a_tasks_folder_holds_its_files_and_progress_photos(self):
		frappe.set_user(self.engineer)
		data = docs.get_task_documents(self.project.name, self.task.name)
		self.assertEqual((data["files"], data["photos"]), (1, 1))
		files = docs.list_task_files(self.project.name, self.task.name)
		self.assertEqual([f["name"] for f in files["rows"]], [self.spec.name])
		photos = docs.list_task_photos(self.project.name, self.task.name)
		self.assertEqual([p["name"] for p in photos["rows"]], [self.photo.name])
		self.assertEqual(photos["total"], 1)
		self.assertTrue(photos["rows"][0]["is_image"])
		self.assertEqual(photos["rows"][0]["progress"], 40)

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
			docs.list_project_files(self.elsewhere.name)
		with self.assertRaises(frappe.PermissionError):
			docs.get_document(self.elsewhere.name, self.other.name)

	def test_upload_is_offered_to_those_who_may_write_the_record(self):
		"""can_upload follows write permission: on the Project for its files, on the Task for a
		task folder (Frappe's upload_file checks the same). A site engineer or foreman may write
		only a task they created (or, the foreman, are assigned to)."""
		expected = {
			# persona: (project files, someone else's task)
			"Site Engineer": (False, False),
			"Foreman / Supervisor": (False, False),
			"Project Manager": (True, True),
			"Estimator": (False, False),
			"Store Keeper": (False, False),
		}
		doc = frappe.get_doc("Project", self.project.name)
		users = {persona: self._make_user(persona) for persona in expected}
		for user in users.values():
			doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)
		for persona, (on_project, on_task) in expected.items():
			with self.subTest(persona=persona):
				frappe.set_user(users[persona])
				self.assertEqual(docs.get_documents(self.project.name)["can_upload"], on_project)
				self.assertEqual(
					docs.get_task_documents(self.project.name, self.task.name)["can_upload"], on_task
				)
				frappe.set_user("Administrator")

		# The site engineer's own task: they may add files to it.
		frappe.set_user(users["Site Engineer"])
		own = self._make_task(self.project.name)
		self.assertTrue(docs.get_task_documents(self.project.name, own.name)["can_upload"])

	def test_the_person_who_added_a_file_removes_it(self):
		frappe.set_user(self.engineer)
		own = self._make_task(self.project.name)
		mine = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{self._n}-mine.txt",
				"content": b"mine",
				"is_private": 1,
				"attached_to_doctype": "Task",
				"attached_to_name": own.name,
			}
		).insert()
		rows = {f["name"]: f for f in docs.list_task_files(self.project.name, own.name)["rows"]}
		self.assertTrue(rows[mine.name]["can_remove"])
		self.assertEqual(docs.remove_file(mine.name), {"removed": mine.name})
		self.assertFalse(frappe.db.exists("File", mine.name))

	def test_someone_who_may_not_change_the_record_may_not_remove_its_files(self):
		frappe.set_user(self.engineer)
		row = docs.list_project_files(self.project.name)["rows"][0]
		self.assertEqual((row["name"], row["can_remove"]), (self.drawing.name, False))
		self.assertFalse(docs.get_document(self.project.name, self.drawing.name)["can_remove"])
		with self.assertRaises(frappe.PermissionError):
			docs.remove_file(self.drawing.name)
		self.assertTrue(frappe.db.exists("File", self.drawing.name))
		# A file of a project they cannot see is not theirs to remove either.
		with self.assertRaises(frappe.PermissionError):
			docs.remove_file(self.other.name)

	def test_someone_who_may_change_the_project_removes_its_files(self):
		pm = self._make_user("Project Manager")
		doc = frappe.get_doc("Project", self.project.name)
		doc.append("custom_team_members", {"user": pm})
		doc.save(ignore_permissions=True)
		frappe.set_user(pm)
		self.assertTrue(docs.list_project_files(self.project.name)["rows"][0]["can_remove"])
		self.assertEqual(docs.remove_file(self.drawing.name), {"removed": self.drawing.name})
