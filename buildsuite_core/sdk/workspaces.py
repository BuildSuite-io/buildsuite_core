# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workspace extension hooks (SDK 1.9): what another app may change about BuildSuite's workspaces
from its own hooks.py, without editing Core.

    # acme/hooks.py
    buildsuite_workspace_shortcuts = {
        "procurement": [
            {"label": "Vendor Portal", "url": "https://vendors.acme.test", "icon": "building-2"},
            {"label": "Site Diaries", "route": "/acme/diaries", "sort_order": 15},
            {"label": "Suppliers", "hidden": 1},  # disable Core's tile once
        ],
    }
    buildsuite_workspace_overrides = {
        "equipment": {"hidden": 1},  # leave the workspace out for everyone
        "stock": {"route": "/acme/stock"},  # its sidebar entry opens the app's page instead
    }

Shortcuts are records (BuildSuite Workspace Shortcut), synced create-only after every migrate and
when the app is installed, tagged with the app, and removed when it is uninstalled. A site's own
edits to those records are kept. Overrides are read when the workspace list is served, so they
need no sync and go away with the app."""

import frappe

from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace_shortcut.buildsuite_workspace_shortcut import (
	EXTERNAL_URL,
)

SHORTCUTS_HOOK = "buildsuite_workspace_shortcuts"
OVERRIDES_HOOK = "buildsuite_workspace_overrides"
SHORTCUT = "BuildSuite Workspace Shortcut"
WORKSPACE = "BuildSuite Workspace"


def _last(value):
	"""Frappe merges a dict hook's leaves into lists ({"hidden": 1} -> {"hidden": [1]}); the
	app installed last wins."""
	return value[-1] if isinstance(value, list) and value else value


def _declared_shortcuts(app: str) -> dict:
	"""{workspace slug: [entry, ...]} as `app` declares them in its own hooks.py."""
	declared = frappe.get_hooks(SHORTCUTS_HOOK, default={}, app_name=app) or {}
	if not isinstance(declared, dict):
		return {}
	out = {}
	for slug, entries in declared.items():
		if isinstance(entries, dict):
			entries = [entries]
		out[slug] = [e for e in (entries or []) if isinstance(e, dict)]
	return out


def sync_app_shortcuts(app: str | None = None) -> None:
	"""Apply the buildsuite_workspace_shortcuts hook of one app (or of every installed app):
	create the shortcuts it adds where missing and disable, once, the ones it hides. Never changes a
	row that already exists, so a site's edits stay. No commit: the caller (migrate, install) does."""
	if not frappe.db.exists("DocType", SHORTCUT):
		return
	apps = [app] if app else frappe.get_installed_apps()
	for name in apps:
		for slug, entries in _declared_shortcuts(name).items():
			if not frappe.db.exists(WORKSPACE, slug):
				continue
			for order, entry in enumerate(entries, start=1):
				label = (entry.get("label") or "").strip()
				if not label:
					continue
				if frappe.utils.cint(entry.get("hidden")):
					_hide_once(name, slug, label)
				else:
					_create_if_missing(name, slug, label, entry, order)


def _create_if_missing(app: str, slug: str, label: str, entry: dict, order: int) -> None:
	if frappe.db.exists(SHORTCUT, {"workspace": slug, "label": label}):
		return
	url = (entry.get("url") or "").strip()
	link_type = entry.get("link_type") or (EXTERNAL_URL if url else "Route")
	doc = frappe.new_doc(SHORTCUT)
	doc.update(
		{
			"workspace": slug,
			"label": label,
			"link_type": link_type,
			"route": (entry.get("route") or "").strip(),
			"url": url,
			"icon": (entry.get("icon") or "").strip() or "🔗",
			"description": entry.get("description") or "",
			"section": entry.get("section") or "",
			# After Core's tiles unless the app says where (Core numbers its own from 1).
			"sort_order": frappe.utils.cint(entry.get("sort_order")) or 100 + order,
			"enabled": 1,
			"app": app,
			"is_standard": 0,
		}
	)
	doc.insert(ignore_permissions=True)


def _hide_once(app: str, slug: str, label: str) -> None:
	"""Disable a shortcut the first time an app asks, and record that it did: a site that turns the
	shortcut back on keeps it on."""
	row = frappe.db.get_value(
		SHORTCUT, {"workspace": slug, "label": label}, ["name", "hidden_by_app", "app"], as_dict=True
	)
	if not row or row.hidden_by_app or row.app == app:
		return
	frappe.db.set_value(SHORTCUT, row.name, {"enabled": 0, "hidden_by_app": app})


def remove_app_shortcuts(app: str) -> None:
	"""Undo what `app` did: delete the shortcuts it added and turn back on the ones it hid."""
	if not app or not frappe.db.exists("DocType", SHORTCUT):
		return
	for name in frappe.get_all(SHORTCUT, filters={"app": app}, pluck="name"):
		frappe.delete_doc(SHORTCUT, name, ignore_permissions=True, force=True)
	for name in frappe.get_all(SHORTCUT, filters={"hidden_by_app": app}, pluck="name"):
		frappe.db.set_value(SHORTCUT, name, {"enabled": 1, "hidden_by_app": ""})


def after_app_install(app_name: str) -> None:
	"""Frappe's after_app_install hook: sync the new app's shortcuts at once."""
	sync_app_shortcuts(app_name)


def after_app_uninstall(app_name: str) -> None:
	"""Frappe's after_app_uninstall hook: remove the app's shortcuts. Frappe calls it on a dry run
	too, so act only when the app is really gone."""
	if _app_installed(app_name):
		return
	remove_app_shortcuts(app_name)


def _app_installed(app_name: str) -> bool:
	return app_name in frappe.get_installed_apps()


def get_workspace_overrides() -> dict:
	"""{slug: {"hidden": bool, "route": str | None}} from every installed app's
	buildsuite_workspace_overrides; the app installed last wins."""
	declared = frappe.get_hooks(OVERRIDES_HOOK, default={}) or {}
	if not isinstance(declared, dict):
		return {}
	out = {}
	for slug, spec in declared.items():
		spec = _last(spec)
		if not isinstance(spec, dict):
			continue
		route = _last(spec.get("route"))
		out[slug] = {
			"hidden": bool(frappe.utils.cint(_last(spec.get("hidden")))),
			"route": route.strip() if isinstance(route, str) and route.strip().startswith("/") else None,
		}
	return out
