"""BuildSuite Field (/field): the phone app for the site team, an installable PWA.

The same frontend build as /core (frontend/field.html is its own page in it), the same boot and
the same access rule. Someone not signed in is sent to the login page and brought back, since an
installed app has no address bar to find it. The service worker and web manifest are served by
buildsuite_core.field_app.
"""

from urllib.parse import quote

import frappe
from frappe import _

from buildsuite_core.api.permission import has_app_permission
from buildsuite_core.field_app import FIELD_APP_NAME, ICONS_BASE, MANIFEST_PATH, THEME_COLOR
from buildsuite_core.www.core import get_boot, get_frontend_assets

no_cache = 1


def get_context():
	if frappe.session.user == "Guest":
		request = getattr(frappe.local, "request", None)
		path = request.full_path.rstrip("?") if request else "/field"
		frappe.local.flags.redirect_location = f"/login?redirect-to={quote(path)}"
		# 302, not Frappe's default 301: a browser keeps a 301, and would send the person back to
		# the login page every time, even once signed in.
		raise frappe.Redirect(302)

	if not has_app_permission():
		frappe.throw(_("You do not have permission to access BuildSuite Core"), frappe.PermissionError)

	context = frappe._dict()
	context.boot = get_boot()
	context.frontend_assets = get_frontend_assets("field.html")
	context.title = FIELD_APP_NAME
	context.app_name = FIELD_APP_NAME
	context.theme_color = THEME_COLOR
	context.manifest_url = f"/{MANIFEST_PATH}"
	context.favicon = "/assets/buildsuite_core/images/bs-icon.svg"
	context.touch_icon = f"{ICONS_BASE}apple-touch-icon.png"
	context.meta = {
		"title": FIELD_APP_NAME,
		"description": _("BuildSuite for the site team: tasks, attendance, material and documents."),
	}
	return context
