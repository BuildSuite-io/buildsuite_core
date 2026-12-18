# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Cost vs Budget by Cost Code, the project report: Planned from the approved BOQ, Committed from
submitted subcontract work orders, Actual from posted costs, and Variance (Actual minus Planned).
test_cost_report.py already covers the no-project case, draft BOQs, cost-type grouping, unclassified
items and journal-entry actuals. This file covers the rest: commitments, over-budget variance,
row order, and who may read a project's figures."""

import frappe

from buildsuite_core.api import boq as boq_api
from buildsuite_core.api.cost_report import cost_vs_budget_by_cost_code
from buildsuite_core.tests.test_project_scope import _ScopeBase


class TestCostVsBudgetReport(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.project = self.mine

	# --- builders ------------------------------------------------------------------------
	def _boq(self, project):
		return frappe.get_doc(
			{"doctype": "BOQ", "project": project, "title": "UAT BOQ", "margin_rate": 0, "tax_rate": 0}
		).insert(ignore_permissions=True)

	def _group(self, boq, code, name):
		return frappe.get_doc({"doctype": "BOQ Group", "boq": boq, "code": code, "group_name": name}).insert(
			ignore_permissions=True
		)

	def _item(self, boq, group, qty, rate, cost_head="Labour"):
		return frappe.get_doc(
			{
				"doctype": "BOQ Item",
				"boq": boq,
				"boq_group": group,
				"code": f"UAT-{frappe.generate_hash(length=6)}",
				"description": "UAT item",
				"unit": "Nos",
				"planned_qty": qty,
				"rate": rate,
				"cost_head": cost_head,
			}
		).insert(ignore_permissions=True)

	def _approved_boq(self, groups):
		"""groups: [(code, name, qty, rate)] -> one item per group, the BOQ approved."""
		boq = self._boq(self.project)
		for code, name, qty, rate in groups:
			group = self._group(boq.name, code, name)
			self._item(boq.name, group.name, qty=qty, rate=rate)
		boq_api.approve_boq(boq.name)
		return boq

	def _subcontract_work_order(self, code, qty, rate):
		sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": "2026-07-01",
				"retention_percent": 5,
				"lines": [
					{"scope": "Tiling", "uom": "Nos", "qty": qty, "rate": rate, "cost_code_group": code}
				],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo

	def _cost_row(self, code):
		rows = cost_vs_budget_by_cost_code(self.project)["rows"]
		return next(r for r in rows if r["code"] == code)

	def _journal_actual(self, code, amount):
		"""A submitted journal line charged to a cost-code group: books the amount as Actual."""
		expense = frappe.db.get_value(
			"Account", {"company": self.company, "root_type": "Expense", "is_group": 0}
		)
		cash = frappe.db.get_value("Account", {"company": self.company, "root_type": "Asset", "is_group": 0})
		cost_center = frappe.db.get_value("Company", self.company, "cost_center")
		je = frappe.new_doc("Journal Entry")
		je.company = self.company
		je.posting_date = "2026-07-20"
		je.append(
			"accounts",
			{
				"account": expense,
				"debit_in_account_currency": amount,
				"cost_center": cost_center,
				"project": self.project,
				"custom_cost_code_type": "Group",
				"custom_cost_code_group": code,
				"custom_cost_code_label": f"{code} · UAT",
			},
		)
		je.append(
			"accounts", {"account": cash, "credit_in_account_currency": amount, "cost_center": cost_center}
		)
		je.flags.ignore_permissions = True
		je.insert()
		je.submit()
		return je

	# --- the figures ---------------------------------------------------------------------
	def test_a_submitted_work_order_is_committed_but_does_not_change_variance(self):
		self._approved_boq([("A", "Civil", 10, 100)])  # planned 1,000
		self._subcontract_work_order("A", qty=4, rate=100)  # commits 400
		row = self._cost_row("A")
		self.assertEqual(row["planned"], 1000)
		self.assertEqual(row["committed"], 400)
		self.assertEqual(row["actual"], 0)
		# Committed is shown beside the budget but is deliberately not part of Variance.
		self.assertEqual(row["variance"], -1000)

	def test_a_code_spent_over_its_budget_shows_a_positive_variance(self):
		self._approved_boq([("A", "Civil", 10, 100)])  # planned 1,000
		self._journal_actual("A", 1500)
		row = self._cost_row("A")
		self.assertEqual(row["actual"], 1500)
		self.assertEqual(row["variance"], 500)
		self.assertAlmostEqual(row["variancePct"], 50.0)

	def test_rows_come_back_in_cost_code_order(self):
		self._approved_boq([("C", "Finishes", 1, 100), ("A", "Civil", 1, 100), ("B", "MEP", 1, 100)])
		codes = [r["code"] for r in cost_vs_budget_by_cost_code(self.project)["rows"]]
		self.assertEqual(codes, ["A", "B", "C"])

	# --- who may read it ----------------------------------------------------------------
	def test_a_team_member_reads_their_project(self):
		self._approved_boq([("A", "Civil", 1, 100)])
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		try:
			res = cost_vs_budget_by_cost_code(self.project)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(len(res["rows"]), 1)

	def test_a_site_engineer_off_the_team_cannot_read_the_project(self):
		# Expected to pass: the Committed figure is read with a project permission check.
		self._approved_boq([("A", "Civil", 1, 100)])
		engineer = self._user("Site Engineer")
		frappe.set_user(engineer)
		try:
			with self.assertRaises(frappe.PermissionError):
				cost_vs_budget_by_cost_code(self.project)
		finally:
			frappe.set_user("Administrator")
