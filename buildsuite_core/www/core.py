import json
from pathlib import Path

import frappe
from frappe import _
from frappe.translate import get_messages_for_boot, get_translated_doctypes, get_user_lang
from frappe.utils import get_system_timezone
from frappe.utils.jinja_globals import is_rtl

from buildsuite_core.api.permission import has_app_permission
from buildsuite_core.sdk import SDK_VERSION, get_apps, get_customisations, get_extension_entries

no_cache = 1


def get_context():
	if not has_app_permission():
		frappe.throw(_("You do not have permission to access BuildSuite Core"), frappe.PermissionError)

	context = frappe._dict()
	context.boot = get_boot()
	context.frontend_assets = get_frontend_assets()
	context.title = "BuildSuite Core"
	context.favicon = "/assets/buildsuite_core/images/bs-icon.svg"
	context.meta = {
		"title": "BuildSuite Core",
		"description": "Construction operations workspace for BuildSuite Core",
	}
	return context


# Gated to developer_mode on the first line; throws immediately in production,
# so there is no guest-reachable behavior.
@frappe.whitelist(methods=["POST"], allow_guest=True)  # nosemgrep
def get_context_for_dev():
	if not frappe.conf.developer_mode:
		frappe.throw(_("This method is only meant for developer mode"))
	if not has_app_permission():
		frappe.throw(_("You do not have permission to access BuildSuite Core"), frappe.PermissionError)
	return get_boot()


def get_boot():
	from buildsuite_core.hooks import APP_ROUTE

	csrf_token = getattr(frappe.session, "csrf_token", None)
	if not csrf_token:
		try:
			from frappe.sessions import get_csrf_token

			csrf_token = get_csrf_token()
		except Exception:
			csrf_token = ""

	defaults = frappe.defaults.get_defaults()

	return frappe._dict(
		{
			"frappe_version": frappe.__version__,
			"session_user": frappe.session.user,
			"sysdefaults": {
				"currency": defaults.get("currency"),
				"currency_precision": defaults.get("currency_precision"),
			},
			"default_route": f"/{APP_ROUTE}",
			"site_name": frappe.local.site,
			"read_only_mode": frappe.flags.read_only,
			"csrf_token": csrf_token,
			"lang": get_user_lang(),
			"text_direction": "rtl" if is_rtl() else "ltr",
			"translated_doctypes": get_translated_doctypes(),
			"translated_messages": get_messages_for_boot(),
			"timezone": {
				"system": get_system_timezone(),
				"user": frappe.db.get_value("User", frappe.session.user, "time_zone")
				or get_system_timezone(),
			},
			# Frontend extensions of the apps installed on this site (see buildsuite_core.sdk).
			"buildsuite_sdk_version": SDK_VERSION,
			"buildsuite_extensions": get_extension_entries(),
			# Site-level customisations stored as data (BuildSuite Customisation).
			"buildsuite_customisations": get_customisations(),
			# Other BuildSuite apps installed on this site, for the app switcher (buildsuite_apps hook).
			"buildsuite_apps": get_apps(),
		}
	)


FRONTEND_BASE = "/assets/buildsuite_core/frontend/"


def get_frontend_assets(page: str = "index.html"):
	"""The built script, styles and preloads of a frontend page (index.html: /core)."""
	manifest_path = Path(frappe.get_app_path("buildsuite_core", "public", "frontend", "manifest.json"))
	if not manifest_path.exists():
		return None
	return page_assets(json.loads(manifest_path.read_text()), page)


def page_assets(manifest: dict, page: str):
	"""A page's entry script, its styles and the scripts to preload, from the Vite build manifest.
	The styles of every chunk the entry imports are included, not only the entry's own (a page
	loses its base styles otherwise when the build has more than one page)."""
	entry = manifest.get(page)
	if not entry:
		return None

	styles, preloads, seen = [], [], set()

	def walk(key, is_entry=False):
		if key in seen or key not in manifest:
			return
		seen.add(key)
		chunk = manifest[key]
		for imported in chunk.get("imports", []):
			walk(imported)
		styles.extend(f"{FRONTEND_BASE}{css}" for css in chunk.get("css", []))
		if not is_entry:
			preloads.append(f"{FRONTEND_BASE}{chunk['file']}")

	walk(page, is_entry=True)
	return frappe._dict(
		{
			"entry": f"{FRONTEND_BASE}{entry['file']}",
			"styles": list(dict.fromkeys(styles)),
			"preloads": list(dict.fromkeys(preloads)),
		}
	)
