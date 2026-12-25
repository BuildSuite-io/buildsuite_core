# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Quotations, layer by layer: the quotation rules (totals, required parties, payment
milestone timing), the lifecycle calls (send, accept, reject) and the status each one leaves, the
offer-status labels, and who may send, accept or reject a quotation.

Each test states one rule. test_quotation.py, test_quotation_lifecycle.py and test_tender_lifecycle.py
already cover margins, lost-reason figures, the KPI cards and the lead conversion; this file covers
the rules and refusals around the lifecycle.
"""

import frappe

from buildsuite_core.api import leads as lead_api
from buildsuite_core.api import quotation as api
from buildsuite_core.api.invoice import ensure_invoice_item
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.quotation import offer_status


class _QuotationBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.item = ensure_invoice_item()
		frappe.db.delete("Item Price", {"item_code": self.item})

	def _lead(self):
		return lead_api.create_lead(first_name=f"UAT Quote {frappe.generate_hash(length=6)}")["name"]

	def _line(self, qty=1, rate=500):
		return {
			"item_code": self.item,
			"item_name": "Site supervision",
			"description": "Site supervision",
			"uom": "Nos",
			"qty": qty,
			"price_list_rate": rate,
			"margin_type": "Percentage",
			"margin_rate_or_amount": 0,
			"source": "Manual",
		}

	def _draft(self, lead=None, items=None, **values):
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Lead",
				"party_name": self._lead() if lead is None else lead,
				"title": "UAT offer",
				"items": items if items is not None else [self._line(qty=2)],
				**values,
			}
		)
		doc.insert()
		return doc

	def _sent(self, **values):
		doc = self._draft(**values)
		api.send_quotation(doc.name)
		return doc

	def _user(self, role):
		email = f"uat-quote-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the quotation rules (validate, totals, milestone timing) -------------------------


class TestQuotationRules(_QuotationBase):
	def test_the_offer_label_follows_the_draft_sent_and_cancelled_states(self):
		self.assertEqual(offer_status(0, "Draft"), "Draft")
		self.assertEqual(offer_status(1, "Open"), "Sent")
		self.assertEqual(offer_status(1, "Replied"), "Sent")
		self.assertEqual(offer_status(2, "Cancelled"), "Cancelled")

	def test_the_offer_label_is_accepted_once_the_accepted_date_is_set(self):
		self.assertEqual(offer_status(1, "Open", "2026-12-01 10:00:00"), "Accepted")

	def test_a_lost_offer_reads_as_rejected_even_with_an_accepted_date(self):
		self.assertEqual(offer_status(1, "Lost", "2026-12-01 10:00:00"), "Rejected")

	def test_an_expired_offer_reads_as_expired(self):
		self.assertEqual(offer_status(1, "Expired"), "Expired")

	def test_the_total_is_the_sum_of_the_lines(self):
		doc = self._draft(items=[self._line(qty=2, rate=500), self._line(qty=1, rate=300)])
		self.assertEqual(doc.total, 1300)
		self.assertEqual(doc.grand_total, 1300)

	def test_a_quotation_needs_at_least_one_line(self):
		with self.assertRaises(frappe.ValidationError):
			self._draft(items=[])

	def test_a_quotation_to_a_lead_needs_the_lead(self):
		with self.assertRaises(frappe.ValidationError):
			self._draft(lead="")

	def test_a_milestone_on_a_date_keeps_its_day_count_and_drops_its_stage(self):
		doc = self._draft(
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

	def test_a_milestone_on_a_stage_keeps_its_stage_and_drops_its_day_count(self):
		doc = self._draft(
			payment_milestones=[
				{
					"description": "Plinth",
					"payable": "Stage completes",
					"stage": "Plinth",
					"days_after_project_start": 30,
					"percentage": 40,
				}
			]
		)
		row = doc.payment_milestones[0]
		self.assertEqual(row.stage, "Plinth")
		self.assertIsNone(row.days_after_project_start)


# --- Layer 2: the lifecycle calls and what each one leaves behind ------------------------------


class TestQuotationLifecycle(_QuotationBase):
	def test_send_submits_the_draft_and_leaves_it_open(self):
		doc = self._draft()
		api.send_quotation(doc.name)
		doc.reload()
		self.assertEqual(doc.docstatus, 1)
		self.assertIn(doc.status, ("Open", "Replied"))
		self.assertEqual(offer_status(doc.docstatus, doc.status, doc.accepted_on), "Sent")

	def test_a_sent_quotation_cannot_be_sent_again(self):
		doc = self._sent()
		with self.assertRaises(frappe.ValidationError):
			api.send_quotation(doc.name)

	def test_accept_records_the_date_and_a_comment(self):
		doc = self._sent()
		api.accept_quotation(doc.name)
		doc.reload()
		self.assertTrue(doc.accepted_on)
		comments = frappe.get_all(
			"Comment",
			filters={"reference_doctype": "Quotation", "reference_name": doc.name, "comment_type": "Comment"},
			pluck="content",
		)
		self.assertTrue(any("Accepted by the client" in c for c in comments))

	def test_a_quotation_cannot_be_accepted_twice(self):
		doc = self._sent()
		api.accept_quotation(doc.name)
		with self.assertRaises(frappe.ValidationError):
			api.accept_quotation(doc.name)

	def test_a_cancelled_quotation_cannot_be_accepted(self):
		doc = self._sent()
		doc.reload()
		doc.cancel()
		with self.assertRaises(frappe.ValidationError):
			api.accept_quotation(doc.name)

	def test_reject_with_only_a_detailed_reason_is_refused(self):
		doc = self._sent()
		with self.assertRaises(frappe.ValidationError):
			api.reject_quotation(doc.name, None, None, "Budget moved to next year")
		doc.reload()
		self.assertEqual(offer_status(doc.docstatus, doc.status, doc.accepted_on), "Sent")

	def test_reject_keeps_the_competitor_that_won(self):
		competitor = frappe.get_doc(
			{"doctype": "Competitor", "competitor_name": f"UAT Rival {self._n}"}
		).insert(ignore_permissions=True)
		doc = self._sent()
		reason = (
			frappe.get_doc(
				{
					"doctype": "Quotation Lost Reason",
					"order_lost_reason": f"UAT Lost {frappe.generate_hash(length=6)}",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		api.reject_quotation(
			doc.name, frappe.as_json([reason]), frappe.as_json([competitor.name]), "Cheaper bid"
		)
		doc.reload()
		self.assertEqual([c.competitor for c in doc.competitors], [competitor.name])

	def test_a_draft_cannot_be_rejected(self):
		doc = self._draft()
		with self.assertRaises(frappe.ValidationError):
			api.reject_quotation(doc.name, None, None, "Not sent yet")


# --- Layer 3: who may send, accept or reject ---------------------------------------------------


class TestQuotationAccess(_QuotationBase):
	def test_a_site_engineer_cannot_send_a_quotation(self):
		draft = self._draft()
		user = self._user("BuildSuite Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.send_quotation, draft.name)
		self.assertEqual(frappe.db.get_value("Quotation", draft.name, "docstatus"), 0)

	def test_a_project_manager_reads_quotations_but_cannot_send_or_reject(self):
		draft = self._draft()
		user = self._user("BuildSuite PM")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.send_quotation, draft.name)
		sent = self._sent()
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.reject_quotation, sent.name, None, None, "No")

	def test_an_estimator_sends_and_accepts_a_quotation(self):
		draft = self._draft()
		user = self._user("BuildSuite Estimator")
		self._as(user, api.send_quotation, draft.name)
		self.assertEqual(frappe.db.get_value("Quotation", draft.name, "docstatus"), 1)
		self._as(user, api.accept_quotation, draft.name)
		self.assertTrue(frappe.db.get_value("Quotation", draft.name, "accepted_on"))

	def test_a_quantity_surveyor_rejects_a_sent_quotation(self):
		sent = self._sent()
		user = self._user("BuildSuite QS")
		reason = (
			frappe.get_doc(
				{
					"doctype": "Quotation Lost Reason",
					"order_lost_reason": f"UAT Lost {frappe.generate_hash(length=6)}",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self._as(user, api.reject_quotation, sent.name, frappe.as_json([reason]), None, "Lost on price")
		self.assertEqual(
			offer_status(
				*frappe.db.get_value("Quotation", sent.name, ["docstatus", "status", "accepted_on"])
			),
			"Rejected",
		)
