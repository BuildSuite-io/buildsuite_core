# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Field app's Attendance and Subcontractors screens (api.field_attendance_app), as the
personas who use them:

- a site engineer gets the project's sheets with their counts, the roster, the last sheet before
  today; a quantity surveyor (no Field Attendance) is refused;
- the worker search puts the project's roster first and is bounded;
- the subcontractors of the day are the ones the project home's tile counts, with today's
  submitted headcount; someone who may only read headcounts is refused."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.field import get_project
from buildsuite_core.api.field_attendance import save_field_attendance, submit_field_attendance
from buildsuite_core.api.field_attendance_app import (
	get_attendance_context,
	get_subcontractor_day,
	search_workers,
)
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.subcon_manpower import ENTRY


class _FieldBase(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.today = nowdate()
		self.project = self._make_project(company=self.company).name

	def _engineer(self):
		user = self._make_user("Site Engineer")
		doc = frappe.get_doc("Project", self.project)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)
		return user

	def _worker(self, name, projects=()):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"{name} {frappe.generate_hash(length=4)}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_wage": 900,
					"custom_wage_for_overtime": 50,
					"custom_project_assigned": [{"project": p} for p in projects],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)


class TestFieldAttendanceApp(_FieldBase):
	def _sheet(self, date, rows, submit=False):
		res = save_field_attendance(
			project=self.project,
			date=date,
			status="Present",
			employee_list=frappe.as_json(rows),
		)
		if submit:
			submit_field_attendance(res["name"])
		return res["name"]

	def test_a_site_engineer_gets_the_sheets_roster_and_last_day(self):
		on_roster = self._worker("Rostered", [self.project])
		other = self._worker("Other")
		yesterday = self._sheet(
			add_days(self.today, -1),
			[
				{"employee": on_roster, "status": "Present", "overtime_hours": 2},
				{"employee": other, "status": "Absent"},
			],
		)
		frappe.set_user(self._engineer())
		ctx = get_attendance_context(self.project)

		self.assertEqual(ctx["today"], self.today)
		sheet = next(s for s in ctx["sheets"] if s["name"] == yesterday)
		self.assertEqual((sheet["present"], sheet["absent"], sheet["overtime_hours"]), (1, 1, 2))
		self.assertEqual([w["employee"] for w in ctx["roster"]], [on_roster])
		self.assertEqual(ctx["last_sheet"]["name"], yesterday)
		self.assertEqual({w["employee"] for w in ctx["last_sheet"]["employees"]}, {on_roster, other})

	def test_todays_sheet_is_not_the_last_day(self):
		worker = self._worker("Today", [self.project])
		self._sheet(self.today, [{"employee": worker, "status": "Present"}])
		frappe.set_user(self._engineer())
		self.assertIsNone(get_attendance_context(self.project)["last_sheet"])

	def test_the_search_puts_the_roster_first(self):
		tag = frappe.generate_hash(length=5)
		elsewhere = self._worker(f"Aaa {tag}")
		on_roster = self._worker(f"Zzz {tag}", [self.project])
		frappe.set_user(self._engineer())
		found = search_workers(self.project, tag)
		self.assertEqual([w["employee"] for w in found], [on_roster, elsewhere])
		self.assertTrue(found[0]["on_roster"])
		self.assertFalse(found[1]["on_roster"])

	def test_a_quantity_surveyor_is_refused(self):
		frappe.set_user(self._make_user("Quantity Surveyor"))
		with self.assertRaises(frappe.PermissionError):
			get_attendance_context(self.project)
		with self.assertRaises(frappe.PermissionError):
			search_workers(self.project, "")


class TestFieldSubcontractorDay(_FieldBase):
	def _sub(self):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Field Sub {frappe.generate_hash(length=6)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)

	def _work_order(self, sub):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": add_days(self.today, -30),
				"billing_basis": "Man-day",
				"retention_percent": 5,
				"lines": [{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 100, "rate": 1000}],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo.reload()

	def test_the_day_agrees_with_the_project_tile(self):
		done_sub, open_sub = self._sub(), self._sub()
		done_wo = self._work_order(done_sub)
		self._work_order(open_sub)
		entry = frappe.get_doc(
			{
				"doctype": ENTRY,
				"work_order": done_wo.name,
				"date": self.today,
				"shift": "Day",
				"rows": [
					{
						"trade": "Mason",
						"headcount": 6,
						"billable": 1,
						"work_order_line": done_wo.lines[0].name,
					}
				],
			}
		).insert(ignore_permissions=True)
		entry.submit()

		frappe.set_user(self._engineer())
		day = get_subcontractor_day(self.project)
		by_sub = {s["subcontractor"]: s for s in day["subcontractors"]}
		self.assertEqual(set(by_sub), {done_sub.name, open_sub.name})
		self.assertTrue(by_sub[done_sub.name]["done"])
		self.assertEqual(by_sub[done_sub.name]["headcount"], 6)
		self.assertFalse(by_sub[open_sub.name]["done"])
		self.assertEqual(len(day["work_orders"][0]["lines"]), 1)

		tile = get_project(self.project)["tiles"]["subcontractors"]
		left = sum(1 for s in day["subcontractors"] if not s["done"])
		self.assertEqual((tile["total"], tile["left"]), (len(day["subcontractors"]), left))

	def test_someone_who_only_reads_headcounts_is_refused(self):
		frappe.set_user(self._make_user("Accountant"))
		with self.assertRaises(frappe.PermissionError):
			get_subcontractor_day(self.project)
