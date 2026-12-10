# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's To-do (api.field_todo), as the site team uses it:

- the home card and the list hold only my open to-dos (Open or In Progress), never someone
  else's or a closed one; overdue first, then by due date, undated last, across pages;
- the search finds a to-do on any page;
- closing one (the desktop's api.todo.set_todo_status) takes it off both, and someone it is not
  for may not close it;
- a to-do about a record the Field app opens carries its Field route."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import field_todo
from buildsuite_core.api.todo import set_todo_status
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class TestFieldTodo(_PersonaBase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.me = self._make_user("Site Engineer")
		self.other = self._make_user("Site Engineer")

	def _todo(self, allocated_to, description, date=None, status="Open", **ref):
		name = (
			frappe.get_doc(
				{
					"doctype": "ToDo",
					"description": f"{description} {self._n}",
					"allocated_to": allocated_to,
					"status": status,
					"date": date,
					**ref,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		if not date:  # ToDo.date defaults to today; a to-do may still have none
			frappe.db.set_value("ToDo", name, "date", None)
		return name

	def _mine(self):
		today = nowdate()
		return {
			"overdue": self._todo(self.me, "Overdue", add_days(today, -2)),
			"today": self._todo(self.me, "Today", today),
			"later": self._todo(self.me, "Later", add_days(today, 5), status="In Progress"),
			"undated": self._todo(self.me, "Undated"),
		}

	def test_only_my_open_todos_in_order_across_pages(self):
		mine = self._mine()
		self._todo(self.me, "Closed", nowdate(), status="Closed")
		self._todo(self.me, "Cancelled", status="Cancelled")
		self._todo(self.other, "Someone else's", nowdate())

		frappe.set_user(self.me)
		self.assertEqual(field_todo.get_todo_summary(), {"count": 4, "overdue": 1, "due_today": 1})
		first = field_todo.list_my_todos(start=0, page_length=3)
		second = field_todo.list_my_todos(start=3, page_length=3)
		self.assertEqual((first["total"], first["has_more"]), (4, True))
		self.assertEqual((second["total"], second["has_more"]), (4, False))
		names = [r["name"] for r in first["rows"] + second["rows"]]
		self.assertEqual(names, [mine["overdue"], mine["today"], mine["later"], mine["undated"]])
		rows = {r["name"]: r for r in first["rows"]}
		self.assertTrue(rows[mine["overdue"]]["overdue"])
		self.assertTrue(rows[mine["today"]]["due_today"])

	def test_search_finds_a_todo_on_any_page(self):
		mine = self._mine()
		frappe.set_user(self.me)
		page = field_todo.list_my_todos(search=f"Undated {self._n}", page_length=1)
		self.assertEqual([r["name"] for r in page["rows"]], [mine["undated"]])
		self.assertEqual(page["total"], 1)

	def test_closing_takes_it_off_my_list_and_only_i_may(self):
		mine = self._mine()
		frappe.set_user(self.other)
		with self.assertRaises(frappe.PermissionError):
			set_todo_status(mine["today"], "Closed")

		frappe.set_user(self.me)
		set_todo_status(mine["today"], "Closed")
		self.assertEqual(frappe.db.get_value("ToDo", mine["today"], "status"), "Closed")
		self.assertEqual(field_todo.get_todo_summary(), {"count": 3, "overdue": 1, "due_today": 0})
		names = [r["name"] for r in field_todo.list_my_todos()["rows"]]
		self.assertNotIn(mine["today"], names)

	def test_a_todo_about_a_field_record_opens_it(self):
		project = self._make_project(company=self.company)
		task = self._make_task(project.name)
		todo = self._todo(self.me, "About a task", nowdate(), reference_type="Task", reference_name=task.name)
		plain = self._todo(self.me, "About a project", reference_type="Project", reference_name=project.name)
		frappe.set_user(self.me)
		rows = {r["name"]: r for r in field_todo.list_my_todos()["rows"]}
		self.assertEqual(rows[todo]["field_route"], f"/p/{project.name}/tasks/{task.name}?from=todo")
		self.assertEqual(rows[todo]["reference_label"], task.subject)
		self.assertIsNone(rows[plain]["field_route"])

	def test_a_guest_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			field_todo.get_todo_summary()
		with self.assertRaises(frappe.PermissionError):
			field_todo.list_my_todos()
