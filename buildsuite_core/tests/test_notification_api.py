# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Characterisation tests for api.notification: every method works on the signed-in user's own
Notification Log rows. Pins the enrichment, the count, the per-user isolation and the empty cases."""

import frappe

from buildsuite_core.api import notification as nt
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestNotificationApi(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		self.me = self._user("Mina", "Me")
		self.other = self._user("Otto", "Other")
		self.sender = self._user("Sasha", "Sender")
		self.project = self._make_project(company=self.company)

	def _user(self, first, last):
		email = f"nt-{first.lower()}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": last,
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		return email

	def _log(self, for_user, subject="<b>Approve</b> the request", read=0, with_ref=True):
		doc = frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": for_user,
				"from_user": self.sender,
				"subject": subject,
				"type": "Alert",
				"document_type": "Project" if with_ref else None,
				"document_name": self.project.name if with_ref else None,
			}
		).insert(ignore_permissions=True)
		if read:
			frappe.db.set_value("Notification Log", doc.name, "read", 1)
		return doc.name

	# --- list_notifications -------------------------------------------------------------------
	def test_the_list_is_mine_only_and_enriched(self):
		mine = self._log(self.me)
		self._log(self.other)
		frappe.set_user(self.me)
		res = nt.list_notifications()
		self.assertEqual(res["me"], self.me)
		self.assertEqual([r["name"] for r in res["notifications"]], [mine])
		row = res["notifications"][0]
		self.assertEqual(row["subject"], "Approve the request")  # HTML stripped
		self.assertEqual(row["from_user_name"], "Sasha Sender")
		self.assertEqual(row["reference_label"], self.project.project_name)  # Project's title field
		self.assertIs(row["read"], False)
		self.assertIsInstance(row["creation"], str)

	def test_the_list_respects_the_limit(self):
		for _ in range(3):
			self._log(self.me)
		frappe.set_user(self.me)
		self.assertEqual(len(nt.list_notifications(limit="2")["notifications"]), 2)

	def test_a_user_with_no_notifications_gets_an_empty_list(self):
		self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.list_notifications(), {"me": self.me, "notifications": []})

	def test_a_row_with_no_reference_has_no_label(self):
		self._log(self.me, with_ref=False)
		frappe.set_user(self.me)
		self.assertIsNone(nt.list_notifications()["notifications"][0]["reference_label"])

	# --- my_unseen_count ----------------------------------------------------------------------
	def test_the_count_is_my_unread_rows(self):
		self._log(self.me)
		self._log(self.me)
		self._log(self.me, read=1)
		self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.my_unseen_count(), 2)

	def test_the_count_is_zero_with_nothing_unread(self):
		self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.my_unseen_count(), 0)

	# --- get_notification ---------------------------------------------------------------------
	def test_getting_my_notification_marks_it_read(self):
		name = self._log(self.me)
		frappe.set_user(self.me)
		row = nt.get_notification(name)
		self.assertEqual(row["name"], name)
		self.assertIs(row["read"], True)
		self.assertNotIn("for_user", row)
		self.assertEqual(frappe.db.get_value("Notification Log", name, "read"), 1)

	def test_someone_elses_notification_reads_as_not_found(self):
		name = self._log(self.other)
		frappe.set_user(self.me)
		with self.assertRaises(frappe.DoesNotExistError):
			nt.get_notification(name)
		self.assertEqual(frappe.db.get_value("Notification Log", name, "read"), 0)  # untouched

	def test_a_missing_notification_reads_as_not_found(self):
		frappe.set_user(self.me)
		with self.assertRaises(frappe.DoesNotExistError):
			nt.get_notification("no-such-notification")

	# --- mark_notification_read ---------------------------------------------------------------
	def test_marking_mine_read(self):
		name = self._log(self.me)
		frappe.set_user(self.me)
		self.assertEqual(nt.mark_notification_read(name), {"name": name, "read": True})
		self.assertEqual(frappe.db.get_value("Notification Log", name, "read"), 1)

	def test_marking_someone_elses_is_a_silent_no_op(self):
		# Today the filter on for_user makes this a no-op, yet the reply still says read: True.
		name = self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.mark_notification_read(name), {"name": name, "read": True})
		self.assertEqual(frappe.db.get_value("Notification Log", name, "read"), 0)

	# --- mark_all_notifications_read ----------------------------------------------------------
	def test_mark_all_marks_only_my_unread_rows(self):
		a = self._log(self.me)
		b = self._log(self.me)
		self._log(self.me, read=1)
		theirs = self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.mark_all_notifications_read(), {"count": 2})
		self.assertEqual(frappe.db.get_value("Notification Log", a, "read"), 1)
		self.assertEqual(frappe.db.get_value("Notification Log", b, "read"), 1)
		self.assertEqual(frappe.db.get_value("Notification Log", theirs, "read"), 0)

	def test_mark_all_with_nothing_unread_counts_zero(self):
		self._log(self.other)
		frappe.set_user(self.me)
		self.assertEqual(nt.mark_all_notifications_read(), {"count": 0})
