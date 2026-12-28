# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Arabic prints: BuildSuite's own print formats read right to left (dir="rtl") when printed in
Arabic and left to right otherwise, keep Latin digits, and the patch that ships the new layout to
existing sites replaces only formats still exactly as seeded."""

import hashlib
import re

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.printing import get_print_html
from buildsuite_core.api.procurement_docs import save_purchase_order
from buildsuite_core.buildsuite_core.doctype.subcontractor.seed_print_assets import (
	_PO_PRINT_HTML,
	PO_PRINT_FORMAT,
)
from buildsuite_core.patches import rtl_aware_print_formats as patch_mod
from buildsuite_core.tests.base import BuildSuiteTestCase

ARABIC_INDIC_DIGITS = re.compile("[\u0660-\u0669\u06f0-\u06f9]")
# The wrapper's own attribute (the format's CSS mentions dir="rtl" too, in its selectors).
RTL_WRAPPER = re.compile(r'class="(bs|po)-print" dir="rtl"')
NUMERIC_TYPES = ("Currency", "Float", "Percent", "Int")


def _sha1(text):
	return hashlib.sha1((text or "").encode()).hexdigest()


class TestRtlPrintFormats(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		previous_lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", previous_lang)

	def _render(self, doc_type, html, lang):
		"""Render a seeded format over a blank document of its doctype, in `lang`."""
		frappe.local.lang = lang
		doc = frappe.new_doc(doc_type)
		for df in doc.meta.fields:
			if df.fieldtype in NUMERIC_TYPES and doc.get(df.fieldname) is None:
				doc.set(df.fieldname, 0)
		doc.company = self.company
		doc.name = "RTL-TEST-0001"
		return frappe.render_template(html, {"doc": doc})

	def _seeds(self):
		return [
			(name, html)
			for name, (html, _css) in patch_mod.current_seeds().items()
			if frappe.db.exists("DocType", self._doc_type(name))
		]

	def _doc_type(self, name):
		from buildsuite_core.print_formats import _FORMATS

		return next((pf["doc_type"] for pf in _FORMATS if pf["name"] == name), "Purchase Order")

	def test_every_format_is_rtl_in_arabic_and_ltr_in_english(self):
		for name, html in self._seeds():
			with self.subTest(print_format=name):
				arabic = self._render(self._doc_type(name), html, "ar")
				self.assertRegex(arabic, RTL_WRAPPER)
				self.assertIsNone(ARABIC_INDIC_DIGITS.search(arabic))
				english = self._render(self._doc_type(name), html, "en")
				self.assertNotRegex(english, RTL_WRAPPER)

	def test_labels_are_translated_in_the_print_language(self):
		frappe.local.lang = "ar"
		qty = frappe._("Qty")
		self.assertIn(qty, self._render("Purchase Order", _PO_PRINT_HTML, "ar"))
		self.assertIn("Qty", self._render("Purchase Order", _PO_PRINT_HTML, "en"))

	def test_print_view_follows_the_language_it_is_printed_in(self):
		supplier = (
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": f"RTL Supplier {self._n}",
					"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
					"supplier_type": "Company",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		item = (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"RTL-ITEM-{self._n}",
					"item_name": "RTL Item",
					"item_group": frappe.db.get_value("Item Group", {}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		po = save_purchase_order(
			supplier=supplier,
			project=self._make_project().name,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json([{"item_code": item, "qty": 2, "rate": 1234.5}]),
		)["name"]
		frappe.db.set_value("Print Format", PO_PRINT_FORMAT, "html", _PO_PRINT_HTML)

		arabic = get_print_html("Purchase Order", po, print_format=PO_PRINT_FORMAT, language="ar")["html"]
		self.assertRegex(arabic, RTL_WRAPPER)
		self.assertIn("1,234.50", arabic)
		self.assertIsNone(ARABIC_INDIC_DIGITS.search(arabic))

		english = get_print_html("Purchase Order", po, print_format=PO_PRINT_FORMAT, language="en")["html"]
		self.assertNotRegex(english, RTL_WRAPPER)

	def test_patch_replaces_unedited_formats_once_and_leaves_edited_ones(self):
		from buildsuite_core.print_formats import seed_print_formats

		seed_print_formats()
		seeds = patch_mod.current_seeds()
		untouched, edited_html, edited_css = (
			"BuildSuite Tax Invoice",
			"BuildSuite Quotation",
			"BuildSuite Tender",
		)
		for name in (untouched, edited_html, edited_css):
			if not frappe.db.exists("Print Format", name):
				self.skipTest(f"{name} is not seeded on this site")

		# Every format as the app seeded it before the patch ...
		previous = {}
		for name in (untouched, edited_html, edited_css):
			old_html, old_css = f"<p>previous seed of {name}</p>", f".old-{self._n} {{}}"
			frappe.db.set_value("Print Format", name, {"html": old_html, "css": old_css})
			previous[name] = (_sha1(old_html), _sha1(old_css))
		original = patch_mod.PREVIOUS_SEEDS
		patch_mod.PREVIOUS_SEEDS = previous
		self.addCleanup(setattr, patch_mod, "PREVIOUS_SEEDS", original)
		# ... then an admin edits one format's html and another's css.
		frappe.db.set_value("Print Format", edited_html, "html", "<p>admin edit</p>")
		frappe.db.set_value("Print Format", edited_css, "css", ".admin-edit {}")
		before_edited_css = frappe.db.get_value("Print Format", edited_css, "html")

		patch_mod.execute()
		self.assertEqual(
			frappe.db.get_value("Print Format", untouched, ["html", "css"]),
			seeds[untouched],
		)
		self.assertEqual(frappe.db.get_value("Print Format", edited_html, "html"), "<p>admin edit</p>")
		self.assertEqual(frappe.db.get_value("Print Format", edited_css, "css"), ".admin-edit {}")
		self.assertEqual(frappe.db.get_value("Print Format", edited_css, "html"), before_edited_css)

		# Idempotent: a second run changes nothing.
		snapshot = {
			name: frappe.db.get_value("Print Format", name, ["html", "css"])
			for name in (untouched, edited_html, edited_css)
		}
		patch_mod.execute()
		for name, values in snapshot.items():
			self.assertEqual(frappe.db.get_value("Print Format", name, ["html", "css"]), values)

	def test_previous_seed_hashes_cover_every_seeded_format(self):
		# Formats added after the patch were never seeded in the old form, so it has nothing to replace.
		added_since = {"BuildSuite Claim to Client"}
		self.assertEqual(set(patch_mod.PREVIOUS_SEEDS), set(patch_mod.current_seeds()) - added_since)
