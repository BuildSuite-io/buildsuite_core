# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Supplier Trades: a regular supplier can sell several trades. The RFQ and Purchase Order
supplier pickers filter on them, so the trades must save, load back and map to suppliers."""

import frappe

from buildsuite_core.api import suppliers as api
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class TestSupplierTrades(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.trade_a = self._trade("Aggregate")
		self.trade_b = self._trade("Cement")

	def _trade(self, label):
		name = f"{label} {self._n}"
		return (
			frappe.get_doc({"doctype": "Material Trade", "trade_name": name, "enabled": 1})
			.insert(ignore_permissions=True)
			.name
		)

	def _supplier(self, label, trades=None):
		return api.create_supplier(f"{label} {self._n}", trades=trades)["name"]

	def _row(self, name):
		return next(r for r in api.list_suppliers() if r["id"] == name)

	def test_supplier_saves_several_trades(self):
		name = self._supplier("Sand Co", [self.trade_a, self.trade_b])
		self.assertEqual(self._row(name)["trades"], [self.trade_a, self.trade_b])

	def test_update_replaces_the_trades(self):
		name = self._supplier("Sand Co", [self.trade_a, self.trade_b])
		api.update_supplier(name, trades=[self.trade_b])
		self.assertEqual(self._row(name)["trades"], [self.trade_b])
		api.update_supplier(name, trades=[])
		self.assertEqual(self._row(name)["trades"], [])

	def test_update_without_trades_keeps_them(self):
		name = self._supplier("Sand Co", [self.trade_a])
		api.update_supplier(name, new_name=f"Sand Renamed {self._n}")
		self.assertEqual(self._row(name)["trades"], [self.trade_a])

	def test_unknown_trade_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._supplier("Bad Trade Co", ["No Such Trade " + self._n])

	def test_disabled_trade_is_refused(self):
		off = self._trade("Retired")
		frappe.db.set_value("Material Trade", off, "enabled", 0)
		with self.assertRaises(frappe.ValidationError):
			self._supplier("Retired Co", [off])

	def test_a_trade_disabled_later_is_kept_on_save(self):
		name = self._supplier("Sand Co", [self.trade_a, self.trade_b])
		frappe.db.set_value("Material Trade", self.trade_b, "enabled", 0)
		api.update_supplier(name, trades=[self.trade_a, self.trade_b])
		self.assertEqual(self._row(name)["trades"], [self.trade_a, self.trade_b])

	def test_trade_map_lists_each_supplier_with_its_trades(self):
		a = self._supplier("Sand Co", [self.trade_a])
		b = self._supplier("Cement Co", [self.trade_a, self.trade_b])
		c = self._supplier("No Trade Co")
		by_name = {r["name"]: r["trades"] for r in api.supplier_trade_map()}
		self.assertEqual(by_name[a], [self.trade_a])
		self.assertEqual(by_name[b], [self.trade_a, self.trade_b])
		self.assertEqual(by_name[c], [])

	def test_trade_map_carries_primary_contact(self):
		name = api.create_supplier(
			f"Contact Co {self._n}",
			contact_person="Iqbal Ahmed",
			email="iqbal@sand.example",
			trades=[self.trade_a],
		)["name"]
		row = next(r for r in api.supplier_trade_map() if r["name"] == name)
		self.assertEqual(row["contact_person"], "Iqbal Ahmed")
		self.assertEqual(row["email_id"], "iqbal@sand.example")

	def test_create_trade_adds_an_enabled_trade(self):
		name = f"Glazing {self._n}"
		self.assertEqual(api.create_material_trade(name), {"name": name})
		self.assertIn(name, api.list_material_trades())

	def test_create_trade_returns_an_existing_trade(self):
		self.assertEqual(api.create_material_trade(self.trade_a), {"name": self.trade_a})

	def test_create_trade_refuses_a_blank_name(self):
		with self.assertRaises(frappe.ValidationError):
			api.create_material_trade("   ")

	def test_create_trade_refuses_a_switched_off_trade(self):
		off = self._trade("Retired")
		frappe.db.set_value("Material Trade", off, "enabled", 0)
		with self.assertRaises(frappe.ValidationError):
			api.create_material_trade(off)

	def test_a_subcontractor_trade_is_not_a_supplier_trade(self):
		# Construction Trades are subcontractor work trades (Earthwork, Masonry...). A supplier
		# can only be given a Material Trade, so a construction trade name is refused.
		work = frappe.get_doc(
			{"doctype": "Construction Trade", "trade_name": f"Earthwork {self._n}", "enabled": 1}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			self._supplier("Dirt", trades=[work.name])

	def test_migration_creates_a_missing_material_trade_for_a_supplier_trade(self):
		from buildsuite_core.patches.supplier_trades_to_material_trade import execute

		name = f"Glass {self._n}"
		frappe.get_doc({"doctype": "Material Trade", "trade_name": name, "enabled": 1}).insert(
			ignore_permissions=True
		)
		self._supplier("Glazier", trades=[name])
		# Simulate an old site: the supplier's trade has no Material Trade row yet.
		frappe.db.sql("delete from `tabMaterial Trade` where name=%s", name)
		execute()
		self.assertTrue(frappe.db.exists("Material Trade", name))
		self.assertTrue(frappe.db.exists("Material Trade", "Aggregate"))

	def test_list_offers_only_enabled_trades(self):
		off = self._trade("Retired")
		frappe.db.set_value("Material Trade", off, "enabled", 0)
		names = api.list_material_trades()
		self.assertIn(self.trade_a, names)
		self.assertNotIn(off, names)


class TestWhoMayPickATrade(_PersonaBase):
	"""The supplier pickers load the trades with the suppliers, so whoever reads suppliers must be able
	to read the trades, on a new site and on one that got Material Trade by an update."""

	PERSONAS = (
		"Director / Owner",
		"Project Manager",
		"Estimator",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Store Keeper",
		"Accountant",
		"BuildSuite Administrator",
	)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()
		frappe.clear_cache(doctype="Material Trade")

	def _roles_with_a_rule(self):
		return set(frappe.get_all("Custom DocPerm", {"parent": "Material Trade"}, pluck="role"))

	def test_an_updated_site_gets_the_missing_rules(self):
		from buildsuite_core.patches.grant_material_trade_access import execute

		# As an update left it: the DocType is there with only its standard System Manager rule.
		frappe.db.delete("Custom DocPerm", {"parent": "Material Trade"})
		frappe.clear_cache(doctype="Material Trade")
		users = {persona: self._make_user(persona) for persona in self.PERSONAS}
		frappe.set_user(users["Project Manager"])
		self.assertRaises(frappe.PermissionError, api.list_material_trades)
		frappe.set_user("Administrator")
		execute()
		for persona, user in users.items():
			with self.subTest(persona=persona):
				frappe.set_user(user)
				self.assertTrue(api.list_material_trades())
				api.supplier_trade_map()
		frappe.set_user("Administrator")
		self.assertIn("System Manager", self._roles_with_a_rule())

	def test_a_rule_the_site_changed_is_kept(self):
		from buildsuite_core.patches.grant_material_trade_access import execute

		execute()
		rule = {"parent": "Material Trade", "role": "BuildSuite QS", "permlevel": 0}
		frappe.db.set_value("Custom DocPerm", rule, "select", 0)
		execute()
		self.assertEqual(frappe.db.get_value("Custom DocPerm", rule, "select"), 0)
