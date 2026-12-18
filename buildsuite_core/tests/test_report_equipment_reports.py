# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The two equipment reports: Machinery utilisation (machinery_usage_report) and Equipment register
(machinery_register). Both are plain lists read with the caller's own permissions, so the tests check
the figures on each row, the order, the names resolved for display, the company filter, and which
personas may open each report."""

from unittest.mock import patch

import frappe
from frappe.utils import flt

from buildsuite_core.api import equipment
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

OPEN_TO_USAGE = (
	"Director / Owner",
	"Project Manager",
	"Foreman / Supervisor",
	"Store Keeper",
	"Procurement Officer",
	"Site Engineer",
	"Accountant",
)
OPEN_TO_REGISTER = OPEN_TO_USAGE
REFUSED = ("Estimator", "Quantity Surveyor", "HR Manager")


class TestEquipmentReports(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._make_project().name
		self.task = self._make_task(self.project).name
		self.machine = self._machine("UAT Excavator", rate=3000, ownership="Owned")
		self.other = self._machine("UAT Compactor", rate=800, ownership="Hired")

	# --- builders ------------------------------------------------------------------------
	def _machine(self, name, rate, ownership):
		mtype = frappe.get_doc(
			{"doctype": "Machinery Type", "type_name": f"UAT Type {frappe.generate_hash(length=5)}"}
		).insert(ignore_permissions=True)
		return frappe.get_doc(
			{
				"doctype": "Machinery",
				"machinery_name": f"{name} {frappe.generate_hash(length=4)}",
				"machinery_type": mtype.name,
				"company": self.company,
				"rate": rate,
				"rate_unit": "Day",
				"ownership": ownership,
				"status": "Active",
			}
		).insert(ignore_permissions=True)

	def _usage(self, machine, date="2026-07-30", submit=True, **kw):
		doc = {
			"doctype": "Machinery Usage",
			"machine": machine.name,
			"project": self.project,
			"task": self.task,
			"date": date,
			"quantity": 2,
			"unit": "Days",
			"rate": machine.rate,
			"fuel_cost": 0,
		}
		doc.update(kw)
		usage = frappe.get_doc(doc).insert(ignore_permissions=True)
		if submit:
			usage.submit()
		return usage

	def _usage_report(self):
		return equipment.machinery_usage_report()

	def _register(self):
		return equipment.machinery_register()

	def _rows_for(self, rows, names):
		return [r for r in rows if r["name"] in names]

	def _run_as(self, persona, fn):
		"""Runs `fn` as `persona`. Returns the rows, or the exception class it raised."""
		frappe.set_user(self._make_user(persona))
		try:
			return fn()
		except frappe.PermissionError as exc:
			return type(exc)
		finally:
			frappe.set_user("Administrator")

	# --- Machinery utilisation: figures -------------------------------------------------
	def test_each_row_totals_quantity_times_rate_plus_fuel(self):
		# The usage's rate is fetched from the machine on save, so the rate is set on the machine.
		loader = self._machine("UAT Loader", rate=1000, ownership="Owned")
		usage = self._usage(loader, quantity=2, fuel_cost=500)
		row = self._rows_for(self._usage_report(), [usage.name])[0]
		self.assertEqual(flt(row["rate"]), 1000)
		self.assertEqual(flt(row["total"]), 2 * 1000 + 500)

	def test_a_draft_usage_is_listed_as_a_draft_and_a_submitted_one_as_submitted(self):
		draft = self._usage(self.machine, submit=False)
		posted = self._usage(self.other, date="2026-07-31")
		rows = {r["name"]: r for r in self._usage_report()}
		self.assertEqual(rows[draft.name]["docstatus"], 0)
		self.assertEqual(rows[posted.name]["docstatus"], 1)

	def test_rows_come_back_newest_first(self):
		older = self._usage(self.machine, date="2026-07-01")
		newer = self._usage(self.machine, date="2026-07-30")
		names = [r["name"] for r in self._rows_for(self._usage_report(), [older.name, newer.name])]
		self.assertEqual(names, [newer.name, older.name])

	def test_names_are_shown_not_ids(self):
		usage = self._usage(self.machine)
		row = self._rows_for(self._usage_report(), [usage.name])[0]
		self.assertEqual(row["machine_name"], self.machine.machinery_name)
		self.assertEqual(row["project_name"], frappe.db.get_value("Project", self.project, "project_name"))
		self.assertEqual(row["task_subject"], frappe.db.get_value("Task", self.task, "subject"))

	def test_the_company_filter_keeps_only_that_company(self):
		usage = self._usage(self.machine)
		with patch.object(equipment, "company_scope", return_value=self.company):
			self.assertIn(usage.name, [r["name"] for r in self._usage_report()])
		with patch.object(equipment, "company_scope", return_value="No Such Company Ltd"):
			self.assertNotIn(usage.name, [r["name"] for r in self._usage_report()])

	# --- Machinery utilisation: who may open it ----------------------------------------
	def test_who_may_read_the_machinery_utilisation_report(self):
		for persona in OPEN_TO_USAGE:
			with self.subTest(persona=persona):
				self.assertIsInstance(self._run_as(persona, self._usage_report), list)
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertIs(self._run_as(persona, self._usage_report), frappe.PermissionError)

	# --- Equipment register: figures ----------------------------------------------------
	def test_the_register_lists_machines_by_name(self):
		ours = {self.machine.name, self.other.name}
		names = [r["machinery_name"] for r in self._register() if r["name"] in ours]
		self.assertEqual(len(names), 2)
		self.assertEqual(names, sorted(names))

	def test_the_register_carries_rate_ownership_and_status(self):
		rows = {r["name"]: r for r in self._register()}
		owned = rows[self.machine.name]
		hired = rows[self.other.name]
		self.assertEqual(flt(owned["rate"]), 3000)
		self.assertEqual(owned["rate_unit"], "Day")
		self.assertEqual(owned["ownership"], "Owned")
		self.assertEqual(hired["ownership"], "Hired")
		self.assertEqual(owned["status"], "Active")

	def test_the_register_company_filter(self):
		with patch.object(equipment, "company_scope", return_value=self.company):
			self.assertIn(self.machine.name, [r["name"] for r in self._register()])
		with patch.object(equipment, "company_scope", return_value="No Such Company Ltd"):
			self.assertNotIn(self.machine.name, [r["name"] for r in self._register()])

	# --- Equipment register: who may open it --------------------------------------------
	def test_who_may_read_the_equipment_register(self):
		for persona in OPEN_TO_REGISTER:
			with self.subTest(persona=persona):
				self.assertIsInstance(self._run_as(persona, self._register), list)
		for persona in REFUSED:
			with self.subTest(persona=persona):
				self.assertIs(self._run_as(persona, self._register), frappe.PermissionError)
