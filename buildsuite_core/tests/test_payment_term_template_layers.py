# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Payment terms templates, layer by layer: the template rules (the 100% total, the
milestone fields, names and links), the tender that takes a template, and who may create or edit a
template.

Each test states one rule. test_buildsuite_payment_term_template.py already covers the count, the
total, the empty case and the timing rule; this file covers the rules around them.
"""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.buildsuite_core.doctype.buildsuite_issuing_body.buildsuite_issuing_body import (
	ensure_issuing_body,
)
from buildsuite_core.tests.base import BuildSuiteTestCase

TEMPLATE = "BuildSuite Payment Term Template"


class _TemplateBase(BuildSuiteTestCase):
	def _template(self, milestones, **values):
		return frappe.get_doc(
			{
				"doctype": TEMPLATE,
				"payment_term_name": f"UAT Terms {frappe.generate_hash(length=6)}",
				"milestones": milestones,
				**values,
			}
		).insert(ignore_permissions=True)

	def _user(self, role):
		email = f"uat-terms-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


# --- Layer 1: the template rules ---------------------------------------------------------------


class TestTemplateRules(_TemplateBase):
	def test_a_milestone_needs_a_percentage(self):
		with self.assertRaises(frappe.ValidationError):
			self._template([{"payable": "On signing"}])

	def test_thirds_that_add_up_to_100_are_accepted(self):
		tpl = self._template(
			[
				{"payable": "On signing", "percentage": 33.33},
				{"payable": "Running bills", "percentage": 33.33},
				{"payable": "Running bills", "percentage": 33.34},
			]
		)
		self.assertAlmostEqual(tpl.total_percentage, 100, places=2)

	def test_a_total_of_99_point_9_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._template(
				[
					{"payable": "On signing", "percentage": 50},
					{"payable": "Running bills", "percentage": 49.9},
				]
			)

	def test_a_disabled_template_is_saved_as_disabled(self):
		tpl = self._template([{"payable": "On signing", "percentage": 100}], enabled=0)
		self.assertEqual(frappe.db.get_value(TEMPLATE, tpl.name, "enabled"), 0)

	def test_two_templates_cannot_share_a_name(self):
		tpl = self._template([{"payable": "On signing", "percentage": 100}])
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": TEMPLATE,
					"payment_term_name": tpl.payment_term_name,
					"milestones": [{"payable": "On signing", "percentage": 100}],
				}
			).insert(ignore_permissions=True)

	def test_a_project_category_must_exist(self):
		with self.assertRaises(frappe.ValidationError):
			self._template(
				[{"payable": "On signing", "percentage": 100}],
				project_category=f"UAT No Such Category {self._n}",
			)

	def test_editing_the_milestones_recounts_them_and_keeps_the_total(self):
		tpl = self._template(
			[
				{"payable": "On signing", "percentage": 50},
				{"payable": "Running bills", "percentage": 50},
			]
		)
		tpl.set("milestones", [])
		for percentage in (40, 30, 30):
			tpl.append("milestones", {"payable": "Running bills", "percentage": percentage})
		tpl.save()
		tpl.reload()
		self.assertEqual(tpl.milestones_count, 3)
		self.assertAlmostEqual(tpl.total_percentage, 100, places=2)


# --- Layer 2: the tender that takes a template --------------------------------------------------


class TestTemplateInTender(_TemplateBase):
	def _tender(self, template):
		return frappe.get_doc(
			{
				"doctype": "BuildSuite Tenders",
				"title": f"UAT bid {frappe.generate_hash(length=4)}",
				"issuing_body": ensure_issuing_body("UAT Authority"),
				"tender_reference": f"UAT/{frappe.generate_hash(length=5)}",
				"submission_deadline": add_days(nowdate(), 14),
				"payment_term_template": template,
				"buildsuite_tenders_items": [
					{"description": "Site supervision", "unit": "Nos", "qty": 1, "rate": 100}
				],
			}
		).insert(ignore_permissions=True)

	def test_a_tender_can_take_a_template(self):
		tpl = self._template([{"payable": "On signing", "percentage": 100}])
		tender = self._tender(tpl.name)
		self.assertEqual(
			frappe.db.get_value("BuildSuite Tenders", tender.name, "payment_term_template"), tpl.name
		)

	def test_a_tender_cannot_take_a_template_that_does_not_exist(self):
		with self.assertRaises(frappe.ValidationError):
			self._tender(f"UAT No Such Terms {self._n}")


# --- Layer 3: who may create or edit a template -------------------------------------------------


class TestTemplateAccess(_TemplateBase):
	def test_a_site_engineer_cannot_create_a_template(self):
		user = self._user("BuildSuite Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._as(
				user,
				lambda: frappe.get_doc(
					{
						"doctype": TEMPLATE,
						"payment_term_name": f"UAT Refused {self._n}",
						"milestones": [{"payable": "On signing", "percentage": 100}],
					}
				).insert(),
			)

	def test_an_estimator_creates_a_template(self):
		user = self._user("BuildSuite Estimator")
		name = self._as(
			user,
			lambda: frappe.get_doc(
				{
					"doctype": TEMPLATE,
					"payment_term_name": f"UAT Estimator {self._n}",
					"milestones": [{"payable": "On signing", "percentage": 100}],
				}
			)
			.insert()
			.name,
		)
		self.assertTrue(frappe.db.exists(TEMPLATE, name))

	def test_a_quantity_surveyor_edits_a_template(self):
		tpl = self._template([{"payable": "On signing", "percentage": 100}])
		user = self._user("BuildSuite QS")

		def edit():
			doc = frappe.get_doc(TEMPLATE, tpl.name)
			doc.description = "Agreed with the client"
			doc.save()

		self._as(user, edit)
		self.assertEqual(frappe.db.get_value(TEMPLATE, tpl.name, "description"), "Agreed with the client")
