# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The roles a site gives ERPNext's reports survive a migrate that imports the report again.

The import is the real one migrate runs for a changed report file (reload_doc, forced), so ERPNext's
own roles come back exactly as they would after an update.
"""

import frappe

from buildsuite_core.permissions import standard_report_roles as kept
from buildsuite_core.permissions.roles import ESTIMATOR, QS
from buildsuite_core.permissions.setup import LEAD_ROLE_PERMS, SALES_REPORTS, _add_report_roles
from buildsuite_core.tests.base import BuildSuiteTestCase

REPORT = "Lost Quotations"


class TestStandardReportRoles(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.exists("Report", REPORT):
			self.skipTest("ERPNext's Lost Quotations report is not on this site")
		_add_report_roles(SALES_REPORTS, LEAD_ROLE_PERMS)
		self.addCleanup(setattr, kept, "_remembered", None)

	def _reimport(self):
		frappe.reload_doc("selling", "report", "lost_quotations", force=True)

	def test_a_reimport_drops_the_sales_personas(self):
		# What the fix is for: ERPNext's report file knows nothing of BuildSuite's roles.
		self._reimport()
		self.assertFalse({ESTIMATOR, QS} & kept.report_roles(REPORT))

	def test_migrate_puts_back_the_roles_the_report_had(self):
		before = kept.report_roles(REPORT)
		self.assertTrue({ESTIMATOR, QS} <= before)
		kept.remember_report_roles()
		self._reimport()
		kept.restore_report_roles()
		self.assertEqual(kept.report_roles(REPORT), before)

	def test_a_role_an_admin_took_off_stays_off(self):
		frappe.db.delete("Has Role", {"parenttype": "Report", "parent": REPORT, "role": QS})
		kept.remember_report_roles()
		self._reimport()
		kept.restore_report_roles()
		roles = kept.report_roles(REPORT)
		self.assertIn(ESTIMATOR, roles)
		self.assertNotIn(QS, roles)

	def test_nothing_remembered_changes_nothing(self):
		self._reimport()
		before = kept.report_roles(REPORT)
		kept.restore_report_roles()
		self.assertEqual(kept.report_roles(REPORT), before)

	def test_the_patch_gives_the_personas_back_their_reports(self):
		from buildsuite_core.patches.restore_erpnext_report_roles import execute
		from buildsuite_core.permissions.setup import _PF_ERPNEXT_REPORTS, _PF_REPORT_ROLES

		self._reimport()
		execute()
		self.assertTrue({ESTIMATOR, QS} <= kept.report_roles(REPORT))
		for report in _PF_ERPNEXT_REPORTS:
			if frappe.db.exists("Report", report):
				roles = kept.report_roles(report)
				self.assertTrue({r for r in _PF_REPORT_ROLES if frappe.db.exists("Role", r)} <= roles, report)
