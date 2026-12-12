# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field App Settings and the endpoint the mobile app reads it through."""

import frappe

from buildsuite_core.api.field_app_settings import SETTINGS, get_field_app_settings
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestFieldAppSettings(BuildSuiteTestCase):
	def _user(self, *roles):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"field-settings-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "Field",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		return user.name

	def _read(self):
		frappe.local.response = frappe._dict(docs=[])
		get_field_app_settings()
		return frappe.local.response

	def _save(self, value):
		doc = frappe.get_single(SETTINGS)
		doc.enable_new_field_app = value
		doc.save()

	def test_on_before_the_settings_are_ever_saved(self):
		frappe.db.delete("Singles", {"doctype": SETTINGS})
		response = self._read()
		self.assertEqual(response.success_key, 1)
		self.assertTrue(response.message)
		self.assertEqual(response.details, {"enable_new_field_app": True, "ui_mode": "new_field"})

	def test_follows_the_checkbox(self):
		self._save(0)
		self.assertEqual(self._read().details, {"enable_new_field_app": False, "ui_mode": "current"})
		self._save(1)
		self.assertEqual(self._read().details, {"enable_new_field_app": True, "ui_mode": "new_field"})

	def test_site_user_reads_it_but_cannot_change_it(self):
		frappe.set_user(self._user("BuildSuite Foreman"))
		self.assertEqual(self._read().success_key, 1)
		self.assertRaises(frappe.PermissionError, self._save, 0)

	def test_buildsuite_administrator_can_change_it(self):
		frappe.set_user(self._user("BuildSuite Administrator"))
		self._save(0)
		self.assertEqual(self._read().details["ui_mode"], "current")

	def test_guest_is_refused(self):
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertRaises(frappe.PermissionError, frappe.is_whitelisted, get_field_app_settings)
