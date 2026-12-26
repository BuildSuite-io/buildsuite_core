# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Data-driven, app-extensible workspaces: the shortcut seed (create-only), the permission gate on
every seeded tile, the buildsuite_workspace_shortcuts / buildsuite_workspace_overrides hooks, the
shortcut editor's save, and Workspace Setting tabs that follow the workspace records."""

import json
from contextlib import contextmanager
from unittest.mock import patch

import frappe

from buildsuite_core.api import workspace_setting as ws_api
from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace import seed_workspaces as seed_module
from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
	SHORTCUTS,
	WORKSPACES,
	get_seeded,
	seed_workspace_shortcuts,
	seed_workspaces,
)
from buildsuite_core.permissions.resource_map import RESOURCE_DOCTYPES, route_doctype
from buildsuite_core.report_access import ROUTE_TO_REPORT
from buildsuite_core.sdk import workspaces as ws_hooks
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

SHORTCUT = "BuildSuite Workspace Shortcut"
WORKSPACE = "BuildSuite Workspace"
APP = "acme_ws_test"

# Every tile the workspace pages hard-coded before they read the records, with the `cap` (resource
# key) the page hid it behind; None = shown to everyone who saw the workspace. The server gate must
# hide exactly what these caps hid.
OLD_TILE_CAPS = {
	"sales": {
		"/leads": "lead",
		"/customers": "customer",
		"/quotations": None,
		"/tenders": None,
		"/payment-term-templates": None,
	},
	"estimation": {
		"/boq": "boq",
		"/rate-master": "rateMaster",
		"/assembly": "assembly",
		"/estimate-template": "estimateTemplate",
	},
	"procurement": {
		"/procurement/material-requests": "materialRequest",
		"/procurement/rfqs": "rfq",
		"/procurement/supplier-quotations": "supplierQuotation",
		"/procurement/purchase-orders": "purchaseOrder",
		"/procurement/receipts": "purchaseReceipt",
		"/procurement/supplier-bills": "supplierBill",
		"/project-finance/suppliers": "supplier",
	},
	"stock": {
		"/stock/stock-entries": "stockEntry",
		"/stock/items": "item",
		"/stock/warehouses": "warehouse",
		"/procurement/receipts": "purchaseReceipt",
	},
	"subcontract": {
		"/subcontractors": "subcontractor",
		"/subcontractor-work-orders": "subcontractorWorkOrder",
		"/subcontractor-manpower": "subcontractorManpower",
		"/measurement-books": "measurementBook",
		"/subcontractor-bills": "subcontractorBill",
	},
	"workforce": {
		"/field-employees": "fieldEmployee",
		"/crews": "crew",
		"/field-attendance": "fieldAttendance",
		"/timesheets": "fieldAttendance",
	},
	"equipment": {"/machinery": "machinery", "/machinery-usage": "machineryUsage"},
	"project-finance": {
		"/project-finance/petty-cash": "pettyCash",
		"/project-finance/expenses": "expense",
		"/project-finance/invoices": "salesInvoice",
		"/project-finance/bills": "supplierBill",
		"/project-finance/payments": "advance",
		"/project-finance/customers": "customer",
		"/project-finance/suppliers": "supplier",
		"/client-bills": "clientBill",
	},
}


# What the test app declares in its hooks.py.
APP_HOOK = {
	"procurement": [
		{"label": "Vendor Portal", "url": "https://vendors.example.com", "icon": "building-2"},
		{"label": "Site Diaries", "route": "/acme/diaries", "sort_order": 15, "section": "Acme"},
		{"label": "Suppliers", "hidden": 1},
	],
	"no-such-workspace": [{"label": "Ghost", "route": "/ghost"}],
}


@contextmanager
def app_hooks(shortcuts=None, overrides=None, app=APP):
	"""Run as if `app` were installed and declared these hooks in its hooks.py."""
	original = frappe.get_hooks

	def get_hooks(hook=None, default="_KEEP_DEFAULT_LIST", app_name=None):
		if hook == ws_hooks.SHORTCUTS_HOOK and app_name == app:
			return shortcuts or {}
		if hook == ws_hooks.OVERRIDES_HOOK and app_name is None:
			# What Frappe returns for a dict hook: every leaf merged into a list.
			return {slug: {k: [v] for k, v in spec.items()} for slug, spec in (overrides or {}).items()}
		return original(hook, default, app_name)

	with patch.object(frappe, "get_hooks", get_hooks):
		yield


def _row(workspace, label):
	return frappe.db.get_value(
		SHORTCUT,
		{"workspace": workspace, "label": label},
		[
			"name",
			"label",
			"icon",
			"route",
			"url",
			"link_type",
			"enabled",
			"app",
			"is_standard",
			"hidden_by_app",
		],
		as_dict=True,
	)


def _shipped(slug):
	return next(w for w in WORKSPACES if w["slug"] == slug)


def _ws_roles(slug):
	return {r.role: r.access for r in frappe.get_doc(WORKSPACE, slug).roles}


def _clear_record(slug):
	"""Make `slug` look like a workspace seeded before the record existed."""
	frappe.db.set_value(WORKSPACE, slug, "seeded_items", None, update_modified=False)


@contextmanager
def _release(workspaces=None, shortcuts=None):
	"""Seed as a later release would: these workspaces (replacing a shipped one with the same slug)
	and these tiles per workspace (replacing that workspace's list)."""
	ws_list = list(WORKSPACES)
	for ws in workspaces or []:
		ws_list = [w for w in ws_list if w["slug"] != ws["slug"]] + [ws]
	with patch.object(seed_module, "WORKSPACES", ws_list), patch.dict(SHORTCUTS, shortcuts or {}):
		yield


class _Base(_PersonaBase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		from buildsuite_core.permissions.setup import setup_record_permissions

		setup_record_permissions()
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- class fixture: roles + registry for every test
		frappe.clear_cache()

	def setUp(self):
		super().setUp()
		seed_workspaces()


class TestShortcutSeed(_Base):
	def test_every_workspace_gets_its_tiles_once(self):
		seed_workspace_shortcuts()
		before = frappe.db.count(SHORTCUT)
		seed_workspace_shortcuts()
		self.assertEqual(frappe.db.count(SHORTCUT), before, "the seed is not idempotent")
		for workspace, tiles in SHORTCUTS.items():
			for tile in tiles:
				with self.subTest(workspace=workspace, label=tile["label"]):
					row = _row(workspace, tile["label"])
					self.assertTrue(row, "seeded tile missing")
					self.assertEqual(
						frappe.db.count(SHORTCUT, {"workspace": workspace, "label": tile["label"]}), 1
					)

	def test_the_seed_keeps_a_sites_edits(self):
		row = _row("procurement", "Supplier Bills")
		frappe.db.set_value(SHORTCUT, row.name, {"icon": "receipt", "enabled": 0, "sort_order": 42})
		leads = _row("sales", "Leads")
		frappe.db.set_value(SHORTCUT, leads.name, "label", "Enquiries")  # renamed: still the Leads tile
		bills = _row("procurement", "Purchase Orders")
		frappe.db.set_value(SHORTCUT, bills.name, "route", "/procurement/purchase-orders?status=Draft")
		seed_workspace_shortcuts()
		edited = frappe.db.get_value(SHORTCUT, row.name, ["icon", "enabled", "sort_order"], as_dict=True)
		self.assertEqual((edited.icon, edited.enabled, edited.sort_order), ("receipt", 0, 42))
		self.assertFalse(_row("sales", "Leads"), "a renamed shipped tile came back")
		self.assertEqual(
			frappe.db.count(SHORTCUT, {"workspace": "procurement", "label": "Purchase Orders"}), 1
		)
		self.assertEqual(
			frappe.db.get_value(SHORTCUT, bills.name, "route"), "/procurement/purchase-orders?status=Draft"
		)

	def test_a_removed_standard_tile_is_not_put_back(self):
		row = _row("stock", "Warehouse")
		frappe.delete_doc(SHORTCUT, row.name, ignore_permissions=True, force=True)
		seed_workspace_shortcuts()
		seed_workspaces()
		self.assertFalse(_row("stock", "Warehouse"), "a tile the site removed came back")

	def test_the_patch_marks_existing_shipped_rows_standard(self):
		from buildsuite_core.patches.seed_every_workspace_shortcut import execute

		row = _row("site-execution", "Projects")
		frappe.db.set_value(SHORTCUT, row.name, {"is_standard": 0, "icon": "folder"})
		execute()
		after = _row("site-execution", "Projects")
		self.assertEqual((after.is_standard, after.icon), (1, "folder"))

	def test_the_workspace_seed_keeps_a_sites_edits(self):
		doc = frappe.get_doc("BuildSuite Workspace", "stock")
		doc.label = "Stores"
		doc.icon = "📦x"
		doc.route = "/stock?tab=1"
		doc.description = ""
		extra = frappe.get_doc({"doctype": "Role", "role_name": f"WS Seed {self._n}"}).insert(
			ignore_permissions=True
		)
		doc.append("roles", {"role": extra.name, "access": "read"})
		for r in doc.roles:
			if r.role == "BuildSuite Store Keeper":
				r.access = "read"
		doc.roles = [r for r in doc.roles if r.role != "BuildSuite Accountant"]
		doc.save(ignore_permissions=True)

		seed_workspaces()
		after = frappe.get_doc("BuildSuite Workspace", "stock")
		self.assertEqual((after.label, after.icon, after.route), ("Stores", "📦x", "/stock?tab=1"))
		self.assertTrue(after.description, "an empty description is filled")
		roles = {r.role: r.access for r in after.roles}
		self.assertEqual(roles.get(extra.name), "read", "a site's own role was removed")
		self.assertEqual(roles.get("BuildSuite Store Keeper"), "read", "an access level was overwritten")
		self.assertNotIn("BuildSuite Accountant", roles, "a standard role the site removed came back")

	def test_a_new_workspace_gets_its_standard_roles_and_tiles(self):
		slug = f"ws-seed-{self._n}"
		ws = {"slug": slug, "label": "Seed Test", "visibility": {"director": "full", "qs": "read"}}
		tiles = [{"label": "Seed BOQ", "icon": "tag", "route": "/boq", "sort": 1}]
		with _release(workspaces=[ws], shortcuts={slug: tiles}):
			seed_workspaces()
		doc = frappe.get_doc(WORKSPACE, slug)
		self.assertEqual(
			{r.role: r.access for r in doc.roles}, {"BuildSuite Director": "full", "BuildSuite QS": "read"}
		)
		tile = _row(slug, "Seed BOQ")
		self.assertEqual((tile.route, tile.is_standard), ("/boq", 1))
		self.assertTrue(
			{"role:BuildSuite Director", "role:BuildSuite QS", "shortcut:Seed BOQ"} <= get_seeded(slug)
		)

	def test_a_later_releases_new_tile_and_role_arrive_once(self):
		role = "BuildSuite HR Manager"
		self.assertNotIn(role, _ws_roles("stock"))
		visibility = {**_shipped("stock")["visibility"], "hr-manager": "read"}
		tile = {"label": f"New Tile {self._n}", "icon": "tag", "route": "/stock/new", "sort": 9}
		release = _release(
			workspaces=[{**_shipped("stock"), "visibility": visibility}],
			shortcuts={"stock": [*SHORTCUTS["stock"], tile]},
		)
		with release:
			seed_workspaces()
			self.assertEqual(_ws_roles("stock").get(role), "read", "the new standard role did not arrive")
			added = _row("stock", tile["label"])
			self.assertEqual((added.route, added.is_standard), ("/stock/new", 1))

			# The site removes both: the seed does not put them back.
			frappe.delete_doc(SHORTCUT, added.name, ignore_permissions=True, force=True)
			doc = frappe.get_doc(WORKSPACE, "stock")
			doc.roles = [r for r in doc.roles if r.role != role]
			doc.save(ignore_permissions=True)
			seed_workspaces()
			self.assertNotIn(role, _ws_roles("stock"))
			self.assertFalse(_row("stock", tile["label"]))

	def test_a_new_tile_a_workspace_already_has_is_only_recorded(self):
		# A later release ships a tile opening a route the workspace already has a row for.
		tile = {"label": f"Stock Entries {self._n}", "icon": "x", "route": "/stock/stock-entries", "sort": 9}
		before = frappe.db.count(SHORTCUT, {"workspace": "stock"})
		with _release(shortcuts={"stock": [*SHORTCUTS["stock"], tile]}):
			seed_workspace_shortcuts()
		self.assertEqual(frappe.db.count(SHORTCUT, {"workspace": "stock"}), before)
		self.assertIn(f"shortcut:{tile['label']}", get_seeded("stock"))

	def test_a_workspace_from_before_the_record_gets_nothing_put_back(self):
		frappe.delete_doc(SHORTCUT, _row("stock", "Warehouse").name, ignore_permissions=True, force=True)
		doc = frappe.get_doc(WORKSPACE, "stock")
		doc.roles = [r for r in doc.roles if r.role != "BuildSuite Accountant"]
		doc.save(ignore_permissions=True)
		_clear_record("stock")

		seed_workspaces()
		self.assertFalse(_row("stock", "Warehouse"))
		self.assertNotIn("BuildSuite Accountant", _ws_roles("stock"))
		self.assertTrue({"shortcut:Warehouse", "role:BuildSuite Accountant"} <= get_seeded("stock"))

	def test_the_record_patch_records_and_adds_nothing(self):
		from buildsuite_core.patches.record_seeded_workspace_items import execute

		frappe.delete_doc(SHORTCUT, _row("stock", "Warehouse").name, ignore_permissions=True, force=True)
		_clear_record("stock")
		before = frappe.db.count(SHORTCUT)
		execute()
		self.assertEqual(frappe.db.count(SHORTCUT), before)
		self.assertIn("shortcut:Warehouse", get_seeded("stock"))
		seed_workspaces()
		self.assertFalse(_row("stock", "Warehouse"))

	def test_a_site_skipping_releases_still_gets_later_items(self):
		"""The record patch runs with a later release's lists: only the frozen items of the release that
		started the record count as given, so the later items arrive and removed ones stay removed."""
		from buildsuite_core.patches.record_seeded_workspace_items import execute

		role = "BuildSuite HR Manager"
		self.assertNotIn(role, _ws_roles("stock"))
		frappe.delete_doc(SHORTCUT, _row("stock", "Warehouse").name, ignore_permissions=True, force=True)
		doc = frappe.get_doc(WORKSPACE, "stock")
		doc.roles = [r for r in doc.roles if r.role != "BuildSuite Accountant"]
		doc.save(ignore_permissions=True)
		_clear_record("stock")

		tile = {"label": f"Later Tile {self._n}", "icon": "tag", "route": "/stock/later", "sort": 9}
		visibility = {**_shipped("stock")["visibility"], "hr-manager": "read"}
		with _release(
			workspaces=[{**_shipped("stock"), "visibility": visibility}],
			shortcuts={"stock": [*SHORTCUTS["stock"], tile]},
		):
			execute()
			seed_workspaces()
		self.assertEqual(_ws_roles("stock").get(role), "read", "a later release's role did not arrive")
		self.assertEqual(_row("stock", tile["label"]).is_standard, 1, "a later release's tile did not arrive")
		self.assertFalse(_row("stock", "Warehouse"), "a tile removed before the record came back")
		self.assertNotIn("BuildSuite Accountant", _ws_roles("stock"), "a removed role came back")

	def test_the_shortcut_patch_adds_missing_tiles_before_the_record(self):
		"""seed_every_workspace_shortcut runs before anything is recorded: it still creates the tiles a
		page had in code, but takes the roles as seeded (a role the site removed stays removed)."""
		from buildsuite_core.patches.seed_every_workspace_shortcut import execute

		frappe.delete_doc(SHORTCUT, _row("stock", "Warehouse").name, ignore_permissions=True, force=True)
		doc = frappe.get_doc(WORKSPACE, "stock")
		doc.roles = [r for r in doc.roles if r.role != "BuildSuite Accountant"]
		doc.save(ignore_permissions=True)
		_clear_record("stock")
		execute()
		self.assertEqual(_row("stock", "Warehouse").is_standard, 1)
		seed_workspaces()
		self.assertNotIn("BuildSuite Accountant", _ws_roles("stock"))

	def test_estimation_ships_no_leads_tile(self):
		self.assertNotIn("/leads", {t["route"] for t in SHORTCUTS["estimation"]})
		self.assertIn("/leads", {t["route"] for t in SHORTCUTS["sales"]})

	def test_the_patch_hides_the_shipped_estimation_leads_tile(self):
		from buildsuite_core.patches import hide_estimation_leads_shortcut

		frappe.db.delete(SHORTCUT, {"workspace": "estimation", "route": "/leads"})
		tile = frappe.get_doc(
			{
				"doctype": SHORTCUT,
				"workspace": "estimation",
				"label": "Leads",
				"link_type": "Route",
				"icon": "users",
				"route": "/leads",
				"sort_order": 2,
				"enabled": 1,
				"is_standard": 1,
			}
		).insert(ignore_permissions=True)
		hide_estimation_leads_shortcut.execute()
		self.assertEqual(frappe.db.get_value(SHORTCUT, tile.name, "enabled"), 0)
		self.assertNotIn("/leads", {s["route"] for s in ws_api.get_workspace_shortcuts("estimation")})
		self.assertEqual(_row("sales", "Leads").enabled, 1, "Sales keeps its Leads tile")

	def test_estimation_ships_one_grid(self):
		self.assertFalse([t["label"] for t in SHORTCUTS["estimation"] if t.get("section")])

	def test_the_patch_puts_estimation_in_one_grid_without_leads(self):
		from buildsuite_core.patches import estimation_shortcuts_one_grid

		frappe.db.delete(SHORTCUT, {"workspace": "estimation", "route": "/leads"})
		rate = _row("estimation", "Rate Master")
		frappe.db.set_value(SHORTCUT, rate.name, "section", "Setup")
		leads = frappe.get_doc(
			{
				"doctype": SHORTCUT,
				"workspace": "estimation",
				"label": "Leads",
				"link_type": "Route",
				"icon": "users",
				"route": "/leads",
				"sort_order": 2,
				"enabled": 1,
				"is_standard": 0,  # a site's own tile is hidden too
			}
		).insert(ignore_permissions=True)
		estimation_shortcuts_one_grid.execute()
		tiles = ws_api.get_workspace_shortcuts("estimation")
		self.assertNotIn("/leads", {s["route"] for s in tiles})
		self.assertEqual({s["section"] for s in tiles}, {""})
		self.assertEqual(frappe.db.get_value(SHORTCUT, leads.name, "enabled"), 0)
		self.assertEqual(_row("sales", "Leads").enabled, 1, "Sales keeps its Leads tile")


class TestShortcutPermissions(_Base):
	def setUp(self):
		super().setUp()
		seed_workspace_shortcuts()

	def test_every_old_cap_maps_to_the_same_doctype(self):
		for workspace, tiles in OLD_TILE_CAPS.items():
			seeded = {t["route"] for t in SHORTCUTS[workspace]}
			self.assertEqual(seeded, set(tiles), f"{workspace}: seed and the page's old tiles differ")
			for route, cap in tiles.items():
				with self.subTest(route=route):
					self.assertNotIn(route, ROUTE_TO_REPORT)
					self.assertEqual(route_doctype(route), RESOURCE_DOCTYPES[cap] if cap else None)

	def test_each_persona_sees_what_the_pages_showed(self):
		for persona in (
			"Foreman / Supervisor",
			"Site Engineer",
			"Quantity Surveyor",
			"Store Keeper",
			"Accountant",
			"HR Manager",
		):
			user = self._make_user(persona)
			frappe.set_user(user)
			try:
				for workspace, tiles in OLD_TILE_CAPS.items():
					shown = {s["route"] for s in ws_api.get_workspace_shortcuts(workspace)}
					if not ws_api.get_visible_workspaces() or workspace not in {
						w["slug"] for w in ws_api.get_visible_workspaces()
					}:
						self.assertEqual(shown, set(), f"{persona} got tiles of {workspace} it can't see")
						continue
					expected = {
						route
						for route, cap in tiles.items()
						if not cap or frappe.has_permission(RESOURCE_DOCTYPES[cap], "read")
					}
					with self.subTest(persona=persona, workspace=workspace):
						self.assertEqual(shown & set(tiles), expected)
			finally:
				frappe.set_user("Administrator")

	def test_a_disabled_shortcut_is_hidden(self):
		row = _row("estimation", "BOQ")
		frappe.db.set_value(SHORTCUT, row.name, "enabled", 0)
		self.assertNotIn("BOQ", {s["label"] for s in ws_api.get_workspace_shortcuts("estimation")})

	def test_an_external_url_shows_to_whoever_sees_the_workspace(self):
		frappe.get_doc(
			{
				"doctype": SHORTCUT,
				"workspace": "site-execution",
				"label": f"Portal {self._n}",
				"link_type": "External URL",
				"url": "https://example.com/portal",
			}
		).insert(ignore_permissions=True)
		user = self._make_user("Foreman / Supervisor")
		frappe.set_user(user)
		try:
			tile = next(
				s
				for s in ws_api.get_workspace_shortcuts("site-execution")
				if s["label"] == f"Portal {self._n}"
			)
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(tile["external"])
		self.assertEqual(tile["route"], "https://example.com/portal")

	def test_only_http_urls_and_in_app_routes_are_accepted(self):
		for values in (
			{"link_type": "External URL", "url": "javascript:alert(1)"},
			{"link_type": "External URL", "url": "ftp://example.com"},
			{"link_type": "Route", "route": "https://example.com"},
			{"link_type": "Route", "route": "//example.com"},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{"doctype": SHORTCUT, "workspace": "sales", "label": f"Bad {self._n}", **values}
				).insert(ignore_permissions=True)


class TestShortcutsHook(_Base):
	def setUp(self):
		super().setUp()
		seed_workspace_shortcuts()

	def test_an_app_adds_and_hides_shortcuts(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.after_app_install(APP)
		portal = _row("procurement", "Vendor Portal")
		self.assertEqual(
			(portal.app, portal.link_type, portal.url), (APP, "External URL", "https://vendors.example.com")
		)
		diaries = _row("procurement", "Site Diaries")
		self.assertEqual((diaries.app, diaries.route, diaries.is_standard), (APP, "/acme/diaries", 0))
		suppliers = _row("procurement", "Suppliers")
		self.assertEqual((suppliers.enabled, suppliers.hidden_by_app), (0, APP))
		self.assertFalse(frappe.db.exists(SHORTCUT, {"label": "Ghost"}))
		labels = [s["label"] for s in ws_api.get_workspace_shortcuts("procurement")]
		self.assertIn("Site Diaries", labels)
		self.assertNotIn("Suppliers", labels)

	def test_a_resync_keeps_the_sites_edits(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.sync_app_shortcuts(APP)
			frappe.db.set_value(SHORTCUT, _row("procurement", "Site Diaries").name, "icon", "book")
			frappe.db.set_value(
				SHORTCUT, _row("procurement", "Suppliers").name, "enabled", 1
			)  # site re-enables
			ws_hooks.sync_app_shortcuts(APP)
		self.assertEqual(_row("procurement", "Site Diaries").icon, "book")
		self.assertEqual(_row("procurement", "Suppliers").enabled, 1, "hidden twice")
		self.assertEqual(frappe.db.count(SHORTCUT, {"app": APP}), 2)

	def test_uninstall_removes_the_apps_rows_and_restores_what_it_hid(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.sync_app_shortcuts(APP)
		with patch.object(ws_hooks, "_app_installed", return_value=False):
			ws_hooks.after_app_uninstall(APP)
		self.assertEqual(frappe.db.count(SHORTCUT, {"app": APP}), 0)
		suppliers = _row("procurement", "Suppliers")
		self.assertEqual((suppliers.enabled, suppliers.hidden_by_app or ""), (1, ""))

	def test_a_dry_run_uninstall_changes_nothing(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.sync_app_shortcuts(APP)
		with patch.object(ws_hooks, "_app_installed", return_value=True):
			ws_hooks.after_app_uninstall(APP)
		self.assertEqual(frappe.db.count(SHORTCUT, {"app": APP}), 2)

	def test_the_hooks_are_registered(self):
		from buildsuite_core import hooks

		self.assertEqual(hooks.after_app_install, "buildsuite_core.sdk.workspaces.after_app_install")
		self.assertEqual(hooks.after_app_uninstall, "buildsuite_core.sdk.workspaces.after_app_uninstall")

	def test_the_editor_save_keeps_app_rows(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.sync_app_shortcuts(APP)
		config = {w["slug"]: w["shortcuts"] for w in ws_api.get_workspace_shortcuts_config()}
		rows = config["procurement"]
		names_before = {r["label"]: r["name"] for r in rows}
		# The admin drops the app rows and one standard row, renames another, reorders, adds a URL.
		kept = [r for r in rows if not r["app"] and r["label"] != "Suppliers"]
		kept[0]["label"] = "MRs"
		kept.reverse()
		kept.append({"label": "Wiki", "link_type": "External URL", "url": "https://wiki.example.com"})
		ws_api.set_workspace_shortcuts("procurement", json.dumps(kept))

		config = {w["slug"]: w["shortcuts"] for w in ws_api.get_workspace_shortcuts_config()}
		after = {r["label"]: r for r in config["procurement"]}
		self.assertIn("Vendor Portal", after, "an app row was deleted")
		self.assertIn("Site Diaries", after)
		self.assertNotIn("Suppliers", after)
		self.assertEqual(after["MRs"]["name"], names_before["Material Requests"], "not updated in place")
		self.assertEqual(after["Wiki"]["link_type"], "External URL")
		saved = [r["label"] for r in after.values() if not r["app"]]
		self.assertEqual(saved, [r["label"] for r in kept])

	def test_the_editor_changes_only_enabled_and_order_on_an_app_row(self):
		with app_hooks(shortcuts=APP_HOOK):
			ws_hooks.sync_app_shortcuts(APP)
		row = _row("procurement", "Site Diaries")
		ws_api.set_workspace_shortcuts(
			"procurement",
			json.dumps([{"name": row.name, "label": "Hijacked", "route": "/elsewhere", "enabled": 0}]),
		)
		after = _row("procurement", "Site Diaries")
		self.assertEqual((after.route, after.enabled), ("/acme/diaries", 0))

	def test_the_editor_is_admin_only_and_post_only(self):
		user = self._make_user("Project Manager")
		frappe.set_user(user)
		try:
			with self.assertRaises(frappe.PermissionError):
				ws_api.set_workspace_shortcuts("procurement", "[]")
			with self.assertRaises(frappe.PermissionError):
				ws_api.get_workspace_shortcuts_config()
		finally:
			frappe.set_user("Administrator")
		self.assertIn(
			"POST", frappe.allowed_http_methods_for_whitelisted_func[ws_api.set_workspace_shortcuts]
		)


class TestWorkspaceOverrides(_Base):
	def _slugs(self, user):
		frappe.set_user(user)
		try:
			return {w["slug"]: w for w in ws_api.get_visible_workspaces()}
		finally:
			frappe.set_user("Administrator")

	def test_an_app_hides_and_reroutes_workspaces(self):
		user = self._make_user("Store Keeper")
		plain = self._slugs(user)
		self.assertIn("equipment", plain)
		self.assertEqual(plain["stock"]["route"], "/stock")
		with app_hooks(overrides={"equipment": {"hidden": 1}, "stock": {"route": "/acme/stock"}}):
			seen = self._slugs(user)
		self.assertNotIn("equipment", seen)
		self.assertEqual(seen["stock"]["route"], "/acme/stock")
		self.assertTrue(seen["stock"]["route_overridden"])
		self.assertFalse(seen["procurement"]["route_overridden"])
		self.assertEqual(seen["stock"]["default_route"], "/stock")
		# Read-time: nothing was written, so without the app the workspaces are back as they were.
		self.assertEqual(self._slugs(user)["stock"]["route"], "/stock")

	def test_a_route_override_must_be_an_in_app_path(self):
		with app_hooks(overrides={"stock": {"route": "https://evil.example.com"}}):
			self.assertEqual(self._slugs("Administrator")["stock"]["route"], "/stock")


class TestWorkspaceSettingTabs(_Base):
	def test_a_workspace_record_gets_a_tab_and_saves_its_tiles(self):
		slug = f"acme-{self._n}"
		frappe.get_doc(
			{
				"doctype": "BuildSuite Workspace",
				"slug": slug,
				"label": "Acme Yard",
				"route": f"/{slug}",
				"sort_order": 900,
				"roles": [{"role": "System Manager", "access": "full"}],
			}
		).insert(ignore_permissions=True)
		settings = ws_api.get_workspace_settings()
		tabs = [w["slug"] for w in settings["workspaces"]]
		self.assertIn(slug, tabs)
		self.assertIn("equipment", tabs)
		self.assertEqual(settings["shortcuts"][slug], [])

		ws_api.set_workspace_reports(slug, json.dumps([{"label": "Yard log", "route": "/acme/yard-log"}]))
		ws_api.set_workspace_doctypes(slug, json.dumps([{"doctype": "ToDo"}]))
		ws_api.set_workspace_shortcuts(slug, json.dumps([{"label": "Gate", "route": "/acme/gate"}]))
		settings = ws_api.get_workspace_settings()
		self.assertEqual([r["label"] for r in settings["reports"][slug]], ["Yard log"])
		self.assertEqual([r["doctype"] for r in settings["doctypes"][slug]], ["ToDo"])
		self.assertEqual([r["label"] for r in settings["shortcuts"][slug]], ["Gate"])
		self.assertEqual([t["label"] for t in ws_api.get_workspace_reports(slug)], ["Yard log"])
		self.assertEqual([t["label"] for t in ws_api.get_workspace_shortcuts(slug)], ["Gate"])

	def test_equipment_gets_the_report_tiles_its_page_showed(self):
		from buildsuite_core.patches.seed_equipment_report_tiles import execute

		settings = frappe.get_single("Workspace Setting")
		settings.set("reports", [r for r in settings.reports if r.workspace != "equipment"])
		settings.save(ignore_permissions=True)
		execute()
		execute()  # idempotent
		tiles = ws_api.get_workspace_reports("equipment")
		self.assertEqual(
			[(t["label"], t["route"]) for t in tiles],
			[("Machinery utilisation", "/machinery-usage"), ("Equipment register", "/machinery")],
		)

	def test_an_unknown_workspace_is_refused(self):
		for fn in (
			ws_api.set_workspace_reports,
			ws_api.set_workspace_doctypes,
			ws_api.set_workspace_shortcuts,
		):
			with self.subTest(fn=fn.__name__), self.assertRaises(frappe.ValidationError):
				fn("no-such-workspace", "[]")
