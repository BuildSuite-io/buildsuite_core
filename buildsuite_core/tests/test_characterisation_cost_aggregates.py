# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests: today's cost aggregates by code (budget, committed, actual and the
cost-vs-budget report), pinned on one small fixture project before they move to
utils/cost_position.py. The source documents are written straight to their tables with the
docstatus each case needs, so every figure below is exact and follows only from the readers."""

import frappe
from frappe.utils import nowdate

from buildsuite_core.api import boq_actuals, cost_report, subcontract
from buildsuite_core.api.procurement_docs import po_committed_by_cost_code, po_uncoded_committed
from buildsuite_core.tests.test_characterisation_cost import _CostFixtures, _raw


def _code(group="", item="", kind=None, label=""):
	kind = kind if kind is not None else ("Item" if item else "Group" if group else "")
	return {
		"cost_code_type": kind,
		"cost_code_group": group,
		"cost_code_item": item,
		"cost_code_label": label,
	}


def _custom(**kw):
	return {f"custom_{k}": v for k, v in _code(**kw).items()}


class TestCharacteriseCostAggregates(_CostFixtures):
	def setUp(self):
		super().setUp()
		self.project = p = self._project()
		self.boq = self._boq(p)  # A: A.01 1000, A.02 200; B: B.01 1000
		frappe.db.set_value("BOQ Item", {"boq": self.boq, "code": "A.01"}, "cost_head", "Labour")
		frappe.db.set_value("BOQ Item", {"boq": self.boq, "code": "A.02"}, "cost_head", "Material")
		# A group with a blank code (only possible in data written around the form): not reported.
		blank = _raw(self, "BOQ Group", docstatus=0, boq=self.boq, code="", group_name="Blank")
		_raw(self, "BOQ Item", docstatus=0, boq=self.boq, boq_group=blank, code="X.01", planned_amount=999)

		# --- committed: Subcontractor Work Orders ---------------------------------------------
		wo_lines = [
			{"scope": "Group A", "amount": 1000, **_code("A", label="A · Civil")},
			{"scope": "Item A.01", "amount": 500, **_code("A", "A.01")},
			{"scope": "Uncoded", "amount": 300, **_code()},
			{"scope": "Not on the BOQ", "amount": 200, **_code("Z")},
			{"scope": "Item only", "amount": 70, **_code("", "A.02")},
		]
		self.wo = _raw(
			self,
			"Subcontractor Work Order",
			project=p,
			subcontractor_name="Sub One",
			children={"lines": wo_lines},
		)
		_raw(
			self,
			"Subcontractor Work Order",
			docstatus=0,
			project=p,
			children={"lines": [{"amount": 999, **_code("A")}]},
		)

		# --- committed: Purchase Orders ---------------------------------------------------------
		self.po = _raw(
			self,
			"Purchase Order",
			project=p,
			supplier_name="Supplier One",
			children={
				"items": [
					{"item_name": "Cement", "amount": 200, **_custom(group="A", label="A · Civil")},
					{"item_name": "Sand", "amount": 300, **_custom(group="A", item="A.02")},
					{"item_name": "Gloves", "amount": 50, **_custom()},
					{"item_name": "Doors", "amount": 40, **_custom(item="B.01")},
				]
			},
		)
		_raw(
			self,
			"Purchase Order",
			docstatus=0,
			project=p,
			children={"items": [{"amount": 777, **_custom(group="A")}]},
		)

		# --- actual: material issues (header code) ----------------------------------------------
		issue = {"project": p, "purpose": "Material Issue", "posting_date": nowdate()}
		_raw(
			self,
			"Stock Entry",
			total_outgoing_value=400,
			**issue,
			**_custom(group="A", item="A.01", label="A.01 · x"),
		)
		_raw(self, "Stock Entry", total_outgoing_value=100, **issue, **_custom(group="B"))
		_raw(self, "Stock Entry", total_outgoing_value=50, **issue, **_custom(group="A", kind=""))  # no type
		_raw(self, "Stock Entry", total_outgoing_value=33, **issue, **_custom(kind="Group"))  # no codes
		_raw(self, "Stock Entry", docstatus=0, total_outgoing_value=999, **issue, **_custom(group="A"))
		_raw(
			self,
			"Stock Entry",
			total_outgoing_value=888,
			**{**issue, "purpose": "Material Receipt"},
			**_custom(group="A"),
		)

		# --- actual: subcontractor bills ---------------------------------------------------------
		_raw(
			self,
			"Subcontractor Bill",
			project=p,
			date=nowdate(),
			ra_no=3,
			subcontractor_name="Sub One",
			children={
				"lines": [
					{"this_period_amount": 600, **_code("A")},
					{"this_period_amount": 0, **_code("A")},
					{"this_period_amount": 250, **_code("A", "A.01", label="A.01 · y")},
					{"this_period_amount": 15, **_code("", "A.02", label="A.02 · z")},
					{"this_period_amount": 11, **_code()},
				]
			},
		)
		_raw(
			self,
			"Subcontractor Bill",
			docstatus=0,
			project=p,
			children={"lines": [{"this_period_amount": 999, **_code("A")}]},
		)

		# --- actual: expenses, journal entries, machinery ---------------------------------------
		_raw(
			self,
			"Expense Entry",
			project=p,
			date=nowdate(),
			children={
				"expense_entry_table": [
					{"amount": 70, "description": "Taxi", "expense_account_name": "Travel", **_code("B")},
					{"amount": 30, "description": "Uncoded", **_code()},
					{"amount": 0, "description": "Zero", **_code("A")},
				]
			},
		)
		_raw(
			self,
			"Journal Entry",
			posting_date=nowdate(),
			children={
				"accounts": [
					{
						"account": "Expense A",
						"project": p,
						"debit_in_account_currency": 90,
						"debit": 9000,
						"user_remark": "JV note",
						**_custom(group="A"),
					},
					{"account": "Cash", "project": p, "credit_in_account_currency": 90, **_custom()},
				]
			},
		)
		machine = {"project": p, "machine": "CHR-MACHINE", "date": nowdate(), "unit": "Days"}
		_raw(self, "Machinery Usage", quantity=2, rate=10, fuel_cost=5, **machine, **_code("A", "A.02"))
		_raw(self, "Machinery Usage", quantity=1, rate=999, **machine, **_code("A", kind=""))

		# --- actual: labour registers ------------------------------------------------------------
		sheet = _raw(
			self,
			"Field Attendance",
			project=p,
			date=nowdate(),
			status="Present",
			**_code("B", label="B · Joinery"),
		)
		draft_sheet = _raw(self, "Field Attendance", docstatus=0, project=p, date=nowdate(), status="Present")
		day = {"project": p, "attendance_date": nowdate(), "status": "Present", "source": "Attendance"}
		hours = {"regular_hours": 8, "full_day_hours": 8}
		_raw(
			self,
			"Labour Attendance Register",
			employee="EMP-1",
			employee_name="One",
			daily_wage_calculated=100,
			field_attendance=sheet,
			**day,
			**hours,
			**_code("A", "A.01", label="A.01 · w"),
		)
		_raw(
			self,
			"Labour Attendance Register",
			employee="EMP-2",
			employee_name="Two",
			daily_wage_calculated=80,
			field_attendance=sheet,
			**day,
			**hours,
			**_code(),
		)
		_raw(
			self,
			"Labour Attendance Register",
			employee="EMP-3",
			employee_name="Three",
			daily_wage_calculated=999,
			field_attendance=draft_sheet,
			**day,
			**hours,
			**_code("A"),
		)
		_raw(
			self,
			"Overtime Attendance Register",
			employee="EMP-1",
			employee_name="One",
			project=p,
			overtime_date=nowdate(),
			overtime_hours=2,
			overtime_wage_calculated=20,
			source="Attendance",
			field_attendance=sheet,
			**_code("A", label="A · Civil"),
		)

	# --- committed ----------------------------------------------------------------------------

	def test_committed_by_group(self):
		self.assertEqual(po_committed_by_cost_code(self.project), {"A": 500})
		self.assertEqual(subcontract.committed_by_cost_code(self.project), {"A": 2000, "Z": 200})
		self.assertEqual(subcontract.committed_by_cost_code(""), {})
		self.assertEqual(po_committed_by_cost_code(""), {})
		self.assertEqual(po_uncoded_committed(self.project), 90)

	def test_committed_by_item(self):
		self.assertEqual(
			subcontract.committed_by_cost_item(self.project), {"A.01": 500, "A.02": 370, "B.01": 40}
		)
		self.assertEqual(subcontract.committed_by_cost_item(""), {})

	def test_committed_drill_down(self):
		group = subcontract.committed_for_code(self.project, group_code="A")
		self.assertEqual(group["total"], 2000)
		self.assertEqual(
			sorted((e["source_doctype"], e["amount"], e["cost_code_label"]) for e in group["entries"]),
			[
				("Purchase Order", 200.0, "A · Civil"),
				("Purchase Order", 300.0, "A.02"),
				("Subcontractor Work Order", 500.0, "A.01"),
				("Subcontractor Work Order", 1000.0, "A · Civil"),
			],
		)
		self.assertEqual(subcontract.committed_for_code(self.project, item_code="A.02")["total"], 370)
		self.assertEqual(subcontract.committed_for_code(self.project), {"entries": [], "total": 0})

	# --- actual -------------------------------------------------------------------------------

	def test_actuals_summary(self):
		self.assertEqual(
			boq_actuals.get_actuals_summary(self.project),
			{
				"by_group": {
					"A": {
						"actual": 1485.0,
						"by_cost_type": {
							"Material": 400.0,
							"Subcontract": 850.0,
							"Overhead": 90.0,
							"Plant": 25.0,
							"Labour": 120.0,
						},
						"item_coded": 775.0,
						"group_coded": 710.0,
						"items": ["A.01", "A.02"],
					},
					"B": {
						"actual": 250.0,
						"by_cost_type": {"Material": 100.0, "Overhead": 70.0, "Labour": 80.0},
						"item_coded": 0,
						"group_coded": 250.0,
						"items": [],
					},
				},
				"by_item": {
					"A.01": {
						"actual": 750.0,
						"by_cost_type": {"Material": 400.0, "Subcontract": 250.0, "Labour": 100.0},
					},
					"A.02": {"actual": 40.0, "by_cost_type": {"Subcontract": 15.0, "Plant": 25.0}},
				},
				"total": 1750.0,
			},
		)
		self.assertEqual(boq_actuals.get_actuals_summary(""), {"by_group": {}, "by_item": {}, "total": 0})

	def test_actuals_log_totals_and_drill_down(self):
		log = boq_actuals.get_actuals_log(self.project)
		self.assertEqual(
			sorted(
				(
					e["source_doctype"],
					e["cost_code_type"],
					e["group_code"],
					e["item_code"],
					e["amount"],
					e["label"],
				)
				for e in log
			),
			sorted(
				[
					("Stock Entry", "Item", "A", "A.01", 400.0, "A.01 · x"),
					("Stock Entry", "Group", "B", "", 100.0, ""),
					("Subcontractor Bill", "Group", "A", "", 600.0, "Bill 3"),
					("Subcontractor Bill", "Item", "A", "A.01", 250.0, "A.01 · y"),
					("Subcontractor Bill", "Item", "", "A.02", 15.0, "A.02 · z"),
					("Expense Entry", "Group", "B", "", 70.0, "Taxi"),
					("Journal Entry", "Group", "A", "", 90.0, "JV note"),
					("Machinery Usage", "Item", "A", "A.02", 25.0, ""),
					("Labour Attendance Register", "Item", "A", "A.01", 100.0, "A.01 · w"),
					("Labour Attendance Register", "Group", "B", "", 80.0, "B · Joinery"),
					("Overtime Attendance Register", "Group", "A", "", 20.0, "A · Civil"),
				]
			),
		)
		self.assertEqual(
			boq_actuals.get_actuals_totals(frappe.as_json([self.project])), {self.project: 1750.0}
		)
		self.assertEqual(boq_actuals.get_actuals_for_code(self.project, group_code="A")["total"], 1485)
		self.assertEqual(len(boq_actuals.get_actuals_for_code(self.project, group_code="A")["entries"]), 7)
		self.assertEqual(boq_actuals.get_actuals_for_code(self.project, item_code="A.02")["total"], 40)

	def test_subcontract_actual_by_group(self):
		self.assertEqual(subcontract.subcontract_actual_by_cost_code(self.project), {"A": 850})
		self.assertEqual(subcontract.subcontract_actual_by_cost_code(""), {})

	# --- cost vs budget -----------------------------------------------------------------------

	def test_cost_vs_budget(self):
		res = cost_report.cost_vs_budget_by_cost_code(self.project)
		self.assertEqual(
			res,
			{
				"project": self.project,
				"boq": self.boq,
				"rows": [
					{
						"key": "A",
						"code": "A",
						"name": "Civil",
						"costType": "Labour",
						"planned": 1200.0,
						"committed": 2000.0,
						"actual": 1485.0,
						"variance": 285.0,
						"variancePct": 23.75,
					},
					{
						"key": "B",
						"code": "B",
						"name": "Joinery",
						"costType": "Unclassified",
						"planned": 1000.0,
						"committed": 0.0,
						"actual": 250.0,
						"variance": -750.0,
						"variancePct": -75.0,
					},
				],
			},
		)

	def test_cost_vs_budget_needs_project_read(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"chr-{self._n}@example.com",
				"first_name": "CHR",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			cost_report.cost_vs_budget_by_cost_code(self.project)
		with self.assertRaises(frappe.PermissionError):
			subcontract.committed_by_cost_code(self.project)
