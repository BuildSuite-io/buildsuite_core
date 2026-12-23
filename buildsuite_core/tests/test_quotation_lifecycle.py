# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The quotation lifecycle on top of Sales > Leads: send, accept (converts the lead), reject with
a reason; the offer-status labels and list filters; lead notes on ERPNext's CRM Note table; and a
project needing a real customer behind the winning quotation."""

import frappe

from buildsuite_core.api import leads as lead_api
from buildsuite_core.api import quotation as quotation_api
from buildsuite_core.api.invoice import ensure_invoice_item
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.quotation import OFFER_STATUS_FILTERS, OFFER_STATUSES, offer_status


class TestQuotationLifecycle(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.item = ensure_invoice_item()
		frappe.db.delete("Item Price", {"item_code": self.item})
		# Ten digits that no fixture uses, so a conversion never links someone else's customer.
		self.mobile = "+91 9" + str(int(frappe.generate_hash(length=6), 16) % 10**9).zfill(9)

	def _lead(self, **values):
		values.setdefault("first_name", f"UAT {self._n}")
		values.setdefault("mobile_no", self.mobile)
		return frappe.get_doc("Lead", lead_api.create_lead(**values)["name"])

	def _quotation(self, lead):
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Lead",
				"party_name": lead.name,
				"title": "UAT offer",
				"items": [
					{
						"item_code": self.item,
						"item_name": "Site supervision",
						"description": "Site supervision",
						"uom": "Nos",
						"qty": 2,
						"price_list_rate": 500,
					}
				],
			}
		)
		doc.insert()
		return doc

	# --- the quotation moves the lead --------------------------------------------------
	def test_sending_a_quotation_puts_the_lead_in_quotation(self):
		lead = self._lead()
		q = self._quotation(lead)
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Draft")
		quotation_api.send_quotation(q.name)
		q.reload()
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Sent")
		self.assertEqual(frappe.db.get_value("Lead", lead.name, "status"), "Quotation")

	def test_accepting_converts_the_lead_and_labels_the_offer_accepted(self):
		lead = self._lead()
		q = self._quotation(lead)
		quotation_api.send_quotation(q.name)
		res = quotation_api.accept_quotation(q.name)
		q.reload()
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Accepted")
		self.assertEqual(frappe.db.get_value("Lead", lead.name, "status"), "Converted")
		self.assertEqual(frappe.db.get_value("Customer", res["customer"], "lead_name"), lead.name)
		with self.assertRaises(frappe.ValidationError):
			quotation_api.accept_quotation(q.name)

	def test_accepting_a_draft_is_refused(self):
		q = self._quotation(self._lead())
		with self.assertRaises(frappe.ValidationError):
			quotation_api.accept_quotation(q.name)

	def test_rejecting_needs_a_reason_and_leaves_the_lead_lost(self):
		lead = self._lead()
		q = self._quotation(lead)
		quotation_api.send_quotation(q.name)
		with self.assertRaises(frappe.ValidationError):
			quotation_api.reject_quotation(q.name)
		with self.assertRaises(frappe.ValidationError):  # a few words alone are not enough
			quotation_api.reject_quotation(q.name, None, None, "Went with a cheaper builder")
		reason = frappe.get_doc(
			{"doctype": "Quotation Lost Reason", "order_lost_reason": f"Too dear {self._n}"}
		).insert(ignore_permissions=True)
		quotation_api.reject_quotation(
			q.name, frappe.as_json([reason.name]), None, "Went with a cheaper builder"
		)
		q.reload()
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Rejected")
		self.assertEqual([r.lost_reason for r in q.lost_reasons], [reason.name])
		self.assertEqual(frappe.db.get_value("Lead", lead.name, "status"), "Lost Quotation")

	def test_an_accepted_offer_cannot_be_rejected(self):
		q = self._quotation(self._lead())
		quotation_api.send_quotation(q.name)
		quotation_api.accept_quotation(q.name)
		with self.assertRaises(frappe.ValidationError):
			quotation_api.reject_quotation(q.name, None, None, "changed our minds")

	def test_accepted_survives_the_expiry_job(self):
		q = self._quotation(self._lead())
		quotation_api.send_quotation(q.name)
		quotation_api.accept_quotation(q.name)
		frappe.db.set_value("Quotation", q.name, "status", "Expired")  # what ERPNext's daily job does
		q.reload()
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Accepted")

	def test_status_labels_and_filters_come_from_one_table(self):
		self.assertEqual(set(OFFER_STATUS_FILTERS), set(OFFER_STATUSES))
		lead = self._lead()
		sent = self._quotation(lead)
		quotation_api.send_quotation(sent.name)
		won = self._quotation(lead)
		quotation_api.send_quotation(won.name)
		quotation_api.accept_quotation(won.name)
		draft = self._quotation(lead)
		for label in OFFER_STATUSES:
			names = set(frappe.get_all("Quotation", filters=OFFER_STATUS_FILTERS[label], pluck="name"))
			for q in (draft, sent, won):
				row = frappe.db.get_value(
					"Quotation", q.name, ["docstatus", "status", "accepted_on"], as_dict=True
				)
				self.assertEqual(
					q.name in names,
					offer_status(row.docstatus, row.status, row.accepted_on) == label,
					f"{label}: filter and label disagree on {q.name}",
				)

	# --- notes (ERPNext's CRM Note table) ----------------------------------------------
	def test_notes_are_added_edited_and_deleted(self):
		lead = self._lead()
		[note] = lead_api.add_note(lead.name, "<p>Wants a two-storey house</p>")
		self.assertEqual(note["added_by"], frappe.session.user)
		[edited] = lead_api.edit_note(lead.name, str(note["name"]), "<p>Wants a three-storey house</p>")
		self.assertIn("three-storey", edited["note"])
		self.assertEqual([n["name"] for n in lead_api.get_lead(lead.name)["notes"]], [note["name"]])
		self.assertEqual(lead_api.delete_note(lead.name, str(note["name"])), [])
		with self.assertRaises(frappe.ValidationError):
			lead_api.add_note(lead.name, "  ")

	# --- a project needs a customer ---------------------------------------------------
	def test_a_project_cannot_be_made_from_a_quotation_to_an_unconverted_lead(self):
		from buildsuite_core.api.boq import _customer_of_won_quotation

		lead = self._lead()
		q = self._quotation(lead)
		won = {"doctype": "Quotation", "name": q.name}
		with self.assertRaises(frappe.ValidationError):
			_customer_of_won_quotation(won)
		quotation_api.send_quotation(q.name)
		res = quotation_api.accept_quotation(q.name)
		self.assertEqual(_customer_of_won_quotation(won), res["customer"])

	def test_a_quotation_to_a_customer_names_that_customer(self):
		from buildsuite_core.api.boq import _customer_of_won_quotation

		customer = self._make_customer()
		q = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Customer",
				"party_name": customer.name,
				"title": "UAT offer",
				"items": [
					{
						"item_code": self.item,
						"item_name": "x",
						"description": "x",
						"uom": "Nos",
						"qty": 1,
						"price_list_rate": 1,
					}
				],
			}
		).insert()
		self.assertEqual(_customer_of_won_quotation({"doctype": "Quotation", "name": q.name}), customer.name)
		self.assertIsNone(_customer_of_won_quotation({"doctype": "BuildSuite Tenders", "name": "x"}))

	def test_accepting_without_the_right_to_create_customers_leaves_the_lead_waiting(self):
		lead = self._lead()
		q = self._quotation(lead)
		quotation_api.send_quotation(q.name)
		original = frappe.has_permission

		def deny_customer_create(doctype=None, ptype=None, *a, **kw):
			if doctype == "Customer" and ptype == "create":
				return False
			return original(doctype, ptype, *a, **kw)

		frappe.has_permission = deny_customer_create
		try:
			res = quotation_api.accept_quotation(q.name)
		finally:
			frappe.has_permission = original
		q.reload()
		self.assertIsNone(res["customer"])
		self.assertEqual(offer_status(q.docstatus, q.status, q.accepted_on), "Accepted")
		self.assertNotEqual(frappe.db.get_value("Lead", lead.name, "status"), "Converted")

	# --- why we lose: the list's lost-reason chips and filter -----------------------------
	def _lost_reason(self, label):
		return (
			frappe.get_doc({"doctype": "Quotation Lost Reason", "order_lost_reason": f"{label} {self._n}"})
			.insert(ignore_permissions=True)
			.name
		)

	def _rejected(self, lead, reasons):
		q = self._quotation(lead)
		quotation_api.send_quotation(q.name)
		quotation_api.reject_quotation(q.name, frappe.as_json(reasons), None, "Lost it")
		return q

	def _persona(self, role):
		email = f"lost-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Lost",
				"user_type": "System User",
				"send_welcome_email": 0,
				"roles": [{"role": role}] if role else [],
			}
		).insert(ignore_permissions=True)
		return email

	def _stats_for(self, reasons):
		return {s["reason"]: s for s in quotation_api.quotation_lost_reason_stats() if s["reason"] in reasons}

	def test_lost_reason_stats_count_rejected_quotations_per_reason(self):
		lead = self._lead()
		price, rival = self._lost_reason("Price"), self._lost_reason("Rival")
		a = self._rejected(lead, [price])
		b = self._rejected(lead, [price, rival])
		# Neither a sent quotation nor a won one counts.
		quotation_api.send_quotation(self._quotation(lead).name)

		stats = self._stats_for({price, rival})
		self.assertEqual(stats[price]["count"], 2)
		self.assertEqual(stats[rival]["count"], 1)
		self.assertAlmostEqual(stats[price]["value"], a.base_grand_total + b.base_grand_total)
		self.assertAlmostEqual(stats[rival]["value"], b.base_grand_total)
		# Most frequent first.
		order = [s["reason"] for s in quotation_api.quotation_lost_reason_stats()]
		self.assertLess(order.index(price), order.index(rival))

	def test_the_lost_reason_filter_narrows_the_list_on_the_server(self):
		"""The exact filters QuotationsListView sends for a picked reason: Rejected plus the
		reason on the child table, through get_list (rows) and reportview.get_count (the total)."""
		from frappe.desk.reportview import get_count

		lead = self._lead()
		price, rival = self._lost_reason("Price"), self._lost_reason("Rival")
		a = self._rejected(lead, [price])
		b = self._rejected(lead, [price, rival])
		filters = [
			["docstatus", "=", 1],
			["status", "=", "Lost"],
			["Quotation Lost Reason Detail", "lost_reason", "=", rival],
		]
		names = set(frappe.get_list("Quotation", filters=filters, pluck="name"))
		self.assertEqual(names, {b.name})
		self.assertNotIn(a.name, names)
		# get_count reads its arguments from the request, as the list's call sends them.
		saved = frappe.local.form_dict
		frappe.local.form_dict = frappe._dict(doctype="Quotation", filters=frappe.as_json(filters))
		try:
			self.assertEqual(get_count(), 1)
		finally:
			frappe.local.form_dict = saved

	def test_each_row_reads_its_own_lost_reasons(self):
		lead = self._lead()
		price, rival = self._lost_reason("Price"), self._lost_reason("Rival")
		b = self._rejected(lead, [price, rival])
		sent = self._quotation(lead)
		got = quotation_api.quotation_lost_reasons(frappe.as_json([b.name, sent.name]))
		self.assertEqual(sorted(got[b.name]), sorted([price, rival]))
		self.assertNotIn(sent.name, got)
		self.assertEqual(quotation_api.quotation_lost_reasons("[]"), {})

	def test_lost_reason_stats_follow_the_readers_permissions(self):
		lead = self._lead()
		price = self._lost_reason("Price")
		q = self._rejected(lead, [price])
		pm, outsider = self._persona("BuildSuite PM"), self._persona("BuildSuite Store Keeper")
		try:
			frappe.set_user(pm)  # reads quotations
			self.assertEqual(self._stats_for({price})[price]["count"], 1)
			frappe.set_user(outsider)  # no read on Quotation
			with self.assertRaises(frappe.PermissionError):
				quotation_api.quotation_lost_reason_stats()
			with self.assertRaises(frappe.PermissionError):
				quotation_api.quotation_lost_reasons([q.name])
		finally:
			frappe.set_user("Administrator")
