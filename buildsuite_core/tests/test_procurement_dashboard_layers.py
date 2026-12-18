# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Procurement workspace dashboard, the "needs action" figures: approved requests not yet ordered,
orders past their required date, part-delivered orders, and receipts not yet billed.

The six headline figures and the recent receipts are already in test_procurement.py. These are the
to-do counts and the oldest wait, read from submitted documents only (drafts never count)."""

import json

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import procurement as dash
from buildsuite_core.api import procurement_docs as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class _DashBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Dash Sup {self._n} {frappe.generate_hash(length=4)}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-DB-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "UAT Dash Item",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		self.warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0}, "name")

	def _submitted_request(self, days_ago=0):
		name = api.save_material_request(
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": 4}]),
		)["name"]
		doc = frappe.get_doc("Material Request", name)
		doc.transaction_date = add_days(nowdate(), -days_ago)
		doc.db_update()
		doc.submit()
		return name

	def _order(self, qty=10, schedule_days=7, submit=True):
		# ERPNext won't take a required-by date before the order date, so an overdue order is made
		# with today's date and its required-by date is moved back afterwards (in this transaction).
		name = api.save_purchase_order(
			supplier=self.supplier.name,
			project=self.project,
			schedule_date=add_days(nowdate(), max(schedule_days, 0)),
			items=json.dumps([{"item_code": self.item.name, "qty": qty, "rate": 100}]),
		)["name"]
		if submit:
			frappe.get_doc("Purchase Order", name).submit()
		if schedule_days < 0:
			past = add_days(nowdate(), schedule_days)
			frappe.db.set_value("Purchase Order", name, "schedule_date", past)
			frappe.db.set_value("Purchase Order Item", {"parent": name}, "schedule_date", past)
		return name

	def _receive(self, po_name, qty):
		out = api.save_purchase_receipt(
			purchase_order=po_name,
			posting_date=nowdate(),
			warehouse=self.warehouse,
			items=json.dumps([{"item_code": self.item.name, "received_qty": qty}]),
		)
		return api.submit_purchase_receipt(out["name"])["name"]


class TestApprovedToOrder(_DashBase):
	def test_a_submitted_purchase_request_not_yet_ordered_is_counted_with_its_wait(self):
		before = dash.get_dashboard()["needs_action"]["approved_to_order"]
		self._submitted_request(days_ago=5)
		after = dash.get_dashboard()["needs_action"]["approved_to_order"]
		self.assertEqual(after["count"], before["count"] + 1)
		self.assertGreaterEqual(after["oldest_days"], 5)

	def test_a_draft_request_is_not_counted(self):
		before = dash.get_dashboard()["needs_action"]["approved_to_order"]["count"]
		api.save_material_request(
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": 1}]),
		)
		self.assertEqual(dash.get_dashboard()["needs_action"]["approved_to_order"]["count"], before)

	def test_a_request_that_is_fully_ordered_leaves_the_count(self):
		name = self._submitted_request()
		before = dash.get_dashboard()["needs_action"]["approved_to_order"]["count"]
		frappe.db.set_value("Material Request", name, "per_ordered", 100)
		self.assertEqual(dash.get_dashboard()["needs_action"]["approved_to_order"]["count"], before - 1)


class TestDeliveriesOverdue(_DashBase):
	def test_an_order_past_its_required_date_with_nothing_received_is_overdue(self):
		before = dash.get_dashboard()["needs_action"]["deliveries_overdue"]["count"]
		self._order(schedule_days=-3)
		self.assertEqual(dash.get_dashboard()["needs_action"]["deliveries_overdue"]["count"], before + 1)

	def test_an_order_due_later_is_not_overdue(self):
		before = dash.get_dashboard()["needs_action"]["deliveries_overdue"]["count"]
		self._order(schedule_days=10)
		self.assertEqual(dash.get_dashboard()["needs_action"]["deliveries_overdue"]["count"], before)

	def test_the_first_overdue_line_carries_the_item_supplier_and_date(self):
		# The site may already hold older overdue orders, so this checks the shape of the line only.
		self._order(schedule_days=-2)
		first = dash.get_dashboard()["needs_action"]["deliveries_overdue"]["first"]
		self.assertIsNotNone(first)
		self.assertEqual(set(first), {"item", "supplier", "required_by"})


class TestPartialDeliveries(_DashBase):
	def test_an_order_part_received_is_a_partial_delivery(self):
		po = self._order(qty=10)
		before = dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"]
		self._receive(po, 4)  # 4 of 10 received: 40%
		self.assertEqual(dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"], before + 1)

	def test_an_order_with_nothing_received_is_not_partial(self):
		before = dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"]
		self._order(qty=10)
		self.assertEqual(dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"], before)

	def test_an_order_fully_received_is_not_partial(self):
		po = self._order(qty=5)
		before = dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"]
		self._receive(po, 5)
		self.assertEqual(dash.get_dashboard()["needs_action"]["partial_deliveries"]["count"], before)


class TestReceivedNotBilled(_DashBase):
	def test_a_submitted_receipt_not_yet_billed_is_counted(self):
		po = self._order(qty=10)
		before = dash.get_dashboard()["needs_action"]["received_not_billed"]["count"]
		self._receive(po, 2)
		self.assertEqual(dash.get_dashboard()["needs_action"]["received_not_billed"]["count"], before + 1)

	def test_a_receipt_fully_billed_leaves_the_count(self):
		po = self._order(qty=10)
		receipt = self._receive(po, 2)
		before = dash.get_dashboard()["needs_action"]["received_not_billed"]["count"]
		frappe.db.set_value("Purchase Receipt", receipt, "per_billed", 100)
		self.assertEqual(dash.get_dashboard()["needs_action"]["received_not_billed"]["count"], before - 1)
