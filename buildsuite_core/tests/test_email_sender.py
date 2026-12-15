# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Settings > Email by Doctype: a sent mail about a mapped document goes out from its account."""

import frappe

from buildsuite_core.tests.base import BuildSuiteTestCase


class TestEmailSenderByDoctype(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.purchase = self._make_account("purchase", enable_outgoing=1)
		self.accounts = self._make_account("accounts", enable_outgoing=1)
		self.disabled = self._make_account("retired", enable_outgoing=0)
		# A site may already hold mappings (test data or real ones). Empty the table once for this
		# test; the change is rolled back at the end.
		settings = frappe.get_single("BuildSuite Core Settings")
		settings.set("email_account_by_doctype", [])
		settings.save(ignore_permissions=True)

	def _make_account(self, label, enable_outgoing):
		doc = frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": f"{label} {self._n}",
				"email_id": f"{label}{self._n}@example.com",
				"service": "Resend",
				"enable_outgoing": enable_outgoing,
				"enable_incoming": 0,
			}
		)
		doc.insert(ignore_permissions=True)
		# The Resend setup forces Enable Outgoing on at save, so switch it off directly for the
		# "disabled account" case.
		if not enable_outgoing:
			frappe.db.set_value("Email Account", doc.name, "enable_outgoing", 0)
			doc.enable_outgoing = 0
		return doc

	def _map(self, doctype, account):
		settings = frappe.get_single("BuildSuite Core Settings")
		settings.append(
			"email_account_by_doctype", {"reference_doctype": doctype, "email_account": account.name}
		)
		settings.save(ignore_permissions=True)

	def _communication(self, sender, doctype, sent_or_received="Sent"):
		return frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"communication_medium": "Email",
				"sent_or_received": sent_or_received,
				"subject": f"Test {self._n}",
				"content": "Test body",
				"sender": sender,
				"recipients": "supplier@example.com",
				"reference_doctype": doctype,
			}
		).insert(ignore_permissions=True)

	def test_mapped_document_sends_from_mapped_account(self):
		self._map("Purchase Order", self.purchase)
		comm = self._communication("dev@example.com", "Purchase Order")
		self.assertEqual(comm.sender, self.purchase.email_id)
		self.assertEqual(comm.email_account, self.purchase.name)

	def test_each_document_type_uses_its_own_account(self):
		self._map("Purchase Order", self.purchase)
		self._map("Sales Invoice", self.accounts)
		po = self._communication("dev@example.com", "Purchase Order")
		si = self._communication("dev@example.com", "Sales Invoice")
		self.assertEqual(po.sender, self.purchase.email_id)
		self.assertEqual(si.sender, self.accounts.email_id)

	def test_unmapped_document_keeps_sender(self):
		self._map("Purchase Order", self.purchase)
		comm = self._communication("dev@example.com", "Sales Invoice")
		self.assertEqual(comm.sender, "dev@example.com")
		self.assertFalse(comm.email_account)

	def test_system_mail_without_mapping_keeps_sender(self):
		# A password reset is sent about a User; no mapping exists for it, so it stays as it was.
		self._map("Purchase Order", self.purchase)
		comm = self._communication("notifications@example.com", "User")
		self.assertEqual(comm.sender, "notifications@example.com")

	def test_disabled_mapped_account_is_not_used(self):
		self._map("Purchase Order", self.disabled)
		comm = self._communication("dev@example.com", "Purchase Order")
		self.assertEqual(comm.sender, "dev@example.com")
		self.assertFalse(comm.email_account)

	def test_valid_outgoing_sender_is_kept(self):
		# The sender already belongs to an outgoing account, so the mapping must not override it.
		self._map("Purchase Order", self.purchase)
		comm = self._communication(self.accounts.email_id, "Purchase Order")
		self.assertEqual(comm.sender, self.accounts.email_id)

	def test_received_mail_is_untouched(self):
		self._map("Purchase Order", self.purchase)
		comm = self._communication("supplier@example.com", "Purchase Order", sent_or_received="Received")
		self.assertEqual(comm.sender, "supplier@example.com")

	def test_document_type_cannot_be_mapped_twice(self):
		self._map("Purchase Order", self.purchase)
		settings = frappe.get_single("BuildSuite Core Settings")
		settings.append(
			"email_account_by_doctype",
			{"reference_doctype": "Purchase Order", "email_account": self.accounts.name},
		)
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)
