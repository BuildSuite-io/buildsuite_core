# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The site's only company can't be deleted; a company that isn't the last one still can be (when
nothing references it)."""

from unittest.mock import patch

import frappe

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.company_guard import prevent_deleting_last_company


class TestCompanyGuard(BuildSuiteTestCase):
	def test_the_only_company_cannot_be_deleted(self):
		doc = frappe.get_doc("Company", self.company)
		with patch("buildsuite_core.utils.company_guard.frappe.db.exists", return_value=None):
			with self.assertRaises(frappe.ValidationError):
				prevent_deleting_last_company(doc)

	def test_another_company_can_be_deleted(self):
		self.assertTrue(frappe.db.exists("Company", {"name": ["!=", self.company]}))
		prevent_deleting_last_company(frappe.get_doc("Company", self.company))  # no throw

	def test_the_hook_runs_on_delete(self):
		hooks = frappe.get_hooks("doc_events").get("Company", {}).get("on_trash", [])
		self.assertIn("buildsuite_core.utils.company_guard.prevent_deleting_last_company", hooks)
