# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Site labour in the accounts (utils.labour_booking):

- a booking posts what attendance and timesheets cost, each register row once, and cancelling undoes it;
- paying wages is never a cost, before or after the booking;
- a labour account is refused on an expense, Journal Entry or bill of such a project, and on no other;
- attendance that is booked can't be cancelled under it;
- with the switch off everything works as it did."""

import frappe
from frappe.utils import add_days, flt, getdate, today

from buildsuite_core.api import expense_entry as expense_api
from buildsuite_core.api import labour_booking as api
from buildsuite_core.api.boq_actuals import _actual_entries
from buildsuite_core.api.field_attendance import save_field_attendance
from buildsuite_core.api.field_employee import ensure_labour_employment_type
from buildsuite_core.api.finance_report import ledger_project_expense, profit_and_loss
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils import labour_booking as lb
from buildsuite_core.utils.petty_cash import get_petty_cash_account
from buildsuite_core.utils.subcontract_billing import _ensure_account


class TestLabourBooking(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_document_cache, lb.SETTINGS, lb.SETTINGS)
		trade = f"Trade {self._n}"
		frappe.get_doc({"doctype": "Labour Trade", "trade": trade}).insert(ignore_permissions=True)
		self.trade = trade
		self.on = self._project("ON", 1)
		self.off = self._project("OFF", 0)
		self.ravi = self._worker("Ravi", 800, 100)
		self.sunil = self._worker("Sunil", 600, 0)
		self.day = add_days(today(), -2)
		self.wages_account = _ensure_account(
			self.company, f"Wages {self._n}", "Expense", "Expense Account", "Direct Expenses"
		)
		settings = frappe.get_single(lb.SETTINGS)
		settings.set(lb.SETTINGS_ACCOUNTS, [{"account": self.wages_account}])
		settings.save(ignore_permissions=True)
		self.cash = get_petty_cash_account(self.company)

	# --- builders ---------------------------------------------------------
	def _project(self, key, on, **kw):
		return (
			frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": f"LB {key} {self._n}",
					"custom_project_id": f"LB-{key}-{self._n}",
					"project_status": "Ongoing",
					"company": self.company,
					lb.PROJECT_FIELD: on,
					**kw,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _worker(self, name, wage, overtime):
		return (
			frappe.get_doc(
				{
					"doctype": "Employee",
					"naming_series": "HR-EMP-",
					"first_name": f"{name} {self._n}",
					"gender": "Male",
					"date_of_birth": "1990-01-01",
					"date_of_joining": "2020-01-01",
					"status": "Active",
					"company": self.company,
					"is_labour": 1,
					"employment_type": ensure_labour_employment_type(),
					"custom_trade": self.trade,
					"custom_wage": wage,
					"custom_wage_for_overtime": overtime,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _attend(self, *workers, project=None, date=None, overtime=0):
		name = save_field_attendance(
			project=project or self.on,
			date=date or self.day,
			status="Present",
			employee_list=frappe.as_json(
				[{"employee": w, "status": "Present", "overtime_hours": overtime} for w in workers]
			),
		)["name"]
		doc = frappe.get_doc("Field Attendance", name)
		doc.submit()
		return doc

	def _booking(self, project=None, to_date=None, submit=True):
		doc = frappe.get_doc(
			{"doctype": lb.BOOKING, "project": project or self.on, "to_date": to_date or today()}
		).insert()
		if submit:
			doc.submit()
		return doc

	def _expense(self, rows, project=None, wages=False, submit=True, **kw):
		"""rows: [(worker or account, amount)]"""
		key = "employee" if wages else "expense_account"
		doc = frappe.get_doc(
			{
				"doctype": "Expense Entry",
				"date": today(),
				"company": self.company,
				"project": project or self.on,
				"entry_type": "Wages" if wages else "Expense",
				"paid_from": "Company",
				"payment_account": self.cash,
				"expense_entry_table": [
					{key: who, "amount": amount, "payment_account": self.cash} for who, amount in rows
				],
				**kw,
			}
		).insert()
		if submit:
			doc.submit()
		return doc

	def _journal(self, account, amount=100, project=None, **kw):
		return frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": self.company,
				"posting_date": kw.pop("date", today()),
				"accounts": [
					{
						"account": account,
						"debit_in_account_currency": amount,
						"project": project or self.on,
					},
					{"account": self.cash, "credit_in_account_currency": amount},
				],
				**kw,
			}
		)

	def _bill(self, project, **kw):
		if not hasattr(self, "service"):
			self.service = (
				frappe.get_doc(
					{
						"doctype": "Item",
						"item_code": f"Loading {self._n}",
						"item_group": frappe.db.get_value("Item Group", {"is_group": 0}),
						"stock_uom": "Nos",
						"is_stock_item": 0,
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
			self.supplier = (
				frappe.get_doc(
					{
						"doctype": "Supplier",
						"supplier_name": f"LB Supplier {self._n}",
						"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}),
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		return frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"supplier": self.supplier,
				"company": self.company,
				"project": project,
				"bill_no": frappe.generate_hash(length=6),
				"items": [
					{
						"item_code": self.service,
						"qty": 1,
						"rate": 800,
						"project": project,
						"expense_account": self.wages_account,
					}
				],
				**kw,
			}
		)

	def _cost(self, project=None):
		return ledger_project_expense([project or self.on], self.company)

	def _payable(self, worker=None):
		filters = {"account": lb.payable_account(self.company), "project": self.on, "is_cancelled": 0}
		if worker:
			filters["employee"] = worker
		return flt(sum(r.credit - r.debit for r in frappe.get_all("GL Entry", filters, ["debit", "credit"])))

	def _due(self, worker):
		return next((r.due for r in lb.wages_due(self.on) if r.employee == worker), 0)

	# --- booking ----------------------------------------------------------
	def test_a_booking_puts_attendance_in_the_project_profit_and_loss(self):
		self._attend(self.ravi, self.sunil, overtime=0)
		self.assertEqual(self._cost(), 0)
		doc = self._booking()
		self.assertEqual((doc.total_cost, doc.daily_wage_total, doc.salaried_total), (1400, 1400, 0))
		self.assertEqual(self._cost(), 1400)
		pnl = profit_and_loss(project=self.on, company=self.company)
		self.assertEqual(
			[(a["name"], a["amount"]) for a in pnl["directExpenses"]], [(lb.cost_account(self.company), 1400)]
		)
		self.assertEqual((self._payable(self.ravi), self._payable(self.sunil)), (800, 600))

	def test_overtime_is_booked_with_the_day(self):
		self._attend(self.ravi, overtime=2)
		self.assertEqual(self._booking().total_cost, 1000)
		self.assertEqual(self._payable(self.ravi), 1000)

	def test_each_day_is_booked_once_and_late_attendance_comes_next(self):
		self._attend(self.ravi)
		self._booking()
		self.assertRaisesRegex(frappe.ValidationError, "no labour to book", self._booking)
		self._attend(self.sunil, date=add_days(self.day, -5))
		self.assertEqual(self._booking().total_cost, 600)
		self.assertEqual(self._cost(), 1400)

	def test_labour_after_the_date_waits(self):
		self._attend(self.ravi)
		self._attend(self.ravi, date=today())
		self.assertEqual(self._booking(to_date=self.day).total_cost, 800)
		self.assertEqual(self._booking().total_cost, 800)

	def test_two_drafts_of_the_same_days_book_them_once(self):
		self._attend(self.ravi)
		first, second = self._booking(submit=False), self._booking(submit=False)
		first.submit()
		self.assertRaisesRegex(frappe.ValidationError, "changed since", second.submit)
		self.assertEqual(self._cost(), 800)

	def test_a_draft_is_refused_once_attendance_changed(self):
		self._attend(self.ravi)
		doc = self._booking(submit=False)
		self._attend(self.sunil)
		self.assertRaisesRegex(frappe.ValidationError, "changed since", doc.submit)

	def test_cancelling_takes_the_cost_back_and_the_days_can_be_booked_again(self):
		self._attend(self.ravi)
		doc = self._booking()
		doc.cancel()
		self.assertEqual((self._cost(), self._payable()), (0, 0))
		self.assertEqual(frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus"), 2)
		self.assertEqual(self._booking().total_cost, 800)

	def test_the_boq_actual_is_not_raised_by_a_booking(self):
		self._attend(self.ravi)
		before = _actual_entries(self.on)
		self._booking()
		self._expense([(self.ravi, 800)], wages=True)
		self.assertEqual(_actual_entries(self.on), before)

	def test_work_before_the_start_date_is_left_out(self):
		project = self._project("START", 1, **{lb.START_FIELD: self.day})
		self._attend(self.ravi, project=project, date=add_days(self.day, -1))
		self._attend(self.ravi, project=project)
		self.assertEqual(self._booking(project=project).total_cost, 800)

	def test_a_project_that_does_not_book_labour_is_refused(self):
		self._attend(self.ravi, project=self.off)
		self.assertRaisesRegex(
			frappe.ValidationError, "does not book labour", self._booking, project=self.off
		)

	def test_a_salaried_worker_moves_salary_to_the_project_and_owes_nobody(self):
		if not frappe.get_meta("Employee").has_field(lb.WAGE_TYPE_FIELD):
			# A field of buildsuite_hr: say who is Salaried the way that app's field would.
			from unittest.mock import patch

			p = patch("buildsuite_core.utils.labour_booking.salaried_workers", return_value={self.sunil})
			p.start()
			self.addCleanup(p.stop)
		else:
			self.skipTest("buildsuite_hr prices a Salaried worker from the salary structure")
		self._attend(self.ravi, self.sunil)
		doc = self._booking()
		self.assertEqual((doc.daily_wage_total, doc.salaried_total), (800, 600))
		self.assertEqual(self._cost(), 1400)
		self.assertEqual((self._payable(self.sunil), self._due(self.sunil)), (0, 0))
		line = frappe.get_all(
			"GL Entry",
			{"voucher_no": doc.journal_entry, "account": lb.salary_account(self.company)},
			["credit", "project"],
		)
		self.assertEqual([(r.credit, r.project) for r in line], [(600, None)])
		self.assertRaisesRegex(
			frappe.ValidationError, "payroll", self._expense, [(self.sunil, 600)], wages=True
		)

	# --- wages --------------------------------------------------------------
	def test_marked_then_paid_costs_once(self):
		self._attend(self.ravi)
		self._booking()
		self._expense([(self.ravi, 800)], wages=True)
		self.assertEqual(self._cost(), 800)
		self.assertEqual((self._payable(self.ravi), self._due(self.ravi)), (0, 0))

	def test_paid_before_the_booking_costs_once(self):
		self._attend(self.ravi)
		self.assertEqual(self._due(self.ravi), 800)
		self._expense([(self.ravi, 800)], wages=True)
		self.assertEqual((self._cost(), self._due(self.ravi)), (0, 0))
		self._booking()
		self.assertEqual((self._cost(), self._payable(self.ravi)), (800, 0))

	def test_part_paid_and_waiting_for_approval(self):
		self._attend(self.ravi)
		self._booking()
		self._expense([(self.ravi, 300)], wages=True)
		self.assertEqual(self._due(self.ravi), 500)
		self._expense([(self.ravi, 200)], wages=True, submit=False)
		self.assertEqual(self._due(self.ravi), 300)

	def test_cancelling_a_payment_makes_it_owed_again(self):
		self._attend(self.ravi)
		self._booking()
		self._expense([(self.ravi, 800)], wages=True).cancel()
		self.assertEqual((self._cost(), self._due(self.ravi)), (800, 800))

	def test_wages_need_a_worker_and_a_project_that_books_labour(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "ordinary expense", self._expense, [(self.ravi, 1)], self.off, True
		)
		self.assertRaisesRegex(
			frappe.ValidationError, "pick the worker", self._expense, [(None, 1)], wages=True
		)

	def test_wages_through_the_app_keep_the_worker_and_the_type(self):
		self._attend(self.ravi)
		payload = {
			"project": self.on,
			"paid_from": "company",
			"company_account": self.cash,
			"entry_type": "Wages",
			"rows": [{"employee": self.ravi, "amount": 800}],
		}
		name = expense_api.save_expense(frappe.as_json(payload))["name"]
		got = expense_api.get_expense(name)
		self.assertEqual(got["entry_type"], "Wages")
		self.assertEqual(got["rows"][0]["employee"], self.ravi)
		payload.pop("entry_type")  # a form that does not know the type
		expense_api.save_expense(frappe.as_json({**payload, "name": name}))
		self.assertEqual(frappe.db.get_value("Expense Entry", name, "entry_type"), "Wages")

	# --- the same wages entered as an expense ---------------------------------
	def test_wages_as_an_ordinary_expense_are_refused(self):
		for account in (self.wages_account, lb.cost_account(self.company)):
			with self.assertRaisesRegex(frappe.ValidationError, "booked from attendance"):
				self._expense([(account, 800)])

	def test_other_expenses_and_other_projects_are_not_touched(self):
		other = _ensure_account(
			self.company, f"Tea {self._n}", "Expense", "Expense Account", "Direct Expenses"
		)
		self._expense([(other, 50)])
		self._expense([(self.wages_account, 800)], project=self.off)
		self._journal(self.wages_account, project=self.off).insert().submit()
		self.assertEqual((self._cost(), self._cost(self.off)), (50, 900))

	def test_a_journal_entry_and_a_bill_are_refused_too(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "booked from attendance", self._journal(self.wages_account).insert
		)
		self.assertRaisesRegex(frappe.ValidationError, "booked from attendance", self._bill(self.on).insert)
		self._bill(self.off).insert().submit()
		self.assertEqual(self._cost(self.off), 800)
		self._bill(self.on, custom_labour_reason="Hired loaders").insert()

	def test_finance_books_a_casual_worker_with_a_reason(self):
		self._expense([(self.wages_account, 500)], labour_reason="Two casual loaders, not in attendance")
		self.assertEqual(self._cost(), 500)
		self._journal(self.wages_account, custom_labour_reason="Loaders").insert()

	def test_wages_for_work_before_the_start_date_are_an_expense(self):
		project = self._project("OLD", 1, **{lb.START_FIELD: today()})
		self._journal(self.wages_account, project=project, date=add_days(today(), -1)).insert()
		self.assertRaises(frappe.ValidationError, self._journal(self.wages_account, project=project).insert)

	# --- attendance under a booking --------------------------------------------
	def test_booked_attendance_cannot_be_cancelled_until_the_booking_is(self):
		sheet = self._attend(self.ravi)
		self._booking(submit=False)  # a draft holds nothing
		booking = self._booking()
		self.assertRaisesRegex(frappe.ValidationError, booking.name, sheet.cancel)
		register = frappe.get_doc("Labour Attendance Register", {"field_attendance": sheet.name})
		self.assertRaisesRegex(frappe.ValidationError, booking.name, register.cancel)
		booking.cancel()
		frappe.get_doc("Field Attendance", sheet.name).cancel()
		self.assertEqual(lb.unbooked_rows(self.on)[0], [])

	# --- the switch -------------------------------------------------------------
	def test_the_site_setting_is_for_new_projects_and_sub_projects_follow(self):
		self.assertFalse(lb.books_labour(self._project("N1", 0)))
		self.assertTrue(lb.books_labour(self._project("SUB", 0, parent_project=self.on)))
		frappe.db.set_single_value(lb.SETTINGS, lb.SETTINGS_FIELD, 1)
		frappe.clear_document_cache(lb.SETTINGS, lb.SETTINGS)
		self.assertTrue(lb.books_labour(self._project("N2", 0)))
		self.assertFalse(lb.books_labour(self.off))

	def test_turning_it_on_starts_today_and_it_is_locked_once_booked(self):
		out = api.set_project_labour_booking(self.off, 1)
		self.assertEqual((out["on"], getdate(out["start"])), (True, getdate()))
		api.set_project_labour_booking(self.off, 1, str(self.day))
		self._attend(self.ravi, project=self.off)
		self._booking(project=self.off)
		self.assertRaisesRegex(
			frappe.ValidationError, "already booked", api.set_project_labour_booking, self.off, 0
		)

	# --- who ----------------------------------------------------------------------
	def test_finance_books_and_the_rest_do_not(self):
		self._attend(self.ravi)
		for persona, allowed in (("Accountant", True), ("Site Engineer", False), ("Project Manager", False)):
			user = self._make_user(persona)
			frappe.set_user(user)
			try:
				self.assertEqual(bool(frappe.has_permission(lb.BOOKING, "create")), allowed, persona)
				self.assertEqual(bool(frappe.has_permission(lb.BOOKING, "read")), allowed, persona)
				if not allowed:
					self.assertRaises(frappe.PermissionError, api.get_unbooked, self.on)
					self.assertRaises(frappe.PermissionError, api.get_wages_due, self.on)
					# A reason is finance's to give.
					with self.assertRaises(frappe.PermissionError):
						lb.check_labour_accounts([(1, self.wages_account, self.on)], today(), "x")
				else:
					self.assertEqual(api.get_unbooked(self.on)["total"], 800)
					self.assertEqual(api.get_wages_due(self.on)[0].due, 800)
					self.assertEqual(self._booking().total_cost, 800)
			finally:
				frappe.set_user("Administrator")
