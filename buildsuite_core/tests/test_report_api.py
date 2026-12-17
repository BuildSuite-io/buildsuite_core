# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for api.report: the in-app report renderer's filter bar
(get_report_filters) and runner (run_report), on a throwaway Query Report."""

from unittest.mock import patch

import frappe
from frappe.utils import nowdate

from buildsuite_core.api import report as rp
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestReportApi(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.project = self._make_project(company=self.company)
		self.report = self._query_report()

	def _query_report(self, disabled=0):
		name = f"UAT Report {self._n} {frappe.generate_hash(length=4)}"
		frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": name,
				"report_type": "Query Report",
				"ref_doctype": "Project",
				"module": "BuildSuite Core",
				"is_standard": "No",  # never exported to files
				"disabled": disabled,
				# `%(only)s` is left unset by callers: the KeyError guard must backfill it.
				"query": "select name, project_name from `tabProject` "
				"where (%(only)s = '' or name = %(only)s)",
				"filters": [
					{"fieldname": "only", "label": "Only", "fieldtype": "Data"},
					{"fieldname": "since", "label": "Since", "fieldtype": "Date", "default": "Today"},
					{
						"fieldname": "js",
						"label": "JS",
						"fieldtype": "Data",
						"default": "frappe.datetime.get_today()",
					},
					{"fieldname": "kind", "label": "Kind", "fieldtype": "Data", "default": "Ongoing"},
					{"fieldname": "brk", "label": "Fold", "fieldtype": "Fold"},
				],
				"roles": [{"role": "System Manager"}],
			}
		).insert(ignore_permissions=True)
		frappe.clear_document_cache("Report", name)
		return name

	def _plain_user(self):
		email = f"rp-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Plain", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		return email

	# --- _resolve_default ---------------------------------------------------------------------
	def test_default_tokens(self):
		self.assertEqual(rp._resolve_default("Date", "Today"), nowdate())
		self.assertEqual(rp._resolve_default("Datetime", "now"), nowdate())
		self.assertEqual(rp._resolve_default("Data", "Today"), "Today")  # only dates resolve it
		self.assertEqual(rp._resolve_default("Link", "frappe.defaults.get_user_default('x')"), "")
		self.assertEqual(rp._resolve_default("Data", "() => 1"), "")
		self.assertEqual(rp._resolve_default("Data", None), "")
		self.assertEqual(rp._resolve_default("Data", "  plain "), "plain")
		with patch.object(frappe.defaults, "get_user_default", return_value="ACME"):
			self.assertEqual(rp._resolve_default("Link", "Company"), "ACME")

	# --- get_report_filters -------------------------------------------------------------------
	def test_filters_come_from_the_child_table_with_defaults_resolved(self):
		res = rp.get_report_filters(self.report)
		self.assertIsInstance(res["script"], str)
		self.assertEqual(
			[(f["fieldname"], f["default"]) for f in res["filters"]],
			[("only", ""), ("since", nowdate()), ("js", ""), ("kind", "Ongoing")],  # the Fold is dropped
		)
		self.assertEqual(
			res["filters"][0],
			{
				"fieldname": "only",
				"label": "Only",
				"fieldtype": "Data",
				"options": None,
				"mandatory": 0,
				"default": "",
			},
		)

	def test_a_report_without_filters_has_an_empty_filter_bar(self):
		frappe.db.delete("Report Filter", {"parent": self.report})
		frappe.clear_document_cache("Report", self.report)
		self.assertEqual(rp.get_report_filters(self.report)["filters"], [])

	def test_a_user_without_the_reports_role_is_refused_the_filters(self):
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			rp.get_report_filters(self.report)

	def test_a_script_failure_returns_an_empty_script(self):
		with patch("frappe.desk.query_report.get_script", side_effect=Exception("boom")):
			self.assertEqual(rp.get_report_filters(self.report)["script"], "")

	# --- run_report ---------------------------------------------------------------------------
	def test_running_backfills_unset_filters_and_returns_the_rows(self):
		res = rp.run_report(self.report, frappe.as_json({"only": self.project.name}))
		self.assertEqual(res["report_name"], self.report)
		self.assertEqual((res["report_type"], res["ref_doctype"]), ("Query Report", "Project"))
		self.assertEqual(
			res["result"], [{"name": self.project.name, "project_name": self.project.project_name}]
		)
		self.assertEqual([c["fieldname"] for c in res["columns"]], ["name", "project_name"])
		self.assertEqual((res["report_summary"], res["chart"], res["skip_total_row"]), ([], None, 0))
		# With no filters at all, %(only)s is backfilled to "" (no KeyError): every project.
		self.assertIn(self.project.name, [r["name"] for r in rp.run_report(self.report)["result"]])

	def test_a_filter_matching_nothing_returns_no_rows(self):
		res = rp.run_report(self.report, frappe.as_json({"only": f"no-such-project-{self._n}"}))
		self.assertEqual(res["result"], [])

	def test_a_missing_report_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			rp.run_report(f"No Such Report {self._n}")

	def test_a_disabled_report_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			rp.run_report(self._query_report(disabled=1))

	def test_a_user_without_the_reports_role_may_not_run_it(self):
		# The refusal comes from frappe.desk.query_report.run (the report's roles), not this module.
		frappe.set_user(self._plain_user())
		with self.assertRaises(frappe.PermissionError):
			rp.run_report(self.report)
