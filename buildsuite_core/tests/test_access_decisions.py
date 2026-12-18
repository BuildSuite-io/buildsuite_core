# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Client access decisions of 2026-12-16.

1. Purchase Orders follow the project team for the PM, Site Engineer, Foreman, Store Keeper and QS
   (permissions/purchase_order): lists, records, and the reports and screens that read orders with
   SQL or get_all. The Procurement Officer, Accountant and Director keep every order; a user who
   also holds a company-wide role is not narrowed.
2. The Finance Overview's company-wide money (receivables, financial position) is for the Director,
   the Accountant and the admins only, on the server and in the SPA payload. The PM sees the money
   of their own projects only (2026-12-18), in the two reports and on Home.
3. The Estimator and the QS see the Sales workspace and its Lost Quotations report."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.permissions import purchase_order as po_scope
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.project import _ensure_team_member

SCOPED_PERSONAS = (
	"Project Manager",
	"Site Engineer",
	"Foreman / Supervisor",
	"Store Keeper",
	"Quantity Surveyor",
)
COMPANY_WIDE_PERSONAS = ("Procurement Officer", "Accountant", "Director / Owner")


class _Base(BuildSuiteTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _user(self, persona, project=None, extra_roles=()):
		email = f"ad-{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Access",
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		if extra_roles:
			user.add_roles(*extra_roles)
		if project:
			_ensure_team_member(project, email)
		return email

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestPurchaseOrderScope(_Base):
	def setUp(self):
		super().setUp()
		self.mine = self._make_project(company=self.company).name
		self._n = frappe.generate_hash(length=6)  # _make_project names by _n
		self.theirs = self._make_project(company=self.company).name
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT PO Scope {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.ours = self._po(self.mine)
		self.other = self._po(self.theirs)

	def _po(self, project):
		due = add_days(nowdate(), 7)
		wh = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-POS-{frappe.generate_hash(length=8)}",
				"item_name": "UAT PO scope item",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project,
				"schedule_date": due,
				"items": [
					{
						"item_code": item.name,
						"qty": 2,
						"rate": 50,
						"schedule_date": due,
						"warehouse": wh,
						"project": project,
					}
				],
			}
		).insert(ignore_permissions=True)
		po.submit()
		return po

	def _listed(self, user):
		names = [self.ours.name, self.other.name]
		return set(
			self._as(
				user,
				frappe.get_list,
				"Purchase Order",
				filters={"name": ["in", names]},
				pluck="name",
			)
		)

	def _opens(self, user, po):
		return bool(frappe.has_permission("Purchase Order", "read", doc=po, user=user))

	def test_scoped_roles_see_their_team_projects_orders_only(self):
		for persona in SCOPED_PERSONAS:
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self.assertTrue(po_scope.is_po_scoped(user))
				self.assertEqual(self._listed(user), {self.ours.name})
				self.assertTrue(self._opens(user, self.ours))
				self.assertFalse(self._opens(user, self.other))

	def test_company_wide_roles_see_every_order(self):
		for persona in COMPANY_WIDE_PERSONAS:
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self.assertFalse(po_scope.is_po_scoped(user))
				self.assertEqual(self._listed(user), {self.ours.name, self.other.name})
				self.assertTrue(self._opens(user, self.other))

	def test_a_company_wide_role_on_top_keeps_every_order(self):
		user = self._user("Project Manager", self.mine, extra_roles=("BuildSuite Accountant",))
		self.assertFalse(po_scope.is_po_scoped(user))
		self.assertEqual(self._listed(user), {self.ours.name, self.other.name})

	def test_visibility_follows_the_persona(self):
		# "All projects until added to a team" (the PM's default): every order until on a team.
		pm = self._user("Project Manager")
		self.assertFalse(po_scope.is_po_scoped(pm))
		self.assertEqual(self._listed(pm), {self.ours.name, self.other.name})
		_ensure_team_member(self.mine, pm)
		self.assertEqual(self._listed(pm), {self.ours.name})
		# "Team projects only" (the Site Engineer's default): none until on a team.
		engineer = self._user("Site Engineer")
		self.assertTrue(po_scope.is_po_scoped(engineer))
		self.assertEqual(self._listed(engineer), set())

	def test_the_procurement_reports_follow_the_scope(self):
		from buildsuite_core.api import procurement_report as reports

		pm = self._user("Project Manager", self.mine)
		register = {r["po"] for r in self._as(pm, reports.purchase_register)}
		self.assertIn(self.ours.name, register)
		self.assertNotIn(self.other.name, register)
		# Asking for another project's orders by name gets nothing.
		self.assertEqual(self._as(pm, reports.purchase_register, project=self.theirs), [])
		followup = {r["name"] for r in self._as(pm, reports.delivery_followup)}
		self.assertIn(self.ours.name, followup)
		self.assertNotIn(self.other.name, followup)
		self.assertEqual(self._as(pm, reports.delivery_followup, project=self.theirs), [])
		self.assertEqual(self._as(pm, reports.rate_check, project=self.theirs)["rows"], [])
		# The Procurement Officer sees both.
		officer = self._user("Procurement Officer", self.mine)
		register = {r["po"] for r in self._as(officer, reports.purchase_register)}
		self.assertTrue({self.ours.name, self.other.name} <= register)

	def test_the_boq_committed_figures_need_the_project(self):
		from buildsuite_core.api.subcontract import committed_by_cost_code, committed_for_code

		engineer = self._user("Site Engineer", self.mine)
		self._as(engineer, committed_by_cost_code, self.mine)
		for fn, args in (
			(committed_by_cost_code, (self.theirs,)),
			(committed_for_code, (self.theirs, "G1")),
		):
			with self.subTest(fn=fn.__name__), self.assertRaises(frappe.PermissionError):
				self._as(engineer, fn, *args)

	def test_dashboards_count_only_the_orders_the_user_sees(self):
		from buildsuite_core.api.supplier_bill import list_billable_purchase_orders

		pm = self._user("Project Manager", self.mine)
		names = {r.name for r in self._as(pm, list_billable_purchase_orders, self.company)}
		self.assertIn(self.ours.name, names)
		self.assertNotIn(self.other.name, names)

	def test_the_material_status_report_needs_the_project(self):
		from buildsuite_core.buildsuite_core.report.material_status import material_status

		engineer = self._user("Site Engineer", self.mine)
		self._as(engineer, material_status.execute, {"project": self.mine})
		with self.assertRaises(frappe.PermissionError):
			self._as(engineer, material_status.execute, {"project": self.theirs})


class TestFinanceOverview(_Base):
	def test_only_director_accountant_and_admins_get_the_company_wide_money(self):
		from buildsuite_core.api import finance_report
		from buildsuite_core.api.permission import get_access_context

		allowed = ("Director / Owner", "Accountant", "BuildSuite Administrator")
		refused = ("Quantity Surveyor", "Estimator", "Procurement Officer", "Store Keeper")
		for persona in (*allowed, *refused):
			with self.subTest(persona=persona):
				user = self._user(persona)
				sees = persona in allowed
				self.assertEqual(finance_report.reads_finance_overview(user), sees)
				self.assertEqual(self._as(user, get_access_context)["finance_overview"], sees)
				for fn in (finance_report.receivables_and_payables, finance_report.financial_position):
					if sees:
						self._as(user, fn, self.company)
					else:
						with self.assertRaises(frappe.PermissionError):
							self._as(user, fn, self.company)

	def test_finance_scope_per_persona(self):
		from buildsuite_core.api.finance_report import finance_scope

		mine = self._make_project(company=self.company).name
		self._n = frappe.generate_hash(length=6)
		theirs = self._make_project(company=self.company).name
		for persona in ("Director / Owner", "Accountant", "BuildSuite Administrator"):
			with self.subTest(persona=persona):
				self.assertIsNone(finance_scope(self._user(persona)))
		for persona in ("Quantity Surveyor", "Estimator", "Procurement Officer", "Store Keeper"):
			with self.subTest(persona=persona):
				self.assertEqual(finance_scope(self._user(persona, mine)), [])
		pm_projects = finance_scope(self._user("Project Manager", mine))
		self.assertIn(mine, pm_projects)
		self.assertNotIn(theirs, pm_projects)

	def test_refused_roles_still_read_the_documents_they_need(self):
		qs = self._user("Quantity Surveyor")
		self.assertTrue(frappe.has_permission("Sales Invoice", "read", user=qs))
		estimator = self._user("Estimator")
		self.assertTrue(frappe.has_permission("Payment Entry", "read", user=estimator))
		keeper = self._user("Store Keeper")
		self.assertTrue(frappe.has_permission("Purchase Invoice", "read", user=keeper))


def insert_open_invoice(doctype, company, project, party, outstanding, **extra):
	"""A submitted invoice row with an outstanding amount, written straight to the table: the
	figures read only these columns, and a full invoice needs a regional setup (tax, address)
	that has nothing to do with who sees the totals."""
	party_field = "customer" if doctype == "Sales Invoice" else "supplier"
	doc = frappe.get_doc(
		{
			"doctype": doctype,
			"name": f"UAT-FS-{frappe.generate_hash(length=10)}",
			"company": company,
			"project": project,
			party_field: party,
			f"{party_field}_name": party,
			"posting_date": nowdate(),
			"due_date": add_days(nowdate(), -10),
			"docstatus": 1,
			"grand_total": outstanding,
			"outstanding_amount": outstanding,
			**extra,
		}
	)
	doc.db_insert()
	return doc.name


class TestPmProjectMoney(_Base):
	"""The PM sees the receivables and payables of their own projects; the company's own money
	(bank, cash, petty cash, advances) belongs to no project and stays with the Overview's roles."""

	def setUp(self):
		super().setUp()
		self.mine = self._make_project(company=self.company).name
		self._n = frappe.generate_hash(length=6)
		self.theirs = self._make_project(company=self.company).name
		customer = self._make_customer().name
		supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT FS {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.si_mine = insert_open_invoice("Sales Invoice", self.company, self.mine, customer, 100)
		self.si_theirs = insert_open_invoice("Sales Invoice", self.company, self.theirs, customer, 200)
		self.si_none = insert_open_invoice("Sales Invoice", self.company, None, customer, 400)
		self.pi_mine = insert_open_invoice("Purchase Invoice", self.company, self.mine, supplier.name, 30)
		self.pi_theirs = insert_open_invoice("Purchase Invoice", self.company, self.theirs, supplier.name, 70)

	def test_the_pm_gets_their_projects_receivables_and_payables(self):
		from buildsuite_core.api import finance_report

		pm = self._user("Project Manager", self.mine)
		self.assertFalse(finance_report.reads_finance_overview(pm))
		data = self._as(pm, finance_report.receivables_and_payables, self.company)
		self.assertEqual(data["scope"], "projects")
		recv = {r.id for r in data["receivables"]}
		pay = {r.id for r in data["payables"]}
		self.assertEqual(recv, {self.si_mine})
		self.assertEqual(pay, {self.pi_mine})

	def test_the_pm_gets_their_projects_position_without_the_company_money(self):
		from buildsuite_core.api import finance_report

		pm = self._user("Project Manager", self.mine)
		fp = self._as(pm, finance_report.financial_position, self.company)
		self.assertEqual(fp["scope"], "projects")
		self.assertEqual(fp["have"]["customersOwe"], 100)
		self.assertEqual(fp["owe"]["suppliers"] + fp["owe"]["subcontractors"], 30)
		for key in ("bank", "cash", "pettyCashOut", "advancesPaid"):
			self.assertEqual(fp["have"][key], 0, key)
		for key in ("advancesReceived", "toReimburse"):
			self.assertEqual(fp["owe"][key], 0, key)

	def test_a_bill_is_subcontractor_money_by_where_it_came_from_not_the_supplier_group(self):
		# The same rule as the Receivables and Payables report: a Subcontractor Bill's invoice is
		# subcontractor money whatever the supplier's group; an ordinary bill from a supplier in a
		# "Subcontractor" group is supplier money. (The PM's project view isolates these rows.)
		from buildsuite_core.api import finance_report

		if not frappe.db.exists("Supplier Group", "Subcontractor"):
			frappe.get_doc(
				{"doctype": "Supplier Group", "supplier_group_name": "Subcontractor", "is_group": 0}
			).insert(ignore_permissions=True)
		grouped = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT FS Grp {self._n}",
				"supplier_group": "Subcontractor",
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		insert_open_invoice("Purchase Invoice", self.company, self.mine, grouped.name, 5)
		insert_open_invoice(
			"Purchase Invoice", self.company, self.mine, grouped.name, 7, subcontractor_bill="UAT-SB-X"
		)
		pm = self._user("Project Manager", self.mine)
		fp = self._as(pm, finance_report.financial_position, self.company)
		# 30 (setUp) + 5 are ordinary bills; 7 came from a Subcontractor Bill.
		self.assertEqual(fp["owe"]["suppliers"], 35)
		self.assertEqual(fp["owe"]["subcontractors"], 7)

	def test_the_accountant_and_director_get_the_whole_company(self):
		from buildsuite_core.api import finance_report

		for persona in ("Accountant", "Director / Owner"):
			with self.subTest(persona=persona):
				user = self._user(persona)
				data = self._as(user, finance_report.receivables_and_payables, self.company)
				self.assertEqual(data["scope"], "company")
				recv = {r.id for r in data["receivables"]}
				self.assertTrue({self.si_mine, self.si_theirs, self.si_none} <= recv)
				fp = self._as(user, finance_report.financial_position, self.company)
				self.assertEqual(fp["scope"], "company")
				self.assertGreaterEqual(fp["have"]["customersOwe"], 700)

	def test_a_pm_on_no_project_of_these_sees_none_of_them(self):
		from buildsuite_core.api import finance_report

		self._n = frappe.generate_hash(length=6)
		elsewhere = self._make_project(company=self.company).name
		pm = self._user("Project Manager", elsewhere)
		data = self._as(pm, finance_report.receivables_and_payables, self.company)
		ids = {r.id for r in data["receivables"]} | {r.id for r in data["payables"]}
		self.assertFalse(ids & {self.si_mine, self.si_theirs, self.si_none, self.pi_mine, self.pi_theirs})


class TestSalesWorkspace(_Base):
	def setUp(self):
		super().setUp()
		from buildsuite_core.permissions.setup import grant_sales_workspace_access

		grant_sales_workspace_access()

	def test_estimator_and_qs_see_sales_and_its_report_the_pm_does_not(self):
		from buildsuite_core.report_access import _workspace_roles

		roles = _workspace_roles("sales")
		for role in ("BuildSuite Estimator", "BuildSuite QS", "BuildSuite Director"):
			self.assertIn(role, roles)
		self.assertNotIn("BuildSuite PM", roles)
		report_roles = set(frappe.get_all("Has Role", filters={"parent": "Lost Quotations"}, pluck="role"))
		# The PM's own Lost Quotations role comes from the lead setup and is left alone.
		self.assertTrue({"BuildSuite Estimator", "BuildSuite QS"} <= report_roles)

	def test_the_grant_is_idempotent(self):
		from buildsuite_core.permissions.setup import grant_sales_workspace_access

		before = frappe.get_doc("BuildSuite Workspace", "sales").roles
		grant_sales_workspace_access()
		after = frappe.get_doc("BuildSuite Workspace", "sales").roles
		self.assertEqual(len(before), len(after))
