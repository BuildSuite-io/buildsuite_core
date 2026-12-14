# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Command palette: doctypes without a bespoke SPA place must be reachable by name."""

import frappe

from buildsuite_core.api import search as api
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestPaletteSearch(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def test_supplier_and_stock_entry_open_via_generic_list(self):
		# No bespoke SPA list for these, so they must not be hidden as "covered".
		self.assertIn("Supplier", {d["doctype"] for d in api.search_doctypes("Supplier")})
		self.assertIn("Stock Entry", {d["doctype"] for d in api.search_doctypes("Stock Entry")})

	def test_doctypes_with_a_bespoke_place_stay_covered(self):
		self.assertNotIn("Customer", {d["doctype"] for d in api.search_doctypes("Customer")})
		self.assertNotIn("Purchase Order", {d["doctype"] for d in api.search_doctypes("Purchase Order")})


class TestRecordSearchByName(BuildSuiteTestCase):
	"""A Purchase Order or Subcontractor Work Order is found by its id (exact or partial) and by its
	supplier, as the personas who may read it, and never by one who may not."""

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Search Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.subcontractor = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Search Sub {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)
		self.po = self._po()
		self.swo = self._swo()

	def _po(self):
		from frappe.utils import add_days, nowdate

		due = add_days(nowdate(), 7)
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-SRCH-{self._n}",
				"item_name": f"UAT Search Item {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		return frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": self.project,
				"schedule_date": due,
				"items": [
					{
						"item_code": item.name,
						"qty": 1,
						"rate": 100,
						"schedule_date": due,
						"warehouse": frappe.db.get_value(
							"Warehouse", {"is_group": 0, "company": self.company}, "name"
						),
					}
				],
			}
		).insert(ignore_permissions=True)

	def _swo(self):
		return frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": self.subcontractor.name,
				"project": self.project,
				"date": "2026-07-20",
				"company": self.company,
				"lines": [
					{
						"scope": "Work",
						"cost_code_type": "Group",
						"cost_code_group": "G1",
						"uom": "Nos",
						"qty": 1,
						"rate": 100,
					}
				],
			}
		).insert(ignore_permissions=True)

	def _user(self, persona):
		email = f"srch-{persona[:4].strip().lower()}-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Search",
				"user_type": "System User",
				"send_welcome_email": 0,
				"persona": persona,
			}
		).insert(ignore_permissions=True)
		return email

	def _found(self, user, text):
		frappe.set_user(user)
		try:
			return [(r["doctype"], r["name"]) for r in api.global_search(text, 25)]
		finally:
			frappe.set_user("Administrator")

	def test_reader_finds_po_and_swo_by_exact_and_partial_id(self):
		accountant = self._user("Accountant")  # reads Purchase Orders and Work Orders
		for doc in (self.po, self.swo):
			key = (doc.doctype, doc.name)
			with self.subTest(doc=doc.name):
				found = self._found(accountant, doc.name)
				# The exact id is the first result.
				self.assertEqual(found[0], key)
				# The numeric tail alone ("00012") still finds it.
				self.assertIn(key, self._found(accountant, doc.name.rsplit("-", 1)[-1]))
				# Case doesn't matter.
				self.assertIn(key, self._found(accountant, doc.name.lower()))

	def test_reader_finds_po_and_swo_by_supplier_name(self):
		accountant = self._user("Accountant")
		self.assertIn(("Purchase Order", self.po.name), self._found(accountant, self.supplier.supplier_name))
		self.assertIn(
			("Subcontractor Work Order", self.swo.name),
			self._found(accountant, self.subcontractor.supplier_name),
		)

	def test_persona_without_work_order_read_never_gets_one(self):
		store_keeper = self._user("Store Keeper")  # reads Purchase Orders, not Work Orders
		self.assertFalse(frappe.has_permission("Subcontractor Work Order", "read", user=store_keeper))
		self.assertIn(("Purchase Order", self.po.name), self._found(store_keeper, self.po.name))
		self.assertNotIn(
			("Subcontractor Work Order", self.swo.name), self._found(store_keeper, self.swo.name)
		)
		self.assertNotIn(
			"Subcontractor Work Order",
			{d for d, _ in self._found(store_keeper, self.subcontractor.supplier_name)},
		)

	def test_wildcards_in_the_query_are_literal(self):
		# "%" alone must not match every record.
		self.assertEqual(api._name_matches("%%", 5), ([], []))

	def test_work_order_is_indexed_for_content_search(self):
		# The shipped definition (what migrate syncs), so the check doesn't depend on a migrated site.
		from frappe.modules import get_doc_path

		path = get_doc_path("BuildSuite Core", "DocType", "Subcontractor Work Order")
		meta = frappe.get_file_json(f"{path}/subcontractor_work_order.json")
		self.assertTrue(meta.get("show_name_in_global_search"))
		self.assertTrue(
			{"subcontractor", "subcontractor_name", "project"}
			<= {f["fieldname"] for f in meta["fields"] if f.get("in_global_search")}
		)
		self.assertIn("Subcontractor Work Order", api._GLOBAL_SEARCH_DOCTYPES)
