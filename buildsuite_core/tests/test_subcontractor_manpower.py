# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor manpower: the daily count, measuring a Man-day work order from it, billing
straight from it, the bill's manpower check and the Labour Count report."""

import json

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import subcontractor_manpower as api
from buildsuite_core.tests.base import BuildSuiteTestCase

ENTRY = "Subcontractor Manpower Entry"


class TestSubcontractorManpower(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		frappe.db.set_value("Project", self.project, "full_day_hours", 8)
		self.sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Labour Sub {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)

	# --- builders --------------------------------------------------------
	def _work_order(self, basis="Man-day", sub=None):
		lines = (
			[
				{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 100, "rate": 1000},
				{"scope": "Helpers", "trade": "Helper", "uom": "Nos", "qty": 100, "rate": 600},
			]
			if basis == "Man-day"
			else [{"scope": "Plastering", "uom": "Nos", "qty": 500, "rate": 100}]
		)
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": (sub or self.sub).name,
				"project": self.project,
				"company": self.company,
				"date": add_days(nowdate(), -30),
				"billing_basis": basis,
				"retention_percent": 5,
				"lines": lines,
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo.reload()

	def _entry(self, wo, date, rows, submit=True, shift="Day"):
		doc = frappe.get_doc(
			{
				"doctype": ENTRY,
				"work_order": wo.name,
				"date": date,
				"shift": shift,
				"rows": rows,
			}
		).insert()
		if submit:
			doc.submit()
		return doc.reload()

	def _masons(self, wo, people, ot=0, helpers=0):
		rows = [
			{
				"trade": "Mason",
				"headcount": people,
				"overtime_hours": ot,
				"billable": 1,
				"work_order_line": wo.lines[0].name,
			}
		]
		rows.append(
			{"trade": "Helper", "headcount": helpers, "billable": 1, "work_order_line": wo.lines[1].name}
		)
		return rows

	# --- the entry -------------------------------------------------------
	def test_man_days_are_people_plus_overtime_over_the_full_day(self):
		wo = self._work_order()
		e = self._entry(wo, add_days(nowdate(), -2), self._masons(wo, people=12, ot=18, helpers=0))
		# 12 people + 18 OT h at 8 h a day = 14.25; the empty Helper row is dropped on submit.
		self.assertEqual(len(e.rows), 1)
		self.assertEqual(flt(e.rows[0].man_days), 14.25)
		self.assertEqual(flt(e.full_day_hours), 8)
		self.assertEqual(e.total_headcount, 12)
		self.assertEqual(e.measured_status, "Not yet")

	def test_submit_refuses_a_bad_count(self):
		wo = self._work_order()
		future = self._entry(wo, add_days(nowdate(), 2), self._masons(wo, 3), submit=False)
		self.assertRaises(frappe.ValidationError, future.submit)

		no_line = self._entry(
			wo, add_days(nowdate(), -1), [{"trade": "Mason", "headcount": 2, "billable": 1}], submit=False
		)
		self.assertRaises(frappe.ValidationError, no_line.submit)

		too_much_ot = self._entry(
			wo,
			add_days(nowdate(), -1),
			[{"trade": "Mason", "headcount": 1, "overtime_hours": 13}],
			submit=False,
		)
		self.assertRaises(frappe.ValidationError, too_much_ot.submit)

	def test_one_submitted_entry_per_subcontractor_day_and_shift(self):
		wo = self._work_order()
		day = add_days(nowdate(), -3)
		self._entry(wo, day, self._masons(wo, 4))
		again = self._entry(wo, day, self._masons(wo, 5), submit=False)
		self.assertRaises(frappe.ValidationError, again.submit)
		# The night shift is a separate count.
		night = self._entry(wo, day, self._masons(wo, 2), shift="Night")
		self.assertEqual(night.docstatus, 1)

	def test_a_work_order_of_another_subcontractor_is_refused(self):
		other = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Other Sub {frappe.generate_hash(length=6)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)
		wo = self._work_order()
		doc = frappe.get_doc(
			{
				"doctype": ENTRY,
				"project": self.project,
				"subcontractor": other.name,
				"work_order": wo.name,
				"date": add_days(nowdate(), -1),
				"rows": [{"trade": "Mason", "headcount": 1}],
			}
		)
		self.assertRaises(frappe.ValidationError, doc.insert)

	# --- measuring from the log ------------------------------------------
	def test_measure_from_the_log_marks_rows_and_deleting_the_book_frees_them(self):
		wo = self._work_order()
		d1 = self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 4, helpers=2))
		d2 = self._entry(wo, add_days(nowdate(), -4), self._masons(wo, 3, helpers=1))

		mb_name = api.measure_from_manpower(wo.name)["measurement_book"]
		mb = frappe.get_doc("Measurement Book", mb_name)
		qty = {e.work_order_line: flt(e.quantity) for e in mb.entries}
		self.assertEqual(qty, {wo.lines[0].name: 7, wo.lines[1].name: 3})
		for e in (d1, d2):
			e.reload()
			self.assertTrue(all(r.measurement_book == mb_name for r in e.rows))
			self.assertEqual(e.measured_status, "In MB")

		# Nothing left to measure, and a measured entry can't be cancelled.
		self.assertRaises(frappe.ValidationError, api.measure_from_manpower, wo.name)
		self.assertRaises(frappe.ValidationError, d1.cancel)

		frappe.delete_doc("Measurement Book", mb_name)
		d1.reload()
		self.assertFalse(any(r.measurement_book for r in d1.rows))
		self.assertEqual(d1.measured_status, "Not yet")

	def test_a_row_goes_into_one_book_only(self):
		wo = self._work_order()
		e = self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 4))
		api.measure_from_manpower(wo.name)
		row = e.reload().rows[0].name
		dup = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": self.project,
				"date": nowdate(),
				"entries": [
					{
						"description": "again",
						"work_order_line": wo.lines[0].name,
						"quantity": 4,
						"source_manpower_rows": json.dumps([row]),
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, dup.insert)

	# --- billing from the count ------------------------------------------
	def test_create_bill_from_manpower_certifies_a_book_and_raises_a_draft(self):
		wo = self._work_order()
		d1 = self._entry(wo, add_days(nowdate(), -6), self._masons(wo, 4, helpers=2))
		d2 = self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 4, helpers=2))
		self._entry(wo, add_days(nowdate(), -4), self._masons(wo, 1))  # left for the next bill

		preview = api.bill_days(wo.name, json.dumps([d1.name, d2.name]))["preview"]
		# 8 mason-days x 1,000 + 4 helper-days x 600 = 10,400; retention 5%.
		self.assertEqual(preview["gross"], 10400)
		self.assertEqual(preview["net"], 9880)

		out = api.create_bill_from_manpower(wo.name, json.dumps([d1.name, d2.name]))
		bill = frappe.get_doc("Subcontractor Bill", out["bill"])
		self.assertEqual(bill.docstatus, 0)
		self.assertEqual(flt(bill.gross), 10400)
		self.assertEqual(str(bill.manpower_from), str(d1.date))
		self.assertEqual(str(bill.manpower_to), str(d2.date))
		self.assertEqual(
			frappe.db.get_value("Measurement Book", out["measurement_book"], "status"), "Certified"
		)

		# The check compares to the end of the billed period: the day left out is no shortfall.
		check = api.bill_manpower_check(bill.name)
		self.assertFalse(check["flagged"])
		self.assertEqual(check["period_to"], str(d2.date))

		# A second bill is refused while that draft is open.
		blocker = api.bill_days(wo.name)["blocker"]
		self.assertIn(bill.name, blocker["reason"])
		self.assertRaises(frappe.ValidationError, api.create_bill_from_manpower, wo.name, json.dumps([]))

	def test_a_measured_quantity_order_is_not_billed_per_man_day(self):
		wo = self._work_order(basis="Measured Quantity")
		self._entry(wo, add_days(nowdate(), -2), [{"trade": "Plasterer", "headcount": 6}])
		ctx = api.bill_days(wo.name)
		self.assertIn("per unit of work", ctx["blocker"]["reason"])
		self.assertEqual(ctx["days"], [])

	def test_the_bill_check_flags_claims_off_the_site_record(self):
		wo = self._work_order()
		self._entry(wo, add_days(nowdate(), -3), self._masons(wo, 10))
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": self.project,
				"date": add_days(nowdate(), -2),
				"entries": [{"description": "claimed", "work_order_line": wo.lines[0].name, "quantity": 12}],
			}
		).insert()
		mb.db_set("status", "Certified")
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": nowdate()})
		bill.fetch_lines()
		bill.insert()
		check = api.bill_manpower_check(bill.name)
		mason = next(x for x in check["lines"] if x["line"] == wo.lines[0].name)
		self.assertEqual((mason["claimed"], mason["recorded"]), (12, 10))
		self.assertTrue(mason["flagged"])  # +20% is over the 5% tolerance

	# --- the report ------------------------------------------------------
	def test_labour_count_shows_worth_billed_and_not_yet_billed(self):
		wo = self._work_order()
		d1 = self._entry(wo, add_days(nowdate(), -6), self._masons(wo, 2))
		self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 3, helpers=1))
		api.create_bill_from_manpower(wo.name, json.dumps([d1.name]))

		out = api.labour_count(project=self.project)
		row = next(r for r in out["rows"] if r["subcontractor"] == self.sub.name)
		self.assertEqual(row["period_man_days"], 6)
		# Worth: 5 mason-days x 1,000 + 1 helper-day x 600. Billed so far: 2 mason-days.
		self.assertEqual(row["value"], 5600)
		self.assertEqual(row["billed"], 2000)
		self.assertEqual(row["not_billed"], 3600)
		self.assertEqual(row["unbilled_days"], 1)
		self.assertEqual(len(row["bills"]), 1)
		self.assertEqual(row["bills"][0]["status"], "Draft")

	def test_full_loop_count_book_bill_payment_report(self):
		"""count -> Measurement Book -> bill -> payment -> report: each step agrees with the last."""
		from buildsuite_core.api.subcontractor_bill import record_payment

		wo = self._work_order()
		d1 = self._entry(wo, add_days(nowdate(), -6), self._masons(wo, 4, ot=4, helpers=2))
		d2 = self._entry(wo, add_days(nowdate(), -5), self._masons(wo, 3, helpers=1))
		# Masons 4.5 + 3 = 7.5 man-days, helpers 2 + 1 = 3.
		out = api.create_bill_from_manpower(wo.name, json.dumps([d1.name, d2.name]))

		# The book measures exactly what the log recorded, line by line.
		mb = frappe.get_doc("Measurement Book", out["measurement_book"])
		measured = {}
		for e in mb.entries:
			measured[e.work_order_line] = flt(measured.get(e.work_order_line)) + flt(e.quantity)
		self.assertEqual(measured, {wo.lines[0].name: 7.5, wo.lines[1].name: 3})

		# The bill charges those man-days at the order's rates: 7.5 x 1,000 + 3 x 600.
		bill = frappe.get_doc("Subcontractor Bill", out["bill"])
		self.assertEqual(flt(bill.gross), 9300)
		bill.submit()
		bill.reload()
		self.assertTrue(bill.purchase_invoice)

		record_payment(bill.name, amount=4000, date=nowdate(), mode_of_payment="Cash")

		row = next(
			r for r in api.labour_count(project=self.project)["rows"] if r["subcontractor"] == self.sub.name
		)
		self.assertEqual(row["period_man_days"], 10.5)
		self.assertEqual(row["value"], 9300)
		self.assertEqual(row["billed"], 9300)
		self.assertEqual(row["not_billed"], 0)
		self.assertEqual(row["unbilled_days"], 0)
		self.assertEqual(row["paid"], 4000)
		self.assertEqual(row["outstanding"], flt(bill.net_payable) - 4000)
		self.assertEqual(row["retention"], flt(bill.retention_amount))

		# The drawer's bill carries the same money and lists the payment.
		[drawer_bill] = row["bills"]
		self.assertEqual(drawer_bill["status"], "Submitted")
		self.assertEqual((drawer_bill["paid"], drawer_bill["outstanding"]), (4000, row["outstanding"]))
		self.assertEqual(len(drawer_bill["payments"]), 1)

	def test_the_filer_alone_edits_their_draft(self):
		wo = self._work_order()
		e = self._entry(wo, add_days(nowdate(), -1), self._masons(wo, 2), submit=False)
		other = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sme-foreman-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "Foreman",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		other.add_roles("BuildSuite Foreman")
		other = other.name
		frappe.set_user(other)
		try:
			e = frappe.get_doc(ENTRY, e.name)
			e.remarks = "not mine"
			self.assertRaises(frappe.PermissionError, e.save)
		finally:
			frappe.set_user("Administrator")

	def test_a_foreman_files_and_submits_from_the_form(self):
		"""The site team can't read work orders, so the form's picks come from form_context."""
		wo = self._work_order()
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"sme-filer-{frappe.generate_hash(length=6)}@example.com",
				"first_name": "Filer",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles("BuildSuite Foreman")
		frappe.set_user(user.name)
		try:
			ctx = api.form_context()
			mine = next(w for w in ctx["work_orders"] if w["name"] == wo.name)
			self.assertEqual(len(mine["lines"]), 2)
			saved = api.save_entry(
				json.dumps(
					{
						"work_order": wo.name,
						"project": self.project,
						"subcontractor": self.sub.name,
						"date": add_days(nowdate(), -1),
						"rows": self._masons(wo, 3),
					}
				)
			)
			self.assertTrue(saved["actions"]["submit"])
			self.assertFalse(saved["actions"]["cancel"])  # cancelling is for a PM or QS
			out = api.submit_entry(saved["name"])
			self.assertEqual(out["status"], "Submitted")
			self.assertRaises(frappe.PermissionError, api.cancel_entry, saved["name"])
		finally:
			frappe.set_user("Administrator")
