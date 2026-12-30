# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The Procurement workspace reports that are not covered elsewhere: Requests waiting to be
ordered, Delivery follow-up, Material at site, Purchase register and Consumption by cost code.
Each figure is checked against the submitted documents it is built from (material requests,
purchase orders, receipts, material issues). test_access_decisions.py already covers the PM's
project scope on Delivery follow-up and Purchase register, and test_rfq.py covers the Supplier
quotation comparison, so this file adds the rest, including who may open each report."""

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import procurement_report as reports
from buildsuite_core.tests.test_project_scope import _ScopeBase

OPEN_CORE = ("Director / Owner", "Project Manager", "Procurement Officer", "Accountant")


class _ProcurementBase(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()
		self.supplier = self._supplier("procurement")
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")

	# --- builders ------------------------------------------------------------------------
	def _stock_item(self, standard_rate=0):
		code = f"UAT-PR-{frappe.generate_hash(length=8)}"
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": f"Item {code}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"standard_rate": standard_rate,
			}
		).insert(ignore_permissions=True)

	def _po(self, project, item, qty, rate, submit=True, on=None, schedule_in=7):
		schedule = add_days(self.today, schedule_in)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project,
				"transaction_date": on or add_days(self.today, -10),
				"schedule_date": schedule,
				"items": [
					{
						"item_code": item.name,
						"qty": qty,
						"rate": rate,
						"schedule_date": schedule,
						"warehouse": self.warehouse,
						"project": project,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def _receive(self, po, qty):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		pr = make_purchase_receipt(po.name)
		pr.project = po.project
		pr.items[0].qty = qty
		pr.insert(ignore_permissions=True)
		pr.submit()
		return pr

	def _issue(self, project, item, qty, cost_code=None, submit=True):
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Issue",
				"purpose": "Material Issue",
				"company": self.company,
				"project": project,
				"custom_cost_code_label": cost_code,
				"items": [{"item_code": item.name, "qty": qty, "s_warehouse": self.warehouse}],
			}
		).insert(ignore_permissions=True)
		if submit:
			se.submit()
		return se

	def _stock_in(self, project, item, qty):
		"""Receive stock first, so an issue of it can be posted."""
		return self._receive(self._po(project, item, qty=qty, rate=10), qty)

	def _can_open(self, report, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", report).is_permitted())
		finally:
			frappe.set_user("Administrator")

	def _check_access(self, report, open_to, refused):
		if not frappe.db.exists("Report", report):
			self.skipTest(f"Report {report!r} is not installed on this site")
		for persona in open_to:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(report, self._user(persona)))
		for persona in refused:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(report, self._user(persona)))


class TestRequestsWaitingToBeOrdered(_ProcurementBase):
	def _request(self, project, item, qty, rate, submit=True, required_in=14):
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": self.company,
				"project": project,
				"transaction_date": self.today,
				"schedule_date": add_days(self.today, required_in),
				"items": [
					{
						"item_code": item.name,
						"qty": qty,
						"rate": rate,
						"schedule_date": add_days(self.today, required_in),
						"warehouse": self.warehouse,
						"project": project,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			mr.submit()
		return mr

	def _row(self, mr):
		return next(r for r in reports.requests_to_order(self.mine) if r["name"] == mr.name)

	def test_a_submitted_request_shows_its_unordered_value(self):
		mr = self._request(self.mine, self._stock_item(), qty=10, rate=50)
		row = self._row(mr)
		self.assertEqual(row["item_count"], 1)
		self.assertEqual(flt(row["value"]), 500)
		self.assertEqual(row["required_by"], str(add_days(self.today, 14)))
		self.assertEqual(row["request_date"], str(self.today))
		self.assertEqual(row["project_name"], frappe.db.get_value("Project", self.mine, "project_name"))
		self.assertEqual(row["status"], mr.workflow_state or mr.status)

	def test_part_ordering_reduces_the_value_and_says_partially_ordered(self):
		item = self._stock_item()
		mr = self._request(self.mine, item, qty=10, rate=50)
		from erpnext.stock.doctype.material_request.material_request import make_purchase_order

		po = frappe.get_doc(make_purchase_order(mr.name))
		po.supplier = self.supplier.name
		po.items[0].qty = 4
		po.insert(ignore_permissions=True)
		po.submit()
		row = self._row(mr)
		self.assertEqual(flt(row["value"]), 300)  # 6 still to order at 50
		self.assertEqual(row["status"], "Partially Ordered")

	def test_a_fully_ordered_request_is_not_listed(self):
		item = self._stock_item()
		mr = self._request(self.mine, item, qty=10, rate=50)
		from erpnext.stock.doctype.material_request.material_request import make_purchase_order

		po = frappe.get_doc(make_purchase_order(mr.name))
		po.supplier = self.supplier.name
		po.insert(ignore_permissions=True)
		po.submit()
		self.assertNotIn(mr.name, [r["name"] for r in reports.requests_to_order(self.mine)])

	def test_a_draft_request_is_not_listed(self):
		mr = self._request(self.mine, self._stock_item(), qty=10, rate=50, submit=False)
		self.assertNotIn(mr.name, [r["name"] for r in reports.requests_to_order(self.mine)])

	def test_another_projects_request_is_not_listed(self):
		mr = self._request(self.theirs, self._stock_item(), qty=10, rate=50)
		self.assertNotIn(mr.name, [r["name"] for r in reports.requests_to_order(self.mine)])

	def test_the_earliest_required_date_comes_first(self):
		later = self._request(self.mine, self._stock_item(), qty=1, rate=10, required_in=20)
		sooner = self._request(self.mine, self._stock_item(), qty=1, rate=10, required_in=3)
		names = [r["name"] for r in reports.requests_to_order(self.mine)]
		self.assertLess(names.index(sooner.name), names.index(later.name))

	def test_who_may_open_it(self):
		self._check_access(
			"BuildSuite Requests Waiting to be Ordered",
			open_to=(
				"Director / Owner",
				"Project Manager",
				"Site Engineer",
				"Procurement Officer",
				"Store Keeper",
			),
			refused=("Quantity Surveyor", "Accountant", "Foreman / Supervisor", "Estimator"),
		)


class TestDeliveryFollowUpFigures(_ProcurementBase):
	def _row(self, po):
		return next(r for r in reports.delivery_followup(self.mine) if r["name"] == po.name)

	def test_an_undelivered_order_shows_its_whole_value_as_due(self):
		po = self._po(self.mine, self._stock_item(), qty=2, rate=100)
		row = self._row(po)
		self.assertEqual(row["pct"], 0)
		self.assertEqual(row["pending_value"], round(flt(po.grand_total)))
		self.assertEqual(row["supplier"], self.supplier.supplier_name)
		self.assertEqual(row["required_by"], str(po.schedule_date))

	def test_a_part_delivery_reduces_the_value_still_due(self):
		po = self._po(self.mine, self._stock_item(), qty=10, rate=100)  # 1,000
		self._receive(po, 4)
		row = self._row(po)
		self.assertEqual(row["pct"], 40)
		self.assertEqual(row["pending_value"], 600)

	def test_a_fully_delivered_order_is_not_chased(self):
		po = self._po(self.mine, self._stock_item(), qty=3, rate=100)
		self._receive(po, 3)
		self.assertNotIn(po.name, [r["name"] for r in reports.delivery_followup(self.mine)])

	def test_a_draft_order_is_not_chased(self):
		po = self._po(self.mine, self._stock_item(), qty=3, rate=100, submit=False)
		self.assertNotIn(po.name, [r["name"] for r in reports.delivery_followup(self.mine)])

	def test_orders_are_listed_by_required_date_earliest_first(self):
		later = self._po(self.mine, self._stock_item(), qty=1, rate=10, schedule_in=20)
		sooner = self._po(self.mine, self._stock_item(), qty=1, rate=10, schedule_in=2)
		names = [r["name"] for r in reports.delivery_followup(self.mine)]
		self.assertLess(names.index(sooner.name), names.index(later.name))

	def test_another_projects_order_is_left_out_when_filtering(self):
		po = self._po(self.theirs, self._stock_item(), qty=1, rate=10)
		self.assertNotIn(po.name, [r["name"] for r in reports.delivery_followup(self.mine)])

	def test_who_may_open_it(self):
		self._check_access(
			"BuildSuite Delivery Follow-up",
			open_to=(
				"Director / Owner",
				"Project Manager",
				"Site Engineer",
				"Procurement Officer",
				"Store Keeper",
			),
			refused=("Quantity Surveyor", "Accountant", "Foreman / Supervisor", "Estimator"),
		)


class TestMaterialAtSiteFigures(_ProcurementBase):
	def _row(self, project, item):
		return next((r for r in reports.site_stock(project) if r["item"] == item.item_name), None)

	def test_received_minus_consumed_per_item_at_the_project_store(self):
		item = self._stock_item()
		po = self._po(self.mine, item, qty=10, rate=20)
		self._receive(po, 10)
		self._issue(self.mine, item, 4)
		row = self._row(self.mine, item)
		self.assertEqual(flt(row["received"]), 10)
		self.assertEqual(flt(row["consumed"]), 4)
		self.assertEqual(flt(row["available"]), 6)
		self.assertEqual(row["uom"], "Nos")
		self.assertEqual(row["project"], self.mine)

	def test_a_cancelled_receipt_never_entered_stock(self):
		item = self._stock_item()
		po = self._po(self.mine, item, qty=5, rate=20)
		self._receive(po, 5).cancel()
		self.assertIsNone(self._row(self.mine, item))

	def test_another_projects_stock_is_kept_apart(self):
		item = self._stock_item()
		self._receive(self._po(self.mine, item, qty=10, rate=20), 10)
		self._receive(self._po(self.theirs, item, qty=50, rate=20), 50)
		self.assertEqual(flt(self._row(self.mine, item)["received"]), 10)
		self.assertEqual(flt(self._row(self.theirs, item)["received"]), 50)

	def test_who_may_open_it(self):
		self._check_access(
			"BuildSuite Material at Site",
			open_to=(
				"Director / Owner",
				"Project Manager",
				"Quantity Surveyor",
				"Site Engineer",
				"Procurement Officer",
				"Store Keeper",
				"Accountant",
			),
			refused=("Estimator", "Foreman / Supervisor"),
		)


class TestMaterialAtSiteByWarehouse(_ProcurementBase):
	def _row(self, item, warehouse=None):
		out = reports.site_stock_by_warehouse(warehouse)
		return next(
			(r for r in out["rows"] if r["item"] == item.item_name and r["warehouse"] == self.warehouse),
			None,
		)

	def test_received_minus_consumed_per_item_in_each_warehouse(self):
		item = self._stock_item()
		self._receive(self._po(self.mine, item, qty=10, rate=20), 10)
		self._issue(self.mine, item, 4)
		row = self._row(item)
		self.assertEqual((flt(row["received"]), flt(row["consumed"]), flt(row["available"])), (10, 4, 6))
		self.assertEqual(row["uom"], "Nos")

	def test_a_warehouse_without_a_project_shows_as_the_company_warehouse(self):
		item = self._stock_item()
		self._receive(self._po(self.mine, item, qty=3, rate=20), 3)
		project = frappe.db.get_value("Warehouse", self.warehouse, "project")
		expected = (
			frappe.db.get_value("Project", project, "project_name")
			if project
			else frappe._("Company warehouse")
		)
		self.assertEqual(self._row(item)["project_name"], expected)

	def test_one_warehouse_narrows_it_and_the_picker_lists_every_stock_warehouse(self):
		item = self._stock_item()
		self._receive(self._po(self.mine, item, qty=5, rate=20), 5)
		out = reports.site_stock_by_warehouse(self.warehouse)
		self.assertTrue(out["rows"])
		self.assertEqual({r["warehouse"] for r in out["rows"]}, {self.warehouse})
		self.assertIn(self.warehouse, [w["value"] for w in out["warehouses"]])
		other = frappe.db.get_value(
			"Warehouse", {"is_group": 0, "disabled": 0, "name": ["!=", self.warehouse]}, "name"
		)
		if other:
			self.assertIsNone(
				next(
					(
						r
						for r in reports.site_stock_by_warehouse(other)["rows"]
						if r["item"] == item.item_name
					),
					None,
				)
			)

	def test_a_cancelled_entry_is_left_out(self):
		item = self._stock_item()
		self._receive(self._po(self.mine, item, qty=5, rate=20), 5).cancel()
		self.assertIsNone(self._row(item))

	def test_refused_to_anyone_the_report_is_not_open_to(self):
		if not frappe.db.exists("Report", "BuildSuite Material at Site"):
			self.skipTest("Report 'BuildSuite Material at Site' is not installed on this site")
		frappe.set_user(self._user("Foreman / Supervisor"))
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			reports.site_stock_by_warehouse()


class TestPurchaseRegisterFigures(_ProcurementBase):
	def test_every_order_line_is_one_row_with_its_amount(self):
		first = self._stock_item()
		second = self._stock_item()
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": self.mine,
				"transaction_date": self.today,
				"schedule_date": add_days(self.today, 7),
				"items": [
					{
						"item_code": item.name,
						"qty": qty,
						"rate": rate,
						"schedule_date": add_days(self.today, 7),
						"warehouse": self.warehouse,
						"project": self.mine,
					}
					for item, qty, rate in ((first, 2, 50), (second, 3, 10))
				],
			}
		).insert(ignore_permissions=True)
		po.submit()
		lines = [r for r in reports.purchase_register(self.mine) if r["po"] == po.name]
		self.assertEqual(len(lines), 2)
		by_item = {r["item"]: r for r in lines}
		self.assertEqual(flt(by_item[first.item_name]["amount"]), 100)
		self.assertEqual(flt(by_item[second.item_name]["amount"]), 30)
		self.assertEqual(by_item[first.item_name]["supplier"], self.supplier.supplier_name)
		self.assertEqual(by_item[first.item_name]["date"], str(po.transaction_date))

	def test_a_cancelled_order_is_left_out(self):
		po = self._po(self.mine, self._stock_item(), qty=1, rate=10)
		po.cancel()
		self.assertNotIn(po.name, [r["po"] for r in reports.purchase_register(self.mine)])

	def test_the_newest_order_comes_first(self):
		older = self._po(self.mine, self._stock_item(), qty=1, rate=10, on=add_days(self.today, -20))
		newer = self._po(self.mine, self._stock_item(), qty=1, rate=10, on=self.today)
		names = [r["po"] for r in reports.purchase_register(self.mine)]
		self.assertLess(names.index(newer.name), names.index(older.name))

	def test_another_projects_orders_are_left_out_when_filtering(self):
		po = self._po(self.theirs, self._stock_item(), qty=1, rate=10)
		self.assertNotIn(po.name, [r["po"] for r in reports.purchase_register(self.mine)])

	def test_who_may_open_it(self):
		self._check_access(
			"BuildSuite Purchase Register",
			open_to=OPEN_CORE,
			refused=("Estimator", "Foreman / Supervisor"),
		)


class TestConsumptionByCostCodeFigures(_ProcurementBase):
	def _row(self, project, item):
		return next(
			(r for r in reports.consumption_by_cost_code(project) if r["item"] == item.item_name), None
		)

	def test_each_issue_line_is_valued_at_the_item_standard_rate(self):
		item = self._stock_item(standard_rate=50)
		self._stock_in(self.mine, item, 10)
		self._issue(self.mine, item, 4, cost_code="A · Civil")
		row = self._row(self.mine, item)
		self.assertEqual(row["code"], "A · Civil")
		self.assertEqual(flt(row["qty"]), 4)
		self.assertEqual(flt(row["value"]), 200)  # 4 x 50 standard rate
		self.assertEqual(row["date"], str(self.today))

	def test_an_issue_with_no_cost_code_is_shown_as_not_coded(self):
		item = self._stock_item(standard_rate=10)
		self._stock_in(self.mine, item, 10)
		self._issue(self.mine, item, 1)
		self.assertEqual(self._row(self.mine, item)["code"], "Not coded")

	def test_a_draft_issue_is_not_counted(self):
		item = self._stock_item(standard_rate=10)
		self._stock_in(self.mine, item, 10)
		self._issue(self.mine, item, 1, submit=False)
		self.assertIsNone(self._row(self.mine, item))

	def test_another_projects_issues_are_left_out_when_filtering(self):
		item = self._stock_item(standard_rate=10)
		self._stock_in(self.theirs, item, 10)
		self._issue(self.theirs, item, 1)
		self.assertIsNone(self._row(self.mine, item))

	def test_who_may_open_it(self):
		self._check_access(
			"BuildSuite Consumption by Cost Code",
			open_to=OPEN_CORE,
			refused=("Quantity Surveyor", "Site Engineer", "Estimator"),
		)
