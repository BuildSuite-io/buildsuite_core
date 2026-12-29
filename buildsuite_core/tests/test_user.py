# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Tests for the User persona / company behaviour. Persona is a Link to the Persona
master; its roles child table drives the user's BuildSuite roles. Company is
optional for a persona'd user (the earlier mandatory-company rule was dropped)."""

from unittest.mock import patch

import frappe

from buildsuite_core.tests.base import BuildSuiteTestCase

WORKFLOW_EDITOR_ROLE = "BuildSuite Project User"


class TestUserPersona(BuildSuiteTestCase):
	def _make_user(self, persona, company=None):
		u = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"uat-{persona[:3].lower()}-{self._n}@example.com",
				"first_name": "UAT",
				"user_type": "System User",
				"send_welcome_email": 0,
				"persona": persona,
				"company": company or "",
			}
		)
		u.insert(ignore_permissions=True)
		return u

	def _roles(self, user):
		return {r.role for r in frappe.get_doc("User", user).roles}

	def test_user_persona_company_optional(self):
		u = self._make_user("Project Manager")  # must not raise with no company
		self.assertEqual(u.persona, "Project Manager")

	def test_user_persona_with_company_ok(self):
		u = self._make_user("Project Manager", company=self.company)
		self.assertEqual(u.company, self.company)

	# --- doctype-driven persona -> role sync ---------------------------------
	def test_default_personas_seeded(self):
		# The 12 defaults exist and the admin persona maps to the native role.
		self.assertGreaterEqual(frappe.db.count("Persona"), 12)
		self.assertEqual(
			frappe.db.get_value("Persona Role", {"parent": "System Manager (Admin)"}, "role"),
			"System Manager",
		)

	def test_persona_grants_its_roles(self):
		u = self._make_user("Project Manager")
		roles = self._roles(u.name)
		self.assertIn("BuildSuite PM", roles)
		self.assertIn(WORKFLOW_EDITOR_ROLE, roles)

	def test_switching_persona_swaps_the_managed_role(self):
		u = self._make_user("Project Manager")
		self.assertIn("BuildSuite PM", self._roles(u.name))
		u.persona = "Estimator"
		u.save(ignore_permissions=True)
		roles = self._roles(u.name)
		self.assertIn("BuildSuite Estimator", roles)
		self.assertNotIn("BuildSuite PM", roles)  # stale managed role dropped

	def test_manually_added_system_manager_survives_persona_switch(self):
		# System Manager added MANUALLY (not granted by the persona) must survive a
		# persona switch — only the previous persona's own grants are ever stripped.
		# (A persona that GRANTS System Manager — the admin persona — is the opposite
		# case, covered in test_permission_matrix: leaving it DOES strip the role.)
		u = self._make_user("Project Manager")
		u.append("roles", {"role": "System Manager"})
		u.persona = "Estimator"
		u.save(ignore_permissions=True)
		self.assertIn("System Manager", self._roles(u.name))

	def test_changing_a_personas_roles_reaches_the_users_who_hold_it(self):
		persona = frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": f"Custom {self._n}",
				"enabled": 1,
				"roles": [{"role": "BuildSuite PM"}],
			}
		).insert(ignore_permissions=True)
		u = self._make_user(persona.name)
		u.append("roles", {"role": "System Manager"})  # added by hand, not by the persona
		u.save(ignore_permissions=True)
		self.assertIn("BuildSuite PM", self._roles(u.name))

		persona.set("roles", [{"role": "BuildSuite Estimator"}])
		persona.save(ignore_permissions=True)

		roles = self._roles(u.name)
		self.assertIn("BuildSuite Estimator", roles)  # the role it now grants
		self.assertNotIn("BuildSuite PM", roles)  # the role it no longer grants
		self.assertIn("System Manager", roles)  # a hand-added role stays
		self.assertIn(WORKFLOW_EDITOR_ROLE, roles)

	def test_saving_a_persona_without_changing_its_roles_leaves_users_alone(self):
		u = self._make_user("Project Manager")
		u.append("roles", {"role": "Projects User"})
		u.save(ignore_permissions=True)
		persona = frappe.get_doc("Persona", "Project Manager")
		persona.description = (persona.description or "") + " "
		persona.save(ignore_permissions=True)
		self.assertIn("Projects User", self._roles(u.name))

	def test_unknown_persona_is_rejected(self):
		# Frappe's Link validation blocks assigning a persona that doesn't exist, so a
		# user can never be left pointing at a missing persona (and thus silently
		# stripped of their roles). The sync hook also guards against it defensively.
		u = self._make_user("BuildSuite Administrator")
		u.persona = "No Such Persona"
		with self.assertRaises(frappe.LinkValidationError):
			u.save(ignore_permissions=True)

	def test_only_the_system_manager_persona_is_backend_only(self):
		# System Manager (Admin) grants platform-admin access, so it's flagged backend-only and
		# left out of the app's assignable set (enabled + not backend_only) that the user-form
		# link picker queries. BuildSuite Administrator is assignable from the app.
		from buildsuite_core.buildsuite_core.doctype.persona.seed_personas import (
			repair_default_personas,
		)

		repair_default_personas()  # what install and the default-persona repair enforce
		self.assertEqual(frappe.db.get_value("Persona", "System Manager (Admin)", "backend_only"), 1)
		self.assertEqual(frappe.db.get_value("Persona", "BuildSuite Administrator", "backend_only"), 0)
		assignable = frappe.get_all("Persona", filters={"enabled": 1, "backend_only": 0}, pluck="name")
		self.assertNotIn("System Manager (Admin)", assignable)
		self.assertIn("BuildSuite Administrator", assignable)
		self.assertIn("Project Manager", assignable)

	def test_the_patch_offers_the_bsa_persona_in_the_app(self):
		from buildsuite_core.patches.bsa_persona_assignable_in_app import execute

		frappe.db.set_value("Persona", "BuildSuite Administrator", "backend_only", 1)
		execute()
		self.assertEqual(frappe.db.get_value("Persona", "BuildSuite Administrator", "backend_only"), 0)
		self.assertEqual(frappe.db.get_value("Persona", "System Manager (Admin)", "backend_only"), 1)

	def test_repair_reenables_disabled_default_personas(self):
		# The repair restores a default persona that was left disabled — so it
		# reappears in the enabled-only user-form picker.
		from buildsuite_core.api.users import list_personas
		from buildsuite_core.buildsuite_core.doctype.persona.seed_personas import (
			repair_default_personas,
		)

		frappe.db.set_value("Persona", "BuildSuite Administrator", "enabled", 0)
		self.assertNotIn("BuildSuite Administrator", [p["name"] for p in list_personas()])
		repair_default_personas()
		self.assertEqual(frappe.db.get_value("Persona", "BuildSuite Administrator", "enabled"), 1)
		self.assertIn("BuildSuite Administrator", [p["name"] for p in list_personas()])

	# --- the setup wizard's first user -------------------------------------
	def _wizard_user(self, persona="", setup_complete=False):
		"""A user made the way the setup wizard makes the first one: System Manager, no persona."""
		u = frappe.new_doc("User")
		u.update(
			{
				"email": f"first-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "First",
				"send_welcome_email": 0,
				"persona": persona,
			}
		)
		u.append_roles("System Manager")
		with patch.object(frappe, "is_setup_complete", return_value=setup_complete):
			u.insert(ignore_permissions=True)
		return u

	def test_the_setup_wizards_first_user_is_a_buildsuite_administrator(self):
		u = self._wizard_user()
		self.assertEqual(u.persona, "BuildSuite Administrator")
		self.assertIn("BuildSuite Administrator", self._roles(u.name))
		self.assertIn("System Manager", self._roles(u.name))

	def test_a_system_manager_added_after_setup_gets_no_persona(self):
		u = self._wizard_user(setup_complete=True)
		self.assertFalse(u.persona)

	def test_a_first_user_given_a_persona_keeps_it(self):
		u = self._wizard_user(persona="Project Manager")
		self.assertEqual(u.persona, "Project Manager")
