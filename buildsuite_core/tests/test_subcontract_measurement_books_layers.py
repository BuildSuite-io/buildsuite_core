# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontract "Measurement Books" tile, in layers: the figures the list shows, sending a draft
back to whoever measured it, and who may raise, certify or revert a book.

The quantity arithmetic, certify, revert, the billed-book block and delete are already in
test_measurement_book.py; these tests cover the rest of the tile."""

import frappe
from frappe.utils import flt

from buildsuite_core.api import subcontract as api
from buildsuite_core.tests.base import BuildSuiteTestCase

MEASUREMENT_BOOK = "Measurement Book"


class _MeasurementBookBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.sub = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"MB Sub {self._n} {frappe.generate_hash(length=4)}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
			}
		).insert(ignore_permissions=True)
		self.wo, self.line = self._submitted_wo()

	def _submitted_wo(self):
		name = api.save_work_order(
			subcontractor=self.sub.name,
			project=self.project,
			date="2026-07-20",
			retention_percent=5,
			lines=frappe.as_json([{"scope": "Tiling", "uom": "Nos", "qty": 100, "rate": 85}]),
		)["name"]
		api.submit_work_order(name)
		return name, frappe.get_doc("Subcontractor Work Order", name).lines[0].name

	def _book(self, nos=2, submit_as=None):
		"""A draft book with one measured entry. nos x 3 x 2 x 1 = 6 per nos."""
		entries = [
			{
				"description": "Bay",
				"work_order_line": self.line,
				"uom": "Nos",
				"nos": nos,
				"length": 3,
				"breadth": 2,
				"depth": 1,
			}
		]
		return api.save_measurement_book(
			work_order=self.wo,
			project=self.project,
			date="2026-07-21",
			measured_by=submit_as,
			entries=frappe.as_json(entries),
		)["name"]

	def _user(self, role):
		email = f"uat-mb-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


# --- Layer 1: the figures the list shows ---------------------------------------------------------


class TestMeasurementBookFigures(_MeasurementBookBase):
	def test_the_entry_count_is_per_book(self):
		two = self._book()
		one = api.save_measurement_book(
			work_order=self.wo,
			project=self.project,
			date="2026-07-22",
			entries=frappe.as_json(
				[{"description": "Slab", "work_order_line": self.line, "uom": "Nos", "quantity": 4}]
			),
		)["name"]
		counts = api.measurement_book_entry_counts()
		self.assertEqual(counts[two], 1)
		self.assertEqual(counts[one], 1)

	def test_the_quantity_is_nos_times_length_breadth_and_depth(self):
		book = self._book(nos=2)
		out = api.get_measurement_book(book)
		self.assertEqual(flt(out["entries"][0]["quantity"]), 12)  # 2 x 3 x 2 x 1


# --- Layer 2: sending a draft back -------------------------------------------------------------


class TestMeasurementBookSendBack(_MeasurementBookBase):
	def test_a_send_back_keeps_the_book_a_draft_and_leaves_the_reason_on_it(self):
		book = self._book()
		out = api.send_back_measurement_book(book, "Bay 2 is missing a dimension")
		self.assertEqual(out["status"], "Draft")
		reasons = frappe.get_all(
			"Comment",
			filters={"reference_doctype": MEASUREMENT_BOOK, "reference_name": book},
			pluck="content",
		)
		self.assertTrue(any("Bay 2 is missing a dimension" in (r or "") for r in reasons))

	def test_a_send_back_needs_a_reason(self):
		book = self._book()
		self.assertRaises(frappe.ValidationError, api.send_back_measurement_book, book, "   ")

	def test_a_certified_book_cannot_be_sent_back(self):
		book = self._book()
		api.certify_measurement_book(book)
		self.assertRaises(frappe.ValidationError, api.send_back_measurement_book, book, "Please re-measure")


# --- Layer 3: who may raise, certify and revert -----------------------------------------------


class TestMeasurementBookAccess(_MeasurementBookBase):
	def test_a_site_engineer_raises_a_book_but_cannot_certify_it(self):
		engineer = self._user("BuildSuite Site Engineer")
		payload = frappe.as_json(
			[{"description": "Bay", "work_order_line": self.line, "uom": "Nos", "quantity": 5}]
		)
		book = self._as(
			engineer,
			api.save_measurement_book,
			work_order=self.wo,
			project=self.project,
			date="2026-07-23",
			entries=payload,
		)["name"]
		self.assertEqual(frappe.db.get_value(MEASUREMENT_BOOK, book, "status"), "Draft")
		self.assertRaises(frappe.PermissionError, self._as, engineer, api.certify_measurement_book, book)

	def test_an_estimator_reads_books_but_cannot_raise_one(self):
		estimator = self._user("BuildSuite Estimator")
		book = self._book()
		self.assertEqual(self._as(estimator, api.get_measurement_book, book)["name"], book)
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			estimator,
			api.save_measurement_book,
			work_order=self.wo,
			project=self.project,
			date="2026-07-24",
			entries=frappe.as_json([]),
		)

	def test_a_quantity_surveyor_certifies_and_reverts(self):
		qs = self._user("BuildSuite QS")
		book = self._book()
		self.assertEqual(self._as(qs, api.certify_measurement_book, book)["status"], "Certified")
		self.assertEqual(self._as(qs, api.revert_measurement_book, book)["status"], "Draft")
