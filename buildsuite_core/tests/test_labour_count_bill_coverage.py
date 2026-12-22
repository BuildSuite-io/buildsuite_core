# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The labour count matches a bill to a period by the days it covers, not by its bill date."""

from unittest import mock

import frappe

from buildsuite_core.api import subcontractor_manpower as api
from buildsuite_core.tests.test_subcontractor_manpower_layers import _ManpowerBase
from buildsuite_core.utils.subcon_manpower import BILL


class TestBillCoverage(_ManpowerBase):
	def _billed_names(self, wo, to_date, bills):
		real = frappe.get_all

		def fake(doctype, *args, **kwargs):
			if doctype == BILL:
				return [frappe._dict(b, work_order=wo.name, docstatus=1) for b in bills]
			return real(doctype, *args, **kwargs)

		with mock.patch.object(api.frappe, "get_all", side_effect=fake):
			rows = api._count_for_work_orders(
				[frappe.get_doc("Subcontractor Work Order", wo.name)], None, to_date
			)
		return rows[0]["bills"]

	def test_a_bill_counts_when_its_covered_days_end_in_the_period(self):
		wo = self._work_order(self.sub)
		bills = [
			{
				"name": "SB-COVER",
				"date": "2026-12-14",
				"manpower_to": "2026-12-05",
				"gross": 0,
				"net_payable": 0,
				"retention_amount": 0,
				"purchase_invoice": None,
			},
		]
		self.assertEqual(self._billed_names(wo, "2026-12-10", bills), ["SB-COVER"])

	def test_a_bill_dated_in_the_period_but_covering_later_days_does_not_count(self):
		wo = self._work_order(self.sub)
		bills = [
			{
				"name": "SB-LATE",
				"date": "2026-12-01",
				"manpower_to": "2026-12-20",
				"gross": 0,
				"net_payable": 0,
				"retention_amount": 0,
				"purchase_invoice": None,
			},
		]
		self.assertEqual(self._billed_names(wo, "2026-12-10", bills), [])

	def test_a_bill_with_no_covered_days_counts_by_its_date(self):
		wo = self._work_order(self.sub)
		bills = [
			{
				"name": "SB-HAND",
				"date": "2026-12-08",
				"manpower_to": None,
				"gross": 0,
				"net_payable": 0,
				"retention_amount": 0,
				"purchase_invoice": None,
			},
		]
		self.assertEqual(self._billed_names(wo, "2026-12-10", bills), ["SB-HAND"])
