# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor Position, the Site Execution report: per subcontractor on one project, the work
order value, measured quantity (certified books only), billed, retention, paid and outstanding.
Each figure is checked against the documents it is built from: submitted work orders, certified
measurement books, submitted subcontractor bills and their purchase invoices."""

import frappe
from frappe.utils import flt

from buildsuite_core.api.subcontractor_bill import make_payment_entry
from buildsuite_core.buildsuite_core.report.subcontractor_position import subcontractor_position as report
from buildsuite_core.tests.test_project_scope import _ScopeBase

REPORT = "Subcontractor Position"
OPEN_TO = ("Director / Owner", "Project Manager", "Accountant", "BuildSuite Administrator")
REFUSED = ("Quantity Surveyor", "Site Engineer", "Foreman / Supervisor", "Procurement Officer")
COLUMNS = (
	"Subcontractor",
	"Name",
	"WO Value",
	"Measured Qty",
	"Billed",
	"Retention",
	"Paid",
	"Outstanding",
)


class TestSubcontractorPosition(_ScopeBase):
	def setUp(self):
		super().setUp()
		self.project = self.mine

	# --- builders ------------------------------------------------------------------------
	def _sub(self, label):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub {label} {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)

	def _work_order(self, sub, qty=100, rate=85, project=None, submit=True):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": project or self.project,
				"company": self.company,
				"date": "2026-07-01",
				"retention_percent": 5,
				"lines": [{"scope": "Tiling", "uom": "Nos", "qty": qty, "rate": rate}],
			}
		).insert(ignore_permissions=True)
		if submit:
			wo.submit()
		return wo.reload()

	def _certified_book(self, wo, qty, status="Certified"):
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": wo.project,
				"date": "2026-07-05",
				"entries": [
					{
						"description": "Tiling work",
						"work_order_line": wo.lines[0].name,
						"quantity": qty,
						"is_deduction": 0,
					}
				],
			}
		).insert(ignore_permissions=True)
		if status != "Draft":
			mb.db_set("status", status)
		return mb

	def _work_order_bill(self, wo):
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"work_order": wo.name,
				"date": "2026-07-20",
			}
		)
		bill.fetch_lines()
		return bill.insert(ignore_permissions=True)

	def _direct_bill(self, sub, project, amount):
		return frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": sub.name,
				"project": project,
				"company": self.company,
				"date": "2026-07-20",
				"retention_percent": 10,
				"lines": [{"scope": "Site clearance", "this_period_amount": amount}],
			}
		).insert(ignore_permissions=True)

	def _pay_in_full(self, bill):
		bill.submit()
		bill.reload()
		pe = frappe.get_doc("Payment Entry", make_payment_entry(bill.name)["payment_entry"])
		pe.submit()
		return frappe.get_doc("Purchase Invoice", bill.purchase_invoice)

	# --- helpers -------------------------------------------------------------------------
	def _run(self, filters):
		columns, data = report.execute(dict(filters))
		self.assertEqual(tuple(c["label"] for c in columns), COLUMNS)
		return data

	def _row(self, data, sub):
		return next(r for r in data if r["subcontractor"] == sub.name)

	def _can_open(self, user):
		frappe.set_user(user)
		try:
			return bool(frappe.get_cached_doc("Report", REPORT).is_permitted())
		finally:
			frappe.set_user("Administrator")

	# --- the figures ---------------------------------------------------------------------
	def test_without_a_project_there_are_no_rows(self):
		columns, data = report.execute({})
		self.assertEqual(data, [])
		self.assertEqual(tuple(c["label"] for c in columns), COLUMNS)

	def test_a_work_order_with_a_certified_book_and_a_bill(self):
		sub = self._sub("tiler")
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_book(wo, qty=40)
		bill = self._work_order_bill(wo)
		bill.submit()
		bill.reload()

		row = self._row(self._run({"project": self.project}), sub)
		self.assertEqual(flt(row["wo_value"]), 8500)  # 100 x 85
		self.assertEqual(flt(row["measured"]), 40)
		self.assertEqual(flt(row["billed"]), flt(bill.gross))  # 40 x 85
		self.assertEqual(flt(row["retention"]), flt(bill.retention_amount))
		self.assertEqual(flt(row["paid"]), 0)
		self.assertEqual(flt(row["outstanding"]), flt(row["billed"]) - flt(row["paid"]))

	def test_a_paid_bill_reduces_outstanding_by_what_was_paid(self):
		sub = self._sub("paid")
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_book(wo, qty=40)
		bill = self._work_order_bill(wo)
		pi = self._pay_in_full(bill)

		row = self._row(self._run({"project": self.project}), sub)
		# The purchase invoice is net of retention, so "paid" is the net payable once it is settled.
		self.assertEqual(flt(row["paid"]), flt(pi.grand_total - pi.outstanding_amount))
		self.assertGreater(flt(row["paid"]), 0)
		# Outstanding as the report defines it: billed (gross) minus paid.
		self.assertEqual(flt(row["outstanding"]), flt(row["billed"]) - flt(row["paid"]))

	def test_only_certified_books_count_as_measured(self):
		sub = self._sub("measured")
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_book(wo, qty=40)
		self._certified_book(wo, qty=25, status="Draft")
		row = self._row(self._run({"project": self.project}), sub)
		self.assertEqual(flt(row["measured"]), 40)

	def test_a_draft_work_order_is_not_counted(self):
		sub = self._sub("draft")
		self._work_order(sub, qty=100, rate=85, submit=False)
		data = self._run({"project": self.project})
		self.assertNotIn(sub.name, {r["subcontractor"] for r in data})

	def test_a_direct_bill_counts_as_billed_with_no_work_order(self):
		sub = self._sub("direct")
		bill = self._direct_bill(sub, self.project, 100000)
		bill.submit()
		bill.reload()
		row = self._row(self._run({"project": self.project}), sub)
		self.assertEqual(flt(row["wo_value"]), 0)
		self.assertEqual(flt(row["billed"]), 100000)
		self.assertEqual(flt(row["retention"]), 10000)

	def test_the_retention_column_is_the_sum_of_bill_retention(self):
		sub = self._sub("ret")
		self._direct_bill(sub, self.project, 100000).submit()
		self._direct_bill(sub, self.project, 50000).submit()
		row = self._row(self._run({"project": self.project}), sub)
		self.assertEqual(flt(row["retention"]), 15000)
		self.assertEqual(flt(row["billed"]), 150000)

	# --- scope and filters ---------------------------------------------------------------
	def test_another_projects_work_is_not_counted(self):
		sub = self._sub("scope")
		self._work_order(sub, qty=100, rate=85, project=self.theirs)
		data = self._run({"project": self.project})
		self.assertNotIn(sub.name, {r["subcontractor"] for r in data})

	def test_the_subcontractor_filter_narrows_to_one_subcontractor(self):
		first = self._sub("first")
		second = self._sub("second")
		self._work_order(first, qty=10, rate=100)
		self._work_order(second, qty=20, rate=100)
		data = self._run({"project": self.project, "subcontractor": second.name})
		self.assertEqual([r["subcontractor"] for r in data], [second.name])

	def test_rows_are_ordered_by_work_order_value_largest_first(self):
		small = self._sub("small")
		large = self._sub("large")
		self._work_order(small, qty=10, rate=100)  # 1,000
		self._work_order(large, qty=100, rate=100)  # 10,000
		data = self._run({"project": self.project})
		order = [r["subcontractor"] for r in data]
		self.assertLess(order.index(large.name), order.index(small.name))

	# --- who may open it ----------------------------------------------------------------
	def test_the_report_is_open_to_the_roles_its_tile_names(self):
		if not frappe.db.exists("Report", REPORT):
			self.skipTest(f"Report {REPORT!r} is not installed on this site")
		for persona in OPEN_TO:
			with self.subTest(persona=persona):
				self.assertTrue(self._can_open(self._user(persona)))
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertFalse(self._can_open(self._user(persona)))
