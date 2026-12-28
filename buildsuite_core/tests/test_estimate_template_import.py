# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Estimate templates that are measured (prototype S533): Fixed, by Size and repeating Units, the
quantities at another size, a typical floor imported many times, the names and codes the copies get,
a new BOQ from a template, and who may do it."""

import frappe

from buildsuite_core.api import boq as api
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils import estimate_template as rules


class TestEstimateTemplateImport(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.boq = frappe.get_doc({"doctype": "BOQ", "project": self.project, "title": "Tower"}).insert().name
		self.mason = self._make_rate_master(rate=100, uom="Kg")
		self.door = self._make_rate_master(rate=5000, uom="Nos")

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _template(self, rows=None, **values):
		return frappe.get_doc(
			{
				"doctype": "Estimate Template",
				"template_code": f"TPL-{frappe.generate_hash(length=8)}",
				"template_name": "Typical",
				"rows": rows
				or [
					self._row("Structure", self.mason, 1000),
					self._row("Doors", self.door, 8),
					self._row("Doors", self.door, 1, scales=0, description="Main door"),
				],
				**values,
			}
		).insert(ignore_permissions=True)

	def _row(self, group, resource, qty, scales=1, description=None):
		return {
			"group_name": group,
			"line_type": "Resource",
			"resource": resource.name,
			"placeholder_qty": qty,
			"scales": scales,
			"description": description,
		}

	def _house(self):
		return self._template(measure_by="Size", base_size=2000, size_uom="sq ft")

	def _floor(self, **values):
		return self._template(measure_by="Unit", repeat_unit="Floor", **values)

	def _groups(self, boq=None):
		return frappe.get_all(
			"BOQ Group",
			filters={"boq": boq or self.boq},
			fields=["code", "group_name"],
			order_by="idx_order",
		)

	# --- the measure ---------------------------------------------------------------------------
	def test_a_template_is_fixed_until_told_otherwise(self):
		tpl = self._template(base_size=500, size_uom="sq ft", repeat_unit="Floor")
		self.assertEqual((tpl.measure_by, tpl.base_size, tpl.size_uom, tpl.repeat_unit), ("Fixed", 0, "", ""))

	def test_a_measure_needs_its_fields(self):
		for values in (
			{"measure_by": "Size", "size_uom": "sq ft"},
			{"measure_by": "Size", "base_size": 2000},
			{"measure_by": "Unit"},
			{"measure_by": "Unit", "repeat_unit": "Floor", "base_size": 800},
		):
			with self.subTest(values=values):
				self.assertRaises(frappe.ValidationError, self._template, **values)

	# --- the plan ------------------------------------------------------------------------------
	def test_quantities_grow_with_the_size(self):
		plan = api.estimate_template_preview(self._house().name, {"size": 2600})
		lines = [line for g in plan["groups"] for line in g["lines"]]
		# 1.3 x 8 doors is 11 whole doors; the main door stays one.
		self.assertEqual([line["qty"] for line in lines], [1300, 11, 1])
		self.assertEqual(plan["total"], 1300 * 100 + 12 * 5000)
		self.assertEqual(plan["per_size"], plan["total"] / 2600)
		self.assertTrue(api.estimate_template_preview(self._house().name, {"size": 0})["issue"])

	def test_the_rate_is_the_current_one(self):
		tpl = self._template()
		self.mason.reload()
		self.mason.current_rate = 150
		self.mason.save(ignore_permissions=True)
		plan = api.estimate_template_preview(tpl.name)
		self.assertEqual(plan["groups"][0]["lines"][0]["amount"], 150000)

	def test_copies_are_checked(self):
		floor = self._floor().name
		for options in (
			{"from_no": 5, "to_no": 3},
			{"from_no": 1.5, "to_no": 3},
			{"from_no": 1, "to_no": 101},
			{"unit_name": " "},
		):
			with self.subTest(options=options):
				self.assertTrue(api.estimate_template_preview(floor, options)["issue"])
				self.assertRaises(frappe.ValidationError, api.import_template, self.boq, floor, options)
		one = api.estimate_template_preview(floor, {"unit_name": "Roof", "from_no": "", "to_no": ""})
		self.assertEqual([g["name"] for g in one["groups"]], ["Roof"])

	# --- the import ----------------------------------------------------------------------------
	def test_a_floor_many_times_each_on_its_own(self):
		floor = self._floor(base_size=8000, size_uom="sq ft").name
		options = {"name": "Tower A", "from_no": 3, "to_no": 30}
		plan = api.estimate_template_preview(floor, options, self.boq)
		res = api.import_template(self.boq, floor, frappe.as_json(options))
		self.assertEqual((res["groups"], res["seeded"], plan["lines"]), (28, 84, 84))
		groups = self._groups()
		self.assertEqual(
			(groups[0].group_name, groups[-1].group_name), ("Tower A · Floor 3", "Tower A · Floor 30")
		)
		self.assertEqual([groups[25].code, groups[26].code, groups[27].code], ["Z", "AA", "AB"])
		self.assertAlmostEqual(frappe.db.get_value("BOQ", self.boq, "planned_amount"), plan["total"])
		api.approve_boq(self.boq)  # every group and line has a code of its own

	def test_floors_combined_into_one_set(self):
		res = api.import_template(
			self.boq, self._floor().name, {"from_no": 1, "to_no": 10, "mode": "combined"}
		)
		self.assertEqual((res["groups"], res["seeded"]), (2, 3))
		self.assertEqual(
			[g.group_name for g in self._groups()], ["Floor 1 to 10 · Structure", "Floor 1 to 10 · Doors"]
		)
		self.assertEqual(
			frappe.db.get_value("BOQ Item", {"boq": self.boq, "description": "Main door"}, "planned_qty"), 10
		)

	def test_the_same_name_twice_is_refused(self):
		floor = self._floor().name
		api.import_template(self.boq, floor, {"from_no": 1, "to_no": 2})
		self.assertRaises(
			frappe.ValidationError, api.import_template, self.boq, floor, {"from_no": 2, "to_no": 3}
		)
		self.assertEqual(len(self._groups()), 2)

	def test_a_fixed_package_twice_joins_its_groups(self):
		tpl = self._template().name
		api.import_template(self.boq, tpl)
		self.assertTrue(api.estimate_template_preview(tpl, boq=self.boq)["note"])
		api.import_template(self.boq, tpl)
		self.assertEqual(len(self._groups()), 2)
		codes = frappe.get_all("BOQ Item", filters={"boq": self.boq}, pluck="code")
		self.assertEqual((len(codes), len(set(codes))), (6, 6))

	def test_group_codes_after_z(self):
		self.assertEqual(rules.next_group_code([]), "A")
		self.assertEqual(rules.next_group_code([chr(65 + i) for i in range(26)]), "AA")
		self.assertEqual(rules.next_group_code(["a", "C"]), "B")

	# --- a new BOQ -----------------------------------------------------------------------------
	def test_a_new_boq_from_a_template(self):
		res = api.create_boq_from_template(self._house().name, {"size": 4000}, title="Villa for Nair")
		doc = frappe.get_doc("BOQ", res["boq"])
		self.assertEqual((doc.title, doc.status, doc.project), ("Villa for Nair", "Draft", None))
		self.assertEqual(doc.planned_amount, 2000 * 100 + 17 * 5000)

	def test_a_template_that_cannot_be_imported_leaves_no_boq(self):
		before = frappe.db.count("BOQ")
		self.assertRaises(
			frappe.ValidationError, api.create_boq_from_template, self._house().name, {"size": 0}, title="X"
		)
		self.assertEqual(frappe.db.count("BOQ"), before)

	# --- who -----------------------------------------------------------------------------------
	def test_who_may_start_a_boq_from_a_template(self):
		tpl = self._house().name
		frappe.set_user(self._make_user("Estimator"))
		boq = api.create_boq_from_template(tpl, title="By the estimator")["boq"]
		self.assertEqual(api.import_template(boq, tpl, {"name": "Block B"})["seeded"], 3)
		for persona in ("Site Engineer", "Accountant", "Director / Owner"):
			frappe.set_user("Administrator")
			frappe.set_user(self._make_user(persona))
			with self.subTest(persona=persona):
				self.assertRaises(frappe.PermissionError, api.create_boq_from_template, tpl, title="No")
				self.assertRaises(frappe.PermissionError, api.import_template, boq, tpl)
