# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Progress Report (S167) — the windowed aggregate."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import progress_report as pr
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestProgressReport(BuildSuiteTestCase):
	def test_report_shape_and_window(self):
		p = self._make_project(company=self.company)
		t = self._make_task(p.name, task_status="In Progress")
		self._file_tpe(t.name, 60)

		rep = pr.get_progress_report(p.name, period="weekly")
		# 7-day window ending today.
		self.assertEqual(rep["window"]["end"], nowdate())
		self.assertEqual(rep["window"]["start"], add_days(nowdate(), -6))
		# Structure the Vue renderer depends on.
		for key in (
			"project",
			"task_stats",
			"kpis",
			"task_activity",
			"stages",
			"materials",
			"look_ahead_tasks",
		):
			self.assertIn(key, rep)
		self.assertEqual(rep["project"]["id"], p.name)
		self.assertEqual(rep["task_stats"]["total"], 1)
		# The progress entry filed today falls in the window → 1 entry, task touched.
		self.assertEqual(rep["kpis"]["entries"], 1)
		self.assertIn(t.name, [r["id"] for r in rep["task_activity"]])
		# Enriched payload the client report renders.
		self.assertEqual(rep["audience"], "client")
		for key in ("programme", "variations", "photos", "company"):
			self.assertIn(key, rep)
		for key in ("actual", "expected", "slip_days", "variance", "days_left"):
			self.assertIn(key, rep["programme"])

	def test_invalid_period_and_audience_default(self):
		p = self._make_project(company=self.company)
		rep = pr.get_progress_report(p.name, period="fortnightly", audience="press")
		self.assertEqual(rep["period"], "weekly")
		self.assertEqual(rep["audience"], "client")

	def test_stages_read_in_planned_order(self):
		p = self._make_project(company=self.company)
		for name, start, end in (("Finishes", -1, 6), ("Structure", -6, -2), ("Services", -3, 2)):
			frappe.get_doc(
				{
					"doctype": "Stage Planning",
					"stage_name": name,
					"project": p.name,
					"planned_start": add_days(nowdate(), start),
					"planned_end": add_days(nowdate(), end),
				}
			).insert(ignore_permissions=True)
		stages = pr.get_progress_report(p.name, period="weekly")["stages"]
		self.assertEqual([s["name"] for s in stages], ["Structure", "Services", "Finishes"])

	def test_missing_project_throws(self):
		self.assertRaises(frappe.ValidationError, pr.get_progress_report, project="NOPE-DOES-NOT-EXIST")

	def test_letterhead_follows_the_company_branding(self):
		"""The report's letterhead uses the logo and subtext set under Settings > Company >
		Branding (what every print's Letter Head shows), and falls back to ERPNext's own Company
		logo; with neither it has no logo (the report shows the initials)."""
		p = self._make_project()
		company = frappe.db.get_value("Project", p.name, "company")
		frappe.db.set_value(
			"Company",
			company,
			{"custom_company_logo": None, "company_logo": None, "custom_letter_head_subtext": None},
		)
		self.assertIsNone(pr.get_progress_report(p.name)["company"]["logo"])

		frappe.db.set_value("Company", company, "company_logo", "/files/erpnext-logo.png")
		self.assertEqual(pr.get_progress_report(p.name)["company"]["logo"], "/files/erpnext-logo.png")

		frappe.db.set_value(
			"Company",
			company,
			{
				"custom_company_logo": "/files/brand-logo.png",
				"custom_letter_head_subtext": "12 MG Road, Bengaluru",
			},
		)
		head = pr.get_progress_report(p.name)["company"]
		self.assertEqual((head["logo"], head["subtext"]), ("/files/brand-logo.png", "12 MG Road, Bengaluru"))

	def test_letter_head_falls_back_to_the_erpnext_company_logo(self):
		from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
			letter_head_name,
			rebuild_letter_head,
		)

		company = frappe.db.get_value("Project", self._make_project().name, "company")
		frappe.db.set_value(
			"Company", company, {"custom_company_logo": None, "company_logo": "/files/erpnext-logo.png"}
		)
		rebuild_letter_head(company)
		self.assertIn(
			"/files/erpnext-logo.png",
			frappe.db.get_value("Letter Head", letter_head_name(company), "content"),
		)
