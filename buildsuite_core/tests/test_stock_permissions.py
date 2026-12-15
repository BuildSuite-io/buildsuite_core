# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The Stock workspace's permissions, as the personas who use it (prototype STOCK_PERMS):

- the DocPerm matrix on Stock Entry, Item, Item Group, Warehouse and Stock Ledger Entry;
- who may record and see each Stock Entry purpose (permissions/stock_entry.py), on a list and on
  one record;
- the Stock Ledger and Stock Dashboard report anchors;
- the patch for existing sites raises what a role lacks and never lowers what it has."""

import frappe

from buildsuite_core.permissions.setup import (
	STOCK_WORKSPACE_PERMS,
	_apply_role_perms,
	grant_missing_stock_permissions,
)
from buildsuite_core.permissions.stock_entry import purpose_access
from buildsuite_core.tests.test_permission_matrix import PERSONA_ROLE, _PersonaBase

ISSUE, TRANSFER, RECEIPT = "Material Issue", "Material Transfer", "Material Receipt"

# persona -> (purposes it may create, purposes it may read)
PURPOSES = {
	"Director / Owner": ({ISSUE, TRANSFER, RECEIPT}, {ISSUE, TRANSFER, RECEIPT}),
	"BuildSuite Administrator": ({ISSUE, TRANSFER, RECEIPT}, {ISSUE, TRANSFER, RECEIPT}),
	"System Manager (Admin)": ({ISSUE, TRANSFER, RECEIPT}, {ISSUE, TRANSFER, RECEIPT}),
	"Store Keeper": ({ISSUE, TRANSFER, RECEIPT}, {ISSUE, TRANSFER, RECEIPT}),
	"Procurement Officer": ({ISSUE, TRANSFER, RECEIPT}, {ISSUE, TRANSFER, RECEIPT}),
	"Project Manager": ({ISSUE, TRANSFER}, {ISSUE, TRANSFER, RECEIPT}),
	"Site Engineer": ({ISSUE}, {ISSUE, TRANSFER}),
	"Foreman / Supervisor": ({ISSUE}, {ISSUE}),
	"Accountant": (set(), {ISSUE, TRANSFER, RECEIPT}),
	"Estimator": (set(), set()),
	"Quantity Surveyor": (set(), {ISSUE}),  # reconciles issues against the BOQ cost codes
	"HR Manager": (set(), set()),
}

# persona -> doctype -> (letters it must hold, letters it must not). "s" = select, checked only
# where it is the whole grant. Submit/cancel on Stock Entry are covered by "x"/"u".
_PTYPE = {
	"c": "create",
	"r": "read",
	"w": "write",
	"d": "delete",
	"u": "submit",
	"x": "cancel",
	"s": "select",
}
OWNER = {
	"Stock Entry": ("crwdux", ""),
	"Item Group": ("crwd", ""),
	"Warehouse": ("crwd", ""),
	"Bin": ("r", ""),
}
MATRIX = {
	"Director / Owner": {**OWNER, "Item": ("crwd", ""), "Stock Ledger Entry": ("r", "")},
	"BuildSuite Administrator": {**OWNER, "Item": ("crwd", ""), "Stock Ledger Entry": ("r", "")},
	"Procurement Officer": {**OWNER, "Item": ("crwd", ""), "Stock Ledger Entry": ("r", "")},
	"Store Keeper": {**OWNER, "Item": ("crw", "d"), "Stock Ledger Entry": ("r", "")},
	"Project Manager": {
		"Stock Entry": ("crwux", "d"),  # cancels a wrong issue; no delete
		"Item": ("crwd", ""),
		"Item Group": ("r", "cwd"),
		"Warehouse": ("r", "cwd"),
		"Stock Ledger Entry": ("r", ""),
	},
	"Site Engineer": {
		"Stock Entry": ("crwu", ""),
		"Item": ("r", "cd"),
		"Item Group": ("s", "rcwd"),
		"Warehouse": ("r", "cwd"),
		"Stock Ledger Entry": ("r", ""),
	},
	"Foreman / Supervisor": {
		"Bin": ("r", ""),  # the Material Issue form lists the site stock
		"Stock Entry": ("crwu", ""),
		"Item": ("r", "cd"),
		"Item Group": ("s", "rcwd"),
		"Warehouse": ("s", "cwd"),
	},
	"Accountant": {
		"Stock Entry": ("r", "cwdux"),
		"Item": ("r", "cwd"),
		"Item Group": ("r", "cwd"),
		"Warehouse": ("r", "cwd"),
		"Stock Ledger Entry": ("r", ""),
	},
	"Estimator": {
		"Bin": ("", "r"),
		"Stock Entry": ("", "rcwd"),
		"Item": ("r", "cwd"),
		"Item Group": ("r", "cwd"),
		"Warehouse": ("s", "cwd"),
	},
	"Quantity Surveyor": {
		"Stock Entry": ("r", "cwdux"),  # reads Material Issues only (the purpose gate)
		"Item": ("r", "cwd"),
		"Item Group": ("r", "cwd"),
		"Warehouse": ("s", "cwd"),
		"Stock Ledger Entry": ("r", "cwd"),  # the Stock Ledger report, read only (2026-12-15)
	},
}

# Report anchor -> personas who may open it (admins included).
STOCK_REPORTS = {
	"BuildSuite Stock Ledger": {
		"Director / Owner",
		"Project Manager",
		"Quantity Surveyor",
		"Site Engineer",
		"Procurement Officer",
		"Store Keeper",
		"Accountant",
		"System Manager (Admin)",
		"BuildSuite Administrator",
	},
}
STOCK_REPORTS["BuildSuite Stock Dashboard"] = STOCK_REPORTS["BuildSuite Stock Ledger"]


class TestStockPermissions(_PersonaBase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The matrix as the code has it (as on a fresh install), whatever this site drifted to.
		# Committed, like TestPersonaCrudMatrix: idempotent site config, not test data.
		for doctype, role_perms, ptypes in STOCK_WORKSPACE_PERMS:
			_apply_role_perms(doctype, role_perms, ptypes)
		from buildsuite_core.report_access import seed_report_anchors

		seed_report_anchors()
		frappe.db.commit()  # nosemgrep -- the matrix is site config both this class and the per-test rollback must see
		frappe.clear_cache()

	def setUp(self):
		super().setUp()
		self.users = {}

	def _user(self, persona):
		if persona not in self.users:
			self.users[persona] = self._make_user(persona)
		return self.users[persona]

	def _as(self, persona):
		frappe.set_user(self._user(persona))
		self.addCleanup(frappe.set_user, "Administrator")

	# --- the DocPerm matrix -------------------------------------------------------------------------
	def test_each_persona_has_the_stock_matrix(self):
		for persona, doctypes in MATRIX.items():
			email = self._user(persona)
			for doctype, (has, lacks) in doctypes.items():
				for letters, expected in ((has, True), (lacks, False)):
					for letter in letters:
						ptype = _PTYPE[letter]
						with self.subTest(persona=persona, doctype=doctype, ptype=ptype):
							self.assertEqual(
								bool(frappe.has_permission(doctype, ptype=ptype, user=email)),
								expected,
								f"{persona} {'should' if expected else 'should NOT'} have {ptype} on {doctype}",
							)

	# --- purposes ---------------------------------------------------------------------------------
	def test_each_persona_records_and_reads_the_purposes_the_prototype_gives_it(self):
		for persona, (create, read) in PURPOSES.items():
			with self.subTest(persona=persona):
				got = purpose_access(self._user(persona))
				self.assertEqual(set(got["create"]), create)
				self.assertEqual(set(got["read"]), read)

	def _entry(self, purpose):
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"ST-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Stock permission cement",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"valuation_rate": 10,
			}
		).insert(ignore_permissions=True)
		wh = frappe.get_all(
			"Warehouse", filters={"is_group": 0, "company": self.company}, pluck="name", limit=2
		)
		row = {"item_code": item.name, "qty": 1, "basic_rate": 10, "allow_zero_valuation_rate": 1}
		if purpose in (ISSUE, TRANSFER):
			row["s_warehouse"] = wh[0]
		if purpose in (RECEIPT, TRANSFER):
			row["t_warehouse"] = wh[-1]
		return frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": purpose,
				"purpose": purpose,
				"company": self.company,
				"project": self.project.name,
				"items": [row],
			}
		).insert(ignore_permissions=True)

	def test_a_list_and_a_record_show_only_the_purposes_the_user_may_read(self):
		if len(frappe.get_all("Warehouse", filters={"is_group": 0, "company": self.company}, limit=2)) < 2:
			self.skipTest("this site's company has fewer than two warehouses")
		self.project = self._make_project(company=self.company)
		entries = {p: self._entry(p) for p in (ISSUE, TRANSFER, RECEIPT)}
		mine = [e.name for e in entries.values()]
		for persona in (
			"Foreman / Supervisor",
			"Site Engineer",
			"Project Manager",
			"Accountant",
			"Quantity Surveyor",
		):
			read = PURPOSES[persona][1]
			self._as(persona)
			listed = set(frappe.get_list("Stock Entry", filters={"name": ["in", mine]}, pluck="name"))
			for purpose, doc in entries.items():
				with self.subTest(persona=persona, purpose=purpose):
					self.assertEqual(doc.name in listed, purpose in read)
					self.assertEqual(bool(frappe.has_permission(doc=doc, ptype="read")), purpose in read)
			frappe.set_user("Administrator")

	def test_a_pm_may_record_a_transfer_but_not_a_receipt(self):
		self._as("Project Manager")
		transfer = frappe.get_doc({"doctype": "Stock Entry", "purpose": TRANSFER})
		receipt = frappe.get_doc({"doctype": "Stock Entry", "purpose": RECEIPT})
		self.assertTrue(frappe.has_permission(doc=transfer, ptype="create"))
		self.assertFalse(frappe.has_permission(doc=receipt, ptype="create"))

	def test_a_foreman_may_record_an_issue_and_nothing_else(self):
		self._as("Foreman / Supervisor")
		for purpose, allowed in ((ISSUE, True), (TRANSFER, False), (RECEIPT, False)):
			with self.subTest(purpose=purpose):
				doc = frappe.get_doc({"doctype": "Stock Entry", "purpose": purpose})
				self.assertEqual(bool(frappe.has_permission(doc=doc, ptype="create")), allowed)

	def test_the_access_context_carries_the_purposes(self):
		from buildsuite_core.api.permission import get_access_context

		self._as("Site Engineer")
		ctx = get_access_context()
		self.assertEqual(set(ctx["stock_entry_purposes"]["create"]), {ISSUE})
		self.assertEqual(set(ctx["stock_entry_purposes"]["read"]), {ISSUE, TRANSFER})

	# --- reports ----------------------------------------------------------------------------------
	def test_the_stock_reports_open_for_their_personas_only(self):
		for report, allowed in STOCK_REPORTS.items():
			for persona in PERSONA_ROLE:
				email = self._user(persona)
				frappe.set_user(email)
				try:
					permitted = bool(frappe.get_cached_doc("Report", report).is_permitted())
				finally:
					frappe.set_user("Administrator")
				with self.subTest(report=report, persona=persona):
					self.assertEqual(permitted, persona in allowed)

	def test_the_stock_landing_gets_its_report_tiles(self):
		from buildsuite_core.api.workspace_setting import get_workspace_reports
		from buildsuite_core.buildsuite_core.doctype.workspace_setting.seed_workspace_reports import (
			STOCK_REPORT_TILES,
		)
		from buildsuite_core.patches.add_stock_workspace import _add_stock_report_tiles

		_add_stock_report_tiles()  # no-op where the site already has Stock tiles
		self._as("Director / Owner")  # may open all three
		routes = {t["route"] for t in get_workspace_reports("stock")}
		self.assertTrue({t["route"] for t in STOCK_REPORT_TILES} <= routes)
		frappe.set_user(self._user("Estimator"))  # may open none of the stock reports
		self.assertEqual(get_workspace_reports("stock"), [])

	# --- the patch --------------------------------------------------------------------------------
	def test_the_patch_raises_what_a_role_lacks_and_lowers_nothing(self):
		from frappe.permissions import update_permission_property

		# A site where the Director could only read stock entries, and the Store Keeper may delete items
		# (the old default, or the site's own choice).
		for ptype in ("create", "write", "submit"):
			update_permission_property("Stock Entry", "BuildSuite Director", 0, ptype, 0, validate=False)
		update_permission_property("Item", "BuildSuite Store Keeper", 0, "delete", 1, validate=False)
		grant_missing_stock_permissions()

		def flag(doctype, role, ptype):
			return frappe.db.get_value(
				"Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}, ptype
			)

		for ptype in ("create", "write", "submit", "read"):
			self.assertEqual(flag("Stock Entry", "BuildSuite Director", ptype), 1)
		self.assertEqual(flag("Item", "BuildSuite Store Keeper", "delete"), 1)  # kept, not lowered

	def test_the_material_issue_patch_gives_the_pm_cancel_and_the_qs_read_and_lowers_nothing(self):
		from frappe.permissions import update_permission_property

		from buildsuite_core.patches.grant_material_issue_pm_cancel_qs_read import execute

		# A site from before ISS-474: the PM could not cancel, the QS had no rule, and the site gave
		# the Site Engineer delete of its own accord.
		update_permission_property("Stock Entry", "BuildSuite PM", 0, "cancel", 0, validate=False)
		frappe.db.delete("Custom DocPerm", {"parent": "Stock Entry", "role": "BuildSuite QS"})
		update_permission_property("Stock Entry", "BuildSuite Site Engineer", 0, "delete", 1, validate=False)
		execute()

		def rule(role):
			return frappe.db.get_value(
				"Custom DocPerm",
				{"parent": "Stock Entry", "role": role, "permlevel": 0},
				["read", "write", "create", "submit", "cancel", "delete", "amend"],
				as_dict=True,
			)

		pm = rule("BuildSuite PM")
		self.assertEqual((pm.cancel, pm.delete, pm.amend), (1, 0, 0))
		qs = rule("BuildSuite QS")
		self.assertEqual((qs.read, qs.write, qs.create, qs.submit, qs.cancel, qs.delete), (1, 0, 0, 0, 0, 0))
		self.assertEqual(rule("BuildSuite Site Engineer").delete, 1)  # kept, not lowered
		self.assertTrue(
			frappe.db.exists(
				"Custom DocPerm", {"parent": "Stock Entry Detail", "role": "BuildSuite QS", "read": 1}
			)
		)

	def test_a_pm_cancels_an_issue_and_a_qs_only_reads_one(self):
		issue = frappe.get_doc({"doctype": "Stock Entry", "purpose": ISSUE, "docstatus": 1})
		self._as("Project Manager")
		self.assertTrue(frappe.has_permission(doc=issue, ptype="cancel"))
		frappe.set_user(self._user("Quantity Surveyor"))
		self.assertTrue(frappe.has_permission(doc=issue, ptype="read"))
		for ptype in ("create", "write", "submit", "cancel", "delete"):
			with self.subTest(ptype=ptype):
				self.assertFalse(frappe.has_permission(doc=issue, ptype=ptype))
		transfer = frappe.get_doc({"doctype": "Stock Entry", "purpose": TRANSFER})
		self.assertFalse(frappe.has_permission(doc=transfer, ptype="read"))
