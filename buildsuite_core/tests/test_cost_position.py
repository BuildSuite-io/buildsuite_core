# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""utils/cost_position on the characterisation fixture project: the helpers give what the
whitelisted aggregates give, and code_balance puts budget, committed and actual together. The
fixture's own characterisation tests are inherited and run here too."""

from buildsuite_core.api import boq_actuals, subcontract
from buildsuite_core.api.procurement_docs import po_committed_by_cost_code
from buildsuite_core.tests import test_characterisation_cost_aggregates as fixture
from buildsuite_core.utils.cost_position import (
	actual_by_code,
	budget_by_code,
	code_balance,
	committed_by_code,
	committed_by_item,
	po_committed_by_code,
)


class TestCostPosition(fixture.TestCharacteriseCostAggregates):
	def test_budget_by_code(self):
		self.assertEqual(
			budget_by_code(self.project),
			{
				"A": {"name": "Civil", "planned": 1200.0, "heads": {"Labour": 1000.0, "Material": 200.0}},
				"B": {"name": "Joinery", "planned": 1000.0, "heads": {}},
			},
		)
		self.assertEqual(budget_by_code(self.project, [self.boq]), budget_by_code(self.project))
		self.assertEqual(budget_by_code(self.project, []), {})
		self.assertEqual(budget_by_code(""), {})

	def test_helpers_match_the_whitelisted_aggregates(self):
		self.assertEqual(committed_by_code(self.project), subcontract.committed_by_cost_code(self.project))
		self.assertEqual(po_committed_by_code(self.project), po_committed_by_cost_code(self.project))
		self.assertEqual(committed_by_item(self.project), subcontract.committed_by_cost_item(self.project))
		self.assertEqual(actual_by_code(self.project), boq_actuals.get_actuals_summary(self.project))
		for helper in (committed_by_code, po_committed_by_code, committed_by_item):
			self.assertEqual(helper(""), {})

	def test_code_balance(self):
		self.assertEqual(
			code_balance(self.project, "A"),
			{"budget": 1200.0, "committed": 2000.0, "actual": 1485.0, "available": -285.0},
		)
		self.assertEqual(
			code_balance(self.project, "B"),
			{"budget": 1000.0, "committed": 0.0, "actual": 250.0, "available": 750.0},
		)
		# Committed to a code that is on no Approved BOQ: no budget, nothing available.
		self.assertEqual(
			code_balance(self.project, "Z"),
			{"budget": 0.0, "committed": 200.0, "actual": 0.0, "available": 0.0},
		)
		self.assertEqual(
			code_balance("", "A"), {"budget": 0.0, "committed": 0.0, "actual": 0.0, "available": 0.0}
		)
