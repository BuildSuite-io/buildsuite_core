# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A bill made from a Work Order has its own cost code per line: it starts as the Work Order line's,
can be changed or cleared while the bill is a Draft, and is where the bill's Actual goes. The Work
Order line keeps its code, and its Committed, whatever the bill does."""

from unittest.mock import patch

import frappe
from frappe.utils import flt

from buildsuite_core.api import subcontract
from buildsuite_core.api import subcontractor_bill as api
from buildsuite_core.tests import test_subcontractor_bill as bill_tests
from buildsuite_core.tests.base import BuildSuiteTestCase

# The project's approved estimate, as cost_code.project_codes gives it.
CODES = [
	{"type": "Group", "group_code": "A", "item_code": "", "label": "A · Civil"},
	{"type": "Group", "group_code": "B", "item_code": "", "label": "B · Finishes"},
]
A = {"type": "group", "group_code": "A", "item_code": None, "label": "A · Civil"}
B = {"type": "group", "group_code": "B", "item_code": None, "label": "B · Finishes"}


class TestBillLineCostCode(BuildSuiteTestCase):
	# The bill test's builders, borrowed so its own tests do not run again from this module.
	_subcontractor = bill_tests.TestSubcontractorBill._subcontractor
	_work_order = bill_tests.TestSubcontractorBill._work_order
	_certified_mb = bill_tests.TestSubcontractorBill._certified_mb

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		patcher = patch("buildsuite_core.utils.cost_code.project_codes", return_value=CODES)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.wo = self._work_order(self._subcontractor(), qty=100, rate=85)
		frappe.db.set_value(
			"Subcontractor Work Order Line",
			self.wo.lines[0].name,
			{"cost_code_type": "Group", "cost_code_group": "A", "cost_code_label": "A · Civil"},
		)
		self._certified_mb(self.wo, 40)
		self.line = self.wo.lines[0].name

	def _save(self, code=..., name=None):
		payload = {"name": name, "is_direct": 0, "work_order": self.wo.name, "date": "2026-07-20"}
		if code is not ...:
			payload["lines"] = [{"work_order_line": self.line, "cost_code": code}]
		return api.save_bill(frappe.as_json(payload))

	def _wo_code(self):
		return frappe.db.get_value("Subcontractor Work Order Line", self.line, "cost_code_group")

	def test_a_line_starts_with_the_work_orders_code(self):
		ctx = api.get_wo_bill_context(self.wo.name)
		self.assertEqual(ctx["lines"][0]["cost_code"]["group_code"], "A")
		bill = self._save()
		self.assertEqual(bill["lines"][0]["cost_code_group"], "A")

	def test_a_changed_code_goes_to_actual_and_the_work_order_keeps_committed(self):
		bill = self._save(B)
		line = bill["lines"][0]
		self.assertEqual((line["cost_code_group"], line["cost_code_label"]), ("B", "B · Finishes"))
		self.assertEqual(line["work_order_cost_code_label"], "A · Civil")
		self.assertEqual(flt(line["this_period_qty"]), 40)  # only the code moved
		frappe.get_doc("Subcontractor Bill", bill["name"]).submit()
		self.assertEqual(subcontract.subcontract_actual_by_cost_code(self.project), {"B": 3400})
		self.assertEqual(self._wo_code(), "A")
		self.assertIn("A", subcontract.committed_by_cost_code(self.project))
		self.assertNotIn("B", subcontract.committed_by_cost_code(self.project))

	def test_a_code_can_be_cleared(self):
		line = self._save(None)["lines"][0]
		self.assertEqual((line["cost_code_group"], line["cost_code_label"]), ("", ""))
		self.assertEqual(self._wo_code(), "A")

	def test_a_code_not_on_the_estimate_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._save({"type": "group", "group_code": "Z", "label": "Z"})

	def test_saving_again_without_lines_keeps_the_bills_code(self):
		# The bill page's billing save sends no lines; the rebuilt lines keep the bill's code.
		bill = self._save(B)
		again = self._save(name=bill["name"])
		self.assertEqual(again["lines"][0]["cost_code_group"], "B")

	def test_a_submitted_bill_cannot_change_its_code(self):
		bill = self._save(B)
		frappe.get_doc("Subcontractor Bill", bill["name"]).submit()
		with self.assertRaises(frappe.ValidationError):
			self._save(A, name=bill["name"])
		self.assertEqual(
			frappe.db.get_value("Subcontractor Bill Line", {"parent": bill["name"]}, "cost_code_group"), "B"
		)


class TestDirectBillKeepsItsCodes(BuildSuiteTestCase):
	def test_saving_the_billing_block_keeps_a_direct_lines_code(self):
		# The bill page re-sends a direct bill's lines with its billing save; their full code must
		# survive it, as the BOQ Actual joins on the group and item codes, not the label.
		sub = bill_tests.TestSubcontractorBill._subcontractor(self)
		project = self._make_project().name
		line = {"scope": "Clearing", "amount": 1000, "cost_code_type": "Group", "cost_code_group": "A"}
		line["cost_code_label"] = "A · Civil"
		payload = {"is_direct": 1, "subcontractor": sub.name, "project": project, "date": "2026-07-20"}
		bill = api.save_bill(frappe.as_json({**payload, "lines": [line]}))
		resent = [
			{
				k: v
				for k, v in r.items()
				if k in ("scope", "cost_code_type", "cost_code_group", "cost_code_item", "cost_code_label")
			}
			| {"amount": r["this_period_amount"]}
			for r in bill["lines"]
		]
		again = api.save_bill(frappe.as_json({**payload, "name": bill["name"], "lines": resent}))
		self.assertEqual(again["lines"][0]["cost_code_group"], "A")
