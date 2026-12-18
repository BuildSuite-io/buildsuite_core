# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for api.project_settings: the site-wide Project tab template (admin
writes, anyone reads) and the per-project overrides (Project write to change)."""

import frappe

from buildsuite_core.api import project_settings as ps
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

TAB_IDS = [t for t, _label in ps.PROJECT_TABS]


class TestProjectSettingsApi(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		# A Single's document cache can outlive the rollback; drop it so later tests read the DB.
		self.addCleanup(frappe.clear_document_cache, ps.SETTINGS, ps.SETTINGS)

	def _plain_user(self):
		email = f"ps-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Plain", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		return email

	# --- get / set_project_settings -----------------------------------------------------------
	def test_the_admin_replaces_the_template_and_anyone_reads_it(self):
		res = ps.set_project_settings(frappe.as_json({"boq": False, "team": True}))
		self.assertEqual(set(res["tabs"]), set(TAB_IDS))
		self.assertFalse(res["tabs"]["boq"])
		self.assertTrue(res["tabs"]["team"])
		self.assertTrue(res["tabs"]["tasks"])  # absent from the map: shown
		frappe.set_user(self._plain_user())
		self.assertEqual(ps.get_project_settings(), res)

	def test_rows_carry_the_backend_labels(self):
		ps.set_project_settings({})
		labels = dict(
			frappe.get_all(
				ps.CHILD,
				filters={"parenttype": ps.SETTINGS, "parentfield": "tab_defaults"},
				fields=["tab", "label"],
				as_list=True,
			)
		)
		self.assertEqual(labels, dict(ps.PROJECT_TABS))

	def test_an_empty_template_shows_every_tab(self):
		res = ps.set_project_settings(None)
		self.assertEqual(res, {"tabs": dict.fromkeys(TAB_IDS, True)})

	def test_a_project_manager_may_not_change_the_template(self):
		before = ps.get_project_settings()
		frappe.set_user(self._make_user("Project Manager"))
		with self.assertRaises(frappe.PermissionError):
			ps.set_project_settings({"boq": False})
		frappe.set_user("Administrator")
		self.assertEqual(ps.get_project_settings(), before)

	def test_seeding_keeps_an_admins_edits(self):
		ps.set_project_settings({"boq": False})
		ps.seed_project_settings()
		self.assertFalse(ps.get_project_settings()["tabs"]["boq"])

	# --- get / set_project_tab_overrides ------------------------------------------------------
	def test_overrides_keep_only_known_tabs_and_booleans(self):
		project = self._make_project(company=self.company)
		res = ps.set_project_tab_overrides(
			project.name, frappe.as_json({"boq": False, "team": True, "nope": True, "tasks": "yes"})
		)
		self.assertEqual(res, {"boq": False, "team": True})
		self.assertEqual(ps.get_project_tab_overrides(project.name), {"boq": False, "team": True})

	def test_a_project_with_no_overrides_has_none(self):
		project = self._make_project(company=self.company)
		self.assertEqual(ps.get_project_tab_overrides(project.name), {})
		ps.set_project_tab_overrides(project.name, {"boq": False})
		self.assertEqual(ps.set_project_tab_overrides(project.name, None), {})  # cleared

	def test_a_user_who_reads_the_project_reads_its_overrides(self):
		project = self._make_project(company=self.company)
		ps.set_project_tab_overrides(project.name, {"boq": False})
		frappe.set_user(self._make_user("Director / Owner"))
		self.assertTrue(frappe.has_permission("Project", "read", doc=project.name))
		self.assertEqual(ps.get_project_tab_overrides(project.name), {"boq": False})

	def test_a_user_who_cannot_read_the_project_may_not_read_its_overrides(self):
		project = self._make_project(company=self.company)
		ps.set_project_tab_overrides(project.name, {"boq": False})
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			ps.get_project_tab_overrides(project.name)

	def test_a_user_without_project_write_may_not_set_overrides(self):
		project = self._make_project(company=self.company)
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			ps.set_project_tab_overrides(project.name, {"boq": False})
		frappe.set_user("Administrator")
		self.assertEqual(ps.get_project_tab_overrides(project.name), {})
