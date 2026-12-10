# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material consumption (api.material_consumption), as BuildSuite Field and the desktop use it:

- saving makes a draft, never a posted entry; posting is the action bar's step;
- the posting date can be chosen (today or earlier) and is kept; a future one is refused;
- a quantity in a "Must be Whole Number" UOM cannot be a fraction (ERPNext checks it on save);
- the Field list searches by id and item, and filters by state, on the server;
- an entry on a project under another company stays in the lists when company awareness is on;
- an entry with a site's own Stock Entry Type (purpose Material Issue) lists and opens."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from buildsuite_core.api.material_consumption import (
	get_material_consumption,
	get_site_stock,
	list_material_consumption,
	save_material_consumption,
)
from buildsuite_core.api.stock_entry import list_stock_entries
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.stock_entry import get_warehouse_from_project


class TestMaterialConsumption(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._project(self.company)
		self.cement = self._item("Cement", "Nos")

	def _project(self, company):
		h = frappe.generate_hash(length=6)
		name = (
			frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": f"UAT MC {h}",
					"custom_project_id": f"UAT-MC-{h}",
					"project_status": "Ongoing",
					"company": company,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		if not get_warehouse_from_project(name):
			self.skipTest("the test project has no store")
		return name

	def _item(self, label, uom):
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"UAT-MC-{label}-{self._n}",
					"item_name": f"UAT {label} {self._n}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": uom,
					"is_stock_item": 1,
					"valuation_rate": 10,  # a draft issue is valued at save
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _issue(self, project=None, item=None, qty=1, **kw):
		return save_material_consumption(
			project=project or self.project,
			items=frappe.as_json([{"item_code": item or self.cement, "qty": qty}]),
			**kw,
		)

	# --- saving makes a draft -----------------------------------------------------------
	def test_saving_makes_a_draft(self):
		frappe.set_user(self._make_user("Site Engineer"))
		res = self._issue()
		self.assertEqual(res["docstatus"], 0)
		self.assertEqual(frappe.db.get_value("Stock Entry", res["name"], "docstatus"), 0)
		# Editing it keeps it a draft and updates the same entry.
		again = self._issue(qty=3, name=res["name"])
		self.assertEqual((again["name"], again["docstatus"]), (res["name"], 0))
		self.assertEqual(again["items"][0]["qty"], 3)

	# --- posting date -----------------------------------------------------------------
	def test_a_back_date_is_kept(self):
		back = add_days(nowdate(), -3)
		res = self._issue(posting_date=back)
		self.assertEqual(getdate(res["posting_date"]), getdate(back))
		self.assertEqual(res["set_posting_time"], 1)
		# An edit that sends no date keeps the chosen one (ERPNext would reset it to today otherwise).
		again = self._issue(qty=2, name=res["name"])
		self.assertEqual(getdate(again["posting_date"]), getdate(back))

	def test_without_a_date_it_is_today(self):
		res = self._issue()
		self.assertEqual(getdate(res["posting_date"]), getdate(nowdate()))

	def test_a_future_or_bad_date_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._issue(posting_date=add_days(nowdate(), 1))
		with self.assertRaises(frappe.ValidationError):
			self._issue(posting_date="not a date")

	# --- whole-number UOM --------------------------------------------------------------
	def test_a_whole_number_uom_refuses_a_fraction(self):
		self.assertTrue(frappe.db.get_value("UOM", "Nos", "must_be_whole_number"))
		with self.assertRaises(frappe.ValidationError):
			self._issue(qty=1.5)
		res = self._issue(qty=2)
		self.assertTrue(res["items"][0]["whole_number"])

	def test_a_fractional_uom_takes_a_fraction(self):
		if not frappe.db.exists("UOM", {"name": "Kg", "must_be_whole_number": 0}):
			self.skipTest("needs a fractional UOM")
		sand = self._item("Sand", "Kg")
		res = self._issue(item=sand, qty=1.5)
		self.assertEqual(res["items"][0]["qty"], 1.5)
		self.assertFalse(res["items"][0]["whole_number"])

	def test_site_stock_carries_the_whole_number_rule(self):
		store = get_warehouse_from_project(self.project)
		frappe.get_doc(
			{
				"doctype": "Bin",
				"item_code": self.cement,
				"warehouse": store,
				"actual_qty": 5,
				"stock_uom": "Nos",
			}
		).insert(ignore_permissions=True)
		rows = {r.item_code: r for r in get_site_stock(self.project)["rows"]}
		self.assertTrue(rows[self.cement].whole_number)

	# --- the Field list: search and state, on the server ------------------------------
	def test_the_list_searches_by_id_and_item_and_filters_by_state(self):
		sand = self._item("Sand", "Nos")
		with_cement = self._issue()["name"]
		with_sand = self._issue(item=sand)["name"]

		def names(**kw):
			return {r.name for r in list_material_consumption(project=self.project, **kw)["rows"]}

		self.assertEqual(names(), {with_cement, with_sand})
		self.assertEqual(names(search=f"Sand {self._n}"), {with_sand})
		self.assertEqual(names(search=sand), {with_sand})
		self.assertEqual(names(search=with_cement), {with_cement})
		self.assertEqual(names(search="no-such-thing-xyz"), set())
		self.assertEqual(names(status="Draft"), {with_cement, with_sand})
		self.assertEqual(names(status="Submitted"), set())
		self.assertEqual(names(status="Cancelled"), set())
		total = list_material_consumption(project=self.project, search=sand)["total_count"]
		self.assertEqual(total, 1)

	# --- bug A: a project under another company, with company awareness on -------------
	def _second_company(self):
		for name in ("XCorp", "XCorp (Demo)", "Parent Group Company India", "_Test Company"):
			if name != self.company and frappe.db.exists("Company", name):
				return name
		self.skipTest("needs a second company")

	def test_an_entry_on_another_companys_project_stays_listed(self):
		other = self._project(self._second_company())
		res = self._issue(project=other)
		self.assertNotEqual(res["company"], self.company)
		frappe.db.set_single_value("BuildSuite Core Settings", "multi_company_enabled", 1)

		field = list_material_consumption(project=other)
		self.assertIn(res["name"], [r.name for r in field["rows"]])
		desk = list_stock_entries(project=other, purpose="Material Issue")
		self.assertIn(res["name"], [r.name for r in desk["rows"]])
		# The whole list still follows the working company.
		self.assertNotIn(res["name"], [r.name for r in list_stock_entries()["rows"]])

	# --- bug B: a site's own Stock Entry Type with the Material Issue purpose ------------
	def test_a_custom_issue_type_lists_and_opens(self):
		site_issue = f"Site Issue {self._n}"
		frappe.get_doc(
			{"doctype": "Stock Entry Type", "name": site_issue, "purpose": "Material Issue"}
		).insert(ignore_permissions=True)
		store = get_warehouse_from_project(self.project)
		entry = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": site_issue,
				"company": self.company,
				"project": self.project,
				"from_warehouse": store,
				"items": [{"item_code": self.cement, "qty": 1, "s_warehouse": store}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(entry.purpose, "Material Issue")

		self.assertIn(entry.name, [r.name for r in list_material_consumption(project=self.project)["rows"]])
		opened = get_material_consumption(entry.name)
		self.assertEqual((opened["name"], opened["stock_entry_type"]), (entry.name, site_issue))
		# Editing it keeps its type.
		edited = self._issue(qty=2, name=entry.name)
		self.assertEqual(edited["stock_entry_type"], site_issue)

	def test_a_transfer_is_not_a_material_issue(self):
		store = get_warehouse_from_project(self.project)
		target = frappe.get_all("Warehouse", filters={"company": self.company, "is_group": 0}, pluck="name")
		target = next((w for w in target if w != store), None)
		if not target:
			self.skipTest("needs a second warehouse")
		entry = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Transfer",
				"company": self.company,
				"project": self.project,
				"from_warehouse": store,
				"to_warehouse": target,
				"items": [{"item_code": self.cement, "qty": 1, "s_warehouse": store, "t_warehouse": target}],
			}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			get_material_consumption(entry.name)
