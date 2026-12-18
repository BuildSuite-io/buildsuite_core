# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests: today's behaviour of the cost-code converters, the approved-estimate
checks and the approved-BOQ lookups, pinned before they move to shared helpers
(utils/cost_code.py, utils/boq_lookup.py). They go through the public surfaces only (whitelisted
saves and reads, controllers, the names that stay), so they hold unchanged across the refactor.

Each case pins a difference between copies on purpose (label vs group/item gate, "item" casing,
{} and None, the header fallback, the messages, the project-change rules): the shared helpers must
keep every one of them."""

import json

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.tests.base import BuildSuiteTestCase

PICK_ITEM = {"type": "item", "group_code": "A", "item_code": "A.01", "label": "A.01 · Excavation"}
PICK_GROUP = {"type": "group", "group_code": "A", "item_code": None, "label": "A · Civil"}
PICK_TITLE_ITEM = {"type": "Item", "group_code": "A", "item_code": "A.01", "label": "A.01 · Excavation"}
PICK_LABEL_ONLY = {"label": "only a label"}
PICK_CODES_NO_LABEL = {"type": "group", "group_code": "A", "item_code": None, "label": ""}
BLANK = {"cost_code_type": "", "cost_code_group": "", "cost_code_item": "", "cost_code_label": ""}
LONG_DESC = "Excavation in all soils including rock, to the levels and lines shown on drawings"


def _prefixed(values, prefix):
	return {prefix + k: v for k, v in values.items()}


class _CostFixtures(BuildSuiteTestCase):
	"""Projects with an Approved estimate: group A (A.01, A.02) and group B (B.01)."""

	def _project(self):
		h = frappe.generate_hash(length=6)
		return (
			frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": f"CHR {h}",
					"custom_project_id": f"CHR-{h}",
					"project_status": "Ongoing",
					"company": self.company,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _boq(self, project, approve=True, revision=None, groups=None):
		boq = frappe.get_doc(
			{"doctype": "BOQ", "project": project, "title": "CHR", "margin_rate": 0, "tax_rate": 0}
		).insert(ignore_permissions=True)
		for code, name, items in groups or (
			("A", "Civil", (("A.01", LONG_DESC, 10, 100), ("A.02", "Backfill", 5, 40))),
			("B", "Joinery", (("B.01", "Wardrobes", 2, 500),)),
		):
			g = frappe.get_doc(
				{"doctype": "BOQ Group", "boq": boq.name, "code": code, "group_name": name}
			).insert(ignore_permissions=True)
			for icode, desc, qty, rate in items:
				frappe.get_doc(
					{
						"doctype": "BOQ Item",
						"boq": boq.name,
						"boq_group": g.name,
						"code": icode,
						"description": desc,
						"unit": "Nos",
						"planned_qty": qty,
						"rate": rate,
					}
				).insert(ignore_permissions=True)
		if approve:
			boq_api.approve_boq(boq.name)
		if revision is not None:
			frappe.db.set_value("BOQ", boq.name, "revision", revision)
		return boq.name

	def _estimated_project(self):
		project = self._project()
		self._boq(project)
		return project


# ---------------------------------------------------------------------------------------------
# Group A: converters, through the saves and reads that use them
# ---------------------------------------------------------------------------------------------


class TestCharacteriseConverters(_CostFixtures):
	def _supplier(self):
		return (
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": f"CHR Supplier {self._n}",
					"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
					"supplier_type": "Company",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _stock_item(self):
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"CHR-ITEM-{self._n}-{frappe.generate_hash(length=4)}",
					"item_name": "CHR Stock Item",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
					"valuation_rate": 10,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	# The picker inputs every converter copy sees, in one order.
	PICKS = (None, {}, PICK_ITEM, PICK_TITLE_ITEM, PICK_LABEL_ONLY, PICK_CODES_NO_LABEL, PICK_GROUP)
	# What a picker -> fields converter stores for each (unprefixed names).
	STORED = (
		BLANK,
		BLANK,
		{
			"cost_code_type": "Item",
			"cost_code_group": "A",
			"cost_code_item": "A.01",
			"cost_code_label": "A.01 · Excavation",
		},
		# Only lowercase "item" maps to Item: a Title-case type is stored as Group.
		{
			"cost_code_type": "Group",
			"cost_code_group": "A",
			"cost_code_item": "A.01",
			"cost_code_label": "A.01 · Excavation",
		},
		# A non-empty dict without a type is a Group.
		{
			"cost_code_type": "Group",
			"cost_code_group": "",
			"cost_code_item": "",
			"cost_code_label": "only a label",
		},
		{"cost_code_type": "Group", "cost_code_group": "A", "cost_code_item": "", "cost_code_label": ""},
		{
			"cost_code_type": "Group",
			"cost_code_group": "A",
			"cost_code_item": "",
			"cost_code_label": "A · Civil",
		},
	)
	# What a label-gated reader (fields -> picker) returns for each stored value.
	READ_BY_LABEL = (
		None,
		None,
		{"type": "item", "group_code": "A", "item_code": "A.01", "label": "A.01 · Excavation"},
		{"type": "group", "group_code": "A", "item_code": "A.01", "label": "A.01 · Excavation"},
		{"type": "group", "group_code": "", "item_code": None, "label": "only a label"},
		None,  # coded but unlabelled reads as uncoded
		{"type": "group", "group_code": "A", "item_code": None, "label": "A · Civil"},
	)

	def _stored(self, doctype, parent, prefix):
		fields = [prefix + f for f in BLANK]
		return [
			{k[len(prefix) :]: v for k, v in r.items()}
			for r in frappe.get_all(doctype, filters={"parent": parent}, fields=fields, order_by="idx asc")
		]

	def test_purchase_order_lines_both_ways(self):
		from buildsuite_core.api.procurement_docs import get_purchase_order, save_purchase_order

		project = self._project()
		item = self._stock_item()
		po = save_purchase_order(
			supplier=self._supplier(),
			project=project,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json(
				[{"item_code": item, "qty": 1, "rate": 10, "cost_code": cc} for cc in self.PICKS]
			),
		)
		self.assertEqual(self._stored("Purchase Order Item", po["name"], "custom_"), list(self.STORED))
		self.assertEqual([r["cost_code"] for r in po["items"]], list(self.READ_BY_LABEL))
		self.assertEqual(
			[r["cost_code"] for r in get_purchase_order(po["name"])["items"]], list(self.READ_BY_LABEL)
		)

	def test_material_request_lines_both_ways(self):
		from buildsuite_core.api.procurement_docs import get_material_request, save_material_request

		project = self._project()
		item = self._stock_item()
		mr = save_material_request(
			project=project,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json([{"item_code": item, "qty": 1, "cost_code": cc} for cc in self.PICKS]),
		)
		self.assertEqual(self._stored("Material Request Item", mr["name"], "custom_"), list(self.STORED))
		self.assertEqual(
			[r["cost_code"] for r in get_material_request(mr["name"])["items"]], list(self.READ_BY_LABEL)
		)

	def test_expense_lines_both_ways_and_the_list_label(self):
		from buildsuite_core.api.expense_entry import get_expense, list_expenses, save_expense

		project = self._project()
		account = frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 0, "root_type": "Expense"}, "name"
		)
		bank = frappe.db.get_value(
			"Account",
			{"company": self.company, "is_group": 0, "account_type": ["in", ["Bank", "Cash"]]},
			"name",
		)
		rows = [
			{"expense_account": account, "amount": 10, "description": f"Spend {i}", "cost_code": cc}
			for i, cc in enumerate(self.PICKS)
		]
		name = save_expense(
			json.dumps({"project": project, "paid_from": "company", "company_account": bank, "rows": rows})
		)["name"]
		self.assertEqual(self._stored("Expense Entry Table", name, ""), list(self.STORED))
		self.assertEqual([r["cost_code"] for r in get_expense(name)["rows"]], list(self.READ_BY_LABEL))
		# The list carries the first line's LABEL STRING under "cost_code" (here the first line is blank).
		listed = next(e for e in list_expenses() if e["name"] == name)
		self.assertEqual(listed["cost_code"], "")

	def test_material_consumption_header_parses_json(self):
		from buildsuite_core.api.material_consumption import (
			get_material_consumption,
			save_material_consumption,
		)
		from buildsuite_core.utils.stock_entry import get_warehouse_from_project

		project = self._project()
		if not get_warehouse_from_project(project):
			self.skipTest("the test project has no store")
		item = self._stock_item()
		cases = (
			(None, BLANK),
			("{}", BLANK),
			('"just a string"', BLANK),
			("[1, 2]", BLANK),
			(json.dumps(PICK_ITEM), self.STORED[2]),
			(json.dumps(PICK_TITLE_ITEM), self.STORED[3]),
			(json.dumps(PICK_LABEL_ONLY), self.STORED[4]),
			(json.dumps(PICK_GROUP), self.STORED[6]),
		)
		for payload, expected in cases:
			with self.subTest(payload=payload):
				res = save_material_consumption(
					project=project,
					items=frappe.as_json([{"item_code": item, "qty": 1}]),
					cost_code=payload,
				)
				stored = frappe.db.get_value(
					"Stock Entry", res["name"], [f"custom_{f}" for f in BLANK], as_dict=True
				)
				self.assertEqual({k[len("custom_") :]: v for k, v in stored.items()}, expected)
				out = get_material_consumption(res["name"])
				self.assertEqual({f: out[f] for f in BLANK}, expected)

		# The read is the raw stored value: a NULL column reads back as None, not "".
		frappe.db.set_value("Stock Entry", res["name"], "custom_cost_code_label", None)
		self.assertIsNone(get_material_consumption(res["name"])["cost_code_label"])

	def test_timesheet_rows_store_custom_fields_and_read_by_label(self):
		from buildsuite_core.api import timesheet as ts_api

		project = self._estimated_project()
		worker = _worker(self)
		day = nowdate()
		ts = ts_api.save_timesheet(
			employee=worker,
			date=day,
			time_logs=frappe.as_json(
				[
					{"project": project, "hours": 1},
					{"project": project, "hours": 1, "cost_code": {}},
					{"project": project, "hours": 1, "cost_code": PICK_ITEM},
				]
			),
		)
		stored = self._stored("Timesheet Detail", ts["name"], "custom_")
		self.assertEqual(stored[:2], [BLANK, BLANK])
		self.assertEqual(stored[2], {**self.STORED[2], "cost_code_label": f"A.01 · {LONG_DESC[:50]}"})
		self.assertEqual([r["cost_code"] for r in ts["rows"]][:2], [None, None])

		# Reader gate is the label: codes without a label read as None; a label alone reads coded.
		rows = frappe.get_all(
			"Timesheet Detail", filters={"parent": ts["name"]}, pluck="name", order_by="idx"
		)
		frappe.db.set_value("Timesheet Detail", rows[0], "custom_cost_code_label", "stray")
		frappe.db.set_value(
			"Timesheet Detail", rows[2], {"custom_cost_code_label": "", "custom_cost_code_type": "Item"}
		)
		read = [r["cost_code"] for r in ts_api.get_timesheet(ts["name"])["rows"]]
		self.assertEqual(read[0], {"type": "", "group_code": "", "item_code": None, "label": "stray"})
		self.assertIsNone(read[2])

	def test_timesheet_registers_copy_the_row_code_as_blanks(self):
		from buildsuite_core.api import timesheet as ts_api

		project = self._estimated_project()
		worker = _worker(self)
		ts = ts_api.save_timesheet(
			employee=worker,
			date=nowdate(),
			submit=1,
			time_logs=frappe.as_json(
				[
					{"project": project, "hours": 2},
					{"project": project, "hours": 2, "is_overtime": 1, "cost_code": PICK_GROUP},
				]
			),
		)
		fields = list(BLANK)
		labour = frappe.get_all(
			"Labour Attendance Register", filters={"timesheet": ts["name"]}, fields=fields
		)
		overtime = frappe.get_all(
			"Overtime Attendance Register", filters={"timesheet": ts["name"]}, fields=fields
		)
		self.assertEqual(labour, [BLANK])
		self.assertEqual(overtime, [{**self.STORED[6], "cost_code_label": "A · Civil"}])

	def test_field_attendance_flat_read_and_header_args(self):
		from buildsuite_core.api.field_attendance import get_field_attendance, save_field_attendance

		fx = _FieldAttendanceFixture(self)
		rows = [{"employee": fx.worker, "status": "Present"}]
		res = save_field_attendance(
			project=fx.project, date=fx.day, status="Present", employee_list=frappe.as_json(rows)
		)
		name = res["name"]
		# Nothing sent for the header code: the stored header stays as it was (blank) and reads "".
		self.assertEqual({f: res[f] for f in BLANK}, BLANK)
		self.assertEqual({f: res["employee_list"][0][f] for f in BLANK}, BLANK)

		# NULL columns read back as "", header and rows.
		frappe.db.set_value("Field Attendance", name, "cost_code_label", None)
		out = get_field_attendance(name)
		self.assertEqual(out["cost_code_label"], "")

		# One header arg sent: every header field is written, None becoming "".
		res = save_field_attendance(
			name=name,
			project=fx.project,
			date=fx.day,
			employee_list=frappe.as_json(rows),
			cost_code_group="A",
		)
		self.assertEqual(
			{f: res[f] for f in BLANK},
			{
				"cost_code_type": "Group",
				"cost_code_group": "A",
				"cost_code_item": "",
				"cost_code_label": "A · Civil",
			},
		)
		# Not sent again: the saved header code is kept.
		res = save_field_attendance(
			name=name, project=fx.project, date=fx.day, employee_list=frappe.as_json(rows)
		)
		self.assertEqual(res["cost_code_group"], "A")

	def test_field_attendance_registers_copy_the_row_code_not_the_header(self):
		from buildsuite_core.api.field_attendance import save_field_attendance

		fx = _FieldAttendanceFixture(self)
		res = save_field_attendance(
			project=fx.project,
			date=fx.day,
			status="Present",
			cost_code_type="Group",
			cost_code_group="B",
			cost_code_item="",
			cost_code_label="",
			employee_list=frappe.as_json(
				[
					{"employee": fx.worker, "status": "Present", "overtime_hours": 1},
					{"employee": fx.worker_b, "status": "Present", "cost_code_item": "A.01"},
				]
			),
		)
		frappe.get_doc("Field Attendance", res["name"]).submit()
		fields = ["employee", *BLANK]
		regs = {
			r.employee: {f: r[f] for f in BLANK}
			for r in frappe.get_all(
				"Labour Attendance Register", filters={"field_attendance": res["name"]}, fields=fields
			)
		}
		self.assertEqual(regs[fx.worker], BLANK)
		self.assertEqual(
			regs[fx.worker_b],
			{
				"cost_code_type": "Item",
				"cost_code_group": "A",
				"cost_code_item": "A.01",
				"cost_code_label": f"A.01 · {LONG_DESC[:50]}",
			},
		)
		ot = frappe.get_all(
			"Overtime Attendance Register", filters={"field_attendance": res["name"]}, fields=list(BLANK)
		)
		self.assertEqual(ot, [BLANK])

	def test_labour_rows_gate_on_codes_and_fall_back_to_the_sheet(self):
		from buildsuite_core.utils.labour_cost import labour_cost_rows

		project = self._project()
		header = {
			"cost_code_type": "Group",
			"cost_code_group": "B",
			"cost_code_item": "",
			"cost_code_label": "B · Joinery",
		}
		fa = _raw(self, "Field Attendance", project=project, date=nowdate(), status="Present", **header)
		cases = {
			"own-item": (
				{
					"cost_code_type": "Item",
					"cost_code_group": "A",
					"cost_code_item": "A.01",
					"cost_code_label": "x",
				},
				{"type": "item", "group_code": "A", "item_code": "A.01", "label": "x"},
			),
			# Group/item gate, not label: a label alone falls back to the sheet's code.
			"label-only": ({**BLANK, "cost_code_label": "stray", "cost_code_type": "Item"}, "header"),
			"blank": (BLANK, "header"),
			# Codes without a label or a type are still coded; the type reads "".
			"item-no-label": (
				{**BLANK, "cost_code_item": "A.02"},
				{"type": "", "group_code": "", "item_code": "A.02", "label": ""},
			),
		}
		names = {}
		for key, (code, _expected) in cases.items():
			names[key] = _raw(
				self,
				"Labour Attendance Register",
				project=project,
				employee=f"EMP-{key}",
				employee_name=key,
				attendance_date=nowdate(),
				status="Present",
				regular_hours=8,
				full_day_hours=8,
				daily_wage_calculated=100,
				source="Attendance",
				field_attendance=fa,
				**code,
			)
		uncoded_fa = _raw(
			self, "Field Attendance", project=project, date=nowdate(), status="Present", **BLANK
		)
		lone = _raw(
			self,
			"Overtime Attendance Register",
			project=project,
			employee="EMP-lone",
			overtime_date=nowdate(),
			overtime_hours=1,
			overtime_wage_calculated=10,
			source="Attendance",
			field_attendance=uncoded_fa,
			**BLANK,
		)
		got = {r["name"]: r["cost_code"] for r in labour_cost_rows({"project": project})}
		from_header = {"type": "group", "group_code": "B", "item_code": None, "label": "B · Joinery"}
		for key, (_code, expected) in cases.items():
			with self.subTest(key=key):
				self.assertEqual(got[names[key]], from_header if expected == "header" else expected)
		self.assertIsNone(got[lone])


# ---------------------------------------------------------------------------------------------
# Group B: the project's valid codes and the approved-estimate checks
# ---------------------------------------------------------------------------------------------


class TestCharacteriseProjectCodes(_CostFixtures):
	def test_codes_shape_order_and_labels(self):
		from buildsuite_core.api.subcontract import get_project_cost_codes, project_cost_codes

		project = self._estimated_project()
		expected = [
			{"type": "Group", "group_code": "A", "item_code": "", "label": "A · Civil"},
			{"type": "Group", "group_code": "B", "item_code": "", "label": "B · Joinery"},
			{"type": "Item", "group_code": "A", "item_code": "A.01", "label": f"A.01 · {LONG_DESC[:50]}"},
			{"type": "Item", "group_code": "A", "item_code": "A.02", "label": "A.02 · Backfill"},
			{"type": "Item", "group_code": "B", "item_code": "B.01", "label": "B.01 · Wardrobes"},
		]
		self.assertEqual(project_cost_codes(project), expected)
		self.assertEqual(get_project_cost_codes(project), expected)
		self.assertEqual(get_project_cost_codes(""), [])
		self.assertEqual(project_cost_codes(None), [])

	def test_only_approved_boqs_and_every_approved_one(self):
		from buildsuite_core.api.subcontract import project_cost_codes

		project = self._project()
		self._boq(project, approve=False)
		self.assertEqual(project_cost_codes(project), [])  # a draft is not an estimate

		first = self._boq(project, groups=(("A", "Civil", (("A.01", "One", 1, 1),)),))
		second = self._boq(project, groups=(("A", "Civil", (("A.01", "One", 1, 1),)),))
		self.assertEqual(frappe.db.get_value("BOQ", first, "status"), "Superseded")
		frappe.db.set_value("BOQ", first, "status", "Approved")  # two Approved: both are read
		self.assertEqual(frappe.db.get_value("BOQ", second, "status"), "Approved")
		codes = project_cost_codes(project)
		self.assertEqual(
			[(c["type"], c["group_code"], c["item_code"]) for c in codes],
			[("Group", "A", ""), ("Group", "A", ""), ("Item", "A", "A.01"), ("Item", "A", "A.01")],
		)


def _worker(case, wage=800, overtime=50, trade=None):
	from buildsuite_core.api.field_employee import ensure_labour_employment_type

	if not trade:
		trade = f"Trade {frappe.generate_hash(length=6)}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": trade}).insert(ignore_permissions=True)
	return (
		frappe.get_doc(
			{
				"doctype": "Employee",
				"naming_series": "HR-EMP-",
				"first_name": f"CHR {frappe.generate_hash(length=4)}",
				"gender": "Male",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
				"status": "Active",
				"company": case.company,
				"is_labour": 1,
				"employment_type": ensure_labour_employment_type(),
				"custom_trade": trade,
				"custom_wage": wage,
				"custom_wage_for_overtime": overtime,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


class _FieldAttendanceFixture:
	def __init__(self, case):
		self.project = case._estimated_project()
		self.worker = _worker(case, 900)
		self.worker_b = _worker(case, 1100)
		self.day = nowdate()


def _raw(case, doctype, docstatus=1, children=None, **values):
	"""Write a document straight to the table (no controller), with the given docstatus: for
	pinning a reader's behaviour on exact stored values."""
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.name = f"CHR-{frappe.generate_hash(length=10)}"
	doc.docstatus = docstatus
	for fieldname, rows in (children or {}).items():
		for row in rows:
			doc.append(fieldname, row)
	doc.set_user_and_timestamp()
	doc.db_insert()
	for child in doc.get_all_children():
		child.name = f"CHR-{frappe.generate_hash(length=10)}"
		child.docstatus = docstatus
		child.db_insert()
	return doc.name


class TestCharacteriseTimesheetCheck(_CostFixtures):
	def setUp(self):
		super().setUp()
		self.project = self._estimated_project()
		self.other = self._estimated_project()
		self.worker = _worker(self)

	def _save(self, rows, **kw):
		from buildsuite_core.api import timesheet as ts_api

		return ts_api.save_timesheet(
			employee=self.worker, date=nowdate(), time_logs=frappe.as_json(rows), **kw
		)

	def _stored(self, name):
		return frappe.get_all(
			"Timesheet Detail",
			filters={"parent": name},
			fields=["custom_" + f for f in BLANK],
			order_by="idx",
		)

	def test_valid_codes_are_rewritten_from_the_estimate(self):
		ts = self._save(
			[
				# a wrong group with a valid item: the group is corrected, never refused
				{
					"project": self.project,
					"hours": 1,
					"cost_code": {**PICK_ITEM, "group_code": "Z", "label": "mine"},
				},
				# a Title-case type: the converter stores Group, the check re-derives Item
				{"project": self.project, "hours": 1, "cost_code": {**PICK_TITLE_ITEM, "item_code": "A.02"}},
				{"project": self.project, "hours": 1, "cost_code": {"type": "group", "group_code": "B"}},
			]
		)
		self.assertEqual(
			self._stored(ts["name"]),
			[
				{
					"custom_cost_code_type": "Item",
					"custom_cost_code_group": "A",
					"custom_cost_code_item": "A.01",
					"custom_cost_code_label": f"A.01 · {LONG_DESC[:50]}",
				},
				{
					"custom_cost_code_type": "Item",
					"custom_cost_code_group": "A",
					"custom_cost_code_item": "A.02",
					"custom_cost_code_label": "A.02 · Backfill",
				},
				{
					"custom_cost_code_type": "Group",
					"custom_cost_code_group": "B",
					"custom_cost_code_item": "",
					"custom_cost_code_label": "B · Joinery",
				},
			],
		)

	def test_a_code_from_another_project_is_refused_with_the_row_and_project(self):
		other_only = self._project()
		self._boq(other_only, groups=(("Q", "Other", (("Q.01", "Theirs", 1, 1),)),))
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save(
				[
					{"project": self.project, "hours": 1},
					{
						"project": self.project,
						"hours": 1,
						"cost_code": {"type": "item", "group_code": "Q", "item_code": "Q.01"},
					},
				]
			)
		self.assertEqual(
			str(ctx.exception), f"Row 2: cost code Q.01 is not on the estimate of {self.project}."
		)

		# A group-coded row names its group in the message.
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save(
				[{"project": self.project, "hours": 1, "cost_code": {"type": "group", "group_code": "Q"}}]
			)
		self.assertEqual(str(ctx.exception), f"Row 1: cost code Q is not on the estimate of {self.project}.")

	def test_a_coded_row_with_no_project_is_refused(self):
		from buildsuite_core.api.timesheet import _ensure_activity_type

		doc = frappe.get_doc(
			{
				"doctype": "Timesheet",
				"employee": self.worker,
				"time_logs": [
					{
						"activity_type": _ensure_activity_type(),
						"from_time": f"{nowdate()} 00:00:00",
						"hours": 1,
						"custom_cost_code_group": "A",
					}
				],
			}
		)
		with self.assertRaises(frappe.ValidationError) as ctx:
			doc.insert(ignore_permissions=True)
		self.assertEqual(str(ctx.exception), "Row 1: pick the project before a cost code.")

	def test_a_row_moved_to_another_project_loses_its_code_without_a_check(self):
		ts = self._save(
			[
				{"project": self.project, "hours": 1, "cost_code": PICK_ITEM},
				{"project": self.project, "hours": 1, "cost_code": PICK_GROUP},
			]
		)
		doc = frappe.get_doc("Timesheet", ts["name"])
		doc.time_logs[0].project = self.other
		# A code that is on no estimate rides along with the move and is dropped, not refused.
		doc.time_logs[0].custom_cost_code_item = "NOWHERE"
		doc.save(ignore_permissions=True)
		stored = self._stored(ts["name"])
		self.assertEqual(stored[0], _prefixed(BLANK, "custom_"))
		self.assertEqual(stored[1]["custom_cost_code_group"], "A")

	def test_submit_does_not_check_again(self):
		ts = self._save([{"project": self.project, "hours": 1, "cost_code": PICK_ITEM}])
		frappe.db.set_value("BOQ", {"project": self.project}, "status", "Draft")
		doc = frappe.get_doc("Timesheet", ts["name"])
		doc.submit()
		self.assertEqual(doc.time_logs[0].custom_cost_code_item, "A.01")

	def test_uncoded_rows_keep_a_stray_type_or_label(self):
		ts = self._save([{"project": self.project, "hours": 1, "cost_code": PICK_LABEL_ONLY}])
		self.assertEqual(
			self._stored(ts["name"])[0],
			{
				"custom_cost_code_type": "Group",
				"custom_cost_code_group": "",
				"custom_cost_code_item": "",
				"custom_cost_code_label": "only a label",
			},
		)


class TestCharacteriseMachineryUsageCheck(_CostFixtures):
	def setUp(self):
		super().setUp()
		self.project = self._estimated_project()
		mtype = frappe.get_doc(
			{"doctype": "Machinery Type", "type_name": f"CHR Type {frappe.generate_hash(length=5)}"}
		).insert(ignore_permissions=True)
		self.machine = (
			frappe.get_doc(
				{
					"doctype": "Machinery",
					"machinery_name": f"CHR Machine {frappe.generate_hash(length=5)}",
					"machinery_type": mtype.name,
					"company": self.company,
					"rate": 100,
					"rate_unit": "Day",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _usage(self, **kw):
		return frappe.get_doc(
			{
				"doctype": "Machinery Usage",
				"machine": self.machine,
				"project": self.project,
				"date": nowdate(),
				"quantity": 1,
				"unit": "Days",
				**kw,
			}
		).insert(ignore_permissions=True)

	def _code(self, doc):
		return {f: doc.get(f) for f in BLANK}

	def test_valid_codes_are_rewritten_from_the_estimate(self):
		doc = self._usage(
			cost_code_type="Group", cost_code_group="Z", cost_code_item="A.01", cost_code_label="mine"
		)
		self.assertEqual(
			self._code(doc),
			{
				"cost_code_type": "Item",
				"cost_code_group": "A",
				"cost_code_item": "A.01",
				"cost_code_label": f"A.01 · {LONG_DESC[:50]}",
			},
		)
		doc = self._usage(cost_code_type="Item", cost_code_group="B", cost_code_label="x")
		self.assertEqual(
			self._code(doc),
			{
				"cost_code_type": "Group",
				"cost_code_group": "B",
				"cost_code_item": "",
				"cost_code_label": "B · Joinery",
			},
		)

	def test_messages(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._usage(cost_code_item="Q.01")
		self.assertEqual(
			str(ctx.exception), f"Cost code Q.01 is not in the approved estimate of project {self.project}."
		)
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._usage(project=None, cost_code_group="A")
		self.assertEqual(str(ctx.exception), "Select a project before choosing a cost code.")

	def test_uncoded_log_is_blanked_and_told(self):
		frappe.clear_messages()
		doc = self._usage(cost_code_type="Item", cost_code_label="stray")
		self.assertEqual(self._code(doc), BLANK)
		self.assertIn(
			"This log has no cost code, so its cost is not posted to the BOQ Actual.",
			[(json.loads(m) if isinstance(m, str) else m).get("message") for m in frappe.message_log],
		)
		frappe.clear_messages()
		self._usage(project=None)
		self.assertEqual(frappe.message_log, [])

	def test_project_change_clears_only_when_the_code_is_unchanged(self):
		other = self._estimated_project()
		doc = self._usage(cost_code_group="A")
		doc.project = other
		doc.save(ignore_permissions=True)
		self.assertEqual(self._code(doc), BLANK)

		doc = self._usage(cost_code_group="A")
		doc.project = other
		doc.cost_code_group = "B"
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.cost_code_group, "B")
		self.assertEqual(doc.cost_code_label, "B · Joinery")

		# The new code is checked against the new project.
		third = self._project()
		doc.project = third
		doc.cost_code_group = "A"
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)

	def test_submit_checks_again(self):
		doc = self._usage(cost_code_item="A.01")
		frappe.db.set_value("BOQ", {"project": self.project}, "status", "Draft")
		with self.assertRaisesRegex(frappe.ValidationError, "not in the approved estimate"):
			doc.submit()


class TestCharacteriseFieldAttendanceCheck(_CostFixtures):
	def setUp(self):
		super().setUp()
		self.fx = _FieldAttendanceFixture(self)

	def _save(self, rows, name=None, project=None, **header):
		from buildsuite_core.api.field_attendance import save_field_attendance

		return save_field_attendance(
			name=name,
			project=project or self.fx.project,
			date=self.fx.day,
			status="Present",
			employee_list=frappe.as_json(rows),
			**header,
		)

	def _row(self, employee=None, **code):
		return {"employee": employee or self.fx.worker, "status": "Present", **code}

	def test_header_and_rows_are_rewritten_from_the_estimate(self):
		res = self._save(
			[self._row(cost_code_group="Z", cost_code_item="A.02", cost_code_type="Group")],
			cost_code_type="Item",
			cost_code_group="B",
			cost_code_item="",
			cost_code_label="mine",
		)
		self.assertEqual(
			{f: res[f] for f in BLANK},
			{
				"cost_code_type": "Group",
				"cost_code_group": "B",
				"cost_code_item": "",
				"cost_code_label": "B · Joinery",
			},
		)
		self.assertEqual(
			{f: res["employee_list"][0][f] for f in BLANK},
			{
				"cost_code_type": "Item",
				"cost_code_group": "A",
				"cost_code_item": "A.02",
				"cost_code_label": "A.02 · Backfill",
			},
		)

	def test_messages_name_the_row_or_the_header(self):
		other = self._project()
		self._boq(other, groups=(("Q", "Other", (("Q.01", "Theirs", 1, 1),)),))
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save([self._row(), self._row(self.fx.worker_b, cost_code_item="Q.01")])
		self.assertEqual(
			str(ctx.exception), "Row 2: cost code Q.01 is not in the approved estimate of this project."
		)
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save([self._row()], cost_code_group="Q")
		self.assertEqual(
			str(ctx.exception), "Header: cost code Q is not in the approved estimate of this project."
		)

	def test_stray_type_or_label_is_cleared_only_when_something_is_coded(self):
		stray = {"cost_code_type": "Item", "cost_code_label": "stray"}
		res = self._save([self._row(**stray)], **stray)
		self.assertEqual(res["employee_list"][0]["cost_code_label"], "stray")
		self.assertEqual(res["cost_code_label"], "stray")

		res = self._save([self._row(**stray), self._row(self.fx.worker_b, cost_code_group="A")], **stray)
		self.assertEqual({f: res["employee_list"][0][f] for f in BLANK}, BLANK)
		self.assertEqual(res["cost_code_label"], "stray")  # an uncoded header is not in `coded`

	def test_project_change_clears_everything_even_new_codes(self):
		res = self._save([self._row(cost_code_group="A")], cost_code_group="A")
		other = self._estimated_project()
		res = self._save(
			[self._row(cost_code_group="B")], name=res["name"], project=other, cost_code_group="B"
		)
		self.assertEqual({f: res[f] for f in BLANK}, BLANK)
		self.assertEqual({f: res["employee_list"][0][f] for f in BLANK}, BLANK)

	def test_submit_checks_again(self):
		res = self._save([self._row(cost_code_group="A")])
		frappe.db.set_value("BOQ", {"project": self.fx.project}, "status", "Draft")
		with self.assertRaisesRegex(frappe.ValidationError, "not in the approved estimate"):
			frappe.get_doc("Field Attendance", res["name"]).submit()


# ---------------------------------------------------------------------------------------------
# Group C: approved-BOQ lookups
# ---------------------------------------------------------------------------------------------


class TestCharacteriseApprovedBoq(_CostFixtures):
	ONE = (("A", "Civil", (("A.01", "One", 1, 100),)),)
	TWO = (("A", "Civil", (("A.01", "One", 2, 100),)),)

	def test_review_amount_no_boq_draft_only_and_highest_revision(self):
		from buildsuite_core.api.review import _approved_boq_amount

		self.assertIsNone(_approved_boq_amount(None))
		self.assertIsNone(_approved_boq_amount(""))
		project = self._project()
		self.assertIsNone(_approved_boq_amount(project))
		self._boq(project, approve=False, groups=self.ONE)
		self.assertIsNone(_approved_boq_amount(project))

		# Two Approved: the highest revision wins, whatever the creation order.
		high = self._boq(project, groups=self.TWO, revision=5)
		low = self._boq(project, groups=self.ONE, revision=2)
		frappe.db.set_value("BOQ", high, "status", "Approved")
		self.assertEqual(frappe.db.get_value("BOQ", low, "status"), "Approved")
		self.assertEqual(_approved_boq_amount(project), 200)
		self.assertEqual(frappe.db.get_value("BOQ", low, "planned_amount"), 100)

	def test_cost_report_reads_every_approved_boq_and_names_the_newest(self):
		from buildsuite_core.api.cost_report import cost_vs_budget_by_cost_code

		project = self._project()
		self.assertEqual(cost_vs_budget_by_cost_code(project), {"project": project, "boq": None, "rows": []})
		self._boq(project, approve=False, groups=self.ONE)
		self.assertEqual(cost_vs_budget_by_cost_code(project)["boq"], None)

		older = self._boq(project, groups=self.TWO, revision=9)
		newer = self._boq(project, groups=self.ONE, revision=1)
		frappe.db.set_value("BOQ", older, "status", "Approved")
		frappe.db.set_value("BOQ", older, "creation", add_days(nowdate(), -3))
		res = cost_vs_budget_by_cost_code(project)
		self.assertEqual(res["boq"], newer)  # newest by creation, not the highest revision
		self.assertEqual([(r["code"], r["planned"]) for r in res["rows"]], [("A", 300)])  # summed


# ---------------------------------------------------------------------------------------------
# The legacy import matcher (left as is): pinned so the estimate move does not change it.
# ---------------------------------------------------------------------------------------------


class TestCharacteriseImportMatcher(_CostFixtures):
	def test_find_cost_code(self):
		from buildsuite_core.api.subcontract import project_cost_codes
		from buildsuite_core.api.timesheet import find_cost_code

		codes = project_cost_codes(self._estimated_project())
		self.assertIsNone(find_cost_code("", codes))
		self.assertFalse(find_cost_code("Q.01", codes))
		self.assertEqual(
			find_cost_code(" a.02 · anything", codes),
			{"type": "item", "group_code": "A", "item_code": "A.02", "label": "A.02 · Backfill"},
		)
		self.assertEqual(
			find_cost_code("b", codes),
			{"type": "group", "group_code": "B", "item_code": None, "label": "B · Joinery"},
		)
