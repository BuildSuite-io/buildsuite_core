# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A new desk user gets an Employee linked to them, made from BuildSuite Settings or from Desk,
never twice, and without changing what the user may see."""

import frappe

from buildsuite_core.api.users import create_buildsuite_user
from buildsuite_core.tests.base import BuildSuiteTestCase

ESTIMATOR = "BuildSuite Estimator"


class TestUserGetsAnEmployee(BuildSuiteTestCase):
	def _email(self, tag):
		return f"emp-{tag}-{self._n}@example.com"

	def _employee(self, user):
		return frappe.db.get_value(
			"Employee",
			{"user_id": user},
			["name", "first_name", "last_name", "company_email", "cell_number", "company", "status"],
			as_dict=True,
		)

	def _desk_user(self, email, roles=(ESTIMATOR,), **values):
		return frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Desk",
				"send_welcome_email": 0,
				"roles": [{"role": r} for r in roles],
				**values,
			}
		).insert(ignore_permissions=True)

	def test_a_user_made_in_settings_gets_a_linked_employee(self):
		email = self._email("settings")
		create_buildsuite_user("Ada Okafor", email, "Estimator", send_welcome=0, mobile_no="+2348012345678")
		emp = self._employee(email)
		self.assertTrue(emp)
		self.assertEqual((emp.first_name, emp.last_name), ("Ada", "Okafor"))
		self.assertEqual((emp.company_email, emp.cell_number), (email, "+2348012345678"))
		self.assertEqual(emp.company, frappe.db.get_value("User", email, "company"))
		self.assertEqual(emp.status, "Active")

	def test_a_user_made_in_desk_gets_one_too(self):
		email = self._email("desk")
		self._desk_user(email, company=self.company)
		self.assertTrue(self._employee(email))

	def test_the_same_user_saves_again_after_the_employee_is_made(self):
		# Linking must not save the User a second time (a later save would fail as edited).
		user = self._desk_user(self._email("resave"))
		user.add_roles("BuildSuite QS")
		self.assertIn("BuildSuite QS", frappe.get_roles(user.name))

	def test_the_users_access_is_left_to_their_persona(self):
		email = self._email("access")
		self._desk_user(email)
		self.assertFalse(frappe.get_all("User Permission", filters={"user": email}))
		self.assertNotIn("Employee", frappe.get_roles(email))

	def test_an_employee_already_linked_to_the_user_is_not_doubled(self):
		# ERPNext's Create User on an Employee links the Employee before the User is saved.
		from erpnext.setup.doctype.employee.employee import create_user

		emp = self._existing_employee()
		email = self._email("linked")
		create_user(emp, email)
		self.assertEqual(frappe.get_all("Employee", filters={"user_id": email}, pluck="name"), [emp])

	def test_an_unlinked_employee_with_the_users_email_is_linked_not_doubled(self):
		email = self._email("same")
		emp = self._existing_employee(personal_email=email)
		self._desk_user(email)
		self.assertEqual(frappe.get_all("Employee", filters={"user_id": email}, pluck="name"), [emp])

	def test_a_website_user_gets_none(self):
		email = self._email("web")
		self._desk_user(email, roles=())
		self.assertEqual(frappe.db.get_value("User", email, "user_type"), "Website User")
		self.assertFalse(self._employee(email))

	def _existing_employee(self, **values):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": f"Existing {self._n}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"company": self.company,
					**values,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
