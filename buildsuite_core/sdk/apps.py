# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Other BuildSuite apps declared by installed apps, for the app switcher in Core's side panel.

An app is a product with its own page (not a route inside /core). An installed app lists it in its
own hooks.py:

    buildsuite_apps = [
        {
            "name": "field",                     # unique id
            "title": "Field",                    # product name, shown as is (not translated)
            "description": "BuildSuite Field, the on-site app",  # tooltip, translated in the SPA
            "route": "/field",                   # a full-page address on this site
            "icon": "hard-hat",                  # a workspace icon name (optional)
            "has_permission": "my_app.field.has_app_permission",  # optional: dotted path, returns bool
        },
    ]

The switcher lists only the apps the current user may open (`has_permission`, when given); with
none it is not shown. A failing `has_permission` hides that app and logs the error."""

import frappe


def get_apps() -> list[dict]:
	"""The declared apps the current user may open, in hook order, each name once."""
	apps, seen = [], set()
	for raw in frappe.get_hooks("buildsuite_apps") or []:
		if not isinstance(raw, dict):
			continue
		name, route = raw.get("name"), raw.get("route")
		if not name or not route or name in seen or not str(route).startswith("/"):
			continue
		if raw.get("has_permission") and not _may_open(raw["has_permission"]):
			continue
		seen.add(name)
		apps.append(
			{
				"name": str(name),
				"title": str(raw.get("title") or name),
				"description": str(raw.get("description") or ""),
				"route": str(route),
				"icon": raw.get("icon") or None,
			}
		)
	return apps


def _may_open(method: str) -> bool:
	try:
		return bool(frappe.get_attr(method)())
	except Exception:
		frappe.log_error(title=f"buildsuite_apps: has_permission failed ({method})")
		return False
