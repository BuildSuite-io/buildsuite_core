# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Why we lose, layer by layer: the lost-reason figures on the Quotations list (which
rejections count, how each is valued and sorted), the reason lookup the list uses, ERPNext's Lost
Quotations report behind the tile, and who may see the figures and open the report.

Each test states one rule. test_quotation_lifecycle.py already covers the basic counts and the list
filter; this file covers the rules around them.
"""

import frappe

from buildsuite_core.api import leads as lead_api
from buildsuite_core.api import quotation as api
from buildsuite_core.api.invoice import ensure_invoice_item
from buildsuite_core.tests.base import BuildSuiteTestCase


class _WhyBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.item = ensure_invoice_item()
		frappe.db.delete("Item Price", {"item_code": self.item})

	def _reason(self, label=None):
		return (
			frappe.get_doc(
				{
					"doctype": "Quotation Lost Reason",
					"order_lost_reason": label or f"UAT Reason {frappe.generate_hash(length=6)}",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _competitor(self):
		return (
			frappe.get_doc(
				{"doctype": "Competitor", "competitor_name": f"UAT Rival {frappe.generate_hash(length=6)}"}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _sent(self, qty=2, rate=500):
		lead = lead_api.create_lead(first_name=f"UAT Lost {frappe.generate_hash(length=6)}")["name"]
		doc = frappe.get_doc(
			{
				"doctype": "Quotation",
				"quotation_to": "Lead",
				"party_name": lead,
				"title": "UAT offer",
				"items": [
					{
						"item_code": self.item,
						"item_name": "Site supervision",
						"description": "Site supervision",
						"uom": "Nos",
						"qty": qty,
						"price_list_rate": rate,
					}
				],
			}
		)
		doc.insert()
		api.send_quotation(doc.name)
		doc.reload()
		return doc

	def _stats(self):
		return {s["reason"]: s for s in api.quotation_lost_reason_stats()}

	def _user(self, role):
		email = f"uat-lost-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: which rejections count, and how they are valued and sorted --------------------------


class TestLostReasonFigures(_WhyBase):
	def test_a_rejection_adds_one_to_its_reason(self):
		reason = self._reason()
		before = self._stats().get(reason, {"count": 0})["count"]
		api.reject_quotation(self._sent().name, frappe.as_json([reason]), None, None)
		self.assertEqual(self._stats()[reason]["count"], before + 1)

	def test_a_quotation_with_two_reasons_counts_under_each(self):
		first, second = self._reason(), self._reason()
		quotation = self._sent(qty=2, rate=500)
		api.reject_quotation(quotation.name, frappe.as_json([first, second]), None, None)
		stats = self._stats()
		self.assertEqual(stats[first]["count"], 1)
		self.assertEqual(stats[second]["count"], 1)
		self.assertAlmostEqual(stats[first]["value"], quotation.base_grand_total, places=2)
		self.assertAlmostEqual(stats[second]["value"], quotation.base_grand_total, places=2)

	def test_a_sent_quotation_is_not_counted_until_it_is_rejected(self):
		reason = self._reason()
		self._sent()
		self.assertNotIn(reason, self._stats())

	def test_an_accepted_quotation_is_not_counted(self):
		reason = self._reason()
		quotation = self._sent()
		api.accept_quotation(quotation.name)
		self.assertNotIn(reason, self._stats())

	def test_a_rejection_with_no_reason_is_left_out_of_the_figures(self):
		before = self._stats()
		api.reject_quotation(self._sent().name, None, None, "Went elsewhere")
		self.assertEqual(self._stats(), before)

	def test_the_value_is_the_quotation_total_in_company_currency(self):
		reason = self._reason()
		quotation = self._sent(qty=3, rate=200)
		api.reject_quotation(quotation.name, frappe.as_json([reason]), None, None)
		self.assertAlmostEqual(self._stats()[reason]["value"], quotation.base_grand_total, places=2)

	def test_the_figures_are_most_frequent_first_then_by_value(self):
		stats = api.quotation_lost_reason_stats()
		keys = [(-s["count"], -s["value"], s["reason"]) for s in stats]
		self.assertEqual(keys, sorted(keys))


# --- Layer 2: the reason lookup and ERPNext's Lost Quotations report ----------------------------


class TestWhyWeLoseReport(_WhyBase):
	def test_the_reason_lookup_returns_each_quotation_its_own_reasons(self):
		first, second = self._reason(), self._reason()
		with_reasons = self._sent()
		api.reject_quotation(with_reasons.name, frappe.as_json([first, second]), None, None)
		without = self._sent()
		out = api.quotation_lost_reasons(frappe.as_json([with_reasons.name, without.name]))
		self.assertEqual(sorted(out[with_reasons.name]), sorted([first, second]))
		self.assertNotIn(without.name, out)

	def test_the_reason_lookup_takes_nothing_and_gives_nothing(self):
		self.assertEqual(api.quotation_lost_reasons(frappe.as_json([])), {})

	def test_the_lost_quotations_report_groups_a_rejection_by_its_reason(self):
		reason = self._reason()
		api.reject_quotation(self._sent().name, frappe.as_json([reason]), None, None)
		labels = self._labels({"group_by": "Lost Reason"})
		self.assertIn(reason, labels)

	def test_the_lost_quotations_report_groups_a_rejection_by_its_competitor(self):
		competitor = self._competitor()
		api.reject_quotation(self._sent().name, None, frappe.as_json([competitor]), "Lower bid")
		labels = self._labels({"group_by": "Competitor"})
		self.assertIn(competitor, labels)

	def test_the_report_shows_a_rejection_with_no_reason_as_not_specified(self):
		# The report and the list's figures disagree on purpose or by accident: the report keeps a
		# rejection with no reason under "Not Specified", while the list's figures leave it out.
		api.reject_quotation(self._sent().name, None, None, "Went elsewhere")
		labels = self._labels({"group_by": "Lost Reason"})
		self.assertIn("Not Specified", labels)

	def _labels(self, filters):
		"""The first column of the report's rows: the reason or the competitor each row is for."""
		from frappe.desk.query_report import run

		result = run(
			"Lost Quotations",
			filters={"company": self.company, "timespan": "This Year", **filters},
		)
		first = result["columns"][0]["fieldname"]
		return [row[first] for row in result["result"]]


# --- Layer 3: who may see the figures and open the report ----------------------------------------


class TestWhyWeLoseAccess(_WhyBase):
	def test_a_site_engineer_cannot_see_the_figures(self):
		user = self._user("BuildSuite Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.quotation_lost_reason_stats)

	def test_a_project_manager_sees_the_figures(self):
		user = self._user("BuildSuite PM")
		self.assertIsInstance(self._as(user, api.quotation_lost_reason_stats), list)

	def test_an_estimator_opens_the_lost_quotations_report(self):
		user = self._user("BuildSuite Estimator")
		self.assertTrue(self._as(user, self._report_permitted))

	def test_a_quantity_surveyor_opens_the_lost_quotations_report(self):
		user = self._user("BuildSuite QS")
		self.assertTrue(self._as(user, self._report_permitted))

	def test_a_site_engineer_cannot_open_the_lost_quotations_report(self):
		user = self._user("BuildSuite Site Engineer")
		self.assertFalse(self._as(user, self._report_permitted))

	def _report_permitted(self):
		return frappe.get_doc("Report", "Lost Quotations").is_permitted()
