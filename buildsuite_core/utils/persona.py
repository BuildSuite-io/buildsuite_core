# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""What kind of home a persona gets (Persona.home_kind): Owner, Office or Site.

My Work shows each kind a different set of things: an Owner sees the whole business, an Office
persona their projects' paperwork and plan, a Site persona the work assigned to them. A site or an
app sets the kind on a Persona record (a custom persona included); a persona with no kind set gets
the default below, which is what the default personas had when the sets were written in code."""

import frappe
from frappe.utils.caching import request_cache

HOME_KINDS = ("Owner", "Office", "Site")

DEFAULT_HOME_KIND = {
	"admin": "Owner",
	"bsa": "Owner",
	"director": "Owner",
	"pm": "Office",
	"qs": "Office",
	"site-engineer": "Site",
	"foreman": "Site",
	"store-keeper": "Site",
}


@request_cache
def home_kind(slug: str | None) -> str | None:
	"""The home kind of the persona with this slug: its own setting, else the default, else None
	(a persona of no kind sees only what My Work offers it by name)."""
	if not slug:
		return None
	kind = frappe.db.get_value("Persona", {"slug": slug}, "home_kind")
	return kind if kind in HOME_KINDS else DEFAULT_HOME_KIND.get(slug)
