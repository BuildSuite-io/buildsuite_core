# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""utils/boq_lookup: which Approved BOQ(s) of a project the costing code reads."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.tests.test_characterisation_cost import _CostFixtures
from buildsuite_core.utils.boq_lookup import approved_boq, approved_boq_amount, approved_boqs

ONE = (("A", "Civil", (("A.01", "One", 1, 100),)),)
TWO = (("A", "Civil", (("A.01", "One", 2, 100),)),)


class TestBoqLookup(_CostFixtures):
	def test_no_project_no_boq_and_draft_only(self):
		for project in (None, ""):
			self.assertEqual(approved_boqs(project), [])
			self.assertIsNone(approved_boq(project))
			self.assertIsNone(approved_boq_amount(project))
		project = self._project()
		self.assertEqual(approved_boqs(project), [])
		self._boq(project, approve=False, groups=ONE)
		self.assertEqual(approved_boqs(project), [])
		self.assertIsNone(approved_boq(project))
		self.assertIsNone(approved_boq_amount(project))

	def test_one_approved(self):
		project = self._project()
		self._boq(project, approve=False, groups=TWO)
		boq = self._boq(project, groups=ONE)
		self.assertEqual(approved_boqs(project), [boq])
		self.assertEqual(approved_boq(project), boq)
		self.assertEqual(approved_boq_amount(project), 100)

	def test_several_approved_revisions(self):
		project = self._project()
		high = self._boq(project, groups=TWO, revision=5)
		low = self._boq(project, groups=ONE, revision=2)  # approving it superseded `high`
		frappe.db.set_value("BOQ", high, "status", "Approved")
		frappe.db.set_value("BOQ", high, "creation", add_days(nowdate(), -3))

		self.assertEqual(approved_boqs(project), [low, high])  # all of them, newest created first
		self.assertEqual(approved_boq(project), high)  # the highest revision
		self.assertEqual(approved_boq_amount(project), 200)

	def test_review_reads_the_same_amount(self):
		from buildsuite_core.api.review import _approved_boq_amount

		project = self._project()
		self._boq(project, groups=TWO, revision=3)
		self.assertEqual(_approved_boq_amount(project), approved_boq_amount(project))
		self.assertEqual(_approved_boq_amount(""), None)
