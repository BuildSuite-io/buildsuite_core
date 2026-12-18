# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Petty Cash report tile (/project-finance/report/petty). Its anchor grants every field role,
so every field persona may open it, and the balances endpoint it reads answers each of them. Ledger
figures and holder scoping are tested in test_petty_cash_ledger.py and test_petty_cash.py."""

import frappe

from buildsuite_core.api.petty_cash import holder_balances
from buildsuite_core.report_access import ROUTE_TO_REPORT, is_route_permitted
from buildsuite_core.tests.test_permission_matrix import FIELD_PERSONAS
from buildsuite_core.tests.test_project_scope import _ScopeBase

ROUTE = "/project-finance/report/petty"


class TestPettyCashReport(_ScopeBase):
	def _open_for(self, persona):
		frappe.set_user(self._user(persona))
		try:
			return is_route_permitted(ROUTE)
		finally:
			frappe.set_user("Administrator")

	def test_the_tile_is_anchored_to_a_report(self):
		self.assertEqual(ROUTE_TO_REPORT.get(ROUTE), "BuildSuite Petty Cash Report")

	def test_every_field_persona_may_open_the_petty_cash_report(self):
		anchor = ROUTE_TO_REPORT[ROUTE]
		if not frappe.db.exists("Report", anchor):
			self.skipTest(f"Anchor Report {anchor!r} is not installed on this site")
		for persona in FIELD_PERSONAS:
			with self.subTest(persona=persona):
				self.assertTrue(self._open_for(persona))

	def test_a_field_persona_can_read_the_balances_the_report_shows(self):
		for persona in FIELD_PERSONAS:
			with self.subTest(persona=persona):
				frappe.set_user(self._user(persona))
				try:
					self.assertIsInstance(holder_balances(company=self.company), list)
				finally:
					frappe.set_user("Administrator")
