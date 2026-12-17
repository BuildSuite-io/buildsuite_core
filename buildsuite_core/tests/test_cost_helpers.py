# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""utils/cost_position quantity, rate and approval helpers: what the approved estimate allows of a
resource on a BOQ line, what has been consumed, the rate it froze, and who approves going over
(nobody yet). Nothing calls them yet; these tests state today's meaning."""

import frappe
from frappe.utils import nowdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.tests.test_characterisation_cost import _CostFixtures, _raw
from buildsuite_core.utils.cost_position import allowed_qty, approval_route, consumed_qty, frozen_rate


class TestCostHelpers(_CostFixtures):
	def setUp(self):
		super().setUp()
		self.project = self._project()
		self.cement = self._make_rate_master(rate=100).name
		self.sand = self._make_rate_master(rate=50).name

		# An older revision, still marked Approved, with other quantities: never read.
		old = self._boq(self.project, approve=False)
		self._sub(old, "A.01", self.cement, qty=999)
		frappe.db.set_value("BOQ", old, {"status": "Approved", "revision": 1})

		self.boq = self._boq(self.project, approve=False)
		self._sub(self.boq, "A.01", self.cement, qty=30)
		self._sub(self.boq, "A.01", self.cement, qty=5)
		self._sub(self.boq, "A.01", self.sand, qty=10)
		self._sub(self.boq, "A.02", self.sand, qty=4)
		self._sub(self.boq, "B.01", self.cement)  # a resource added on its own: no Total Qty
		boq_api.approve_boq(self.boq)
		frappe.db.set_value("BOQ", self.boq, "revision", 2)
		frappe.db.set_value("BOQ", old, "status", "Approved")

	def _sub(self, boq, code, rate_master, qty=None):
		line = frappe.db.get_value("BOQ Item", {"boq": boq, "code": code}, "name")
		frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": boq,
				"boq_item": line,
				"rate_master": rate_master,
				"qty_per_unit": 1,
				"qty": qty,
			}
		).insert(ignore_permissions=True)

	def _item(self, rate_master):
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"CHR-RM-{frappe.generate_hash(length=6)}",
					"item_name": "CHR resource",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
					"custom_rate_master": rate_master,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _issue(
		self, lines, docstatus=1, project=None, item_code="A.01", kind="Item", purpose="Material Issue"
	):
		return _raw(
			self,
			"Stock Entry",
			docstatus=docstatus,
			project=project or self.project,
			purpose=purpose,
			posting_date=nowdate(),
			custom_cost_code_type=kind,
			custom_cost_code_group="A",
			custom_cost_code_item=item_code,
			children={"items": [{"item_code": i, "transfer_qty": q, "qty": q} for i, q in lines]},
		)

	def test_allowed_qty(self):
		self.assertEqual(allowed_qty(self.project, "A.01", self.cement), 35)
		self.assertEqual(allowed_qty(self.project, "A.01", self.sand), 10)
		self.assertEqual(allowed_qty(self.project, "A.02", self.sand), 4)
		self.assertEqual(allowed_qty(self.project, "B.01", self.cement), 0)
		self.assertEqual(allowed_qty(self.project, "A.02", self.cement), 0)
		self.assertEqual(allowed_qty(self.project, "Z.99", self.cement), 0)
		self.assertEqual(allowed_qty(self._project(), "A.01", self.cement), 0)  # no Approved BOQ

	def test_frozen_rate(self):
		self.assertEqual(frozen_rate(self.project, "A.01", self.cement), 100)
		frappe.db.set_value("Construction Rate Master", self.cement, "current_rate", 150)
		self.assertEqual(frozen_rate(self.project, "A.01", self.cement), 100)  # the snapshot stays
		self.assertEqual(frozen_rate(self.project, "A.02", self.sand), 50)
		self.assertIsNone(frozen_rate(self.project, "A.02", self.cement))
		self.assertIsNone(frozen_rate(self._project(), "A.01", self.cement))

	def test_consumed_qty(self):
		cement, cement_b, sand = self._item(self.cement), self._item(self.cement), self._item(self.sand)
		self._issue([(cement, 4), (cement_b, 1), (sand, 7)])
		second = self._issue([(cement, 2)])
		self._issue([(cement, 100)], docstatus=0)  # draft
		self._issue([(cement, 100)], docstatus=2)  # cancelled
		self._issue([(cement, 50)], item_code="A.02")  # another line
		self._issue([(cement, 9)], purpose="Material Receipt")
		self._issue([(cement, 11)], project=self._project())
		self._issue([(cement, 13)], kind="")  # not posted to the BOQ Actual

		self.assertEqual(consumed_qty(self.project, "A.01", self.cement), 7)
		self.assertEqual(consumed_qty(self.project, "A.01", self.cement, exclude=second), 5)
		self.assertEqual(consumed_qty(self.project, "A.01", self.sand), 7)
		self.assertEqual(consumed_qty(self.project, "A.02", self.cement), 50)
		self.assertEqual(consumed_qty(self.project, "B.01", self.cement), 0)

	def test_approval_route_is_none_today(self):
		self.assertIsNone(approval_route(None, "quantity", 1000))
		self.assertIsNone(approval_route(frappe._dict(doctype="Stock Entry"), "rate", 0))
