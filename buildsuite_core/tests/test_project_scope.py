# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The project scope registry (permissions/project_scope): dependency access narrowed to the user's
projects, for lists and records alike.

- every registered path compiles and runs; the grammar refuses what it does not know;
- each path kind (field, child, reverse, dynamic link) shows what reaches the user's projects and
  hides the rest; a user who sees all projects is never narrowed;
- a party that reaches no project is hidden, a company's own address is not, and what came from a
  lead is visible to whoever may read the lead;
- the list and the record checks agree;
- the features the registry replaced elevation for, as the persona: a Site Engineer reads their
  project's supplier address and not another's, an Estimator converts a lead, an Accountant saves a
  bill and an invoice, and the subcontractor headcount form lists only the user's projects' work
  orders;
- who sees the whole master (client decision, 2026-12-16): the maintainers (Administrator,
  Director, Procurement Officer, Accountant) see every supplier and its addresses and contacts; the
  PM, the QS and the site team see the whole supplier list but only their projects' addresses and
  contacts; the company-wide roles see every purchase order;
- who sees every project's documents is the persona's Document visibility (seeded for the
  Procurement Officer, Accountant, Director and admins); a company-wide role added on top of a
  persona keeps it, and a user with no persona follows their roles; the seeding patch keeps what
  each persona's users saw.

The grants these use come from permissions.setup (install) and the grant_scoped_dependency_access
patch (existing sites); setUp applies the patch inside the test's transaction."""

import importlib.util
import json

import frappe
from frappe.utils import add_days, nowdate
from pypika.terms import LiteralValue

from buildsuite_core.permissions import project_scope
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


def _uncache_permissions():
	frappe.clear_cache()


class _ScopeBase(_PersonaBase):
	def setUp(self):
		# Registered first so it runs last, after the base class's rollback: the grant below changes
		# the doctypes' cached meta, which must not outlive the test.
		self.addCleanup(_uncache_permissions)
		super().setUp()
		from buildsuite_core.permissions.setup import grant_missing_scoped_dependency_permissions

		grant_missing_scoped_dependency_permissions()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.mine = self._project()
		self.theirs = self._project()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# --- builders ------------------------------------------------------------------------------
	def _project(self):
		self._n = frappe.generate_hash(length=6)
		return self._make_project(company=self.company).name

	def _team(self, project, user):
		doc = frappe.get_doc("Project", project)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)

	def _user(self, persona, project=None):
		user = self._make_user(persona)
		if project:
			self._team(project, user)
		return user

	def _supplier(self, label="Supplier"):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Scope {label} {frappe.generate_hash(length=6)}",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)

	def _customer(self):
		return self._make_customer()

	def _item(self):
		code = f"UAT-SCOPE-{frappe.generate_hash(length=6)}"
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": code,
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		return code

	def _po(self, supplier, project, item_project=None):
		due = add_days(nowdate(), 7)
		warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		return frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": supplier,
				"company": self.company,
				"project": project,
				"schedule_date": due,
				"items": [
					{
						"item_code": self._item(),
						"qty": 1,
						"rate": 100,
						"schedule_date": due,
						"warehouse": warehouse,
						"project": item_project or project,
					}
				],
			}
		).insert(ignore_permissions=True)

	def _address(self, links=(), **values):
		country = frappe.db.get_value("Company", self.company, "country") or "India"
		return frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": f"UAT Scope {frappe.generate_hash(length=6)}",
				"address_type": "Billing",
				"address_line1": "1 Scope Road",
				"city": "Kochi",
				"country": country,
				"links": [{"link_doctype": dt, "link_name": name} for dt, name in links],
				**values,
			}
		).insert(ignore_permissions=True)

	def _contact(self, links=()):
		return frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"UAT Scope {frappe.generate_hash(length=6)}",
				"links": [{"link_doctype": dt, "link_name": name} for dt, name in links],
			}
		).insert(ignore_permissions=True)

	def _lead(self):
		return frappe.get_doc(
			{"doctype": "Lead", "first_name": f"UAT Scope {frappe.generate_hash(length=6)}"}
		).insert(ignore_permissions=True)

	# --- checks --------------------------------------------------------------------------------
	def _listed(self, user, doctype, names):
		frappe.set_user(user)
		try:
			return set(
				frappe.get_list(
					doctype, filters={"name": ["in", list(names)]}, pluck="name", limit_page_length=0
				)
			)
		finally:
			frappe.set_user("Administrator")

	def _can(self, user, doctype, name, ptype="read"):
		return bool(frappe.has_permission(doctype, ptype, doc=frappe.get_doc(doctype, name), user=user))

	def _assert_sees(self, user, doctype, visible, hidden):
		"""The list shows exactly `visible` of the records, and each record check says the same."""
		names = [*visible, *hidden]
		self.assertEqual(self._listed(user, doctype, names), set(visible), doctype)
		for name in names:
			with self.subTest(doctype=doctype, name=name):
				self.assertEqual(self._can(user, doctype, name), name in visible)


class TestRegistry(_ScopeBase):
	def test_every_path_compiles_and_runs(self):
		for (doctype, _exempt, _lead), sql in project_scope.compile_all().items():
			if sql in ("TRUE", "FALSE"):
				continue
			condition = sql.replace(project_scope._USER_TOKEN, frappe.db.escape("nobody@example.com"))
			table = frappe.qb.DocType(doctype)
			frappe.qb.from_(table).select(table.name).where(LiteralValue(condition)).limit(1).run()

	def test_the_grammar_refuses_what_it_does_not_know(self):
		for bad in ("items.", "<Purchase Order", "links.link_name ->", "two words"):
			with self.subTest(path=bad), self.assertRaises(ValueError):
				project_scope.parse_path(bad)
		with self.assertRaises(ValueError):
			project_scope._validate_registry(
				{"Supplier": {"paths": ("<Nowhere.supplier",), "unlinked": "hidden"}}
			)
		with self.assertRaises(ValueError):
			project_scope._validate_registry(
				{"Address": {"paths": ("links.link_name -> Item",), "unlinked": "hidden"}}
			)

	def test_hooks_are_wired_for_every_registered_doctype(self):
		query = frappe.get_hooks("permission_query_conditions")
		has_permission = frappe.get_hooks("has_permission")
		for doctype in project_scope.SCOPED_DOCTYPES:
			with self.subTest(doctype=doctype):
				self.assertIn(project_scope.QUERY_HOOK, query.get(doctype, []))
				self.assertIn(project_scope.HAS_PERMISSION_HOOK, has_permission.get(doctype, []))
		# A doctype's own hook stays alongside it.
		self.assertIn(
			"buildsuite_core.permissions.procurement_status.has_status_step_permission",
			has_permission["Purchase Order"],
		)


class TestPathKinds(_ScopeBase):
	def test_field_path_purchase_orders_on_the_users_projects(self):
		supplier = self._supplier().name
		mine, theirs = self._po(supplier, self.mine), self._po(supplier, self.theirs)
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Purchase Order", [mine.name], [theirs.name])

	def test_child_path_a_line_on_the_users_project_is_enough(self):
		supplier = self._supplier().name
		via_line = self._po(supplier, self.theirs, item_project=self.mine)
		neither = self._po(supplier, self.theirs)
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Purchase Order", [via_line.name], [neither.name])

	def test_reverse_path_a_supplier_through_an_order_on_the_users_project(self):
		ours, other, unused = self._supplier("ours"), self._supplier("other"), self._supplier("unused")
		self._po(ours.name, self.mine)
		self._po(other.name, self.theirs)
		# The Estimator reads suppliers but neither maintains the master nor picks it for a receipt.
		estimator = self._user("Estimator", self.mine)
		self._assert_sees(estimator, "Supplier", [ours.name], [other.name, unused.name])

	def test_dynamic_link_path_addresses_and_contacts_follow_their_party(self):
		ours, other = self._supplier("ours"), self._supplier("other")
		self._po(ours.name, self.mine)
		self._po(other.name, self.theirs)
		our_address = self._address([("Supplier", ours.name)])
		their_address = self._address([("Supplier", other.name)])
		our_contact = self._contact([("Supplier", ours.name)])
		their_contact = self._contact([("Supplier", other.name)])
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Address", [our_address.name], [their_address.name])
		self._assert_sees(engineer, "Contact", [our_contact.name], [their_contact.name])

	def test_a_user_who_sees_all_projects_is_not_narrowed(self):
		supplier = self._supplier("theirs")
		po = self._po(supplier.name, self.theirs)
		address = self._address([("Supplier", supplier.name)])
		director = self._user("Director / Owner")
		self._assert_sees(director, "Purchase Order", [po.name], [])
		self._assert_sees(director, "Address", [address.name], [])
		self.assertFalse(project_scope.is_narrowed("Address", director))
		self.assertEqual(project_scope.scope_query_conditions(director, doctype="Address"), "")

	def test_portal_users_are_left_to_frappe(self):
		portal = self._user("Site Engineer", self.mine)
		frappe.db.set_value("User", portal, "user_type", "Website User")
		frappe.clear_document_cache("User", portal)
		self.assertFalse(project_scope.is_narrowed("Address", portal))
		self.assertEqual(project_scope.scope_query_conditions(portal, doctype="Address"), "")

	def test_until_teamed_is_narrowed_only_once_on_a_team(self):
		supplier = self._supplier("theirs")
		po = self._po(supplier.name, self.theirs)
		keeper = self._user("Store Keeper")
		self._assert_sees(keeper, "Purchase Order", [po.name], [])
		self._team(self.mine, keeper)
		self._assert_sees(keeper, "Purchase Order", [], [po.name])

	def test_a_new_record_is_left_to_the_docperms(self):
		engineer = self._user("Site Engineer", self.mine)
		new = frappe.new_doc("Material Request")
		new.project = self.theirs
		self.assertTrue(project_scope.scope_has_permission(new, "create", engineer))

	def test_pickers_list_every_supplier_but_reach_addresses_by_project(self):
		ours, other = self._supplier("ours"), self._supplier("other")
		self._po(ours.name, self.mine)
		their_address = self._address([("Supplier", other.name)])
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Supplier", [ours.name, other.name], [])
		self._assert_sees(engineer, "Address", [], [their_address.name])


class TestUnlinkedAndLeads(_ScopeBase):
	def test_a_party_on_no_project_is_hidden_and_company_addresses_are_not(self):
		engineer = self._user("Site Engineer", self.mine)
		loose = self._supplier("loose")
		loose_address = self._address([("Supplier", loose.name)])
		orphan_contact = self._contact()
		company_linked = self._address([("Company", self.company)])
		company_flag = self._address(is_your_company_address=1, links=[("Company", self.company)])
		self._assert_sees(self._user("Estimator", self.mine), "Supplier", [], [loose.name])
		self._assert_sees(
			engineer,
			"Address",
			[company_linked.name, company_flag.name],
			[loose_address.name],
		)
		self._assert_sees(engineer, "Contact", [], [orphan_contact.name])

	def test_what_the_user_created_stays_visible(self):
		engineer = self._user("Site Engineer", self.mine)
		contact = self._contact()
		frappe.db.set_value("Contact", contact.name, "owner", engineer)
		self._assert_sees(engineer, "Contact", [contact.name], [])

	def test_a_lead_s_customer_contact_and_address_follow_the_lead(self):
		lead = self._lead()
		customer = self._customer()
		frappe.db.set_value("Customer", customer.name, "lead_name", lead.name)
		contact = self._contact([("Lead", lead.name)])
		address = self._address([("Lead", lead.name)])
		# Reads leads (and converts them, so reads addresses and contacts); team-scoped on a team.
		estimator = self._user("Estimator", self.mine)
		engineer = self._user("Site Engineer", self.mine)  # no Lead read
		self.assertTrue(project_scope.is_narrowed("Customer", estimator))
		self._assert_sees(estimator, "Customer", [customer.name], [])
		self._assert_sees(estimator, "Contact", [contact.name], [])
		self._assert_sees(estimator, "Address", [address.name], [])
		self._assert_sees(engineer, "Contact", [], [contact.name])
		self._assert_sees(engineer, "Address", [], [address.name])

	def test_customers_follow_their_projects(self):
		ours, other = self._customer(), self._customer()
		frappe.db.set_value("Project", self.mine, "customer", ours.name)
		frappe.db.set_value("Project", self.theirs, "customer", other.name)
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Customer", [ours.name], [other.name])

	def test_lists_and_records_agree(self):
		"""Across a mix of reachable and unreachable records, the list and the record checks give
		the same answer for every doctype the user may read."""
		ours, other = self._supplier("ours"), self._supplier("other")
		self._po(ours.name, self.mine)
		self._po(other.name, self.theirs)
		self._address([("Supplier", ours.name)])
		self._address([("Supplier", other.name)])
		self._address([("Company", self.company)])
		self._contact([("Supplier", ours.name)])
		self._contact()
		engineer = self._user("Site Engineer", self.mine)
		for doctype in ("Purchase Order", "Address", "Contact"):
			names = frappe.get_all(doctype, pluck="name", order_by="creation desc", limit_page_length=40)
			listed = self._listed(engineer, doctype, names)
			for name in names:
				with self.subTest(doctype=doctype, name=name):
					self.assertEqual(self._can(engineer, doctype, name), name in listed)


class TestRemovedElevations(_ScopeBase):
	def test_the_elevation_helper_is_gone(self):
		self.assertIsNone(importlib.util.find_spec("buildsuite_core.utils.session"))

	def test_a_site_engineer_reads_their_project_s_supplier_address_only(self):
		ours, other = self._supplier("ours"), self._supplier("other")
		self._po(ours.name, self.mine)
		self._po(other.name, self.theirs)
		our_address = self._address([("Supplier", ours.name)])
		their_address = self._address([("Supplier", other.name)])
		engineer = self._user("Site Engineer", self.mine)
		frappe.set_user(engineer)
		self.assertTrue(frappe.get_doc("Address", our_address.name).has_permission("read"))
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Address", their_address.name).check_permission("read")

	def test_an_estimator_converts_a_lead_as_themselves(self):
		from buildsuite_core.api import leads as api

		lead = self._lead()
		contact = self._contact([("Lead", lead.name)])
		address = self._address([("Lead", lead.name)])
		estimator = self._user("Estimator", self.mine)
		frappe.set_user(estimator)
		out = api.convert_lead(lead.name)
		frappe.set_user("Administrator")
		customer = frappe.get_doc("Customer", out["customer"])
		self.assertEqual(customer.lead_name, lead.name)
		self.assertEqual(frappe.db.get_value("Lead", lead.name, "status"), "Converted")
		for doc in (frappe.get_doc("Contact", contact.name), frappe.get_doc("Address", address.name)):
			self.assertTrue(doc.has_link("Customer", customer.name), doc.doctype)
		# The new customer is the Estimator's to see.
		self._assert_sees(estimator, "Customer", [customer.name], [])

	def test_the_qs_does_not_convert_a_lead(self):
		from buildsuite_core.api import leads as api

		lead = self._lead()
		qs = self._user("Quantity Surveyor", self.mine)
		self.assertFalse(frappe.has_permission("Customer", "create", user=qs))
		frappe.set_user(qs)
		with self.assertRaises(frappe.PermissionError):
			api.convert_lead(lead.name)

	def _billing_party(self, doctype, name):
		"""A party with a billing address and a primary contact, as ERPNext fills on the document."""
		address = self._address([(doctype, name)], is_primary_address=1)
		contact = self._contact([(doctype, name)])
		frappe.db.set_value("Contact", contact.name, "is_primary_contact", 1)
		return address, contact

	def test_an_accountant_saves_a_bill_as_themselves(self):
		from buildsuite_core.api.supplier_bill import save_bill

		supplier = self._supplier("billed").name
		address, _contact = self._billing_party("Supplier", supplier)
		accountant = self._user("Accountant", self.mine)
		frappe.set_user(accountant)
		name = save_bill(
			json.dumps(
				{
					"supplier": supplier,
					"project": self.mine,
					"date": nowdate(),
					"items": [{"description": "Cement", "qty": 10, "rate": 400}],
				}
			)
		)["name"]
		frappe.set_user("Administrator")
		bill = frappe.get_doc("Purchase Invoice", name)
		self.assertEqual(bill.owner, accountant)
		self.assertEqual(bill.supplier_address, address.name)

	def test_an_accountant_saves_an_invoice_as_themselves(self):
		from buildsuite_core.api.invoice import save_invoice

		customer = self._customer().name
		address, _contact = self._billing_party("Customer", customer)
		accountant = self._user("Accountant", self.mine)
		frappe.set_user(accountant)
		name = save_invoice(
			json.dumps(
				{
					"customer": customer,
					"project": self.mine,
					"date": nowdate(),
					"due_date": add_days(nowdate(), 30),
					"items": [{"description": "Milestone 1", "qty": 1, "rate": 1000}],
				}
			)
		)["name"]
		frappe.set_user("Administrator")
		invoice = frappe.get_doc("Sales Invoice", name)
		self.assertEqual(invoice.owner, accountant)
		self.assertEqual(invoice.customer_address, address.name)

	def test_a_party_editor_saves_the_primary_contact_of_a_supplier_off_their_projects(self):
		"""The primary contact is part of the supplier's record: whoever may edit the supplier saves
		it, even when its contacts are not theirs to list (a PM, a supplier on no project of theirs)."""
		from buildsuite_core.utils.party import primary_contact, upsert_primary_contact

		for persona in ("Procurement Officer", "Project Manager"):
			with self.subTest(persona=persona):
				supplier = self._supplier("edited")
				editor = self._user(persona, self.mine)
				self.assertTrue(frappe.has_permission("Supplier", "write", user=editor))
				frappe.set_user(editor)
				upsert_primary_contact(
					"Supplier", supplier.name, supplier.supplier_name, "Asha", "9847120101", None
				)
				upsert_primary_contact(
					"Supplier", supplier.name, supplier.supplier_name, "Asha K", None, None
				)
				frappe.set_user("Administrator")
				self.assertEqual(primary_contact("Supplier", supplier.name)["contact_person"], "Asha K")


class TestWhoSeesTheWholeMaster(_ScopeBase):
	"""Client decision, 2026-12-16."""

	def _two_suppliers(self):
		ours, other = self._supplier("ours"), self._supplier("other")
		self._po(ours.name, self.mine)
		self._po(other.name, self.theirs)
		return ours, other

	def test_maintainers_see_every_supplier_with_its_addresses_and_contacts(self):
		ours, other = self._two_suppliers()
		their_address = self._address([("Supplier", other.name)])
		their_contact = self._contact([("Supplier", other.name)])
		for persona in ("Procurement Officer", "Accountant"):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)  # on a team: their persona scopes projects
				self._assert_sees(user, "Supplier", [ours.name, other.name], [])
				self._assert_sees(user, "Address", [their_address.name], [])
				self._assert_sees(user, "Contact", [their_contact.name], [])

	def test_pm_qs_and_site_team_see_the_supplier_list_but_only_their_projects_contacts(self):
		ours, other = self._two_suppliers()
		our_address = self._address([("Supplier", ours.name)])
		their_address = self._address([("Supplier", other.name)])
		our_contact = self._contact([("Supplier", ours.name)])
		their_contact = self._contact([("Supplier", other.name)])
		for persona in ("Project Manager", "Site Engineer"):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self._assert_sees(user, "Supplier", [ours.name, other.name], [])
				self._assert_sees(user, "Address", [our_address.name], [their_address.name])
				self._assert_sees(user, "Contact", [our_contact.name], [their_contact.name])
		qs = self._user("Quantity Surveyor", self.mine)
		self._assert_sees(qs, "Supplier", [ours.name, other.name], [])

	def test_the_pm_no_longer_reads_other_projects_addresses_and_contacts(self):
		"""The PM reads Address and Contact only to save the supplier bills they raise, and only for
		the parties on their projects (or the company's own): not another project's."""
		_ours, other = self._two_suppliers()
		pm = self._user("Project Manager", self.mine)
		self.assertTrue(project_scope.is_narrowed("Address", pm))
		self.assertTrue(project_scope.is_narrowed("Contact", pm))
		their_contact = self._contact([("Supplier", other.name)])
		their_address = self._address([("Supplier", other.name)])
		frappe.set_user(pm)
		for doc in (their_contact, their_address):
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(doc.doctype, doc.name).check_permission("read")

	def test_company_wide_roles_see_every_purchase_order(self):
		supplier = self._supplier().name
		mine, theirs = self._po(supplier, self.mine), self._po(supplier, self.theirs)
		for persona in ("Procurement Officer", "Accountant"):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				self._assert_sees(user, "Purchase Order", [mine.name, theirs.name], [])
		pm = self._user("Project Manager", self.mine)
		self._assert_sees(pm, "Purchase Order", [mine.name], [theirs.name])


class TestWorkOrderReads(_ScopeBase):
	def _work_order(self, project, subcontractor):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": subcontractor,
				"project": project,
				"company": self.company,
				"date": add_days(nowdate(), -10),
				"billing_basis": "Man-day",
				"lines": [{"scope": "Masons", "trade": "Mason", "uom": "Nos", "qty": 10, "rate": 1000}],
			}
		).insert(ignore_permissions=True)
		wo.submit()
		return wo

	def test_the_headcount_form_lists_only_the_user_s_projects_work_orders(self):
		from buildsuite_core.api.field_attendance_app import get_subcontractor_day
		from buildsuite_core.api.subcontractor_manpower import form_context

		sub = self._supplier("sub").name
		ours = self._work_order(self.mine, sub)
		theirs = self._work_order(self.theirs, sub)
		for persona in ("Site Engineer", "Foreman / Supervisor"):
			with self.subTest(persona=persona):
				user = self._user(persona, self.mine)
				frappe.set_user(user)
				context = form_context()
				names = {w["name"] for w in context["work_orders"]}
				self.assertIn(ours.name, names)
				self.assertNotIn(theirs.name, names)
				self.assertNotIn(self.theirs, {p["value"] for p in context["projects"]})
				day = get_subcontractor_day(self.mine)
				listed = {w["name"] for row in day["rows"] for w in row["work_orders"]}
				self.assertEqual(listed, {ours.name})
				frappe.set_user("Administrator")
				self._assert_sees(user, "Subcontractor Work Order", [ours.name], [theirs.name])


class TestDocumentVisibility(_ScopeBase):
	"""Persona.document_visibility decides who sees every project's documents (orders, receipts,
	requests, work orders, invoices), separately from the persona's project visibility."""

	def setUp(self):
		super().setUp()
		supplier = self._supplier().name
		self.ours = self._po(supplier, self.mine).name
		self.other = self._po(supplier, self.theirs).name

	def _set(self, persona, value):
		doc = frappe.get_doc("Persona", persona)
		doc.document_visibility = value
		doc.save(ignore_permissions=True)

	def _no_persona_user(self, role, project):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"docvis-{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Docvis",
				"user_type": "System User",
				"send_welcome_email": 0,
			}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		self._team(project, user.name)
		return user.name

	def test_the_seeded_personas_keep_who_saw_every_document(self):
		from buildsuite_core.permissions.project import ALL_DOCUMENTS, FOLLOW_PROJECTS, document_visibility

		for persona, expected in (
			("Procurement Officer", ALL_DOCUMENTS),
			("Accountant", ALL_DOCUMENTS),
			("Director / Owner", ALL_DOCUMENTS),
			("Project Manager", FOLLOW_PROJECTS),
			("Site Engineer", FOLLOW_PROJECTS),
		):
			with self.subTest(persona=persona):
				self.assertEqual(document_visibility(self._user(persona, self.mine)), expected)

	def test_all_projects_documents_shows_every_order_to_a_team_scoped_persona(self):
		from buildsuite_core.permissions.project import ALL_DOCUMENTS

		self._set("Site Engineer", ALL_DOCUMENTS)
		engineer = self._user("Site Engineer", self.mine)
		self._assert_sees(engineer, "Purchase Order", [self.ours, self.other], [])
		# Projects themselves still follow project visibility.
		frappe.set_user(engineer)
		try:
			self.assertEqual(
				set(
					frappe.get_list(
						"Project", filters={"name": ["in", [self.mine, self.theirs]]}, pluck="name"
					)
				),
				{self.mine},
			)
		finally:
			frappe.set_user("Administrator")

	def test_follow_project_visibility_narrows_a_company_wide_persona(self):
		from buildsuite_core.permissions.project import FOLLOW_PROJECTS

		self._set("Accountant", FOLLOW_PROJECTS)
		accountant = self._user("Accountant", self.mine)
		self._assert_sees(accountant, "Purchase Order", [self.ours], [self.other])

	def test_a_company_wide_role_on_top_of_the_persona_keeps_every_document(self):
		pm = self._user("Project Manager", self.mine)
		frappe.get_doc("User", pm).add_roles("BuildSuite Accountant")
		self._assert_sees(pm, "Purchase Order", [self.ours, self.other], [])

	def test_with_no_persona_the_roles_decide(self):
		accountant = self._no_persona_user("BuildSuite Accountant", self.mine)
		self._assert_sees(accountant, "Purchase Order", [self.ours, self.other], [])
		engineer = self._no_persona_user("BuildSuite Site Engineer", self.mine)
		self._assert_sees(engineer, "Purchase Order", [self.ours], [self.other])

	def test_the_patch_gives_each_persona_what_its_users_saw(self):
		from buildsuite_core.permissions.project import ALL_DOCUMENTS, FOLLOW_PROJECTS

		custom = {}
		for label, role in (("Payables", "BuildSuite Accountant"), ("Checker", "BuildSuite Site Engineer")):
			doc = frappe.get_doc(
				{
					"doctype": "Persona",
					"persona_name": f"UAT Docvis {label} {frappe.generate_hash(length=4)}",
					"slug": f"uat-docvis-{frappe.generate_hash(length=6)}",
					"roles": [{"role": role}],
				}
			).insert(ignore_permissions=True)
			custom[doc.name] = ALL_DOCUMENTS if role == "BuildSuite Accountant" else FOLLOW_PROJECTS
		for persona in frappe.get_all("Persona", pluck="name"):
			frappe.db.set_value("Persona", persona, "document_visibility", FOLLOW_PROJECTS)

		patch = importlib.import_module("buildsuite_core.patches.seed_persona_document_visibility")
		patch.execute()
		patch.execute()  # idempotent

		expected = {
			"Accountant": ALL_DOCUMENTS,
			"Procurement Officer": ALL_DOCUMENTS,
			"Director / Owner": ALL_DOCUMENTS,
			"BuildSuite Administrator": ALL_DOCUMENTS,
			"Project Manager": FOLLOW_PROJECTS,
			"Site Engineer": FOLLOW_PROJECTS,
			**custom,
		}
		for persona, value in expected.items():
			with self.subTest(persona=persona):
				self.assertEqual(frappe.db.get_value("Persona", persona, "document_visibility"), value)

	def test_the_persona_screen_reads_and_saves_it(self):
		from buildsuite_core.api.persona import get_persona, list_personas, save_persona
		from buildsuite_core.permissions.project import ALL_DOCUMENTS

		current = get_persona("Quantity Surveyor")
		saved = save_persona(
			name="Quantity Surveyor",
			enabled=current["enabled"],
			sort_order=current["sort_order"],
			roles=json.dumps(current["roles"]),
			document_visibility=ALL_DOCUMENTS,
		)
		self.assertEqual(saved["document_visibility"], ALL_DOCUMENTS)
		self.assertEqual(get_persona("Quantity Surveyor")["document_visibility"], ALL_DOCUMENTS)
		listed = {p["name"]: p for p in list_personas()}
		self.assertEqual(listed["Quantity Surveyor"]["document_visibility"], ALL_DOCUMENTS)
