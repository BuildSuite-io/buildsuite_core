# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Sales > Customers, layer by layer: the customer rules (name, type, tax id, defaults and
duplicates), the primary contact and advance held that the Customers list shows, the whitelisted
customer API, and who may create, edit or list customers.

Each test states one rule. test_leads.py already covers creating a customer from a lead; this file
covers the Customers master itself.
"""

import frappe

from buildsuite_core.api import customers as api
from buildsuite_core.api.invoice import record_advance
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.subcontract_billing import _ensure_account


class _CustomerBase(BuildSuiteTestCase):
	def _user(self, role):
		email = f"uat-cust-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _new(self, name=None, **values):
		return api.create_customer(name or f"UAT Client {frappe.generate_hash(length=6)}", **values)["name"]

	def _cash(self):
		return _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")

	def _row(self, name):
		return next(r for r in api.list_customers() if r["id"] == name)


# --- Layer 1: the customer rules ---------------------------------------------------------------


class TestCustomerRules(_CustomerBase):
	def test_a_name_is_required(self):
		with self.assertRaises(frappe.ValidationError):
			api.create_customer("   ")

	def test_the_name_is_trimmed_when_saved(self):
		name = self._new(name="  UAT Trimmed Client  ")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_name"), "UAT Trimmed Client")

	def test_each_known_customer_type_is_kept(self):
		for customer_type in ("Company", "Individual", "Partnership"):
			name = self._new(customer_type=customer_type)
			self.assertEqual(frappe.db.get_value("Customer", name, "customer_type"), customer_type)

	def test_an_unknown_customer_type_falls_back_to_company(self):
		name = self._new(customer_type="Trust")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_type"), "Company")

	def test_a_second_customer_with_the_same_name_is_refused(self):
		label = f"UAT Twin {self._n}"
		self._new(name=label)
		with self.assertRaises(frappe.ValidationError):
			self._new(name=label)

	def test_the_tax_id_is_trimmed_and_a_blank_one_is_stored_empty(self):
		with_id = self._new(gstin="  27ABCDE1234F1Z5 ")
		self.assertEqual(frappe.db.get_value("Customer", with_id, "tax_id"), "27ABCDE1234F1Z5")
		blank = self._new(gstin="   ")
		self.assertFalse(frappe.db.get_value("Customer", blank, "tax_id"))

	def test_a_new_customer_gets_a_customer_group_and_territory(self):
		name = self._new()
		self.assertTrue(frappe.db.get_value("Customer", name, "customer_group"))
		self.assertTrue(frappe.db.get_value("Customer", name, "territory"))

	def test_renaming_to_another_customers_name_is_refused(self):
		taken = self._new(name=f"UAT Taken {self._n}")
		other = self._new()
		with self.assertRaises(frappe.ValidationError):
			api.update_customer(other, new_name=f"UAT Taken {self._n}")
		self.assertNotEqual(frappe.db.get_value("Customer", other, "customer_name"), f"UAT Taken {self._n}")
		self.assertTrue(frappe.db.exists("Customer", taken))

	def test_renaming_to_its_own_name_is_allowed(self):
		name = self._new(name=f"UAT Same {self._n}")
		api.update_customer(name, new_name=f"UAT Same {self._n}")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_name"), f"UAT Same {self._n}")

	def test_an_update_changes_type_and_tax_id(self):
		name = self._new(customer_type="Company")
		api.update_customer(name, customer_type="Individual", gstin="  29AAAAA0000A1Z5 ")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_type"), "Individual")
		self.assertEqual(frappe.db.get_value("Customer", name, "tax_id"), "29AAAAA0000A1Z5")

	def test_an_update_with_an_unknown_type_keeps_the_old_one(self):
		name = self._new(customer_type="Partnership")
		api.update_customer(name, customer_type="Trust")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_type"), "Partnership")

	def test_an_update_with_a_blank_tax_id_clears_it(self):
		name = self._new(gstin="27ABCDE1234F1Z5")
		api.update_customer(name, gstin="")
		self.assertFalse(frappe.db.get_value("Customer", name, "tax_id"))

	def test_an_update_that_leaves_out_the_tax_id_keeps_it(self):
		name = self._new(gstin="27ABCDE1234F1Z5")
		api.update_customer(name, customer_type="Individual")
		self.assertEqual(frappe.db.get_value("Customer", name, "tax_id"), "27ABCDE1234F1Z5")


# --- Layer 2: the primary contact and the advance held -----------------------------------------


class TestCustomerContactAndAdvance(_CustomerBase):
	def test_contact_details_make_one_primary_contact_on_the_customer(self):
		name = self._new(contact_person="Anil Kumar", phone="+91 98471 20101", email="anil@example.com")
		contacts = frappe.get_all(
			"Dynamic Link",
			filters={"link_doctype": "Customer", "link_name": name, "parenttype": "Contact"},
			pluck="parent",
		)
		self.assertEqual(len(contacts), 1)
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_primary_contact"), contacts[0])
		self.assertEqual(frappe.db.get_value("Customer", name, "email_id"), "anil@example.com")

	def test_a_customer_without_contact_details_has_no_contact(self):
		name = self._new()
		linked = frappe.db.count("Dynamic Link", {"link_doctype": "Customer", "link_name": name})
		self.assertEqual(linked, 0)

	def test_saving_a_new_phone_updates_the_same_contact(self):
		name = self._new(contact_person="Anil Kumar", phone="+91 98471 20101")
		api.update_customer(name, contact_person="Anil Kumar", phone="+91 90000 11111")
		count = frappe.db.count("Dynamic Link", {"link_doctype": "Customer", "link_name": name})
		self.assertEqual(count, 1)
		self.assertEqual(self._row(name)["phone"], "+91 90000 11111")

	def test_the_list_shows_the_primary_contact(self):
		name = self._new(contact_person="Meera Joseph", phone="+91 98000 22222", email="meera@example.com")
		row = self._row(name)
		self.assertEqual(row["contactPerson"], "Meera Joseph")
		self.assertEqual(row["phone"], "+91 98000 22222")
		self.assertEqual(row["email"], "meera@example.com")

	def test_the_list_shows_the_advance_held_from_a_submitted_payment(self):
		name = self._new()
		record_advance(name, amount=30000, date="2026-07-20", deposit_to=self._cash(), mode_of_payment="Cash")
		self.assertAlmostEqual(self._row(name)["advance"], 30000, places=2)

	def test_a_draft_payment_is_not_counted_as_an_advance(self):
		name = self._new()
		frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"payment_type": "Receive",
				"company": self.company,
				"party_type": "Customer",
				"party": name,
				"paid_from": frappe.db.get_value("Company", self.company, "default_receivable_account"),
				"paid_to": self._cash(),
				"paid_amount": 5000,
				"received_amount": 5000,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(self._row(name)["advance"], 0)

	def test_the_list_puts_the_latest_change_first(self):
		older = self._new()
		newer = self._new()
		names = [r["id"] for r in api.list_customers()]
		self.assertLess(names.index(newer), names.index(older))
		api.update_customer(older, customer_type="Individual")
		names = [r["id"] for r in api.list_customers()]
		self.assertLess(names.index(older), names.index(newer))


# --- Layer 3: who may create, edit and list customers -------------------------------------------


class TestCustomerAccess(_CustomerBase):
	def test_a_site_engineer_cannot_create_a_customer(self):
		user = self._user("BuildSuite Site Engineer")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.create_customer, f"UAT Refused {self._n}")
		self.assertFalse(frappe.db.exists("Customer", {"customer_name": f"UAT Refused {self._n}"}))

	def test_a_quantity_surveyor_cannot_create_a_customer(self):
		user = self._user("BuildSuite QS")
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.create_customer, f"UAT QS {self._n}")

	def test_a_project_manager_creates_and_edits_a_customer(self):
		user = self._user("BuildSuite PM")
		name = self._as(user, api.create_customer, f"UAT PM Client {self._n}")["name"]
		self._as(user, api.update_customer, name, customer_type="Partnership")
		self.assertEqual(frappe.db.get_value("Customer", name, "customer_type"), "Partnership")

	def test_an_estimator_creates_a_customer_but_cannot_edit_one(self):
		user = self._user("BuildSuite Estimator")
		name = self._as(user, api.create_customer, f"UAT Est Client {self._n}")["name"]
		self.assertTrue(frappe.db.exists("Customer", name))
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.update_customer, name, customer_type="Individual")

	def test_an_accountant_can_edit_a_customer(self):
		user = self._user("BuildSuite Accountant")
		name = self._new()
		self._as(user, api.update_customer, name, gstin="27ABCDE1234F1Z5")
		self.assertEqual(frappe.db.get_value("Customer", name, "tax_id"), "27ABCDE1234F1Z5")

	def test_a_site_engineer_lists_only_their_projects_customers_without_the_advance(self):
		# The Site Engineer reads the customers of the projects they are on (the client picker),
		# but not their money: the advance is a Payment Entry figure.
		user = self._user("BuildSuite Site Engineer")
		mine, other = self._new(), self._new()
		project = frappe.get_doc("Project", self._make_project().name)
		project.customer = mine
		project.append("custom_team_members", {"user": user})
		project.save(ignore_permissions=True)

		rows = {r["id"]: r for r in self._as(user, api.list_customers)}
		self.assertIn(mine, rows)
		self.assertNotIn(other, rows)
		self.assertIsNone(rows[mine]["advance"])
		self.assertEqual(self._row(mine)["advance"], 0)

	def test_someone_who_cannot_read_customers_is_refused_the_list(self):
		# A signed-in user with no role at all.
		user = f"uat-cust-norole-{self._n}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": user, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		self.assertFalse(frappe.has_permission("Customer", "read", user=user))
		with self.assertRaises(frappe.PermissionError):
			self._as(user, api.list_customers)
