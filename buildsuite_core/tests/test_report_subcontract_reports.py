# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The subcontract and client billing reports that were not covered before: Work Order Register,
Measurement Book Register, Subcontractor Bill Register, Subcontractor Ledger, Subcontractor Labour
Count, Client Bill Register and Cost Code Variance. Each figure is checked against the submitted
documents it is built from. Who may open each report is checked against the report's own roles."""

import json

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.api import subcontractor_manpower as manpower
from buildsuite_core.api.cost_report import cost_vs_budget_by_cost_code
from buildsuite_core.api.invoice import save_invoice, submit_invoice
from buildsuite_core.api.subcontractor_bill import make_payment_entry
from buildsuite_core.buildsuite_core.report.client_bill_register import client_bill_register
from buildsuite_core.buildsuite_core.report.cost_code_variance import cost_code_variance
from buildsuite_core.buildsuite_core.report.measurement_book_register import measurement_book_register
from buildsuite_core.buildsuite_core.report.subcontractor_bill_register import subcontractor_bill_register
from buildsuite_core.buildsuite_core.report.subcontractor_ledger import subcontractor_ledger
from buildsuite_core.buildsuite_core.report.subcontractor_work_order_register import (
	subcontractor_work_order_register,
)
from buildsuite_core.report_access import is_route_permitted
from buildsuite_core.tests.test_project_scope import _ScopeBase

ENTRY = "Subcontractor Manpower Entry"
LABOUR_ROUTE = "/subcontract/report/labour-count"


class _RegisterBase(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()

	# --- builders ------------------------------------------------------------------------
	def _sub(self, label="Sub"):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"{label} {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)

	def _wo(self, sub, project, basis="Measured Quantity", date="2026-07-01", submit=True, lines=None):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": project,
				"company": self.company,
				"date": date,
				"billing_basis": basis,
				"retention_percent": 5,
				"lines": lines
				or (
					[{"scope": "Tiling", "uom": "Nos", "qty": 100, "rate": 85}]
					if basis == "Measured Quantity"
					else [
						{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 100, "rate": 1000},
						{"scope": "Helpers", "trade": "Helper", "uom": "Nos", "qty": 100, "rate": 600},
					]
				),
			}
		).insert(ignore_permissions=True)
		if submit:
			wo.submit()
		return wo.reload()

	def _mb(self, wo, quantities, status="Certified"):
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": wo.project,
				"date": "2026-07-05",
				"entries": [
					{
						"description": f"Work {i}",
						"work_order_line": wo.lines[0].name,
						"quantity": q,
						"is_deduction": 0,
					}
					for i, q in enumerate(quantities)
				],
			}
		).insert(ignore_permissions=True)
		if status != "Draft":
			mb.db_set("status", status)
		return mb

	def _bill_for(self, wo):
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		bill.fetch_lines()
		bill.insert(ignore_permissions=True)
		bill.submit()
		return bill.reload()

	def _direct_bill(self, sub, project, amount, retention=10, date="2026-07-20", submit=True):
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": sub.name,
				"project": project,
				"company": self.company,
				"date": date,
				"retention_percent": retention,
				"lines": [{"scope": "Site clearance", "this_period_amount": amount}],
			}
		).insert(ignore_permissions=True)
		if submit:
			bill.submit()
		return bill.reload()

	def _customer(self):
		return self._make_customer()

	def _invoice(self, project, customer, amount, date="2026-07-20", submit=True):
		name = save_invoice(
			json.dumps(
				{
					"customer": customer.name,
					"project": project,
					"date": date,
					"due_date": add_days(date, 30),
					"items": [{"description": "Milestone", "qty": 1, "rate": amount}],
				}
			)
		)["name"]
		if submit:
			submit_invoice(name)
		return name

	def _entry(self, wo, date, rows, submit=True, shift="Day"):
		doc = frappe.get_doc(
			{"doctype": ENTRY, "work_order": wo.name, "date": date, "shift": shift, "rows": rows}
		).insert()
		if submit:
			doc.submit()
		return doc.reload()

	def _masons(self, wo, people, helpers=0):
		return [
			{"trade": "Mason", "headcount": people, "billable": 1, "work_order_line": wo.lines[0].name},
			{"trade": "Helper", "headcount": helpers, "billable": 1, "work_order_line": wo.lines[1].name},
		]

	def _boq_with_group(self, code, name, qty, rate):
		boq = frappe.get_doc(
			{"doctype": "BOQ", "project": self.mine, "title": "UAT BOQ", "margin_rate": 0, "tax_rate": 0}
		).insert(ignore_permissions=True)
		group = frappe.get_doc(
			{"doctype": "BOQ Group", "boq": boq.name, "code": code, "group_name": name}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "BOQ Item",
				"boq": boq.name,
				"boq_group": group.name,
				"code": f"UAT-{frappe.generate_hash(length=6)}",
				"description": "UAT item",
				"unit": "Nos",
				"planned_qty": qty,
				"rate": rate,
				"cost_head": "Labour",
			}
		).insert(ignore_permissions=True)
		boq_api.approve_boq(boq.name)

	# --- running a report ----------------------------------------------------------------
	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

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


class TestWorkOrderRegister(_RegisterBase):
	REPORT = "Subcontractor Work Order Register"
	OPEN_TO = (
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Accountant",
	)
	REFUSED = ("Store Keeper", "Estimator", "Foreman / Supervisor")

	def _rows(self, **filters):
		return subcontractor_work_order_register.execute(dict(filters))[1]

	def _row(self, wo):
		return next(r for r in self._rows(project=self.mine) if r["work_order"] == wo.name)

	def test_a_submitted_order_is_one_row_with_value_and_percent_billed(self):
		sub = self._sub("WO")
		wo = self._wo(sub, self.mine)  # 100 x 85 = 8,500
		mb = self._mb(wo, [40])
		self._bill_for(wo)  # bills the certified 40: 40 x 85 = 3,400
		row = self._row(wo)
		self.assertEqual(row["subcontractor"], sub.supplier_name)
		self.assertEqual(row["project"], frappe.db.get_value("Project", self.mine, "project_name"))
		self.assertEqual(flt(row["total_value"]), 8500)
		self.assertEqual(flt(row["percent_billed"]), 40)
		self.assertEqual(row["status"], "Submitted")
		self.assertTrue(mb.name)

	def test_a_draft_order_is_not_listed(self):
		wo = self._wo(self._sub("Draft"), self.mine, submit=False)
		self.assertNotIn(wo.name, [r["work_order"] for r in self._rows(project=self.mine)])

	def test_a_cancelled_order_is_not_listed(self):
		wo = self._wo(self._sub("Cancel"), self.mine)
		wo.cancel()
		self.assertNotIn(wo.name, [r["work_order"] for r in self._rows(project=self.mine)])

	def test_the_filters_narrow_the_list(self):
		first = self._sub("First")
		second = self._sub("Second")
		wo_first = self._wo(first, self.mine, date="2026-06-01")
		wo_second = self._wo(second, self.mine, date="2026-08-01")
		by_sub = [r["work_order"] for r in self._rows(project=self.mine, subcontractor=first.name)]
		self.assertEqual(by_sub, [wo_first.name])
		by_date = {r["work_order"] for r in self._rows(project=self.mine, from_date="2026-07-15")}
		self.assertIn(wo_second.name, by_date)
		self.assertNotIn(wo_first.name, by_date)

	def test_another_projects_order_is_left_out_when_filtering(self):
		wo = self._wo(self._sub("Other"), self.theirs)
		self.assertNotIn(wo.name, [r["work_order"] for r in self._rows(project=self.mine)])

	def test_the_site_team_sees_the_order_without_its_value(self):
		engineer = self._user("Site Engineer", self.mine)
		wo = self._wo(self._sub("Site"), self.mine)
		rows = self._as(engineer, self._rows, project=self.mine)
		row = next(r for r in rows if r["work_order"] == wo.name)
		self.assertNotIn("total_value", row)
		self.assertEqual(row["status"], "Submitted")

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)


class TestMeasurementBookRegister(_RegisterBase):
	REPORT = "Measurement Book Register"
	OPEN_TO = ("Director / Owner", "Project Manager", "Quantity Surveyor", "Site Engineer")
	REFUSED = ("Procurement Officer", "Accountant", "Store Keeper")

	def _rows(self, **filters):
		return measurement_book_register.execute(dict(filters))[1]

	def test_a_certified_book_is_one_row_with_its_entries_and_total(self):
		sub = self._sub("MB")
		wo = self._wo(sub, self.mine)
		mb = self._mb(wo, [40, 10])
		row = next(r for r in self._rows(project=self.mine) if r["measurement_book"] == mb.name)
		self.assertEqual(row["entries"], 2)
		self.assertEqual(flt(row["measured"]), flt(mb.measured_total))
		self.assertEqual(row["work_order"], wo.name)
		self.assertEqual(row["subcontractor"], sub.supplier_name)
		self.assertEqual(row["status"], "Certified")

	def test_a_draft_book_is_left_out(self):
		wo = self._wo(self._sub("MBDraft"), self.mine)
		mb = self._mb(wo, [5], status="Draft")
		self.assertNotIn(mb.name, [r["measurement_book"] for r in self._rows(project=self.mine)])

	def test_the_work_order_and_date_filters_narrow_the_list(self):
		wo_a = self._wo(self._sub("A"), self.mine)
		wo_b = self._wo(self._sub("B"), self.mine)
		mb_a = self._mb(wo_a, [5])
		mb_b = self._mb(wo_b, [7])
		only_a = [r["measurement_book"] for r in self._rows(project=self.mine, work_order=wo_a.name)]
		self.assertEqual(only_a, [mb_a.name])
		future = [
			r["measurement_book"] for r in self._rows(project=self.mine, from_date=add_days(self.today, 30))
		]
		self.assertNotIn(mb_b.name, future)

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)


class TestSubcontractorBillRegister(_RegisterBase):
	REPORT = "Subcontractor Bill Register"
	OPEN_TO = (
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Procurement Officer",
		"Accountant",
	)
	REFUSED = ("Site Engineer", "Store Keeper", "Foreman / Supervisor")

	def _rows(self, **filters):
		return subcontractor_bill_register.execute(dict(filters))[1]

	def _row(self, bill):
		return next(r for r in self._rows(project=self.mine) if r["bill"] == bill.name)

	def test_a_submitted_bill_shows_gross_retention_and_net(self):
		sub = self._sub("SB")
		bill = self._direct_bill(sub, self.mine, 10000, retention=10)
		row = self._row(bill)
		self.assertEqual(row["subcontractor"], sub.supplier_name)
		self.assertEqual(flt(row["gross"]), flt(bill.gross))
		self.assertEqual(flt(row["retention"]), flt(bill.retention_amount))
		self.assertEqual(flt(row["net_payable"]), flt(bill.net_payable))
		self.assertEqual(flt(row["gross"]), 10000)
		self.assertEqual(flt(row["net_payable"]), 9000)

	def test_the_payment_column_follows_the_purchase_invoice(self):
		bill = self._direct_bill(self._sub("Pay"), self.mine, 10000)

		# The column is the linked Purchase Invoice's own status, whatever ERPNext calls it.
		def pi_status():
			return frappe.db.get_value("Purchase Invoice", bill.purchase_invoice, "status")

		self.assertEqual(self._row(bill)["payment_status"], pi_status())
		self.assertNotEqual(pi_status(), "Paid")
		frappe.get_doc("Payment Entry", make_payment_entry(bill.name)["payment_entry"]).submit()
		self.assertEqual(self._row(bill)["payment_status"], pi_status())
		self.assertEqual(pi_status(), "Paid")

	def test_a_draft_bill_is_left_out(self):
		bill = self._direct_bill(self._sub("Draft"), self.mine, 10000, submit=False)
		self.assertNotIn(bill.name, [r["bill"] for r in self._rows(project=self.mine)])

	def test_the_filters_narrow_the_list(self):
		first = self._sub("F1")
		second = self._sub("F2")
		b1 = self._direct_bill(first, self.mine, 1000)
		b2 = self._direct_bill(second, self.mine, 2000)
		self.assertEqual(
			[r["bill"] for r in self._rows(project=self.mine, subcontractor=first.name)], [b1.name]
		)
		self.assertEqual([r["bill"] for r in self._rows(project=self.mine, status="Draft")], [])
		self.assertIn(b2.name, [r["bill"] for r in self._rows(project=self.mine, status=b2.status)])

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)


class TestSubcontractorLedger(_RegisterBase):
	REPORT = "Subcontractor Ledger"
	OPEN_TO = ("Director / Owner", "Project Manager", "Procurement Officer", "Accountant")
	REFUSED = ("Quantity Surveyor", "Site Engineer", "Store Keeper")

	def _run(self, **filters):
		return subcontractor_ledger.execute(dict(filters))

	def _row(self, data, sub):
		return next(r for r in data if r["subcontractor"] == sub.name)

	def test_committed_billed_retention_and_to_bill_per_subcontractor(self):
		sub = self._sub("Ledger")
		self._wo(sub, self.mine)  # committed 8,500
		self._direct_bill(sub, self.mine, 4000, retention=10)  # net 3,600, retention 400
		_, data, *_ = self._run(project=self.mine)
		row = self._row(data, sub)
		self.assertEqual(flt(row["committed"]), 8500)
		self.assertEqual(flt(row["billed"]), 3600)
		self.assertEqual(flt(row["retention"]), 400)
		self.assertEqual(flt(row["to_bill"]), 8500 - 3600)

	def test_a_draft_order_is_not_committed(self):
		sub = self._sub("LedgerDraft")
		self._wo(sub, self.mine, submit=False)
		_, data, *_ = self._run(project=self.mine)
		self.assertNotIn(sub.name, [r["subcontractor"] for r in data])

	def test_the_total_row_adds_up_the_subcontractors(self):
		first = self._sub("T1")
		second = self._sub("T2")
		self._wo(first, self.mine)  # 8,500
		self._wo(second, self.mine, lines=[{"scope": "Paint", "uom": "Nos", "qty": 10, "rate": 100}])  # 1,000
		_, data, *_ = self._run(project=self.mine)
		total = data[-1]
		self.assertEqual(total["subcontractor"], "Total")
		self.assertEqual(total["is_total"], 1)
		body = [r for r in data if not r.get("is_total")]
		self.assertEqual(flt(total["committed"]), sum(flt(r["committed"]) for r in body))
		self.assertEqual(flt(total["to_bill"]), sum(flt(r["to_bill"]) for r in body))

	def test_the_project_filter_narrows_to_that_project(self):
		sub = self._sub("Proj")
		self._wo(sub, self.theirs)
		_, data, *_ = self._run(project=self.mine)
		self.assertNotIn(sub.name, [r["subcontractor"] for r in data])

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)


class TestSubcontractorLabourCount(_RegisterBase):
	OPEN_TO = (
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Accountant",
	)
	REFUSED = ("Store Keeper", "Estimator", "Foreman / Supervisor")

	def _count(self, **filters):
		return manpower.labour_count(**filters)["rows"]

	def _row(self, rows, sub):
		return next(r for r in rows if r["subcontractor"] == sub.name)

	def test_man_days_and_days_are_counted_per_subcontractor(self):
		sub = self._sub("Days")
		wo = self._wo(sub, self.mine, basis="Man-day")
		self._entry(wo, add_days(self.today, -6), self._masons(wo, 2))
		self._entry(wo, add_days(self.today, -5), self._masons(wo, 3, helpers=1))
		row = self._row(self._count(project=self.mine), sub)
		self.assertEqual(row["period_man_days"], 6)
		self.assertEqual(row["days"], 2)
		self.assertEqual(row["unbilled_days"], 2)
		self.assertTrue(row["has_man_day"])

	def test_a_measured_order_with_no_daily_count_is_not_in_the_count(self):
		# The count is for man-day work: a measured order with no daily log is not listed.
		sub = self._sub("Lump")
		self._wo(sub, self.mine, basis="Measured Quantity")
		self.assertNotIn(sub.name, [r["subcontractor"] for r in self._count(project=self.mine)])

	def test_only_days_inside_the_date_window_are_counted(self):
		sub = self._sub("Window")
		wo = self._wo(sub, self.mine, basis="Man-day")
		self._entry(wo, add_days(self.today, -6), self._masons(wo, 2))
		self._entry(wo, add_days(self.today, -40), self._masons(wo, 9))
		row = self._row(self._count(project=self.mine, from_date=add_days(self.today, -10)), sub)
		self.assertEqual(row["period_man_days"], 2)

	def test_the_subcontractor_filter_narrows_to_one(self):
		first = self._sub("LC1")
		second = self._sub("LC2")
		self._wo(first, self.mine, basis="Man-day")
		self._wo(second, self.mine, basis="Man-day")
		names = [r["subcontractor"] for r in self._count(project=self.mine, subcontractor=first.name)]
		self.assertEqual(names, [first.name])

	def test_the_site_engineer_sees_the_days_but_not_the_rates(self):
		engineer = self._user("Site Engineer", self.mine)
		sub = self._sub("Rates")
		wo = self._wo(sub, self.mine, basis="Man-day")
		self._entry(wo, add_days(self.today, -3), self._masons(wo, 2))
		row = self._row(self._as(engineer, self._count, project=self.mine), sub)
		self.assertEqual(row["period_man_days"], 2)
		self.assertIsNone(row["value"])
		self.assertIsNone(row["not_billed"])

	def test_who_may_open_it(self):
		for persona in self.OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._as(self._user(persona), is_route_permitted, LABOUR_ROUTE))
		for persona in self.REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._as(self._user(persona), is_route_permitted, LABOUR_ROUTE))


class TestClientBillRegister(_RegisterBase):
	REPORT = "Client Bill Register"
	OPEN_TO = (
		"System Manager (Admin)",
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Accountant",
	)
	REFUSED = ("Procurement Officer", "Site Engineer", "Store Keeper")

	def _rows(self, **filters):
		return client_bill_register.execute(dict(filters))[1]

	def _row(self, invoice):
		return next(r for r in self._rows(project=self.mine) if r["invoice"] == invoice)

	def test_a_submitted_invoice_is_claimable_in_full_with_no_client_retention(self):
		customer = self._customer()
		name = self._invoice(self.mine, customer, 50000)
		row = self._row(name)
		self.assertEqual(row["customer"], customer.customer_name)
		self.assertEqual(flt(row["gross"]), 50000)
		self.assertEqual(flt(row["retention_held"]), 0)
		self.assertEqual(flt(row["net_claimable"]), 50000)
		self.assertEqual(row["doc_status"], "Submitted")

	def test_a_draft_invoice_is_listed_as_draft(self):
		name = self._invoice(self.mine, self._customer(), 20000, submit=False)
		self.assertEqual(self._row(name)["doc_status"], "Draft")

	def test_a_cancelled_invoice_is_left_out(self):
		name = self._invoice(self.mine, self._customer(), 20000)
		frappe.get_doc("Sales Invoice", name).cancel()
		self.assertNotIn(name, [r["invoice"] for r in self._rows(project=self.mine)])

	def test_the_customer_and_date_filters_narrow_the_list(self):
		mine = self._customer()
		other = self._customer()
		a = self._invoice(self.mine, mine, 1000, date="2026-07-01")
		b = self._invoice(self.mine, other, 2000, date="2026-08-01")
		by_customer = [r["invoice"] for r in self._rows(project=self.mine, customer=mine.name)]
		self.assertEqual(by_customer, [a])
		by_date = {r["invoice"] for r in self._rows(project=self.mine, from_date="2026-07-15")}
		self.assertIn(b, by_date)
		self.assertNotIn(a, by_date)

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)


class TestCostCodeVariance(_RegisterBase):
	REPORT = "Cost Code Variance"
	OPEN_TO = ("Director / Owner", "Project Manager", "Accountant")
	REFUSED = ("Quantity Surveyor", "Site Engineer", "Procurement Officer")

	def test_without_a_project_there_are_no_rows(self):
		_, data = cost_code_variance.execute({})
		self.assertEqual(data, [])

	def test_each_cost_code_matches_the_project_cost_view(self):
		self._boq_with_group("A", "Civil", 10, 100)  # planned 1,000
		self._wo(
			self._sub("CCV"),
			self.mine,
			basis="Measured Quantity",
			lines=[{"scope": "Civil", "uom": "Nos", "qty": 4, "rate": 100, "cost_code_group": "A"}],
		)
		_, data = cost_code_variance.execute({"project": self.mine})
		view = {r["code"]: r for r in cost_vs_budget_by_cost_code(self.mine)["rows"]}
		self.assertEqual(len(data), len(view))
		row = next(r for r in data if r["code"] == "A")
		self.assertEqual(row["cost_name"], "Civil")
		self.assertEqual(row["cost_type"], "Labour")
		self.assertEqual(flt(row["planned"]), 1000)
		self.assertEqual(flt(row["committed"]), 400)
		self.assertEqual(flt(row["actual"]), 0)
		self.assertEqual(flt(row["variance"]), -1000)
		self.assertAlmostEqual(flt(row["variance_pct"]), -100.0)

	def test_who_may_open_it(self):
		self._check_access(self.REPORT, self.OPEN_TO, self.REFUSED)
