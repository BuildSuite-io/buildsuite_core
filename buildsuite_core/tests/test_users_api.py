# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Settings > Users (api/users.py): which personas the app may give."""

import frappe

from buildsuite_core.api.users import create_buildsuite_user, update_buildsuite_user
from buildsuite_core.tests.base import BuildSuiteTestCase, drop_auto_employee

SYSTEM_MANAGER_PERSONA = "System Manager (Admin)"
BSA_PERSONA = "BuildSuite Administrator"


class TestUsersApiPersonas(BuildSuiteTestCase):
	def _email(self, tag):
		return f"users-api-{tag}-{self._n}@example.com"

	def _create(self, tag, persona):
		email = self._email(tag)
		create_buildsuite_user("Test Person", email, persona, send_welcome=0)
		self.addCleanup(
			lambda: frappe.db.exists("User", email) and frappe.delete_doc("User", email, force=True)
		)
		drop_auto_employee(email)
		return email

	def test_an_admin_can_name_another_admin(self):
		email = self._create("bsa", BSA_PERSONA)
		self.assertIn("BuildSuite Administrator", frappe.get_roles(email))

	def test_the_system_manager_persona_cannot_be_given_from_the_app(self):
		with self.assertRaises(frappe.PermissionError):
			create_buildsuite_user("Test Person", self._email("sm"), SYSTEM_MANAGER_PERSONA, send_welcome=0)
		email = self._create("pm", "Project Manager")
		with self.assertRaises(frappe.PermissionError):
			update_buildsuite_user(email, persona=SYSTEM_MANAGER_PERSONA)
		self.assertNotIn("System Manager", frappe.get_roles(email))

	def test_a_system_manager_keeps_the_persona_when_the_form_saves_it_back(self):
		email = self._create("keep", "Project Manager")
		frappe.db.set_value("User", email, "persona", SYSTEM_MANAGER_PERSONA)
		update_buildsuite_user(email, full_name="Renamed Person", persona=SYSTEM_MANAGER_PERSONA)
		self.assertEqual(frappe.db.get_value("User", email, "persona"), SYSTEM_MANAGER_PERSONA)
