# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's money screens (api.field_money), as the site team uses them:

- petty cash: my cash in hand is the home card's figure, and I see my own requests only;
- expenses: my own expenses (I am their owner), as many drafts as the home counts, and the
  form's default project is mine;
- someone who may read neither (a user with no persona) is refused, and someone with no Employee may not request."""

import json

import frappe

from buildsuite_core.api import field_money
from buildsuite_core.api.expense_entry import save_expense
from buildsuite_core.api.field import get_home
from buildsuite_core.api.petty_cash import save_request
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class _MoneyData(_PersonaBase):
	def setUp(self):
		super().setUp()
		from buildsuite_core.utils.petty_cash import resolve_petty_cash_account

		resolve_petty_cash_account(self.company)

	def _employee(self, user):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": f"Field {self._n}",
					"employee_name": f"Field {self._n}",
					"company": self.company,
					"status": "Active",
					"date_of_joining": "2020-01-01",
					"date_of_birth": "1990-01-01",
					"gender": frappe.db.get_value("Gender", {}, "name") or "Male",
					"user_id": user,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _holder(self, persona="Site Engineer"):
		frappe.set_user("Administrator")
		user = self._make_user(persona)
		self._employee(user)
		return user

	def _expense_account(self):
		return frappe.db.get_value(
			"Account", {"company": self.company, "is_group": 0, "root_type": "Expense"}, "name"
		)

	def _team(self, project, user):
		doc = frappe.get_doc("Project", project.name)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)

	def _refused_persona(self, doctype):
		"""Every BuildSuite persona reads petty cash and expenses (money follows the person), so
		the one refused is a signed-in user with no persona."""
		frappe.set_user("Administrator")
		email = f"field-nomoney-{self._n}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "No money", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		self.assertFalse(frappe.has_permission(doctype, "read", user=email))
		return email


class TestFieldPettyCash(_MoneyData):
	def test_my_balance_is_the_home_cards_and_i_see_my_requests(self):
		me, other = self._holder(), self._holder()
		frappe.set_user(other)
		save_request(json.dumps({"amount": 700, "purpose": "Not mine"}))
		frappe.set_user(me)
		mine = save_request(json.dumps({"amount": 1500, "purpose": "Diesel"}))

		data = field_money.get_petty_cash()
		self.assertEqual(data["balance"], get_home()["money"]["balance"])
		self.assertTrue(data["can_request"])
		page = field_money.list_petty_cash_requests()
		self.assertEqual([r["name"] for r in page["rows"]], [mine["name"]])
		self.assertEqual((page["total"], page["has_more"]), (1, False))
		self.assertEqual(page["rows"][0]["status"], "Requested")
		self.assertIsNone(page["rows"][0]["paid_on"])

	def test_my_requests_page_without_overlap(self):
		me = self._holder()
		frappe.set_user(me)
		for amount in (100, 200, 300):
			save_request(json.dumps({"amount": amount, "purpose": f"Spend {amount}"}))
		first = field_money.list_petty_cash_requests(start=0, page_length=2)
		second = field_money.list_petty_cash_requests(start=2, page_length=2)
		self.assertEqual((first["total"], first["has_more"]), (3, True))
		self.assertEqual((len(second["rows"]), second["has_more"]), (1, False))
		names = {r["name"] for r in first["rows"]} | {r["name"] for r in second["rows"]}
		self.assertEqual(len(names), 3)

	def test_someone_with_no_employee_may_not_request(self):
		frappe.set_user(self._make_user("Site Engineer"))
		data = field_money.get_petty_cash()
		self.assertFalse(data["can_request"])
		self.assertEqual(field_money.list_petty_cash_requests()["rows"], [])

	def test_someone_who_may_not_read_petty_cash_is_refused(self):
		refused = self._refused_persona("Petty Cash Request")
		frappe.set_user(refused)
		with self.assertRaises(frappe.PermissionError):
			field_money.get_petty_cash()
		with self.assertRaises(frappe.PermissionError):
			field_money.list_petty_cash_requests()


class TestFieldExpenses(_MoneyData):
	def _log(self, project, description="Diesel for the mixer"):
		return save_expense(
			json.dumps(
				{
					"project": project,
					"paid_from": "petty",
					"rows": [
						{
							"expense_account": self._expense_account(),
							"amount": 250,
							"description": description,
						}
					],
				}
			)
		)["name"]

	def test_my_expenses_drafts_match_the_home_and_default_project(self):
		me, other = self._holder(), self._holder()
		project = self._make_project(company=self.company)
		self._team(project, me)
		self._team(project, other)
		frappe.set_user(other)
		self._log(project.name, "Not mine")
		frappe.set_user(me)
		name = self._log(project.name)

		data = field_money.get_expenses()
		self.assertTrue(data["can_log"])
		# One project on their team: it is the form's default.
		self.assertEqual(data["default_project"]["name"], project.name)
		self.assertEqual(data["default_project"]["company"], self.company)
		page = field_money.list_my_expenses()
		self.assertEqual([e["name"] for e in page["rows"]], [name])
		self.assertEqual(page["total"], 1)
		row = page["rows"][0]
		self.assertEqual((row["status"], row["description"]), ("Draft", "Diesel for the mixer"))
		self.assertEqual(row["project_name"], project.project_name)
		drafts = sum(1 for e in page["rows"] if e["status"] == "Draft")
		self.assertEqual(drafts, get_home()["money"]["draft_expenses"])

	def test_my_expenses_page_and_the_project_search_finds_any_page(self):
		me = self._holder()
		self._n = "aaa" + frappe.generate_hash(length=5)
		first_project = self._make_project(company=self.company)
		self._n = "zzz" + frappe.generate_hash(length=5)
		last_project = self._make_project(company=self.company)
		self._team(first_project, me)
		self._team(last_project, me)
		frappe.set_user(me)
		names = [self._log(first_project.name, f"Spend {i}") for i in range(3)]

		first = field_money.list_my_expenses(start=0, page_length=2)
		second = field_money.list_my_expenses(start=2, page_length=2)
		self.assertEqual((first["total"], first["has_more"]), (3, True))
		self.assertEqual((len(second["rows"]), second["has_more"]), (1, False))
		self.assertEqual(sorted(e["name"] for e in first["rows"] + second["rows"]), sorted(names))

		# Two projects: no default; the search finds the one the first page does not show.
		self.assertIsNone(field_money.get_expenses()["default_project"])
		page = field_money.search_projects(page_length=1)
		self.assertEqual((page["total"], page["has_more"]), (2, True))
		self.assertEqual(page["rows"][0]["name"], first_project.name)
		found = field_money.search_projects(search=last_project.project_name, page_length=1)
		self.assertEqual([p["name"] for p in found["rows"]], [last_project.name])
		self.assertEqual(found["rows"][0]["company"], self.company)

	def test_someone_with_no_employee_may_not_log(self):
		frappe.set_user(self._make_user("Site Engineer"))
		self.assertFalse(field_money.get_expenses()["can_log"])

	def test_someone_who_may_not_read_expenses_is_refused(self):
		refused = self._refused_persona("Expense Entry")
		frappe.set_user(refused)
		with self.assertRaises(frappe.PermissionError):
			field_money.get_expenses()
		with self.assertRaises(frappe.PermissionError):
			field_money.list_my_expenses()
