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
from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import (
	SHORTCUTS,
	seed_workspace_shortcuts,
	seed_workspaces,
)
from buildsuite_core.permissions.resource_map import RESOURCE_DOCTYPES, route_doctype
from buildsuite_core.report_access import ROUTE_TO_REPORT
from buildsuite_core.sdk import workspaces as ws_hooks
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

SHORTCUT = "BuildSuite Workspace Shortcut"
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
		"/leads": "lead",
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

	def test_a_deleted_tile_is_recreated_standard(self):
		row = _row("stock", "Warehouse")
		frappe.delete_doc(SHORTCUT, row.name, ignore_permissions=True, force=True)
		seed_workspace_shortcuts()
		again = _row("stock", "Warehouse")
		self.assertTrue(again)
		self.assertEqual(again.is_standard, 1)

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
		# A seeded role the site took out comes back (only missing rows are filled).
		doc.roles = [r for r in doc.roles if r.role != "BuildSuite Accountant"]
		doc.save(ignore_permissions=True)

		seed_workspaces()
		after = frappe.get_doc("BuildSuite Workspace", "stock")
		self.assertEqual((after.label, after.icon, after.route), ("Stores", "📦x", "/stock?tab=1"))
		self.assertTrue(after.description, "an empty description is filled")
		roles = {r.role: r.access for r in after.roles}
		self.assertEqual(roles.get(extra.name), "read", "a site's own role was removed")
		self.assertEqual(roles.get("BuildSuite Store Keeper"), "read", "an access level was overwritten")
		self.assertIn("BuildSuite Accountant", roles)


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
