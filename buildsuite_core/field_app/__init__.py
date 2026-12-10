"""BuildSuite Field: the phone app for the site team, an installable PWA at /field.

The page itself is www/field.{py,html}. Two files an installed app needs are served from here, by
a page renderer (hooks.py `page_renderer`), because neither can be a static asset:

	/field-sw.js        the service worker. A worker controls only the pages under the path it is
	                    served from, so it cannot live under /assets; at the site root it may take
	                    the /field scope. It is built per request from sw.js, with the current
	                    frontend build's version and the files to keep for opening offline.
	/field.webmanifest  the web manifest: name, icons, start page, scope.

Both are public (no data in either): a phone fetches them before and after sign-in.
"""

import hashlib
import json
from pathlib import Path

import frappe
from frappe import _
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

FIELD_APP_NAME = "BuildSuite Field"
THEME_COLOR = "#16A34A"
BACKGROUND_COLOR = "#ffffff"
SW_PATH = "field-sw.js"
MANIFEST_PATH = "field.webmanifest"
ASSETS_BASE = "/assets/buildsuite_core/frontend/"
ICONS_BASE = "/assets/buildsuite_core/images/field/"
FIELD_ENTRY = "field.html"  # the field page's key in the Vite build manifest

ICONS = [
	{"src": f"{ICONS_BASE}icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
	{"src": f"{ICONS_BASE}icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
	{
		"src": f"{ICONS_BASE}icon-maskable-512.png",
		"sizes": "512x512",
		"type": "image/png",
		"purpose": "maskable",
	},
]


def field_route() -> str:
	from buildsuite_core.hooks import FIELD_ROUTE

	return f"/{FIELD_ROUTE}"


def _build_manifest() -> dict:
	path = Path(frappe.get_app_path("buildsuite_core", "public", "frontend", "manifest.json"))
	if not path.exists():
		return {}
	return json.loads(path.read_text())


def shell_files(build: dict | None = None) -> list[str]:
	"""The field page's files (its entry, the chunks it imports and loads later, their styles) and
	the icons: what the service worker keeps so the app opens quickly. Only the field page's
	chunks: none of the full app's screens."""
	build = _build_manifest() if build is None else build
	files, seen = [], set()

	def walk(key):
		if key in seen or key not in build:
			return
		seen.add(key)
		chunk = build[key]
		files.append(f"{ASSETS_BASE}{chunk['file']}")
		files.extend(f"{ASSETS_BASE}{css}" for css in chunk.get("css", []))
		for imported in (*chunk.get("imports", []), *chunk.get("dynamicImports", [])):
			walk(imported)

	walk(FIELD_ENTRY)
	return [*dict.fromkeys(files), *(icon["src"] for icon in ICONS)]


def build_version(build: dict | None = None) -> str:
	"""Changes with every frontend build, so a new build installs a new worker."""
	build = _build_manifest() if build is None else build
	return hashlib.sha256(json.dumps(build, sort_keys=True).encode()).hexdigest()[:12]


def web_manifest() -> dict:
	route = field_route()
	return {
		"id": route,
		"name": FIELD_APP_NAME,
		"short_name": FIELD_APP_NAME,
		"description": _("BuildSuite for the site team: tasks, attendance, material and documents."),
		"start_url": route,
		"scope": route,
		"display": "standalone",
		"orientation": "portrait",
		"background_color": BACKGROUND_COLOR,
		"theme_color": THEME_COLOR,
		"icons": ICONS,
	}


def service_worker() -> str:
	template = Path(__file__).with_name("sw.js").read_text()
	build = _build_manifest()
	offline = {
		"title": _("You're offline"),
		"body": _(
			"BuildSuite Field needs a connection for this. It will open again once you're back online."
		),
		"retry": _("Try again"),
	}
	return (
		template.replace("__VERSION__", build_version(build))
		.replace("__SCOPE__", field_route())
		.replace("__ASSETS__", ASSETS_BASE)
		.replace("__SHELL__", json.dumps(shell_files(build)))
		.replace("__OFFLINE__", json.dumps(offline))
	)


class FieldAppFiles(BaseRenderer):
	"""Serves /field-sw.js and /field.webmanifest; steps aside for every other path."""

	def can_render(self):
		return self.path in (SW_PATH, MANIFEST_PATH)

	def render(self):
		if self.path == SW_PATH:
			body, mimetype = service_worker(), "text/javascript"
		else:
			body, mimetype = json.dumps(web_manifest()), "application/manifest+json"
		response = Response(body, mimetype=mimetype)
		# Always check for a newer worker or manifest; browsers cap a worker's cache at a day anyway.
		response.headers["Cache-Control"] = "no-cache"
		return response
