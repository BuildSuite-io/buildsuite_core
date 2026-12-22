# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Leads, layer by layer: the Lead rules (the Lead validate hook), the Quotation hooks that
move a lead's status, the whitelisted lead API, and who may call each part of it.

Each test states one rule. test_leads.py covers the same-mobile warning and the conversion; this
file covers the rules and refusals around them.
"""

import frappe

from buildsuite_core import hooks
from buildsuite_core.api import leads as api
from buildsuite_core.api.invoice import ensure_invoice_item
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils import lead as rules


class _LeadBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.item = ensure_invoice_item()
		# Ten digits that no fixture uses, so the mobile warning only finds what the test made.
		self.mobile = "+91 9" + str(int(frappe.generate_hash(length=6), 16) % 10**9).zfill(9)

	def _lead(self, **values):
		values.setdefault("first_name", f"UAT Lead {self._n}")
		return api.create_lead(**values)["name"]

	def _quote(self, lead):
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
						"qty": 1,
						"price_list_rate": 500,
						"margin_type": "Percentage",
						"margin_rate_or_amount": 0,
						"source": "Manual",
					}
				],
			}
		)
		doc.insert()
		return doc

	def _status(self, lead):
		return frappe.db.get_value("Lead", lead, "status")

	def _user(self, role):
		email = f"uat-lead-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the Lead rules (Lead validate hook, and the lead API's checks) -------------------


class TestLeadRules(_LeadBase):
	def test_a_name_is_trimmed_when_saved(self):
		lead = self._lead(first_name="  Ravi  ")
		self.assertEqual(frappe.db.get_value("Lead", lead, "first_name"), "Ravi")

	def test_an_unknown_source_is_dropped_rather_than_saved(self):
		lead = self._lead(utm_source="No Such Source")
		self.assertFalse(frappe.db.get_value("Lead", lead, "utm_source"))

	def test_an_owner_given_on_create_is_kept(self):
		owner = self._user("BuildSuite Estimator")
		lead = self._lead(lead_owner=owner)
		self.assertEqual(frappe.db.get_value("Lead", lead, "lead_owner"), owner)

	def test_an_unknown_status_is_refused(self):
		lead = self._lead()
		with self.assertRaises(frappe.ValidationError):
			api.update_lead(lead, status="Hot")
		self.assertEqual(self._status(lead), "Lead")

	def test_a_system_status_cannot_be_set_by_hand(self):
		lead = self._lead()
		with self.assertRaises(frappe.ValidationError):
			api.update_lead(lead, status="Lost Quotation")
		self.assertEqual(self._status(lead), "Lead")

	def test_the_hand_stages_can_be_set_and_changed_without_quotations(self):
		lead = self._lead()
		api.update_lead(lead, status="Interested")
		self.assertEqual(self._status(lead), "Interested")
		api.update_lead(lead, status="Open")
		self.assertEqual(self._status(lead), "Open")

	def test_do_not_contact_survives_a_later_save_even_with_quotations(self):
		lead = self._lead()
		self._quote(lead)
		api.update_lead(lead, status="Do Not Contact")
		api.update_lead(lead, last_name="Rao")
		self.assertEqual(self._status(lead), "Do Not Contact")

	def test_a_converted_lead_status_cannot_be_changed_by_hand(self):
		lead = self._lead(company_name=f"UAT Converted {self._n}")
		api.convert_lead(lead)
		with self.assertRaises(frappe.ValidationError):
			api.update_lead(lead, status="Interested")
		self.assertEqual(self._status(lead), "Converted")

	def test_a_blank_name_on_update_is_refused_and_nothing_is_saved(self):
		org = f"UAT Org {self._n}"
		lead = self._lead(company_name=org)
		with self.assertRaises(frappe.ValidationError):
			api.update_lead(lead, first_name="", company_name="")
		self.assertEqual(frappe.db.get_value("Lead", lead, "company_name"), org)


# --- Layer 2: the Quotation hooks that move a lead's status ------------------------------------


class TestQuotationHooks(_LeadBase):
	def test_a_lost_quotation_puts_the_lead_in_lost_quotation(self):
		lead = self._lead()
		quotation = self._quote(lead)
		frappe.db.set_value("Quotation", quotation.name, "status", "Lost")
		rules.sync_lead_status(lead)
		self.assertEqual(self._status(lead), "Lost Quotation")

	def test_an_expired_quotation_counts_as_ended(self):
		lead = self._lead()
		quotation = self._quote(lead)
		frappe.db.set_value("Quotation", quotation.name, "status", "Expired")
		rules.sync_lead_status(lead)
		self.assertEqual(self._status(lead), "Lost Quotation")

	def test_the_lead_stays_in_quotation_while_one_quotation_is_still_live(self):
		lead = self._lead()
		lost = self._quote(lead)
		self._quote(lead)
		frappe.db.set_value("Quotation", lost.name, "status", "Lost")
		rules.sync_lead_status(lead)
		self.assertEqual(self._status(lead), "Quotation")

	def test_a_cancelled_quotation_no_longer_counts(self):
		lead = self._lead()
		quotation = self._quote(lead)
		self.assertEqual(self._status(lead), "Quotation")
		frappe.db.set_value("Quotation", quotation.name, "docstatus", 2)
		rules.sync_lead_status(lead)
		self.assertEqual(self._status(lead), "Open")

	def test_deleting_one_of_two_quotations_keeps_the_lead_in_quotation(self):
		lead = self._lead()
		first = self._quote(lead)
		second = self._quote(lead)
		frappe.delete_doc("Quotation", first.name)
		self.assertEqual(self._status(lead), "Quotation")
		frappe.delete_doc("Quotation", second.name)
		self.assertEqual(self._status(lead), "Open")

	def test_moving_a_draft_to_another_lead_resyncs_both_leads(self):
		first = self._lead()
		second = self._lead()
		quotation = self._quote(first)
		self.assertEqual(self._status(first), "Quotation")
		quotation.party_name = second
		quotation.save()
		self.assertEqual(self._status(first), "Open")
		self.assertEqual(self._status(second), "Quotation")

	def test_a_converted_lead_does_not_follow_its_quotations_back(self):
		lead = self._lead(company_name=f"UAT Stays {self._n}")
		self._quote(lead)
		api.convert_lead(lead)
		rules.sync_lead_status(lead)
		self.assertEqual(self._status(lead), "Converted")

	def test_every_lead_hook_points_at_a_real_function(self):
		wired = [
			path
			for doctype in ("Quotation", "Lead")
			for path in hooks.doc_events.get(doctype, {}).values()
			if "utils.lead" in path
		]
		self.assertTrue(wired)
		for path in wired:
			frappe.get_attr(path)


# --- Layer 3: the whitelisted lead API ---------------------------------------------------------


class TestLeadApi(_LeadBase):
	def test_the_list_shows_each_lead_with_its_quotation_facts(self):
		org = f"UAT List {self._n}"
		lead = self._lead(company_name=org)
		self._quote(lead)
		row = next(r for r in api.list_leads() if r.name == lead)
		self.assertEqual(row.quotation_count, 1)
		self.assertEqual(row.latest_quotation_status, "Draft")
		self.assertEqual(row.party_name, org)

	def test_the_list_is_newest_first(self):
		older = self._lead()
		newer = self._lead()
		names = [r.name for r in api.list_leads()]
		self.assertLess(names.index(newer), names.index(older))

	def test_opening_a_missing_lead_says_so(self):
		with self.assertRaises(frappe.DoesNotExistError):
			api.get_lead(f"UAT Missing {self._n}")

	def test_the_mobile_warning_finds_a_customer_by_her_contacts_phone(self):
		customer = self._make_customer()
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"UAT Contact {self._n}",
				"phone_nos": [{"phone": self.mobile, "is_primary_phone": 1}],
				"links": [{"link_doctype": "Customer", "link_name": customer.name}],
			}
		).insert(ignore_permissions=True)
		matches = api.find_mobile_matches(self.mobile)
		self.assertIn(customer.name, [m["id"] for m in matches if m["kind"] == "Customer"])

	def test_a_note_records_who_wrote_it_and_when(self):
		lead = self._lead()
		[note] = api.add_note(lead, "<p>Rang back on Monday</p>")
		self.assertEqual(note["added_by"], "Administrator")
		self.assertTrue(note["added_on"])

	def test_a_converted_lead_refuses_delete(self):
		lead = self._lead(company_name=f"UAT Kept {self._n}")
		api.convert_lead(lead)
		with self.assertRaises(frappe.ValidationError):
			api.delete_lead(lead)
		self.assertTrue(frappe.db.exists("Lead", lead))

	def test_a_lead_that_has_gone_nowhere_can_be_deleted(self):
		lead = self._lead()
		api.delete_lead(lead)
		self.assertFalse(frappe.db.exists("Lead", lead))

	def test_converting_a_disabled_lead_is_refused(self):
		lead = self._lead()
		frappe.db.set_value("Lead", lead, "disabled", 1)
		with self.assertRaises(frappe.ValidationError):
			api.convert_lead(lead)
		self.assertEqual(self._status(lead), "Lead")

	def test_a_customer_already_linked_to_another_lead_is_not_taken(self):
		other = self._lead()
		customer = self._make_customer()
		customer.db_set("mobile_no", self.mobile)
		customer.db_set("lead_name", other)
		lead = self._lead(mobile_no=self.mobile)
		out = api.convert_lead(lead)
		self.assertFalse(out["linked"])
		self.assertNotEqual(out["customer"], customer.name)


# --- Layer 4: who may call each part of the lead API -------------------------------------------


class TestLeadAccess(_LeadBase):
	def test_a_site_engineer_cannot_list_or_open_leads(self):
		user = self._user("BuildSuite Site Engineer")
		lead = self._lead()
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.list_leads)
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.get_lead, lead)

	def test_an_accountant_cannot_see_the_mobile_warning_either(self):
		user = self._user("BuildSuite Accountant")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.find_mobile_matches, self.mobile)

	def test_a_project_manager_reads_leads_but_cannot_change_them(self):
		user = self._user("BuildSuite PM")
		lead = self._lead()
		self.assertIn(lead, [r.name for r in self._as(user, api.list_leads)])
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.create_lead, first_name=f"UAT PM {self._n}")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.update_lead, lead, last_name="Nair")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.add_note, lead, "<p>Not mine to write</p>")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.delete_lead, lead)
		can = self._as(user, api.get_lead, lead)["can"]
		self.assertFalse(can["write"])
		self.assertFalse(can["convert"])

	def test_a_quantity_surveyor_manages_leads_but_cannot_convert_them(self):
		user = self._user("BuildSuite QS")
		lead = self._lead()
		saved = self._as(user, api.update_lead, lead, last_name="Mehta")
		self.assertEqual(saved["lead"]["last_name"], "Mehta")
		can = self._as(user, api.get_lead, lead)["can"]
		self.assertTrue(can["write"])
		self.assertFalse(can["convert"])

	def test_an_estimator_creates_and_converts_a_lead(self):
		user = self._user("BuildSuite Estimator")
		name = self._as(user, api.create_lead, first_name=f"UAT Estimator {self._n}")["name"]
		self.assertEqual(frappe.db.get_value("Lead", name, "lead_owner"), user)
		self.assertTrue(self._as(user, api.get_lead, name)["can"]["convert"])

	def test_a_director_can_delete_a_lead_that_has_gone_nowhere(self):
		user = self._user("BuildSuite Director")
		lead = self._lead()
		self._as(user, api.delete_lead, lead)
		self.assertFalse(frappe.db.exists("Lead", lead))
