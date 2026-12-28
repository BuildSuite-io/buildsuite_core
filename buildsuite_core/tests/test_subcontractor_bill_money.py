# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A Subcontractor Bill's money is not the Site Engineer's (client decision, 2026-12-18), as a work
order's is not the site team's.

The line Rate and This Period Amount, each tax row's Amount and the totals waterfall are permission
level 1 (permissions/subcontractor_bill). The Site Engineer reads a bill's quantities, dates and
status; the PM, QS, Procurement Officer, Accountant, Director and the admins read its money too.
Checked on what each endpoint sends (the keys stay, null), on the labour count, on a list read, on
the SPA's permission payload, and on the patch that adds the rules to an existing site."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.permissions import subcontractor_bill as money
from buildsuite_core.permissions.roles import DIRECTOR, PM, SITE_ENGINEER
from buildsuite_core.permissions.setup import (
	grant_subcontractor_bill_money_permissions,
	grant_work_order_rate_permissions,
)
from buildsuite_core.tests.test_project_scope import _ScopeBase

ENGINEER = "Site Engineer"
MONEY_READERS = (
	"Project Manager",
	"Quantity Surveyor",
	"Procurement Officer",
	"Accountant",
	"Director / Owner",
	"BuildSuite Administrator",
)
# No Subcontractor Bill access at all, so no money either.
NO_BILL_READ = ("Foreman / Supervisor", "Estimator")


class TestSubcontractorBillMoney(_ScopeBase):
	def setUp(self):
		super().setUp()
		grant_work_order_rate_permissions()
		grant_subcontractor_bill_money_permissions()
		self.sub = self._supplier("sub").name
		self.wo = self._work_order(self.mine, self.sub)
		self.bill = self._bill(self.wo)

	def _work_order(self, project, subcontractor):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": subcontractor,
				"project": project,
				"company": self.company,
				"date": add_days(nowdate(), -10),
				"billing_basis": "Man-day",
				"retention_percent": 5,
				"lines": [{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 10, "rate": 1000}],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo

	def _bill(self, wo):
		"""A draft bill for 4 of the 10 man-days measured (4 x 1,000 = 4,000; 5% retention)."""
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": wo.project,
				"date": add_days(nowdate(), -5),
				"entries": [{"description": "days", "work_order_line": wo.lines[0].name, "quantity": 4}],
			}
		).insert(ignore_permissions=True)
		mb.db_set("status", "Certified")
		bill = frappe.get_doc(
			{"doctype": "Subcontractor Bill", "work_order": wo.name, "date": add_days(nowdate(), -4)}
		)
		bill.fetch_lines()
		return bill.insert(ignore_permissions=True)

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_the_money_fields_are_level_one(self):
		for doctype, fields in money.MONEY_FIELDS.items():
			meta = frappe.get_meta(doctype)
			level_one = {df.fieldname for df in meta.fields if df.permlevel == money.MONEY_PERMLEVEL}
			self.assertEqual(level_one, set(fields), doctype)

	def test_who_reads_the_money(self):
		for persona in (ENGINEER, *MONEY_READERS, *NO_BILL_READ):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self.assertEqual(money.can_read_bill_money(user), persona in MONEY_READERS)
		self.assertTrue(money.can_read_bill_money("Administrator"))

	def test_the_bill_page_sends_the_site_engineer_quantities_only(self):
		from buildsuite_core.api.subcontractor_bill import get_bill

		engineer = self._user(ENGINEER, self.mine)
		out = self._as(engineer, get_bill, self.bill.name)
		for field in money.MONEY_FIELDS[money.BILL]:
			self.assertIn(field, out)
			self.assertIsNone(out[field], field)
		line = out["lines"][0]
		self.assertEqual((line["this_period_qty"], line["measured_qty_to_date"]), (4, 4))
		self.assertIsNone(line["rate"])
		self.assertIsNone(line["this_period_amount"])
		self.assertEqual(out["advances"], [])
		self.assertIsNone(out["advance_adjusted"])
		for key in ("invoiced", "paid", "outstanding"):
			self.assertIsNone(out["payment"][key])
		self.assertIn("status", out["payment"])

		pm = self._user("Project Manager", self.mine)
		out = self._as(pm, get_bill, self.bill.name)
		self.assertEqual((out["gross"], out["retention_amount"]), (4000, 200))
		self.assertEqual((out["lines"][0]["rate"], out["lines"][0]["this_period_amount"]), (1000, 4000))

	def test_the_bill_list_sends_the_site_engineer_no_amounts(self):
		from buildsuite_core.api.subcontractor_bill import list_bills

		for persona, sees in ((ENGINEER, False), ("Accountant", True)):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				row = next(b for b in self._as(user, list_bills, self.mine) if b["name"] == self.bill.name)
				for key in ("gross", "retention_amount", "net_payable"):
					self.assertIn(key, row)
				self.assertEqual(row["gross"], 4000 if sees else None)

	def test_payments_and_advances_are_refused_to_the_site_engineer(self):
		from buildsuite_core.api.subcontractor_bill import available_advances, list_payments

		engineer = self._user(ENGINEER, self.mine)
		for fn in (list_payments, available_advances):
			with self.subTest(fn=fn.__name__):
				with self.assertRaises(frappe.PermissionError):
					self._as(engineer, fn, self.bill.name)
		pm = self._user("Project Manager", self.mine)
		self.assertEqual(self._as(pm, list_payments, self.bill.name), [])  # a draft: nothing paid

	def test_a_list_read_of_the_money_is_refused_or_dropped_for_the_site_engineer(self):
		engineer = self._user(ENGINEER, self.mine)
		frappe.set_user(engineer)
		try:
			doc = frappe.get_doc("Subcontractor Bill", self.bill.name)
			self.assertTrue(doc.has_permission("read"))
			self.assertFalse(doc.has_permlevel_access_to("gross"))
			doc.apply_fieldlevel_read_permissions()
			self.assertIsNone(doc.get("gross"))
			self.assertIsNone(doc.lines[0].get("this_period_amount"))
			self.assertEqual(doc.lines[0].this_period_qty, 4)
			try:
				rows = frappe.get_list(
					"Subcontractor Bill", filters={"name": self.bill.name}, fields=["name", "gross"]
				)
			except frappe.PermissionError:
				rows = []  # Frappe v16: a field the user may not read refuses the query
			for row in rows:  # older Frappe: the field is dropped from the result
				self.assertNotIn("gross", row)
		finally:
			frappe.set_user("Administrator")

	def test_billed_by_line_is_empty_for_the_site_engineer(self):
		from buildsuite_core.api.subcontract import get_wo_billed_by_line

		self.bill.submit()
		engineer = self._user(ENGINEER, self.mine)
		self.assertEqual(self._as(engineer, get_wo_billed_by_line, self.wo.name), {})
		pm = self._user("Project Manager", self.mine)
		self.assertEqual(self._as(pm, get_wo_billed_by_line, self.wo.name), {self.wo.lines[0].name: 4000})

	def test_the_labour_count_sends_the_site_engineer_no_bill_money(self):
		from buildsuite_core.api.subcontractor_manpower import labour_count

		for persona, sees in ((ENGINEER, False), ("Project Manager", True)):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				out = self._as(user, labour_count, self.mine)
				row = next(r for r in out["rows"] if r["subcontractor"] == self.sub)
				wo = next(w for w in row["work_orders"] if w["work_order"] == self.wo.name)
				bill = next(b for b in row["bills"] if b["name"] == self.bill.name)
				for payload, keys in (
					(row, ("billed", "paid", "outstanding", "retention", "in_draft")),
					(wo, ("billed", "in_draft", "net_payable", "paid", "outstanding", "retention")),
					(bill, ("gross", "retention", "net", "paid", "outstanding")),
					(wo["lines"][0], ("billed",)),
				):
					for key in keys:
						self.assertIn(key, payload)
						if not sees:
							self.assertIsNone(payload[key], key)
				# The draft's 4 are not billed yet; the line's quantity is still sent, not hidden.
				self.assertEqual(wo["lines"][0]["billed_qty"], 0)
				self.assertEqual(bill["payments"], [])
				if sees:
					self.assertEqual((bill["gross"], wo["in_draft"]), (4000, 4000))

	def test_the_spa_payload_says_which_levels_the_user_reads(self):
		from buildsuite_core.api.permission import _resource_permissions

		for persona, levels in ((ENGINEER, [0]), ("Project Manager", [0, 1])):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				caps = self._as(user, _resource_permissions)
				self.assertEqual(caps["subcontractorBill"]["readLevels"], levels)

	def test_the_patch_adds_the_level_one_rules_and_removes_nothing(self):
		from buildsuite_core.patches import subcontractor_bill_money_permlevel as patch

		doctype = "Subcontractor Bill"
		level_zero = frappe.get_all(
			"Custom DocPerm", filters={"parent": doctype, "permlevel": 0}, fields=["name", "role", "read"]
		)
		frappe.db.delete("Custom DocPerm", {"parent": doctype, "permlevel": 1, "role": PM})
		patch.execute()
		patch.execute()  # idempotent: no second rule
		rules = frappe.get_all(
			"Custom DocPerm",
			filters={"parent": doctype, "permlevel": 1},
			fields=["role", "read", "write"],
		)
		by_role = {r.role: r for r in rules}
		self.assertEqual(len(rules), len(by_role))
		self.assertEqual((by_role[PM].read, by_role[PM].write), (1, 1))
		self.assertEqual((by_role[DIRECTOR].read, by_role[DIRECTOR].write), (1, 0))
		self.assertNotIn(SITE_ENGINEER, by_role)
		self.assertEqual(
			frappe.get_all(
				"Custom DocPerm", filters={"parent": doctype, "permlevel": 0}, fields=["name", "role", "read"]
			),
			level_zero,
		)
