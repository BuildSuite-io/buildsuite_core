# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A frontend page's scripts and styles, read from the Vite build manifest (www/core.py
page_assets): a page gets the styles of the chunks it shares with another page, not only its own
(a page lost its base styles when a build gained a second page)."""

from frappe.tests import IntegrationTestCase

from buildsuite_core.www.core import page_assets

# A Vite build manifest with two pages sharing a chunk that holds the base styles.
BUILD = {
	"index.html": {"file": "assets/index-a.js", "css": ["assets/index-a.css"], "imports": ["_session-s.js"]},
	"other.html": {
		"file": "assets/other-f.js",
		"css": ["assets/other-f.css"],
		"imports": ["_session-s.js"],
		"dynamicImports": ["src/other/HomeView.vue"],
	},
	"_session-s.js": {"file": "assets/session-s.js", "css": ["assets/session-s.css"]},
	"src/other/HomeView.vue": {"file": "assets/HomeView-h.js", "imports": ["_session-s.js"]},
}
BASE = "/assets/buildsuite_core/frontend/"


class TestFrontendPages(IntegrationTestCase):
	def test_each_page_gets_the_styles_of_the_chunks_it_shares(self):
		core = page_assets(BUILD, "index.html")
		self.assertEqual(core.entry, f"{BASE}assets/index-a.js")
		self.assertEqual(core.styles, [f"{BASE}assets/session-s.css", f"{BASE}assets/index-a.css"])
		self.assertEqual(core.preloads, [f"{BASE}assets/session-s.js"])
		other = page_assets(BUILD, "other.html")
		self.assertIn(f"{BASE}assets/session-s.css", other.styles)
		self.assertNotIn(f"{BASE}assets/index-a.css", other.styles)

	def test_a_page_missing_from_the_build_has_no_assets(self):
		self.assertIsNone(page_assets(BUILD, "missing.html"))
