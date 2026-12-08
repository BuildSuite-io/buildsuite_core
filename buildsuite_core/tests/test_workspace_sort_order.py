# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite workspace order: a Sort Order another workspace has pushes it and those after it down
by one; duplicates left by earlier edits are untangled; Sales sits right after Site Execution by
default, as in the prototype."""

import frappe

from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.buildsuite_workspace import (
	WORKSPACE,
	resolve_duplicate_sort_orders,
)
from buildsuite_core.buildsuite_core.doctype.buildsuite_workspace.seed_workspaces import WORKSPACES
from buildsuite_core.patches import workspace_sort_order_sales_after_site_execution as patch
from buildsuite_core.tests.base import BuildSuiteTestCase

OLD_DEFAULT = [
	"site-execution",
	"estimation",
	"sales",
	"procurement",
	"stock",  # a BuildSuite workspace since the Stock workspace (patches.add_stock_workspace)
	"subcontract",
	"workforce",
	"equipment",
	"project-finance",
]


class TestWorkspaceSortOrder(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		missing = [s for s in OLD_DEFAULT if not frappe.db.exists(WORKSPACE, s)]
		if missing:
			self.skipTest(f"workspaces not seeded on this site: {missing}")
		self._arrange(OLD_DEFAULT)

	def _arrange(self, slugs):
		for i, slug in enumerate(slugs):
			frappe.db.set_value(WORKSPACE, slug, "sort_order", i, update_modified=False)

	def _order(self):
		return frappe.get_all(
			WORKSPACE, filters={"workspace_group": "buildsuite"}, order_by="sort_order asc", pluck="name"
		)

	def _orders(self):
		return frappe.get_all(WORKSPACE, pluck="sort_order")

	def _move(self, slug, sort_order):
		doc = frappe.get_doc(WORKSPACE, slug)
		doc.sort_order = sort_order
		doc.save(ignore_permissions=True)

	def test_a_taken_sort_order_pushes_the_others_down(self):
		self._move("sales", 1)  # Estimation's place
		self.assertEqual(self._order()[:4], ["site-execution", "sales", "estimation", "procurement"])
		values = self._orders()
		self.assertEqual(len(values), len(set(values)))  # no two share a place

	def test_a_free_sort_order_moves_nothing_else(self):
		before = {n: frappe.db.get_value(WORKSPACE, n, "sort_order") for n in OLD_DEFAULT if n != "sales"}
		self._move("sales", 500)
		after = {n: frappe.db.get_value(WORKSPACE, n, "sort_order") for n in before}
		self.assertEqual(before, after)

	def test_duplicates_are_untangled_most_recent_change_first(self):
		# Sales set to Estimation's 1 before this rule existed: both are at 1, Sales changed later.
		frappe.db.set_value(WORKSPACE, "estimation", "modified", "2026-01-01 00:00:00", update_modified=False)
		frappe.db.set_value(
			WORKSPACE, "sales", {"sort_order": 1, "modified": "2026-11-01 00:00:00"}, update_modified=False
		)
		resolve_duplicate_sort_orders()
		self.assertEqual(self._order()[:3], ["site-execution", "sales", "estimation"])
		values = self._orders()
		self.assertEqual(len(values), len(set(values)))

	def test_new_sites_put_sales_after_site_execution(self):
		self.assertEqual([w["slug"] for w in WORKSPACES[:3]], ["site-execution", "sales", "estimation"])

	def test_the_patch_moves_sales_from_its_shipped_place(self):
		patch.execute()
		self.assertEqual(self._order()[:3], ["site-execution", "sales", "estimation"])

	def test_the_patch_leaves_a_place_an_admin_chose(self):
		custom = [
			"site-execution",
			"estimation",
			"procurement",
			"sales",
			"stock",
			"subcontract",
			"workforce",
			"equipment",
			"project-finance",
		]
		self._arrange(custom)
		patch.execute()
		self.assertEqual(self._order(), custom)
