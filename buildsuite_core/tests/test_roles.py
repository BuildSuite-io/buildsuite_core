# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""permissions/roles.py: the role names, each group's exact members, type and order, and the old
module names that now point at it (other modules and patches import them)."""

import importlib

from buildsuite_core.permissions import roles as R
from buildsuite_core.tests.base import BuildSuiteTestCase

ACC = "BuildSuite Accountant"
BSA = "BuildSuite Administrator"
DIR = "BuildSuite Director"
EST = "BuildSuite Estimator"
FORE = "BuildSuite Foreman"
HR = "BuildSuite HR Manager"
PM = "BuildSuite PM"
PO = "BuildSuite Procurement Officer"
QS = "BuildSuite QS"
SE = "BuildSuite Site Engineer"
SK = "BuildSuite Store Keeper"
SM = "System Manager"


class TestRoleNames(BuildSuiteTestCase):
	def test_role_constants(self):
		self.assertEqual(
			{
				"ACCOUNTANT": R.ACCOUNTANT,
				"BUILDSUITE_ADMINISTRATOR": R.BUILDSUITE_ADMINISTRATOR,
				"DIRECTOR": R.DIRECTOR,
				"ESTIMATOR": R.ESTIMATOR,
				"FOREMAN": R.FOREMAN,
				"HR_MANAGER": R.HR_MANAGER,
				"PM": R.PM,
				"PROCUREMENT_OFFICER": R.PROCUREMENT_OFFICER,
				"QS": R.QS,
				"SITE_ENGINEER": R.SITE_ENGINEER,
				"STORE_KEEPER": R.STORE_KEEPER,
				"PROJECT_USER": R.PROJECT_USER,
				"SYSTEM_MANAGER": R.SYSTEM_MANAGER,
				"ADMINISTRATOR": R.ADMINISTRATOR,
				"ALL": R.ALL,
				"GUEST": R.GUEST,
				"STOCK_MANAGER": R.STOCK_MANAGER,
				"STOCK_USER": R.STOCK_USER,
				"MANUFACTURING_MANAGER": R.MANUFACTURING_MANAGER,
				"MANUFACTURING_USER": R.MANUFACTURING_USER,
			},
			{
				"ACCOUNTANT": ACC,
				"BUILDSUITE_ADMINISTRATOR": BSA,
				"DIRECTOR": DIR,
				"ESTIMATOR": EST,
				"FOREMAN": FORE,
				"HR_MANAGER": HR,
				"PM": PM,
				"PROCUREMENT_OFFICER": PO,
				"QS": QS,
				"SITE_ENGINEER": SE,
				"STORE_KEEPER": SK,
				"PROJECT_USER": "BuildSuite Project User",
				"SYSTEM_MANAGER": SM,
				"ADMINISTRATOR": "Administrator",
				"ALL": "All",
				"GUEST": "Guest",
				"STOCK_MANAGER": "Stock Manager",
				"STOCK_USER": "Stock User",
				"MANUFACTURING_MANAGER": "Manufacturing Manager",
				"MANUFACTURING_USER": "Manufacturing User",
			},
		)


# name -> (type, members). Sets and frozensets compare unordered; tuples and lists in order.
GROUPS = {
	"ADMIN_ROLES": (set, {SM, BSA}),
	"REPORT_ADMIN_ROLES": (tuple, (BSA, SM)),
	"OVERSIGHT_ROLES": (set, {DIR, SM, BSA}),
	"PLAIN_STATUS_ROLES": (tuple, (DIR, BSA, SM)),
	"ALWAYS_ALL_ROLES": (set, {SM}),
	"PROTECTED_ROLES": (set, {"Administrator", "All", "Guest"}),
	"LEADERSHIP_ROLES": (set, {DIR, PM, BSA, SM}),
	"BOQ_APPROVE_ROLES": (tuple, (DIR, PM, BSA, SM)),
	"STAGE_FULL_ROLES": (list, [DIR, PM, BSA, SM]),
	"SITE_TEAM_ROLES": (set, {SE, FORE}),
	"SCO_OWN_SCOPE_ROLES": (set, {SE}),
	"SCO_BROADER_ROLES": (set, {DIR, PM, QS, BSA, SM, EST, PO, ACC}),
	"FLIP_ROLES": (set, {PM, HR, EST, QS, PO, SK, ACC}),
	"PO_SCOPED_ROLES": (frozenset, {PM, SE, FORE, SK, QS}),
	"PETTY_CASH_DISBURSE_ROLES": (tuple, (ACC, DIR, BSA, SM)),
	"FINANCE_MANAGE_ROLES": (set, {SM, BSA, DIR, ACC}),
	"FINANCE_OVERVIEW_ROLES": (frozenset, {DIR, ACC, BSA, SM}),
	"UNRESTRICTED_EXPENSE_ROLES": (set, {ACC, DIR, BSA, SM, "Administrator"}),
	"PF_REPORT_ROLES": (tuple, (BSA, DIR, ACC)),
	"ACCOUNTING_DIMENSION_READ_ROLES": (tuple, (BSA, DIR, ACC, PM, QS)),
	"PM_QS_FINANCE_ROLES": (tuple, (PM, QS)),
	"ESTIMATION_ROLES": (tuple, (BSA, DIR, PM, EST, QS)),
	"UOM_READ_ROLES": (tuple, (BSA, DIR, PM, EST, QS, PO)),
	"RATE_UPDATE_GOVERNANCE_ROLES": (tuple, (DIR, PM, EST, QS, PO, BSA, SM, "Administrator")),
	"SALES_WORKSPACE_ROLES": (tuple, (EST, QS)),
	"TERMS_FULL_ROLES": (tuple, (BSA, ACC, PO, EST)),
	"STOCK_OWNER_ROLES": (tuple, (BSA, DIR, SK, PO)),
	"STOCK_ENTRY_OWNER_ROLES": (tuple, (DIR, BSA, SK, PO)),
	"STOCK_UNRESTRICTED_ROLES": (
		set,
		{SM, "Stock Manager", "Stock User", "Manufacturing Manager", "Manufacturing User"},
	),
	"STOCK_REPORT_ROLES": (tuple, (DIR, PM, QS, SE, PO, SK, ACC)),
	"COMPANY_WIDE_DOCUMENT_ROLES": (tuple, (BSA, DIR, PO, ACC)),
	"LEGACY_PURCHASE_ORDER_ROLES": (list, [PO, PM, BSA, SM]),
	"SUBCONTRACT_FULL_ROLES": (tuple, (PO, PM, DIR, BSA)),
	"SUBCONTRACT_READ_ROLES": (tuple, (QS, SE, ACC)),
	"MB_FULL_ROLES": (tuple, (PM, DIR, BSA, QS)),
	"BILL_FULL_ROLES": (tuple, (PO, PM, DIR, BSA, QS)),
	"MOBILE_FIELD_ATT_ROLES": (tuple, (SE, FORE, HR)),
	"MOBILE_ALL_ROLES": (tuple, (DIR, PM, QS, EST, SE, FORE, PO, SK, ACC, HR)),
}

# module, old name -> the roles.py group it now is (the same object).
ALIASES = {
	("api.company", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.core_settings", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.diagnostics", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.persona", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.project_template", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.role_permissions", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.users", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.workspace_setting", "ADMIN_ROLES"): "ADMIN_ROLES",
	("utils.full_day", "ADMIN_ROLES"): "ADMIN_ROLES",
	("api.project_settings", "_ADMIN_ROLES"): "ADMIN_ROLES",
	("report_access", "_ADMIN_ROLES"): "REPORT_ADMIN_ROLES",
	("report_access", "_STOCK_REPORT_ROLES"): "STOCK_REPORT_ROLES",
	("api.todo", "_CAN_SEE_ALL"): "OVERSIGHT_ROLES",
	("permissions.project", "EXEMPT_ROLES"): "OVERSIGHT_ROLES",
	("permissions.project", "ALWAYS_ALL_ROLES"): "ALWAYS_ALL_ROLES",
	("permissions.project", "FLIP_ROLES"): "FLIP_ROLES",
	("permissions.project", "TEAM_ONLY_ROLES"): "SITE_TEAM_ROLES",
	("permissions.stage_planning", "FULL_WRITE_ROLES"): "LEADERSHIP_ROLES",
	("permissions.stage_planning", "OWN_SCOPE_ROLES"): "SITE_TEAM_ROLES",
	("permissions.task_progress_entry", "FULL_WRITE_ROLES"): "LEADERSHIP_ROLES",
	("permissions.task_progress_entry", "OWN_SCOPE_ROLES"): "SITE_TEAM_ROLES",
	("permissions.task", "FULL_TASK_WRITE_ROLES"): "LEADERSHIP_ROLES",
	("permissions.sco", "OWN_SCOPE_ROLES"): "SCO_OWN_SCOPE_ROLES",
	("permissions.sco", "_BROADER_ROLES"): "SCO_BROADER_ROLES",
	("permissions.purchase_order", "SCOPED_ROLES"): "PO_SCOPED_ROLES",
	("permissions.procurement_status", "DIRECTOR"): "DIRECTOR",
	("permissions.stock_entry", "_OWNERS"): "STOCK_ENTRY_OWNER_ROLES",
	("permissions.stock_entry", "_UNRESTRICTED_ROLES"): "STOCK_UNRESTRICTED_ROLES",
	("permissions.project_scope", "_COMPANY_WIDE"): "COMPANY_WIDE_DOCUMENT_ROLES",
	("api.finance_account", "_MANAGE_ROLES"): "FINANCE_MANAGE_ROLES",
	("api.finance_report", "FINANCE_OVERVIEW_ROLES"): "FINANCE_OVERVIEW_ROLES",
	("buildsuite_core.doctype.expense_entry.expense_entry", "_SITE_CONFINED_ROLES"): "SITE_TEAM_ROLES",
	(
		"buildsuite_core.doctype.expense_entry.expense_entry",
		"_UNRESTRICTED_EXPENSE_ROLES",
	): "UNRESTRICTED_EXPENSE_ROLES",
	("utils.procurement_workflow", "_PLAIN_ROLES"): "PLAIN_STATUS_ROLES",
	("utils.user", "PROTECTED_ROLES"): "PROTECTED_ROLES",
	("default_workflows", "LEGACY_PURCHASE_ORDER_ROLES"): "LEGACY_PURCHASE_ORDER_ROLES",
	("permissions.setup", "BOQ_APPROVE_ROLES"): "BOQ_APPROVE_ROLES",
	("permissions.setup", "PETTY_CASH_DISBURSE_ROLES"): "PETTY_CASH_DISBURSE_ROLES",
	("permissions.setup", "RATE_UPDATE_GOVERNANCE_ROLES"): "RATE_UPDATE_GOVERNANCE_ROLES",
	("permissions.setup", "SALES_WORKSPACE_ROLES"): "SALES_WORKSPACE_ROLES",
	("permissions.setup", "PM_QS_FINANCE_ROLES"): "PM_QS_FINANCE_ROLES",
	("permissions.setup", "WORKFLOW_EDITOR_ROLE"): "PROJECT_USER",
	("permissions.setup", "_ESTIMATION_ROLES"): "ESTIMATION_ROLES",
	("permissions.setup", "_UOM_READ_ROLES"): "UOM_READ_ROLES",
	("permissions.setup", "_STOCK_OWNER_ROLES"): "STOCK_OWNER_ROLES",
	("permissions.setup", "_STAGE_FULL_ROLES"): "STAGE_FULL_ROLES",
	("permissions.setup", "_SUBCONTRACT_FULL_ROLES"): "SUBCONTRACT_FULL_ROLES",
	("permissions.setup", "_SUBCONTRACT_READ_ROLES"): "SUBCONTRACT_READ_ROLES",
	("permissions.setup", "_MB_FULL_ROLES"): "MB_FULL_ROLES",
	("permissions.setup", "_BILL_FULL_ROLES"): "BILL_FULL_ROLES",
	("permissions.setup", "_TERMS_FULL_ROLES"): "TERMS_FULL_ROLES",
	("permissions.setup", "_PF_REPORT_ROLES"): "PF_REPORT_ROLES",
	("permissions.setup", "_ACCOUNTING_DIMENSION_READ_ROLES"): "ACCOUNTING_DIMENSION_READ_ROLES",
	("permissions.setup", "_MOBILE_FIELD_ATT_ROLES"): "MOBILE_FIELD_ATT_ROLES",
	("permissions.setup", "_MOBILE_ALL_ROLES"): "MOBILE_ALL_ROLES",
}


class TestRoleGroups(BuildSuiteTestCase):
	def test_each_group_type_and_members(self):
		for name, (kind, members) in GROUPS.items():
			with self.subTest(group=name):
				value = getattr(R, name)
				self.assertIs(type(value), kind)
				self.assertEqual(value, kind(members))

	def test_same_name_different_members_stay_apart(self):
		# sco's own scope is the Site Engineer alone; Stage Planning's and Task Progress Entry's
		# include the Foreman.
		from buildsuite_core.permissions import sco, stage_planning, task_progress_entry

		self.assertEqual(sco.OWN_SCOPE_ROLES, {SE})
		self.assertEqual(stage_planning.OWN_SCOPE_ROLES, {SE, FORE})
		self.assertEqual(task_progress_entry.OWN_SCOPE_ROLES, {SE, FORE})
		# home._ADMIN_ROLES are persona slugs, not roles.
		from buildsuite_core.api import home

		self.assertEqual(home._ADMIN_ROLES, ("admin", "bsa"))

	def test_old_names_are_the_shared_groups(self):
		for (module, name), group in ALIASES.items():
			with self.subTest(module=module, name=name):
				mod = importlib.import_module(f"buildsuite_core.{module}")
				self.assertIs(getattr(mod, name), getattr(R, group))

	def test_patch_imports_still_resolve(self):
		from buildsuite_core.default_workflows import LEGACY_PURCHASE_ORDER_ROLES
		from buildsuite_core.permissions.setup import BUILDSUITE_ROLES, PROJECT_ROLE_PERMS
		from buildsuite_core.report_access import _ADMIN_ROLES

		self.assertEqual(LEGACY_PURCHASE_ORDER_ROLES, [PO, PM, BSA, SM])
		self.assertEqual(_ADMIN_ROLES, (BSA, SM))
		self.assertEqual(BUILDSUITE_ROLES, tuple(PROJECT_ROLE_PERMS))
		self.assertEqual(set(BUILDSUITE_ROLES), {ACC, BSA, DIR, EST, FORE, HR, PM, PO, QS, SE, SK})

	def test_stock_report_anchors_share_one_tuple(self):
		# permissions/setup finds the stock report anchors by identity.
		from buildsuite_core.report_access import _REPORT_ANCHORS, _STOCK_REPORT_ROLES

		stock = [name for name, _ref, _route, roles in _REPORT_ANCHORS if roles is _STOCK_REPORT_ROLES]
		self.assertEqual(len(stock), 3)
		self.assertIs(_STOCK_REPORT_ROLES, R.STOCK_REPORT_ROLES)
