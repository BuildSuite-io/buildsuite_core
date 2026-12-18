# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Tenders, layer by layer: the tender rules (status on create, totals and sell rates, the
deadline check, milestone timing), the lifecycle moves beyond the basic ones, the calls the Tenders
list makes, and who may create, move or copy a tender.

Each test states one rule. test_tender_lifecycle.py and test_tender_company.py already cover the
basic lifecycle, the freeze, the delete rule, copying and the list figures; this file covers the
rules and refusals around them.
"""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import tender as api
from buildsuite_core.buildsuite_core.doctype.buildsuite_issuing_body.buildsuite_issuing_body import (
	ensure_issuing_body,
)
from buildsuite_core.tests.base import BuildSuiteTestCase

TENDER = "BuildSuite Tenders"


class _TenderBase(BuildSuiteTestCase):
	def _values(self, deadline_in=14, **values):
		return {
			"doctype": TENDER,
			"title": f"UAT bid {frappe.generate_hash(length=4)}",
			"issuing_body": ensure_issuing_body("UAT Authority"),
			"tender_reference": f"UAT/{frappe.generate_hash(length=5)}",
			"submission_deadline": add_days(nowdate(), deadline_in),
			"buildsuite_tenders_items": [
				{"description": "Site supervision", "unit": "Nos", "qty": 1, "rate": 100}
			],
			**values,
		}

	def _tender(self, deadline_in=14, **values):
		return frappe.get_doc(self._values(deadline_in, **values)).insert(ignore_permissions=True)

	def _move(self, doc, *statuses):
		for status in statuses:
			api.set_tender_status(doc.name, status)
		doc.reload()
		return doc

	def _user(self, role):
		email = f"uat-tender-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the tender rules (controller: status, totals, dates, milestone timing) ----------


class TestTenderRules(_TenderBase):
	def test_a_new_tender_starts_as_a_draft_whatever_status_is_asked(self):
		doc = self._tender(status="Awarded")
		self.assertEqual(doc.status, "Draft")

	def test_the_totals_add_up_from_the_lines(self):
		doc = self._tender(
			margin_percent=20,
			tax_percent=18,
			buildsuite_tenders_items=[
				{"description": "Masonry", "unit": "Nos", "qty": 2, "rate": 100},
				{"description": "Plaster", "unit": "Nos", "qty": 3, "rate": 50},
			],
		)
		self.assertEqual(doc.items_count, 2)
		self.assertEqual(doc.subtotal, 350)
		self.assertAlmostEqual(doc.bid_before_tax, 420, places=2)
		self.assertAlmostEqual(doc.margin_amount, 70, places=2)
		self.assertAlmostEqual(doc.tax_amount, 75.6, places=2)
		self.assertAlmostEqual(doc.bid_value, 495.6, places=2)

	def test_each_line_gets_its_sell_rate_and_amount(self):
		doc = self._tender(
			margin_percent=20,
			buildsuite_tenders_items=[{"description": "Masonry", "unit": "Nos", "qty": 2, "rate": 100}],
		)
		row = doc.buildsuite_tenders_items[0]
		self.assertAlmostEqual(row.sell_rate, 120, places=2)
		self.assertAlmostEqual(row.amount, 240, places=2)

	def test_editing_a_draft_rate_moves_the_totals(self):
		doc = self._tender(margin_percent=10)
		doc.buildsuite_tenders_items[0].rate = 200
		doc.save()
		doc.reload()
		self.assertAlmostEqual(doc.subtotal, 200, places=2)
		self.assertAlmostEqual(doc.bid_before_tax, 220, places=2)

	def test_a_deadline_before_the_issue_date_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._tender(date_issued=nowdate(), submission_deadline=add_days(nowdate(), -1))

	def test_a_deadline_on_the_issue_date_is_allowed(self):
		doc = self._tender(date_issued=nowdate(), submission_deadline=nowdate())
		self.assertTrue(doc.name)

	def test_a_milestone_keeps_only_the_timing_its_payable_uses(self):
		doc = self._tender(
			payment_milestones=[
				{
					"description": "Advance",
					"payable": "On a date",
					"stage": "Plinth",
					"days_after_project_start": 30,
					"percentage": 30,
				}
			]
		)
		row = doc.payment_milestones[0]
		self.assertIsNone(row.stage)
		self.assertEqual(row.days_after_project_start, 30)


# --- Layer 2: the lifecycle moves beyond the basic ones, and what each leaves behind ----------


class TestTenderLifecycle(_TenderBase):
	def test_a_submitted_tender_can_be_withdrawn_to_draft_and_edited(self):
		doc = self._move(self._tender(), "Submitted", "Draft")
		self.assertEqual(doc.status, "Draft")
		doc.margin_percent = 15
		doc.save()

	def test_under_evaluation_cannot_go_back_to_submitted(self):
		doc = self._move(self._tender(), "Submitted", "Under Evaluation")
		with self.assertRaises(frappe.ValidationError):
			api.set_tender_status(doc.name, "Submitted")

	def test_a_tender_under_evaluation_can_be_rejected(self):
		doc = self._move(self._tender(), "Submitted", "Under Evaluation", "Rejected")
		self.assertEqual(doc.status, "Rejected")

	def test_a_rejected_tender_can_be_deleted(self):
		doc = self._move(self._tender(), "Submitted", "Rejected")
		frappe.delete_doc(TENDER, doc.name)
		self.assertFalse(frappe.db.exists(TENDER, doc.name))

	def test_a_move_to_an_unknown_status_is_refused(self):
		doc = self._tender()
		with self.assertRaises(frappe.ValidationError):
			api.set_tender_status(doc.name, "Shortlisted")
		self.assertEqual(frappe.db.get_value(TENDER, doc.name, "status"), "Draft")

	def test_a_copy_has_no_project_and_starts_as_a_draft_after_an_award(self):
		project = self._make_project(company=self.company)
		src = self._move(self._tender(project=project.name), "Submitted", "Under Evaluation", "Awarded")
		copy = frappe.get_doc(TENDER, api.copy_tender(src.name)["name"])
		self.assertEqual(copy.status, "Draft")
		self.assertFalse(copy.project)
		self.assertEqual(frappe.db.get_value(TENDER, src.name, "project"), project.name)

	def test_a_tender_past_its_deadline_is_flagged_overdue_on_the_list(self):
		overdue = self._tender(deadline_in=-2, date_issued=add_days(nowdate(), -30))
		row = next(d for d in api.tender_kpis()["due_soon"] if d["name"] == overdue.name)
		self.assertTrue(row["overdue"])

	def test_a_tender_due_in_more_than_a_week_is_not_on_the_list(self):
		later = self._tender(deadline_in=30)
		self.assertNotIn(later.name, [d["name"] for d in api.tender_kpis()["due_soon"]])

	def test_a_submitted_tender_is_not_due_soon_even_near_its_deadline(self):
		doc = self._move(self._tender(deadline_in=2), "Submitted")
		self.assertNotIn(doc.name, [d["name"] for d in api.tender_kpis()["due_soon"]])

	def test_awarding_a_tender_takes_its_deposit_out_of_the_stake(self):
		before = api.tender_kpis()["emd_at_stake"]
		doc = self._tender(emd_amount=500)
		self.assertAlmostEqual(api.tender_kpis()["emd_at_stake"] - before, 500, places=2)
		self._move(doc, "Submitted", "Under Evaluation", "Awarded")
		self.assertAlmostEqual(api.tender_kpis()["emd_at_stake"], before, places=2)


# --- Layer 3: who may create, move and copy a tender --------------------------------------------


class TestTenderAccess(_TenderBase):
	def test_a_site_engineer_cannot_move_a_tender(self):
		doc = self._tender()
		user = self._user("BuildSuite Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.set_tender_status, doc.name, "Submitted")
		self.assertEqual(frappe.db.get_value(TENDER, doc.name, "status"), "Draft")

	def test_a_project_manager_cannot_award_a_tender(self):
		doc = self._move(self._tender(), "Submitted", "Under Evaluation")
		user = self._user("BuildSuite PM")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.set_tender_status, doc.name, "Awarded")
		self.assertEqual(frappe.db.get_value(TENDER, doc.name, "status"), "Under Evaluation")

	def test_a_project_manager_cannot_copy_a_tender(self):
		doc = self._move(self._tender(), "Submitted")
		user = self._user("BuildSuite PM")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.copy_tender, doc.name)

	def test_an_estimator_creates_and_submits_a_tender(self):
		user = self._user("BuildSuite Estimator")
		values = self._values()
		name = self._as(user, self._insert_as_user, values)
		self.assertEqual(frappe.db.get_value(TENDER, name, "status"), "Draft")
		self._as(user, api.set_tender_status, name, "Submitted")
		self.assertEqual(frappe.db.get_value(TENDER, name, "status"), "Submitted")

	def test_a_quantity_surveyor_can_award_a_tender(self):
		doc = self._move(self._tender(), "Submitted", "Under Evaluation")
		user = self._user("BuildSuite QS")
		self._as(user, api.set_tender_status, doc.name, "Awarded")
		self.assertEqual(frappe.db.get_value(TENDER, doc.name, "status"), "Awarded")

	def _insert_as_user(self, values):
		"""Insert a tender without ignore_permissions, so the logged-in user's rights apply."""
		return frappe.get_doc(values).insert().name
