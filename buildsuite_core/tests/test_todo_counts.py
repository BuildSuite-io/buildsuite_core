# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The to-do counts behind the side panel's My Work badge and the top-nav To-dos badge."""

import frappe

from buildsuite_core.api.todo import my_open_todo_count, my_unread_todo_count
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestTodoCounts(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.me = self._user("me")
		self.other = self._user("other")

	def _user(self, tag):
		email = f"todo-count-{tag}-{self._n}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": tag, "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		return email

	def _todo(self, allocated_to, status="Open"):
		return frappe.get_doc(
			{
				"doctype": "ToDo",
				"description": f"count test {frappe.generate_hash(length=4)}",
				"allocated_to": allocated_to,
				"status": status,
			}
		).insert(ignore_permissions=True)

	def test_open_count_is_my_open_todos_only(self):
		self._todo(self.me)
		self._todo(self.me)
		self._todo(self.me, status="Closed")
		self._todo(self.me, status="Cancelled")
		self._todo(self.other)

		frappe.set_user(self.me)
		self.assertEqual(my_open_todo_count(), 2)

		frappe.set_user(self.other)
		self.assertEqual(my_open_todo_count(), 1)

	def test_open_count_includes_read_ones_unlike_the_unread_badge(self):
		todo = self._todo(self.me)
		frappe.set_user(self.me)
		todo.add_seen(self.me)  # opened it: no longer unread, still open
		self.assertEqual(my_open_todo_count(), 1)
		self.assertEqual(my_unread_todo_count(), 0)

	def test_open_count_and_list_include_in_progress(self):
		from buildsuite_core.api.todo import list_my_open_todos

		self._todo(self.me)
		self._todo(self.me, status="In Progress")
		self._todo(self.me, status="Closed")
		frappe.set_user(self.me)
		self.assertEqual(my_open_todo_count(), 2)
		listed = list_my_open_todos()
		self.assertEqual(listed["total"], 2)
		self.assertEqual({r.status for r in listed["todos"]}, {"Open", "In Progress"})
