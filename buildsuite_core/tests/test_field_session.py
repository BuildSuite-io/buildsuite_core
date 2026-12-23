# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The SPA's session refresh (api.session.get_csrf_token), used by the request layer when a write
is refused as "Invalid Request" (a stale CSRF token after the session changed under the tab):

- it returns the signed-in person and the token their session expects, so the retry passes;
- it is a GET (a stale tab has no valid token to send), and a Guest may not call it."""

import frappe

from buildsuite_core.api import session as session_api
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class TestSessionToken(_PersonaBase):
	def test_returns_the_signed_in_person_and_their_session_token(self):
		user = self._make_user("Site Engineer")
		frappe.set_user(user)
		out = session_api.get_csrf_token()
		self.assertEqual(out["user"], user)
		self.assertTrue(out["csrf_token"])
		# The token is the one the session checks a write against (frappe.auth.validate_csrf_token).
		self.assertEqual(out["csrf_token"], frappe.session.data.csrf_token)
		# Asked again, the same session keeps the same token (no rotation that would break other tabs).
		self.assertEqual(session_api.get_csrf_token()["csrf_token"], out["csrf_token"])

	def test_is_a_get_and_refuses_a_guest(self):
		fn = session_api.get_csrf_token
		self.assertIn(fn, frappe.whitelisted)
		self.assertNotIn(fn, frappe.guest_methods)
		# Frappe 16.6x keeps a tuple and lets every GET method answer QUERY too.
		self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]) - {"QUERY"}, {"GET"})
