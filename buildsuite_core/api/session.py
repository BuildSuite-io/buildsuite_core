"""The signed-in person's session, for the SPA's request layer (/core and /field).

A tab keeps the CSRF token it was served with. When the session changes under it (signed out and
in again, a persona switch on another tab, an expired session renewed), every write from that tab
is refused as an "Invalid Request" (frappe.CSRFTokenError). The request layer then asks here, with
a GET (which needs no token), for the current session's token and user, retries once with the new
token, or reloads the page when the person signed in is no longer the one the page started as.
"""

import frappe
from frappe.sessions import get_csrf_token as _session_csrf_token


@frappe.whitelist(methods=["GET"])
def get_csrf_token() -> dict:
	"""The current session's user and CSRF token (a Guest never reaches this: login required)."""
	return {"user": frappe.session.user, "csrf_token": _session_csrf_token()}
