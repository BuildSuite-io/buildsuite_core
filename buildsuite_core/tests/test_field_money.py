# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field's money screens (api.field_money), as the site team uses them:

- petty cash: my cash in hand is the home card's figure, and I see my own requests only;
- expenses: my own expenses (I am their owner), as many drafts as the home counts, and the
  form's default project is mine;
- someone who may read neither (a user with no persona) is refused, and someone with no Employee may not request;
- both lists search and filter by status on the server;
- each record opens in full, with the reason it was sent back;
- the action bar (api.field_records): a request still Requested may be edited, withdrawn (Cancel)
  or deleted by its holder, a raise-own persona (store keeper, procurement, HR, estimator) too, but
  never someone else's; an expense draft may be edited and deleted by its holder (a raise-own
  persona's too), and only finance verifies (submits) it;
- a persona who may not create a petty cash request (the QS reads its own only) is refused;
- Pay (api.petty_cash.disburse, from the Field's Pay sheet): finance pays a Requested request from a
  cash or bank account with a reference, which lands on the Journal Entry; the request is Disbursed.
  Someone who may not pay is refused;
- an expense's receipt is removable (can_remove) by the person who added it while it is a draft."""

import json

import frappe

from buildsuite_core.api import field_money
from buildsuite_core.api.expense_entry import save_expense, send_back_expense
from buildsuite_core.api.field import get_home
from buildsuite_core.api.field_records import get_record_actions, run_record_action
from buildsuite_core.api.petty_cash import save_request
from buildsuite_core.tests.base import drop_auto_employee
from buildsuite_core.tests.test_permission_matrix import _PersonaBase

PETTY = "Petty Cash Request"
EXPENSE = "Expense Entry"


class _MoneyData(_PersonaBase):
	def setUp(self):
		super().setUp()
		from buildsuite_core.utils.petty_cash import resolve_petty_cash_account

		resolve_petty_cash_account(self.company)

	def _employee(self, user):
		drop_auto_employee(user)  # this test's own Employee replaces the one the user got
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
		self.assertIsNone(page["rows"][0]["paid_amount"])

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

	def test_my_requests_search_and_filter_by_status_on_the_server(self):
		me = self._holder()
		frappe.set_user(me)
		diesel = save_request(json.dumps({"amount": 100, "purpose": f"Diesel {self._n}"}))["name"]
		cement = save_request(json.dumps({"amount": 200, "purpose": "Cement"}))["name"]
		run_record_action(PETTY, cement, "cancel")

		found = field_money.list_petty_cash_requests(search=f"Diesel {self._n}")
		self.assertEqual([r["name"] for r in found["rows"]], [diesel])
		cancelled = field_money.list_petty_cash_requests(status="Cancelled")
		self.assertEqual(([r["name"] for r in cancelled["rows"]], cancelled["total"]), ([cement], 1))
		self.assertEqual(field_money.list_petty_cash_requests(status="Disbursed")["rows"], [])

	def test_a_requested_request_may_be_edited_withdrawn_or_deleted_by_its_holder(self):
		me = self._holder()
		frappe.set_user(me)
		name = save_request(json.dumps({"amount": 400, "purpose": "Nails"}))["name"]

		data = field_money.get_petty_cash_request(name)
		self.assertEqual((data["status"], data["amount_value"], data["purpose"]), ("Requested", 400, "Nails"))
		self.assertIsNone(data["sent_back"])
		actions = get_record_actions(PETTY, name)
		self.assertTrue(actions["can_edit"] and actions["can_cancel"] and actions["can_delete"])
		self.assertFalse(actions["can_submit"])

		after = run_record_action(PETTY, name, "cancel")
		self.assertEqual(frappe.db.get_value(PETTY, name, "status"), "Cancelled")
		self.assertFalse(after["can_edit"] or after["can_cancel"])
		self.assertTrue(after["can_delete"])
		self.assertEqual(run_record_action(PETTY, name, "delete"), {"deleted": True})
		self.assertFalse(frappe.db.exists(PETTY, name))

	def test_a_raise_own_persona_changes_its_own_request_only(self):
		for persona in ("Store Keeper", "Procurement Officer", "HR Manager", "Estimator"):
			with self.subTest(persona=persona):
				mine = self._holder(persona)
				other = self._holder(persona)
				frappe.set_user(other)
				theirs = save_request(json.dumps({"amount": 20, "purpose": "Not mine"}))["name"]
				frappe.set_user(mine)
				name = save_request(json.dumps({"amount": 50, "purpose": "Tape"}))["name"]
				actions = get_record_actions(PETTY, name)
				self.assertTrue(actions["can_edit"] and actions["can_cancel"] and actions["can_delete"])
				edited = save_request(json.dumps({"name": name, "amount": 60, "purpose": "Tape"}))
				self.assertEqual(edited["amount"], 60)
				# Someone else's request is not theirs to open, let alone change.
				with self.assertRaises(frappe.PermissionError):
					get_record_actions(PETTY, theirs)
				self.assertEqual(run_record_action(PETTY, name, "delete"), {"deleted": True})
				frappe.set_user("Administrator")

	def test_a_persona_who_may_not_raise_petty_cash_is_refused(self):
		qs = self._holder("Quantity Surveyor")
		frappe.set_user(qs)
		self.assertFalse(frappe.has_permission(PETTY, "create"))
		with self.assertRaises(frappe.PermissionError):
			save_request(json.dumps({"amount": 10, "purpose": "Pens"}))

	def _bank(self):
		from buildsuite_core.api.petty_cash import list_cash_bank_accounts

		accounts = list_cash_bank_accounts(self.company)
		if not accounts:
			self.skipTest("no cash or bank account to pay from on this site")
		return accounts[0]["name"]

	def test_finance_pays_a_request_with_a_reference(self):
		from buildsuite_core.api.petty_cash import disburse

		holder = self._holder()
		frappe.set_user(holder)
		name = save_request(json.dumps({"amount": 75, "purpose": "Bolts"}))["name"]
		self.assertFalse(field_money.get_petty_cash_request(name)["can_disburse"])
		with self.assertRaises(frappe.PermissionError):
			disburse(name, "anything")

		frappe.set_user(self._make_user("Accountant"))
		bank = self._bank()
		self.assertTrue(field_money.get_petty_cash_request(name)["can_disburse"])
		done = disburse(name, bank, frappe.utils.nowdate(), "CHQ-" + self._n)
		self.assertEqual(done["status"], "Disbursed")
		je = frappe.db.get_value(
			"Journal Entry", done["journal_entry"], ["cheque_no", "docstatus"], as_dict=True
		)
		self.assertEqual((je.cheque_no, je.docstatus), ("CHQ-" + self._n, 1))

	def test_my_list_shows_what_was_paid_beside_what_was_requested(self):
		from buildsuite_core.api.petty_cash import disburse

		holder = self._holder()
		frappe.set_user(holder)
		short = save_request(json.dumps({"amount": 5000, "purpose": "Cement"}))["name"]
		older = save_request(json.dumps({"amount": 800, "purpose": "Nails"}))["name"]

		frappe.set_user(self._make_user("Accountant"))
		bank = self._bank()
		disburse(short, bank, paid_amount=1200, amount_change_reason="Only 1,200 in the box")
		disburse(older, bank)
		# Disbursed before Amount Paid existed: the column's default, 0.
		frappe.db.set_value(PETTY, older, "paid_amount", 0)

		frappe.set_user(holder)
		currency = field_money._currency()
		rows = {r["name"]: r for r in field_money.list_petty_cash_requests()["rows"]}
		self.assertEqual(rows[short]["amount"], field_money._money(5000, currency))
		self.assertEqual(rows[short]["paid_amount"], field_money._money(1200, currency))
		self.assertEqual(rows[older]["paid_amount"], field_money._money(800, currency))

	def test_someone_with_no_employee_may_not_request(self):
		user = self._make_user("Site Engineer")
		drop_auto_employee(user)  # e.g. a user made before users got an Employee
		frappe.set_user(user)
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

	def test_my_expenses_search_and_filter_by_status_on_the_server(self):
		me = self._holder()
		project = self._make_project(company=self.company)
		self._team(project, me)
		frappe.set_user(me)
		diesel = self._log(project.name, f"Diesel {self._n}")
		self._log(project.name, "Cement")

		found = field_money.list_my_expenses(search=f"Diesel {self._n}")
		self.assertEqual([e["name"] for e in found["rows"]], [diesel])
		self.assertEqual(field_money.list_my_expenses(status="Draft")["total"], 2)
		self.assertEqual(field_money.list_my_expenses(status="Submitted")["rows"], [])

	def test_a_draft_opens_in_full_with_why_it_was_sent_back(self):
		me = self._holder()
		project = self._make_project(company=self.company)
		self._team(project, me)
		frappe.set_user(me)
		name = self._log(project.name)

		data = field_money.get_my_expense(name)
		self.assertEqual((data["status"], data["project_name"]), ("Draft", project.project_name))
		self.assertEqual(data["rows"][0]["description"], "Diesel for the mixer")
		self.assertEqual(data["rows"][0]["amount_value"], 250)
		self.assertIsNone(data["sent_back"])

		frappe.set_user(self._make_user("Accountant"))
		send_back_expense(name, "Receipt is unreadable")
		frappe.set_user(me)
		self.assertEqual(field_money.get_my_expense(name)["sent_back"]["reason"], "Receipt is unreadable")
		row = field_money.list_my_expenses()["rows"][0]
		self.assertTrue(row["sent_back"])

	def test_the_holder_edits_and_deletes_a_draft_and_only_finance_verifies_it(self):
		me = self._holder()
		project = self._make_project(company=self.company)
		self._team(project, me)
		frappe.set_user(me)
		name = self._log(project.name)

		actions = get_record_actions(EXPENSE, name)
		self.assertTrue(actions["can_edit"] and actions["can_delete"])
		self.assertFalse(actions["can_submit"])
		with self.assertRaises(frappe.PermissionError):
			run_record_action(EXPENSE, name, "submit")
		self.assertEqual(frappe.db.get_value(EXPENSE, name, "docstatus"), 0)

		frappe.set_user(self._make_user("Accountant"))
		self.assertTrue(get_record_actions(EXPENSE, name)["can_submit"])

		frappe.set_user(me)
		self.assertEqual(run_record_action(EXPENSE, name, "delete"), {"deleted": True})
		self.assertFalse(frappe.db.exists(EXPENSE, name))

	def test_a_raise_own_persona_edits_and_deletes_its_own_expense_draft(self):
		keeper = self._holder("Procurement Officer")
		project = self._make_project(company=self.company)
		self._team(project, keeper)
		frappe.set_user(keeper)
		name = self._log(project.name)
		actions = get_record_actions(EXPENSE, name)
		self.assertTrue(actions["can_edit"] and actions["can_delete"])
		self.assertFalse(actions["can_submit"])
		self.assertEqual(run_record_action(EXPENSE, name, "delete"), {"deleted": True})

	def test_a_receipt_is_removable_while_the_expense_is_a_draft(self):
		from buildsuite_core.api.field_documents import remove_file

		me = self._holder()
		project = self._make_project(company=self.company)
		self._team(project, me)
		frappe.set_user(me)
		name = self._log(project.name)
		receipt = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"receipt-{self._n}.txt",
				"content": "receipt",
				"is_private": 1,
				"attached_to_doctype": EXPENSE,
				"attached_to_name": name,
			}
		).insert()
		rows = field_money.get_my_expense(name)["attachments"]
		self.assertEqual([(a["name"], a["can_remove"]) for a in rows], [(receipt.name, True)])
		self.assertEqual(remove_file(receipt.name), {"removed": receipt.name})
		self.assertFalse(frappe.db.exists("File", receipt.name))

	def test_someone_with_no_employee_may_not_log(self):
		user = self._make_user("Site Engineer")
		drop_auto_employee(user)  # e.g. a user made before users got an Employee
		frappe.set_user(user)
		self.assertFalse(field_money.get_expenses()["can_log"])

	def test_someone_who_may_not_read_expenses_is_refused(self):
		refused = self._refused_persona("Expense Entry")
		frappe.set_user(refused)
		with self.assertRaises(frappe.PermissionError):
			field_money.get_expenses()
		with self.assertRaises(frappe.PermissionError):
			field_money.list_my_expenses()
