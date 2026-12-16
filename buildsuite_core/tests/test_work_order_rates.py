# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Work Order's money is not the site team's (client decision, 2026-12-16).

Total Value and each line's Rate and Amount are permission level 1 (permissions/work_order). The
Site Engineer and the Foreman read a work order's scope and quantities; the PM, QS, Procurement
Officer, Accountant, Estimator, Director and the admins read its money too. Checked on what each
endpoint sends (the keys stay, null), on the field headcount API the mobile app reads, on the
register report, on the print and on the SPA's permission payload."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.permissions import work_order as rates
from buildsuite_core.permissions.setup import grant_work_order_rate_permissions
from buildsuite_core.tests.test_project_scope import _ScopeBase

SITE_TEAM = ("Site Engineer", "Foreman / Supervisor")
RATE_READERS = (
	"Project Manager",
	"Quantity Surveyor",
	"Procurement Officer",
	"Accountant",
	"Estimator",
	"Director / Owner",
	"BuildSuite Administrator",
)


class TestWorkOrderRates(_ScopeBase):
	def setUp(self):
		super().setUp()
		grant_work_order_rate_permissions()
		self.sub = self._supplier("sub").name
		self.wo = self._work_order(self.mine, self.sub)

	def _work_order(self, project, subcontractor):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": subcontractor,
				"project": project,
				"company": self.company,
				"date": add_days(nowdate(), -10),
				"billing_basis": "Man-day",
				"lines": [{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 10, "rate": 1000}],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_the_money_fields_are_level_one(self):
		for doctype, fields in rates.RATE_FIELDS.items():
			meta = frappe.get_meta(doctype)
			level_one = {df.fieldname for df in meta.fields if df.permlevel == rates.RATE_PERMLEVEL}
			self.assertEqual(level_one, set(fields), doctype)

	def test_who_reads_the_money(self):
		for persona in (*SITE_TEAM, *RATE_READERS):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self.assertEqual(rates.can_read_rates(user), persona in RATE_READERS)
		self.assertTrue(rates.can_read_rates("Administrator"))

	def test_the_work_order_page_sends_the_site_team_quantities_only(self):
		from buildsuite_core.api.subcontract import get_wo_print_data, get_work_order

		for persona in SITE_TEAM:
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				for fn in (get_work_order, get_wo_print_data):
					out = self._as(user, fn, self.wo.name)
					self.assertIn("total_value", out)
					self.assertIsNone(out["total_value"])
					line = out["lines"][0]
					self.assertEqual(line["qty"], 10)
					self.assertIn("rate", line)
					self.assertIn("amount", line)
					self.assertIsNone(line["rate"])
					self.assertIsNone(line["amount"])
		pm = self._user("Project Manager", self.mine)
		out = self._as(pm, get_work_order, self.wo.name)
		self.assertEqual(out["total_value"], 10000)
		self.assertEqual((out["lines"][0]["rate"], out["lines"][0]["amount"]), (1000, 10000))

	def test_the_headcount_apis_send_no_rate_to_the_site_team(self):
		"""The full app's headcount form and the BuildSuite Field headcount API (same endpoint name,
		same arguments, same keys): each line keeps its `rate` key, null for the site team."""
		from buildsuite_core.api.field_attendance_app import get_subcontractor_day
		from buildsuite_core.api.subcontractor_manpower import form_context

		for persona, sees in (
			("Site Engineer", False),
			("Foreman / Supervisor", False),
			("Project Manager", True),
		):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				context = self._as(user, form_context)
				wo = next(w for w in context["work_orders"] if w["name"] == self.wo.name)
				day = self._as(user, get_subcontractor_day, self.mine)
				listed = next(
					w for row in day["rows"] for w in row["work_orders"] if w["name"] == self.wo.name
				)
				for line in (wo["lines"][0], listed["lines"][0]):
					self.assertIn("rate", line)
					self.assertEqual(line["qty"], 10)
					self.assertEqual(line["rate"], 1000 if sees else None)

	def test_a_list_read_of_the_money_is_refused_or_dropped_for_the_site_team(self):
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		try:
			doc = frappe.get_doc("Subcontractor Work Order", self.wo.name)
			self.assertFalse(doc.has_permlevel_access_to("total_value"))
			doc.apply_fieldlevel_read_permissions()
			self.assertIsNone(doc.get("total_value"))
			self.assertIsNone(doc.lines[0].get("rate"))
			try:
				rows = frappe.get_list(
					"Subcontractor Work Order",
					filters={"name": self.wo.name},
					fields=["name", "total_value"],
				)
			except frappe.PermissionError:
				rows = []  # Frappe v16: a field the user may not read refuses the query
			for row in rows:  # older Frappe: the field is dropped from the result
				self.assertNotIn("total_value", row)
		finally:
			frappe.set_user("Administrator")

	def test_the_register_report_has_no_value_column_for_the_site_team(self):
		from buildsuite_core.buildsuite_core.report.subcontractor_work_order_register import (
			subcontractor_work_order_register as report,
		)

		engineer = self._user("Site Engineer", self.mine)
		columns, data = self._as(engineer, report.execute, {"project": self.mine})
		self.assertNotIn("total_value", {c["fieldname"] for c in columns})
		self.assertTrue(all("total_value" not in row for row in data))
		pm = self._user("Project Manager", self.mine)
		columns, _data = self._as(pm, report.execute, {"project": self.mine})
		self.assertIn("total_value", {c["fieldname"] for c in columns})

	def test_the_print_leaves_the_money_out_for_the_site_team(self):
		from buildsuite_core.print_formats import _FORMATS

		html = next(pf["html"] for pf in _FORMATS if pf["name"] == "BuildSuite Work Order")
		for persona, sees in (("Site Engineer", False), ("Project Manager", True)):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				frappe.set_user(user)
				try:
					doc = frappe.get_doc("Subcontractor Work Order", self.wo.name)
					out = frappe.render_template(html, {"doc": doc, "_": frappe._})
				finally:
					frappe.set_user("Administrator")
				self.assertEqual("Total order value" in out, sees)

	def test_the_spa_payload_says_which_levels_the_user_reads(self):
		from buildsuite_core.api.permission import _resource_permissions

		for persona, levels in (("Site Engineer", [0]), ("Project Manager", [0, 1])):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				caps = self._as(user, _resource_permissions)
				self.assertEqual(caps["subcontractorWorkOrder"]["readLevels"], levels)
