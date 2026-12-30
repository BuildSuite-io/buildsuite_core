# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Material cost booked on the supplier's bill (utils.expense_booking):

- the site setting is the default for new projects only; changing a running project books what no bill
  will book any more, and nothing twice;
- a bill books the cost whether or not its material was received first, once, and cancelling undoes it;
- consumption by hand is refused on such a project, and unchanged on every other;
- material already booked moves to another project with its cost, back to a company store, or back to
  the supplier, and never more than is there."""

import frappe
from frappe.utils import flt, nowdate

from buildsuite_core.api import expense_booking as mode_api
from buildsuite_core.api import stock_entry as stock_api
from buildsuite_core.api import supplier_bill as bill_api
from buildsuite_core.api.boq_actuals import _actual_entries
from buildsuite_core.api.material_consumption import (
	get_site_stock,
	save_material_consumption,
	submit_material_consumption,
)
from buildsuite_core.api.procurement_report import consumption_by_cost_code, site_stock
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils import expense_booking as eb
from buildsuite_core.utils.consumption_account import ensure_account
from buildsuite_core.utils.stock_entry import get_warehouse_from_project

CODE_A = {"type": "item", "group_code": "D", "item_code": "D.02", "label": "D.02 Plaster"}
CODE_B = {"type": "group", "group_code": "B", "item_code": None, "label": "B Structure"}


class TestExpenseBooking(_PersonaBase):
	def setUp(self):
		super().setUp()
		if not frappe.get_cached_value("Company", self.company, "enable_perpetual_inventory"):
			self.skipTest("the company does not post stock to the ledger")
		self.addCleanup(frappe.clear_document_cache, eb.SETTINGS, eb.SETTINGS)
		self.a = self._project("A", eb.ON_INVOICE)
		self.b = self._project("B", eb.ON_INVOICE)
		self.c = self._project("C", eb.ON_CONSUMPTION)
		self.store_a, self.store_b, self.store_c = (
			get_warehouse_from_project(p) for p in (self.a, self.b, self.c)
		)
		self.item = self._item("Cement")
		self.supplier = (
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": f"EB Supplier {self._n}",
					"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.account = ensure_account(self.company)

	# --- builders ---------------------------------------------------------------------------------
	def _project(self, tag, mode=None):
		doc = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"EB {tag} {self._n}",
				"custom_project_id": f"EB-{tag}-{self._n}",
				"project_status": "Ongoing",
				"company": self.company,
				eb.PROJECT_FIELD: mode,
			}
		)
		return doc.insert(ignore_permissions=True).name

	def _sub_project(self, tag, parent):
		frappe.db.set_value("Project", parent, "is_group", 1)
		return (
			frappe.get_doc(
				{
					"doctype": "Project",
					"project_name": f"EB {tag} {self._n}",
					"custom_project_id": f"EB-{tag}-{self._n}",
					"parent_project": parent,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _item(self, name, stock=1):
		return (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"EB-{name}-{self._n}",
					"item_name": f"{name} {self._n}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": stock,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _order(self, project, qty, rate, code=None):
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"project": project,
				"transaction_date": nowdate(),
				"schedule_date": nowdate(),
				"items": [
					{
						"item_code": self.item,
						"qty": qty,
						"rate": rate,
						"warehouse": get_warehouse_from_project(project),
						"project": project,
						"schedule_date": nowdate(),
						"custom_cost_code_type": (code or {}).get("type", "").title(),
						"custom_cost_code_group": (code or {}).get("group_code"),
						"custom_cost_code_item": (code or {}).get("item_code"),
						"custom_cost_code_label": (code or {}).get("label"),
					}
				],
			}
		)
		po.insert(ignore_permissions=True)
		po.submit()
		return po

	def _receive(self, po, qty):
		try:
			from erpnext.buying.doctype.purchase_order.mapper import make_purchase_receipt
		except ImportError:
			from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		pr = make_purchase_receipt(po.name)
		pr.items[0].qty = pr.items[0].received_qty = qty
		pr.insert(ignore_permissions=True)
		pr.submit()
		return pr

	def _bill(self, project, qty, rate, po=None, item=None, submit=True):
		line = {"item_code": item or self.item, "qty": qty, "rate": rate, "uom": "Nos"}
		if po:
			line.update(purchase_order=po.name, po_detail=po.items[0].name)
		name = bill_api.save_bill(
			frappe.as_json({"supplier": self.supplier, "project": project, "items": [line]})
		)["name"]
		if submit:
			bill_api.submit_bill(name)
		return name

	def _transfer(self, source, target, qty, booked=True, code=None, submit=True):
		name = stock_api.save_stock_entry(
			purpose="Material Transfer",
			from_warehouse=source,
			to_warehouse=target,
			items=frappe.as_json([{"item_code": self.item, "qty": qty}]),
			move_booked=booked,
			cost_code=frappe.as_json(code) if code else None,
		)["name"]
		if submit:
			stock_api.submit_stock_entry(name)
		return name

	# --- readers ----------------------------------------------------------------------------------
	def _cost(self, project):
		"""Net on the project's expense accounts in the ledger."""
		expense = frappe.get_all("Account", {"company": self.company, "root_type": "Expense"}, pluck="name")
		rows = frappe.get_all(
			"GL Entry",
			filters={"project": project, "is_cancelled": 0, "account": ["in", expense]},
			fields=["debit", "credit"],
		)
		return flt(sum(r.debit - r.credit for r in rows), 2)

	def _on_hand(self, warehouse):
		return flt(frappe.db.get_value("Bin", {"item_code": self.item, "warehouse": warehouse}, "actual_qty"))

	def _actual(self, project):
		return flt(sum(e["amount"] for e in _actual_entries(project)), 2)

	def _erpnext_cost(self, project):
		doc = frappe.get_doc("Project", project)
		doc.set_consumed_material_cost()
		return flt(doc.total_consumed_material_cost, 2)

	def _booked(self, warehouse):
		return {r["item_code"]: r["available"] for r in stock_api.get_warehouse_stock(warehouse, True)}

	# --- the mode ---------------------------------------------------------------------------------
	def test_the_setting_is_the_default_for_new_projects_only(self):
		settings = frappe.get_single(eb.SETTINGS)
		settings.project_expense_booking = eb.ON_INVOICE
		settings.save()
		self.assertEqual(eb.project_mode(self._project("D")), eb.ON_INVOICE)
		self.assertEqual(eb.project_mode(self.c), eb.ON_CONSUMPTION)
		# A copy, and a sub-project under a project that books on consumption, are new projects too.
		copy = frappe.copy_doc(frappe.get_doc("Project", self.c), ignore_no_copy=False)
		copy.project_name, copy.custom_project_id = f"EB copy {self._n}", f"EB-copy-{self._n}"
		copy.insert()
		self.assertEqual(eb.project_mode(copy.name), eb.ON_INVOICE)
		self.assertEqual(eb.project_mode(self._sub_project("S1", self.c)), eb.ON_INVOICE)
		settings.project_expense_booking = eb.ON_CONSUMPTION
		settings.save()
		self.assertEqual(eb.project_mode(self._project("E")), eb.ON_CONSUMPTION)
		self.assertEqual(eb.project_mode(self._sub_project("S2", self.a)), eb.ON_INVOICE)
		frappe.db.set_value("Project", self.c, eb.PROJECT_FIELD, None)
		self.assertEqual(eb.project_mode(self.c), eb.ON_CONSUMPTION)

	# --- changing a running project ------------------------------------------------------------------
	def test_changing_to_the_bill_books_what_is_billed_and_leaves_the_rest_for_its_bill(self):
		po = self._order(self.c, 100, 10)
		self._receive(po, 100)
		self._bill(self.c, 60, 10, po)
		used = save_material_consumption(
			project=self.c, items=frappe.as_json([{"item_code": self.item, "qty": 20}])
		)["name"]
		submit_material_consumption(used)
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (200, 80))

		info = mode_api.get_project_expense_booking(self.c)
		self.assertEqual([r["qty"] for r in info["to_book"]], [40])  # 80 there, 40 not yet billed
		self.assertEqual(info["to_book_value"], 400)
		mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (600, 40))
		self._bill(self.c, 40, 10, po)
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (1000, 0))
		# Nothing was booked twice, and what was booked at the change can move.
		self.assertEqual(self._erpnext_cost(self.c), 1000)
		self.assertEqual(self._booked(self.store_c), {self.item: 80})
		self._transfer(self.store_c, self.store_b, 50)
		self.assertEqual((self._cost(self.c), self._cost(self.b)), (500, 500))

	def test_material_used_by_hand_before_the_change_is_not_booked_again_by_its_bill(self):
		po = self._order(self.c, 10, 10)
		self._receive(po, 10)
		used = save_material_consumption(
			project=self.c, items=frappe.as_json([{"item_code": self.item, "qty": 7}])
		)["name"]
		submit_material_consumption(used)
		mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (70, 3))
		self._bill(self.c, 10, 10, po)
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (100, 0))

	def test_a_project_billed_ahead_of_its_material_is_not_changed_yet(self):
		po = self._order(self.c, 10, 10)
		self._bill(self.c, 10, 10, po)
		self.assertEqual(mode_api.get_project_expense_booking(self.c)["blocked_by"], [po.name])
		with self.assertRaisesRegex(frappe.ValidationError, po.name):
			mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		self._receive(po, 10)
		mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		self.assertEqual(self._cost(self.c), 100)

	def test_changing_to_consumption_keeps_what_is_booked(self):
		from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

		bill = self._bill(self.a, 10, 5)
		po = self._order(self.a, 10, 5)
		self._receive(po, 10)
		mode_api.set_project_expense_booking(self.a, eb.ON_CONSUMPTION)
		self.assertEqual((self._cost(self.a), self._on_hand(self.store_a)), (50, 10))
		self._bill(self.a, 10, 5, po)
		self.assertEqual((self._cost(self.a), self._on_hand(self.store_a)), (50, 10))
		used = save_material_consumption(
			project=self.a, items=frappe.as_json([{"item_code": self.item, "qty": 10}])
		)["name"]
		submit_material_consumption(used)
		self.assertEqual((self._cost(self.a), self._on_hand(self.store_a)), (100, 0))
		# The earlier bill's material still moves with its cost, and can still be returned.
		self._transfer(self.store_a, self.store_b, 4)
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (80, 20))
		note = make_debit_note(bill)
		note.items[0].qty = note.items[0].received_qty = -6
		note.insert(ignore_permissions=True)
		note.submit()
		self.assertEqual((self._cost(self.a), self._on_hand(self.store_a)), (50, 0))

	def test_a_change_made_by_mistake_can_be_undone(self):
		self._receive(po := self._order(self.c, 10, 5), 10)
		self._bill(self.c, 10, 5, po)
		mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		doc = frappe.get_doc("Stock Entry", {"project": self.c, "custom_booked_at_switch": 1})
		self.assertRaisesRegex(frappe.ValidationError, "Change the project back", doc.cancel)
		mode_api.set_project_expense_booking(self.c, eb.ON_CONSUMPTION)
		frappe.get_doc("Stock Entry", doc.name).cancel()
		self.assertEqual((self._cost(self.c), self._on_hand(self.store_c)), (0, 10))

	def test_only_an_admin_or_the_projects_pm_changes_it(self):
		pm, other = self._make_user("Project Manager"), self._make_user("Project Manager")
		doc = frappe.get_doc("Project", self.c)
		doc.project_manager = pm
		doc.append("users", {"user": pm, "welcome_email_sent": 1})
		doc.append("users", {"user": other, "welcome_email_sent": 1})
		doc.save()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(other)
		self.assertFalse(mode_api.get_project_expense_booking(self.c)["can_change"])
		self.assertRaises(frappe.PermissionError, mode_api.set_project_expense_booking, self.c, eb.ON_INVOICE)
		frappe.set_user(pm)
		self.assertTrue(mode_api.get_project_expense_booking(self.c)["can_change"])
		mode_api.set_project_expense_booking(self.c, eb.ON_INVOICE)
		self.assertEqual(eb.project_mode(self.c), eb.ON_INVOICE)

	# --- the bill ---------------------------------------------------------------------------------
	def test_a_bill_without_a_receipt_books_the_cost(self):
		bill = self._bill(self.a, 100, 400)
		self.assertEqual(self._cost(self.a), 40000)
		self.assertEqual(self._erpnext_cost(self.a), 40000)
		self.assertEqual(self._on_hand(self.store_a), 0)
		debits = frappe.get_all(
			"GL Entry",
			filters={"project": self.a, "is_cancelled": 0, "debit": [">", 0], "account": self.account},
			pluck="debit",
		)
		self.assertEqual(debits, [40000])
		row = next(r for r in site_stock(self.a) if self._n in r["item"])
		self.assertEqual((row["received"], row["consumed"], row["available"]), (100, 100, 0))

		bill_api.cancel_bill(bill)
		self.assertEqual(self._cost(self.a), 0)
		self.assertEqual(self._erpnext_cost(self.a), 0)
		self.assertEqual(self._on_hand(self.store_a), 0)

	def test_a_received_order_is_booked_when_billed_and_only_the_billed_part(self):
		po = self._order(self.a, 100, 400, CODE_A)
		self._receive(po, 100)
		self.assertEqual(self._cost(self.a), 0)
		self.assertEqual(self._on_hand(self.store_a), 100)
		self._bill(self.a, 60, 400, po)
		self.assertEqual(self._cost(self.a), 24000)
		self.assertEqual(self._on_hand(self.store_a), 40)
		# The order line's cost code reaches the BOQ actual.
		entries = _actual_entries(self.a)
		self.assertEqual([(e["item_code"], flt(e["amount"])) for e in entries], [("D.02", 24000)])
		self._bill(self.a, 40, 400, po)
		self.assertEqual(self._cost(self.a), 40000)
		self.assertEqual(self._on_hand(self.store_a), 0)

	def test_a_part_received_order_cannot_be_billed_beyond_what_came(self):
		po = self._order(self.a, 100, 400)
		self._receive(po, 60)
		bill = self._bill(self.a, 100, 400, po, submit=False)
		self.assertRaisesRegex(frappe.ValidationError, "only 60", bill_api.submit_bill, bill)

	def test_an_order_billed_before_it_is_received_is_received_by_the_bill(self):
		po = self._order(self.a, 10, 5, CODE_A)
		self._bill(self.a, 10, 5, po)
		self.assertEqual(self._cost(self.a), 50)
		self.assertEqual(flt(frappe.db.get_value("Purchase Order", po.name, "per_received")), 100)

	def test_services_and_other_projects_are_untouched(self):
		service = self._item("Hire", stock=0)
		bill = self._bill(self.a, 1, 500, item=service)
		self.assertFalse(frappe.db.exists("Stock Entry", {"custom_source_bill": bill}))
		self.assertEqual(self._cost(self.a), 500)
		bill = self._bill(self.c, 10, 5)
		self.assertFalse(frappe.db.get_value("Purchase Invoice", bill, "update_stock"))
		self.assertFalse(frappe.db.exists("Stock Entry", {"custom_source_bill": bill}))

	def test_a_debit_note_takes_the_returned_part_off_the_cost(self):
		from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import make_debit_note

		bill = self._bill(self.a, 100, 400)
		note = make_debit_note(bill)
		note.items[0].qty = note.items[0].received_qty = -25
		note.insert(ignore_permissions=True)
		note.submit()
		self.assertEqual(self._cost(self.a), 30000)
		self.assertEqual(self._erpnext_cost(self.a), 30000)
		self.assertEqual(self._on_hand(self.store_a), 0)
		self.assertEqual(self._booked(self.store_a), {self.item: 75})
		note.reload()
		note.cancel()
		self.assertEqual(self._cost(self.a), 40000)
		self.assertEqual(self._on_hand(self.store_a), 0)

	# --- consumption by hand ------------------------------------------------------------------------
	def test_consumption_by_hand_is_refused_only_on_such_a_project(self):
		self.assertTrue(get_site_stock(self.a)["books_on_invoice"])
		items = frappe.as_json([{"item_code": self.item, "qty": 1}])
		with self.assertRaisesRegex(frappe.ValidationError, "not issued by hand"):
			save_material_consumption(project=self.a, items=items)
		self.assertFalse(get_site_stock(self.c)["books_on_invoice"])
		self._receive(self._order(self.c, 5, 10), 5)
		save_material_consumption(project=self.c, items=items)

	def test_an_entry_a_bill_made_is_not_cancelled_alone(self):
		bill = self._bill(self.a, 1, 10)
		doc = frappe.get_doc("Stock Entry", {"custom_source_bill": bill})
		self.assertRaisesRegex(frappe.ValidationError, bill, doc.cancel)

	# --- moving booked material ---------------------------------------------------------------------
	def test_booked_material_moves_with_its_cost(self):
		po = self._order(self.a, 100, 400, CODE_A)
		bill = self._bill(self.a, 100, 400, po)
		self.assertEqual(self._booked(self.store_a), {self.item: 100})
		move = self._transfer(self.store_a, self.store_b, 30, code=CODE_B)
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (28000, 12000))
		self.assertEqual((self._erpnext_cost(self.a), self._erpnext_cost(self.b)), (28000, 12000))
		self.assertEqual((self._actual(self.a), self._actual(self.b)), (28000, 12000))
		self.assertEqual((self._on_hand(self.store_a), self._on_hand(self.store_b)), (0, 0))
		self.assertEqual(self._booked(self.store_a), {self.item: 70})
		self.assertEqual(self._booked(self.store_b), {self.item: 30})
		self.assertEqual(sum(r["qty"] for r in consumption_by_cost_code(self.a)), 70)

		# The bill can't go while its material is elsewhere; nor the move once it moved on.
		with self.assertRaisesRegex(frappe.ValidationError, move):
			bill_api.cancel_bill(bill)
		onward = self._transfer(self.store_b, self.store_a, 10, code=CODE_A)
		with self.assertRaisesRegex(frappe.ValidationError, onward):
			stock_api.cancel_stock_entry(move)
		stock_api.cancel_stock_entry(onward)

		stock_api.cancel_stock_entry(move)
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (40000, 0))
		self.assertEqual(self._booked(self.store_a), {self.item: 100})
		bill_api.cancel_bill(bill)
		self.assertEqual(self._cost(self.a), 0)

	def test_a_draft_move_changes_nothing_and_too_much_is_refused(self):
		self._bill(self.a, 10, 5)
		draft = self._transfer(self.store_a, self.store_b, 11, submit=False)
		self.assertEqual(self._cost(self.a), 50)
		with self.assertRaisesRegex(frappe.ValidationError, "Only 10"):
			stock_api.submit_stock_entry(draft)

	def test_moved_to_a_project_that_books_on_consumption_it_is_stock_again(self):
		self._bill(self.a, 10, 5)
		self._transfer(self.store_a, self.store_c, 4)
		self.assertEqual((self._cost(self.a), self._cost(self.c)), (30, 0))
		self.assertEqual(self._on_hand(self.store_c), 4)

	def test_back_to_a_company_warehouse_and_out_again(self):
		central = (
			frappe.get_doc(
				{"doctype": "Warehouse", "warehouse_name": f"Central {self._n}", "company": self.company}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self._bill(self.a, 10, 5)
		self._transfer(self.store_a, central, 4)
		self.assertEqual((self._cost(self.a), self._on_hand(central)), (30, 4))
		# From a company store it is booked on arrival: no bill will follow.
		self._transfer(central, self.store_b, 4, booked=False)
		self.assertEqual((self._cost(self.b), self._on_hand(self.store_b)), (20, 0))

	def test_material_moved_before_its_bill_is_charged_where_it_went(self):
		po = self._order(self.a, 10, 5, CODE_A)
		self._receive(po, 10)
		self._transfer(self.store_a, self.store_b, 4, booked=False, code=CODE_B)
		self.assertEqual((self._cost(self.b), self._on_hand(self.store_b)), (0, 4))
		bill = self._bill(self.a, 10, 5, po)
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (30, 20))
		self.assertEqual((self._actual(self.a), self._actual(self.b)), (30, 20))
		self.assertEqual((self._on_hand(self.store_a), self._on_hand(self.store_b)), (0, 0))
		bill_api.cancel_bill(bill)
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (0, 0))
		self.assertEqual((self._on_hand(self.store_a), self._on_hand(self.store_b)), (6, 4))

	def test_material_moved_before_its_bill_to_a_consumption_project_is_its_stock(self):
		po = self._order(self.a, 10, 5)
		self._receive(po, 10)
		self._transfer(self.store_a, self.store_c, 4, booked=False)
		self._bill(self.a, 10, 5, po)
		self.assertEqual((self._cost(self.a), self._cost(self.c)), (30, 0))
		self.assertEqual(self._on_hand(self.store_c), 4)

	def test_only_such_a_project_has_booked_material_to_move(self):
		self.assertEqual(self._booked(self.store_c), {})
		with self.assertRaises(frappe.ValidationError):
			self._transfer(self.store_c, self.store_b, 1)

	def test_each_delivery_moves_at_its_own_price_latest_first(self):
		self._bill(self.a, 10, 400)
		self._bill(self.a, 10, 450)
		self._transfer(self.store_a, self.store_b, 15)
		self.assertEqual(self._cost(self.b), 10 * 450 + 5 * 400)
		self.assertEqual(self._cost(self.a), 5 * 400)

	# --- as the people who do it ----------------------------------------------------------------------
	def test_the_accountant_bills_and_the_store_keeper_moves(self):
		bill = self._bill(self.a, 10, 5, submit=False)
		frappe.set_user(self._make_user("Accountant"))
		self.addCleanup(frappe.set_user, "Administrator")
		bill_api.submit_bill(bill)
		frappe.set_user(self._make_user("Store Keeper"))
		self._transfer(self.store_a, self.store_b, 4)
		frappe.set_user("Administrator")
		self.assertEqual((self._cost(self.a), self._cost(self.b)), (30, 20))

	def test_a_site_engineer_cannot_move_it(self):
		frappe.set_user(self._make_user("Site Engineer"))
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertRaises(frappe.PermissionError, stock_api.get_warehouse_stock, self.store_a, True)
