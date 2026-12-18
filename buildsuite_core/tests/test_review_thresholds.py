# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Review thresholds as BuildSuite Core Settings (review_rate_tolerance, review_scope_change_share).

With the default 5% the Review checks raise exactly the flags they raised when 5% was a fixed
constant in api/review.py; a changed setting moves the line.
"""

import json
import os

import frappe
from frappe.utils import fmt_money

from buildsuite_core.api import core_settings, review
from buildsuite_core.patches import set_default_review_thresholds
from buildsuite_core.tests.base import BuildSuiteTestCase

SETTINGS = "BuildSuite Core Settings"
FIELDS = ("review_rate_tolerance", "review_scope_change_share")


class TestReviewThresholds(BuildSuiteTestCase):
	def setUp(self):
		# Registered before the base rollback, so it runs after it (cleanups are LIFO): the meta
		# cache never keeps the fields this test may add on a site that hasn't migrated yet.
		self.addCleanup(frappe.clear_cache, doctype=SETTINGS)
		super().setUp()
		self._ensure_fields()
		for fieldname in FIELDS:
			frappe.db.set_single_value(SETTINGS, fieldname, None)
		self.currency = frappe.get_cached_value("Company", self.company, "default_currency")

	def _ensure_fields(self):
		"""On a site that hasn't migrated to this version, add the two fields to the doctype's
		meta inside the test transaction (rolled back afterwards). A migrated site has them."""
		meta = frappe.get_meta(SETTINGS)
		missing = [f for f in FIELDS if not meta.has_field(f)]
		if not missing:
			return
		idx = len(meta.fields) + 1
		for i, fieldname in enumerate(missing):
			frappe.get_doc(
				{
					"doctype": "DocField",
					"parent": SETTINGS,
					"parenttype": "DocType",
					"parentfield": "fields",
					"fieldname": fieldname,
					"fieldtype": "Percent",
					"label": fieldname,
					"idx": idx + i,
				}
			).db_insert()
		frappe.clear_cache(doctype=SETTINGS)
		self.assertTrue(all(frappe.get_meta(SETTINGS).has_field(f) for f in FIELDS))

	def _money(self, value):
		return fmt_money(value, currency=self.currency)

	# --- the getter -------------------------------------------------------------------------------
	def test_getter_falls_back_to_five_percent(self):
		for fieldname in FIELDS:
			self.assertEqual(review.review_threshold(fieldname), 0.05)
			frappe.db.set_single_value(SETTINGS, fieldname, 0)
			self.assertEqual(review.review_threshold(fieldname), 0.05)

	def test_getter_reads_the_setting_as_a_fraction(self):
		frappe.db.set_single_value(SETTINGS, "review_rate_tolerance", 12.5)
		frappe.db.set_single_value(SETTINGS, "review_scope_change_share", 10)
		self.assertEqual(review.review_threshold("review_rate_tolerance"), 0.125)
		self.assertEqual(review.review_threshold("review_scope_change_share"), 0.1)

	# --- the patch --------------------------------------------------------------------------------
	def test_patch_sets_five_where_empty_and_keeps_an_edit(self):
		frappe.db.set_single_value(SETTINGS, "review_scope_change_share", 8)
		set_default_review_thresholds.execute()
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "review_rate_tolerance"), 5)
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "review_scope_change_share"), 8)

	def test_doctype_declares_both_fields_beside_the_rate_master_threshold(self):
		path = frappe.get_app_path(
			"buildsuite_core",
			"buildsuite_core",
			"doctype",
			"buildsuite_core_settings",
			"buildsuite_core_settings.json",
		)
		with open(path) as f:
			doc = json.load(f)
		order = doc["field_order"]
		at = order.index("rate_master_update_threshold")
		self.assertEqual(order[at + 1 : at + 3], list(FIELDS))
		fields = {d["fieldname"]: d for d in doc["fields"]}
		for fieldname in FIELDS:
			self.assertEqual(fields[fieldname]["fieldtype"], "Percent")
			self.assertEqual(fields[fieldname]["default"], "5.0")
		self.assertTrue(os.path.exists(path))

	# --- the in-app settings screen (api/core_settings) ---------------------------------------------
	def test_settings_screen_reads_and_saves_both_thresholds(self):
		core_settings.set_review_thresholds(review_rate_tolerance=7.5, review_scope_change_share=12)
		self.assertEqual(
			core_settings.get_core_settings()["review_thresholds"],
			{"review_rate_tolerance": 7.5, "review_scope_change_share": 12.0},
		)
		self.assertEqual(review.review_threshold("review_rate_tolerance"), 0.075)
		self.assertEqual(review.review_threshold("review_scope_change_share"), 0.12)

	def test_settings_screen_zero_means_the_default(self):
		core_settings.set_review_thresholds(review_rate_tolerance=0, review_scope_change_share=0)
		self.assertEqual(review.review_threshold("review_rate_tolerance"), 0.05)
		self.assertEqual(review.review_threshold("review_scope_change_share"), 0.05)

	def test_settings_screen_keeps_a_threshold_left_out(self):
		core_settings.set_review_thresholds(review_rate_tolerance=8, review_scope_change_share=9)
		core_settings.set_review_thresholds(review_scope_change_share=11)
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "review_rate_tolerance"), 8)
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "review_scope_change_share"), 11)

	def test_negative_threshold_is_refused_in_the_doctype(self):
		# The doctype's validate refuses it, so Desk and the settings screen share the rule.
		frappe.db.set_single_value(SETTINGS, "review_rate_tolerance", 6)
		with self.assertRaises(frappe.ValidationError):
			core_settings.set_review_thresholds(review_rate_tolerance=-1, review_scope_change_share=5)
		doc = frappe.get_single(SETTINGS)
		doc.review_scope_change_share = -2
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "review_rate_tolerance"), 6)

	def test_settings_screen_save_is_admin_only(self):
		user = f"uat-rt-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": user, "first_name": "RT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		frappe.set_user(user)
		try:
			with self.assertRaises(frappe.PermissionError):
				core_settings.set_review_thresholds(review_rate_tolerance=9, review_scope_change_share=9)
			with self.assertRaises(frappe.PermissionError):
				core_settings.get_core_settings()
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_single_value(SETTINGS, "review_rate_tolerance"))

	# --- material request: line rate vs Rate Master ----------------------------------------------
	def _mr_flags(self, line_rate, ref_rate=100):
		rm = self._make_rate_master(rate=ref_rate)
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-RT-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": f"UAT Cement {self._n}",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"custom_rate_master": rm.name,
			}
		).insert(ignore_permissions=True)
		doc = frappe._dict(name=f"UAT-MR-{self._n}", project=None, company=self.company)
		line = {
			"at_site": 0,
			"uom": "Nos",
			"item_code": item.name,
			"item_name": item.item_name,
			"rate": line_rate,
			"cost_code": "UAT-CC",
		}
		checks = review._mr_checks(doc, [line])
		return [c["text"] for c in checks if not c["ok"] and "Rate Master" in c["text"]]

	def test_default_rate_tolerance_flags_as_before(self):
		# 6% over is flagged, with today's message; exactly 5% over is not (strict "more than").
		self.assertEqual(
			self._mr_flags(106),
			[
				f"UAT Cement {self._n} is estimated at {self._money(106)}, 6% over the Rate Master's "
				f"{self._money(100)}"
			],
		)
		self.assertEqual(self._mr_flags(105), [])
		self.assertEqual(self._mr_flags(100), [])

	def test_changed_rate_tolerance_moves_the_flag(self):
		frappe.db.set_single_value(SETTINGS, "review_rate_tolerance", 10)
		self.assertEqual(self._mr_flags(106), [])
		self.assertEqual(
			self._mr_flags(111),
			[
				f"UAT Cement {self._n} is estimated at {self._money(111)}, 11% over the Rate Master's "
				f"{self._money(100)}"
			],
		)

	# --- scope change: impact vs the approved estimate -------------------------------------------
	def _sco_check(self, impact):
		"""The share check of a scope change with this impact, on a project whose approved
		estimate is planned at 1000."""
		if not getattr(self, "_sco_project", None):
			project = self._make_project(company=self.company)
			boq = frappe.get_doc(
				{
					"doctype": "BOQ",
					"project": project.name,
					"title": f"RT {self._n}",
					"margin_rate": 10,
					"tax_rate": 18,
				}
			).insert(ignore_permissions=True)
			boq.db_set({"status": "Approved", "planned_amount": 1000})
			self._sco_project = project.name
		row = frappe._dict(project=self._sco_project, impact=impact, recoverable=1, company=self.company)
		checks = review._sco_checks(row)
		return next(c for c in checks if c["text"].startswith("Adds "))

	def test_default_scope_change_share_flags_as_before(self):
		self.assertEqual(
			self._sco_check(60),
			{"ok": False, "text": f"Adds 6.0% to the approved estimate ({self._money(1000)})"},
		)
		self.assertEqual(self._sco_check(50), {"ok": True, "text": "Adds 5.0% to the approved estimate"})
		self.assertEqual(self._sco_check(10), {"ok": True, "text": "Adds 1.0% to the approved estimate"})

	def test_changed_scope_change_share_moves_the_flag(self):
		frappe.db.set_single_value(SETTINGS, "review_scope_change_share", 10)
		self.assertEqual(self._sco_check(60), {"ok": True, "text": "Adds 6.0% to the approved estimate"})
		self.assertEqual(
			self._sco_check(120),
			{"ok": False, "text": f"Adds 12.0% to the approved estimate ({self._money(1000)})"},
		)
