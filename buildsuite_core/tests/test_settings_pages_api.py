# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for the api.settings_pages wrapper: it returns exactly what
sdk.get_settings_pages returns (the SDK function itself is covered in test_sdk_extensions)."""

from unittest.mock import patch

import frappe

from buildsuite_core.api import settings_pages as sp
from buildsuite_core.tests.base import BuildSuiteTestCase


def _hooks(pages):
	real = frappe.get_hooks

	def fake(hook=None, *args, **kwargs):
		if hook == "buildsuite_settings_pages":
			return pages
		return real(hook, *args, **kwargs)

	return patch.object(frappe, "get_hooks", side_effect=fake)


class TestSettingsPagesApi(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_readable_single_is_listed(self):
		with _hooks([{"doctype": "System Settings", "group": "Acme", "label": "Acme"}]):
			self.assertEqual(
				sp.list_settings_pages(),
				[
					{
						"doctype": "System Settings",
						"group": "Acme",
						"label": "Acme",
						"description": "",
						"icon": None,
					}
				],
			)

	def test_no_declared_pages_gives_an_empty_list(self):
		with _hooks([]):
			self.assertEqual(sp.list_settings_pages(), [])

	def test_a_user_who_cannot_read_the_single_gets_nothing(self):
		with _hooks([{"doctype": "System Settings"}]):
			frappe.set_user("Guest")
			self.assertEqual(sp.list_settings_pages(), [])
