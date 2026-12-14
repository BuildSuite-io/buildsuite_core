# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material Consumption posts its cost to a site cost account (ISS-312), not Stock Adjustment:

- a Material Issue saved and posted by the Site Engineer books its cost to "Material Consumed at
  Site" (under Direct Expenses), against the project and the company's cost center;
- an account a person chose on the row (e.g. on the Desk form) is kept;
- a draft saved before the fix (holding Stock Adjustment) posts to the site account;
- the Material Consumption Account setting is used for its company, and must be an Expense ledger;
- the seed and the patch are idempotent."""

import frappe

from buildsuite_core.api.material_consumption import (
	save_material_consumption,
	submit_material_consumption,
)
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.consumption_account import (
	ACCOUNT_NAME,
	SETTINGS,
	SETTINGS_FIELD,
	ensure_account,
)
from buildsuite_core.utils.stock_entry import get_warehouse_from_project


class TestMaterialConsumptionAccount(_PersonaBase):
	def setUp(self):
		super().setUp()
		# The setting is new: sync the doctype for this test (rolled back after it), as migrate does.
		self.addCleanup(frappe.clear_cache, doctype=SETTINGS)
		frappe.reload_doc("buildsuite_core", "doctype", "buildsuite_core_settings", force=True)
		if not frappe.get_cached_value("Company", self.company, "enable_perpetual_inventory"):
			self.skipTest("the company does not post stock to the ledger")
		self.project = self._make_project(company=self.company).name
		self.warehouse = get_warehouse_from_project(self.project)
		if not self.warehouse:
			self.skipTest("the test project has no store")
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"MCA-{self._n}",
				"item_name": f"Site cement {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"purpose": "Material Receipt",
				"company": self.company,
				"project": self.project,
				"items": [
					{
						"item_code": self.item.name,
						"qty": 10,
						"basic_rate": 10,
						"t_warehouse": self.warehouse,
						"uom": "Nos",
						"conversion_factor": 1,
					}
				],
			}
		).insert(ignore_permissions=True).submit()
		self.account = ensure_account(self.company)
		self.stock_adjustment = frappe.get_cached_value("Company", self.company, "stock_adjustment_account")
		frappe.db.set_single_value(SETTINGS, SETTINGS_FIELD, None)

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _save(self):
		return save_material_consumption(
			project=self.project, items=frappe.as_json([{"item_code": self.item.name, "qty": 2}])
		)

	def _gl(self, name):
		return frappe.get_all(
			"GL Entry",
			filters={"voucher_type": "Stock Entry", "voucher_no": name, "is_cancelled": 0},
			fields=["account", "debit", "credit", "project", "cost_center"],
		)

	def _expense_ledger(self, label):
		parent = frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 1, "root_type": "Expense"}, "name"
		)
		return (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": f"{label} {self._n}",
					"company": self.company,
					"parent_account": parent,
					"root_type": "Expense",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	# --- posting ----------------------------------------------------------------------------------
	def test_site_engineer_issue_posts_to_the_site_account(self):
		self._as(self._make_user("Site Engineer"))
		name = self._save()["name"]
		submit_material_consumption(name)

		frappe.set_user("Administrator")
		debits = {r.account: r for r in self._gl(name) if r.debit}
		self.assertIn(self.account, debits, "the cost is not on the site consumption account")
		self.assertNotIn(self.stock_adjustment, debits, "the cost still went to Stock Adjustment")
		self.assertEqual(debits[self.account].debit, 20)
		self.assertEqual(debits[self.account].project, self.project)
		self.assertEqual(
			debits[self.account].cost_center, frappe.get_cached_value("Company", self.company, "cost_center")
		)

	def test_the_site_account_sits_under_direct_expenses(self):
		direct = frappe.db.get_value(
			"Account", {"account_name": "Direct Expenses", "company": self.company, "is_group": 1}, "name"
		)
		if not direct:
			self.skipTest("this chart has no Direct Expenses group")
		acc = frappe.db.get_value("Account", self.account, ["lft", "rgt", "root_type"], as_dict=True)
		lft, rgt = frappe.db.get_value("Account", direct, ["lft", "rgt"])
		self.assertEqual(acc.root_type, "Expense")
		self.assertTrue(lft < acc.lft and acc.rgt < rgt)

	def test_an_account_chosen_on_the_row_is_kept(self):
		chosen = self._expense_ledger("Chosen Site Cost")
		name = self._save()["name"]
		doc = frappe.get_doc("Stock Entry", name)
		doc.items[0].expense_account = chosen  # as a person would on the Desk form
		doc.save()
		submit_material_consumption(name)

		debits = {r.account for r in self._gl(name) if r.debit}
		self.assertIn(chosen, debits)
		self.assertNotIn(self.account, debits)

	def test_a_draft_saved_before_the_fix_posts_to_the_site_account(self):
		name = self._save()["name"]
		frappe.db.set_value(
			"Stock Entry Detail", {"parent": name}, "expense_account", self.stock_adjustment
		)  # what ERPNext's fallback stamped on drafts saved before
		submit_material_consumption(name)

		debits = {r.account for r in self._gl(name) if r.debit}
		self.assertIn(self.account, debits)
		self.assertNotIn(self.stock_adjustment, debits)

	# --- the setting ------------------------------------------------------------------------------
	def test_the_setting_is_used_for_its_company(self):
		chosen = self._expense_ledger("Site Materials")
		frappe.db.set_single_value(SETTINGS, SETTINGS_FIELD, chosen)
		name = self._save()["name"]
		self.assertEqual(frappe.get_doc("Stock Entry", name).items[0].expense_account, chosen)

	def test_the_setting_must_be_an_expense_ledger(self):
		from buildsuite_core.utils.consumption_account import validate_consumption_account

		group = frappe.db.get_value("Account", {"company": self.company, "is_group": 1}, "name")
		with self.assertRaises(frappe.ValidationError):
			validate_consumption_account(group)
		validate_consumption_account(self.account)  # the seeded ledger is fine

	# --- seeding ----------------------------------------------------------------------------------
	def test_seed_and_patch_are_idempotent(self):
		from buildsuite_core.install import seed_company_accounts
		from buildsuite_core.patches.add_material_consumption_account import execute

		seed_company_accounts(self.company)
		seed_company_accounts(self.company)
		execute()
		rows = frappe.get_all(
			"Account", filters={"account_name": ACCOUNT_NAME, "company": self.company, "is_group": 0}
		)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].name, self.account)
