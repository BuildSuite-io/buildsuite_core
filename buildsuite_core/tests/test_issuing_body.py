# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A tender's Issuing body is a BuildSuite Issuing Body record: a tender must name one that exists;
code that names a body itself creates it; the patch turns existing tenders' bodies into records."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.buildsuite_core.doctype.buildsuite_issuing_body.buildsuite_issuing_body import (
	ISSUING_BODY,
	ensure_issuing_body,
)
from buildsuite_core.patches import issuing_bodies_from_tenders
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestIssuingBody(BuildSuiteTestCase):
	def _tender(self, body):
		return frappe.get_doc(
			{
				"doctype": "BuildSuite Tenders",
				"title": "UAT bid",
				"issuing_body": body,
				"tender_reference": f"UAT/{frappe.generate_hash(length=5)}",
				"submission_deadline": add_days(nowdate(), 14),
				"buildsuite_tenders_items": [
					{"description": "Site supervision", "unit": "Nos", "qty": 1, "rate": 100}
				],
			}
		).insert(ignore_permissions=True)

	def test_a_tender_names_an_issuing_body_record(self):
		body = ensure_issuing_body(f"UAT Highways Board {self._n}")
		self.assertEqual(self._tender(body).issuing_body, body)
		with self.assertRaises(frappe.LinkValidationError):
			self._tender(f"Nobody {self._n}")

	def test_ensure_issuing_body_creates_once_and_trims(self):
		name = f"UAT Water Authority {self._n}"
		self.assertEqual(ensure_issuing_body(f"  {name} "), name)
		self.assertEqual(ensure_issuing_body(name), name)
		self.assertEqual(frappe.db.count(ISSUING_BODY, {"name": name}), 1)
		self.assertIsNone(ensure_issuing_body("  "))

	def test_the_patch_makes_records_of_existing_bodies(self):
		body = ensure_issuing_body(f"UAT Port Trust {self._n}")
		tender = self._tender(body)
		# a tender from before the link: a body with no record, typed with stray spaces
		old = f"UAT Metro Rail {self._n}"
		frappe.db.set_value(
			"BuildSuite Tenders", tender.name, "issuing_body", f" {old} ", update_modified=False
		)
		issuing_bodies_from_tenders.execute()
		self.assertTrue(frappe.db.exists(ISSUING_BODY, old))
		self.assertEqual(frappe.db.get_value("BuildSuite Tenders", tender.name, "issuing_body"), old)
