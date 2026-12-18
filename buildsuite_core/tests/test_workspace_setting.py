# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Workspace Setting — per-workspace report-style shortcut tiles."""

import json

import frappe

from buildsuite_core.api import workspace_setting as ws
from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import seed_workspaces
from buildsuite_core.patches import remove_erpnext_workspaces
from buildsuite_core.tests.base import BuildSuiteTestCase

WORKSPACE = "BuildSuite Workspace"


class TestWorkspaceSetting(BuildSuiteTestCase):
	def _set(self, workspace, rows):
		return ws.set_workspace_reports(workspace, json.dumps(rows))

	def test_explicit_route_and_external_flag(self):
		self._set(
			"subcontract",
			[
				{"label": "WO Register", "route": "/subcontractor-work-orders", "icon": "clipboard-list"},
				{"label": "Stock", "route": "/app/query-report/Stock Balance", "icon": "chart-bar"},
			],
		)
		tiles = ws.get_workspace_reports("subcontract")
		self.assertEqual(
			[t["route"] for t in tiles],
			["/subcontractor-work-orders", "/app/query-report/Stock Balance"],
		)
		# In-app path is internal; Desk URL is external.
		self.assertEqual([t["external"] for t in tiles], [False, True])
		self.assertEqual(tiles[0]["label"], "WO Register")

	def test_report_link_resolves_route_and_label(self):
		rep = frappe.get_all("Report", limit=1, pluck="name")
		self.assertTrue(rep, "expected at least one seeded Report")
		self._set("estimation", [{"report": rep[0], "icon": "file-text"}])
		tiles = ws.get_workspace_reports("estimation")
		self.assertEqual(len(tiles), 1)
		self.assertTrue(tiles[0]["route"])  # derived a Desk route from the report
		self.assertTrue(tiles[0]["label"])  # fell back to the report's name

	def test_set_replaces_only_target_workspace(self):
		self._set("subcontract", [{"label": "A", "route": "/a"}])
		self._set("procurement", [{"label": "B", "route": "/b"}])
		self._set("subcontract", [{"label": "C", "route": "/c"}])  # re-set subcontract only
		self.assertEqual([t["label"] for t in ws.get_workspace_reports("subcontract")], ["C"])
		self.assertEqual([t["label"] for t in ws.get_workspace_reports("procurement")], ["B"])

	def test_unknown_workspace_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._set("bogus", [{"label": "X", "route": "/x"}])

	def test_rows_without_destination_dropped(self):
		self._set("estimation", [{"label": "no dest", "icon": "x"}])
		self.assertEqual(ws.get_workspace_reports("estimation"), [])

	def _workspace(self, slug, route):
		if not frappe.db.exists(WORKSPACE, slug):
			frappe.get_doc(
				{"doctype": WORKSPACE, "slug": slug, "label": slug.title(), "route": route}
			).insert(ignore_permissions=True)
		frappe.db.set_value(WORKSPACE, slug, "route", route)

	def test_erpnext_workspaces_retired(self):
		# Accounting is still as seeded; Buying was pointed at a page of the site's own.
		self._workspace("accounting", "/accounting")
		self._workspace("buying", "/our-buying")
		self._set("accounting", [{"label": "GL", "route": "/app/general-ledger", "icon": "book"}])
		ws.set_workspace_shortcuts(
			"accounting", json.dumps([{"label": "Ledger", "route": "/x", "icon": "book"}])
		)
		singles = frappe.qb.DocType("Singles")
		frappe.qb.into(singles).columns("doctype", "field", "value").insert(
			"Workspace Setting", "show_erpnext_nav", "1"
		).run()

		remove_erpnext_workspaces.execute()

		self.assertFalse(frappe.db.exists(WORKSPACE, "accounting"))
		self.assertTrue(frappe.db.exists(WORKSPACE, "buying"), "a workspace the site repointed is kept")
		self.assertFalse(frappe.get_all("BuildSuite Workspace Shortcut", filters={"workspace": "accounting"}))
		self.assertFalse(frappe.get_all("Workspace Report", filters={"workspace": "accounting"}))
		self.assertFalse(
			frappe.db.exists("Singles", {"doctype": "Workspace Setting", "field": "show_erpnext_nav"})
		)
		settings = ws.get_workspace_settings()
		self.assertNotIn("show_erpnext_nav", settings)
		self.assertTrue(all(set(w) == {"slug", "label"} for w in settings["workspaces"]))
		# The seed no longer brings it back.
		seed_workspaces()
		self.assertFalse(frappe.db.exists(WORKSPACE, "accounting"))
