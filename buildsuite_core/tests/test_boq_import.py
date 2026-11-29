# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The server-side BOQ spreadsheet importer (utils/boq_import.py): the same rules as the BOQ Import
screen (frontend/src/utils/boqImport.js), and its payload accepted by api.boq.import_rows."""

import frappe

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils import boq_import as bi

UNITS = ["Nos", "Cubic Meter", "Square Meter", "Meter", "Kg", "Tonne"]


class TestColumnsAndNumbers(BuildSuiteTestCase):
	def test_finds_the_header_below_title_rows(self):
		rows = [
			["ACME TOWERS - BILL OF QUANTITIES"],
			["Rev 2"],
			["Sl No", "Description of Work", "Unit", "Qty", "Rate (Rs)", "Amount"],
			["1", "PCC 1:4:8", "cum", "12.5", "5200", "65000"],
		]
		d = bi.detect_columns(rows)
		self.assertEqual(d["header_row"], 2)
		self.assertEqual(
			d["mapping"], {"code": 0, "description": 1, "unit": 2, "qty": 3, "rate": 4, "amount": 5}
		)

	def test_no_header_without_a_description_column(self):
		self.assertEqual(bi.detect_columns([["Qty", "Rate"], ["1", "2"]])["header_row"], -1)

	def test_numbers_in_the_formats_boqs_use(self):
		self.assertEqual(bi.to_number("1,25,000.50"), 125000.5)
		self.assertEqual(bi.to_number("₹ 450"), 450.0)
		self.assertEqual(bi.to_number("Rs. 1,200"), 1200.0)
		self.assertEqual(bi.to_number(12), 12.0)
		self.assertIsNone(bi.to_number(""))
		self.assertIsNone(bi.to_number("-"))
		self.assertTrue(bi._isnan(bi.to_number("approx")))

	def test_units_exact_alias_unknown_missing(self):
		self.assertEqual(bi.match_unit("nos", UNITS)["status"], "exact")
		self.assertEqual(bi.match_unit("Cu.M", UNITS)["status"], "alias")  # dots ignored: "cum"
		self.assertEqual(
			bi.match_unit("cum", UNITS), {"status": "alias", "raw": "cum", "suggestion": "Cubic Meter"}
		)
		self.assertEqual(bi.match_unit("sq.ft", UNITS)["status"], "unknown")
		self.assertEqual(bi.match_unit("", UNITS)["status"], "missing")


class TestPlan(BuildSuiteTestCase):
	HEADER = ("Code", "Description", "Unit", "Qty", "Rate", "Amount")

	def plan(self, body, ctx=None):
		rows = [list(self.HEADER), *body]
		return bi.plan_import(rows, bi.detect_columns(rows), {"units": UNITS, **(ctx or {})})

	def test_heading_rows_become_groups_and_totals_are_skipped(self):
		p = self.plan(
			[
				["A", "Civil works", "", "", "", ""],
				["A1", "PCC 1:4:8", "cum", "10", "5000", "50000"],
				["A2", "RCC M25", "Cubic Meter", "20", "8000", "160000"],
				["", "Sub Total", "", "", "", "210000"],
				["B", "Finishes", "", "", "", ""],
				["B1", "Tiling", "Square Meter", "100", "1200", "120000"],
			]
		)
		self.assertEqual(
			[(g["name"], g["code"], g["count"]) for g in p["groups"]],
			[("Civil works", "A", 2), ("Finishes", "B", 1)],
		)
		self.assertEqual([i["description"] for i in p["items"]], ["PCC 1:4:8", "RCC M25", "Tiling"])
		self.assertEqual(p["skipped"][0]["rowNo"], 5)

	def test_a_group_column_wins_over_heading_rows(self):
		rows = [
			["Group", "Description", "Unit", "Qty", "Rate"],
			["Masonry", "Brickwork", "Cubic Meter", "5", "6000"],
		]
		p = bi.plan_import(rows, bi.detect_columns(rows), {"units": UNITS})
		self.assertEqual(p["groups"][0]["name"], "Masonry")

	def test_amount_only_lines_and_bad_numbers(self):
		p = self.plan(
			[["1", "Site mobilisation", "", "", "", "250000"], ["2", "Excavation", "cum", "abc", "300", ""]]
		)
		mob, exc = p["items"]
		self.assertEqual((mob["qty"], mob["rate"], mob["unit"]["raw"]), (1.0, 250000.0, "LS"))
		self.assertEqual(exc["qty"], 0.0)
		self.assertTrue(any("not a number" in n for n in exc["notes"]))

	def test_an_amount_that_is_not_qty_times_rate_is_flagged(self):
		p = self.plan([["1", "Plaster", "Square Meter", "100", "400", "50000"]])
		self.assertEqual(p["items"][0]["amount"], 40000.0)
		self.assertTrue(any("not quantity x rate" in n for n in p["items"][0]["notes"]))

	def test_duplicate_and_taken_codes_get_new_ones(self):
		p = self.plan(
			[
				["X1", "One", "Nos", "1", "1", ""],
				["X1", "Two", "Nos", "1", "1", ""],
				["T9", "Three", "Nos", "1", "1", ""],
			],
			{"codes": ["t9"]},
		)
		self.assertEqual([i["code"] for i in p["items"]], ["X1", "", ""])

	def test_units_needing_a_decision_are_listed_once(self):
		p = self.plan(
			[
				["1", "A", "cum", "1", "1", ""],
				["2", "B", "cum", "1", "1", ""],
				["3", "C", "bags of 50kg", "1", "1", ""],
				["4", "D", "", "1", "1", ""],
			]
		)
		self.assertEqual({u["raw"]: u["count"] for u in p["units"]}, {"cum": 2, "bags of 50kg": 1})
		self.assertEqual(p["missingUnit"], 1)

	def test_default_decisions_map_create_and_default_the_missing_unit(self):
		p = self.plan(
			[
				["1", "A", "cum", "2", "10", ""],
				["2", "B", "Running Ft", "3", "5", ""],
				["3", "C", "", "1", "1", ""],
			]
		)
		payload = bi.build_payload(p, bi.default_decisions(p))
		self.assertEqual([i["unit"] for i in payload["items"]], ["Cubic Meter", "Running Ft", "Nos"])
		self.assertEqual(payload["units"], ["Running Ft"])
		self.assertEqual(payload["skippedByChoice"], 0)


class TestFileToBoq(BuildSuiteTestCase):
	def test_a_csv_upload_plans_and_imports_into_a_draft_boq(self):
		from buildsuite_core.api.boq import import_rows

		content = (
			"Code,Description,Unit,Qty,Rate\n"
			"A,Civil works,,,\n"
			'A1,"PCC 1:4:8, below footings",cum,12.5,5200\n'
			"A2,RCC M25,Cubic Meter,40,7800\n"
			"B,Finishes,,,\n"
			'B1,Tiling,Square Meter,850,"1,250"\n'
		)
		f = frappe.get_doc(
			{"doctype": "File", "file_name": f"boq-{self._n}.csv", "content": content, "is_private": 1}
		).insert(ignore_permissions=True)
		project = self._make_project()
		boq = frappe.get_doc({"doctype": "BOQ", "project": project.name, "title": "Imported"}).insert(
			ignore_permissions=True
		)

		result = bi.plan_file(f.name, boq.name)
		self.assertEqual(len(result["payload"]["items"]), 3)
		self.assertEqual(result["total"], round(12.5 * 5200 + 40 * 7800 + 850 * 1250, 2))

		import_rows(boq.name, result["payload"])
		items = frappe.get_all(
			"BOQ Item",
			filters={"boq": boq.name},
			fields=["description", "unit", "planned_qty", "rate"],
			order_by="code asc",
		)
		self.assertEqual(
			[(i.description, i.unit, i.planned_qty, i.rate) for i in items],
			[
				("PCC 1:4:8, below footings", "Cubic Meter", 12.5, 5200),
				("RCC M25", "Cubic Meter", 40, 7800),
				("Tiling", "Square Meter", 850, 1250),
			],
		)
		self.assertEqual(frappe.db.count("BOQ Group", {"boq": boq.name}), 2)

	def test_old_xls_and_non_spreadsheets_are_refused(self):
		for name in (f"old-{self._n}.xls", f"notes-{self._n}.txt"):
			f = frappe.get_doc(
				{"doctype": "File", "file_name": name, "content": "x", "is_private": 1}
			).insert(ignore_permissions=True)
			with self.assertRaises(frappe.ValidationError):
				bi.read_rows(f.name)
