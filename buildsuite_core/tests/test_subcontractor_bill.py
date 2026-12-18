# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Subcontractor Bill → Purchase Invoice generation, both modes, plus payment/cancel.

The bill is the front-end instrument; the PI it generates on submit does the accounting
(payable, retention, taxes) via ERPNext's framework. Taxes are country-agnostic — nothing
here is GST-specific."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import flt

from buildsuite_core.tests.base import BuildSuiteTestCase


class TestSubcontractorBill(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		# The interactively-configured default company (consistent CoA currency), not the
		# arbitrary first company base picks — this site has several part-configured ones.
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name

	# --- builders --------------------------------------------------------
	def _subcontractor(self):
		"""A subcontractor is a native Supplier tagged supplier_type='Subcontractor'."""
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Sub {self._n}",
				"supplier_type": "Subcontractor",
				"supplier_group": "Subcontractor",
				"custom_trade": frappe.db.get_value("Construction Trade", {}, "name"),
			}
		).insert(ignore_permissions=True)

	def _work_order(self, sub, qty=100, rate=85):
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": "2026-07-01",
				"retention_percent": 5,
				"lines": [{"scope": "Tiling", "uom": "Nos", "qty": qty, "rate": rate}],
			}
		).insert(ignore_permissions=True)
		wo.submit()  # a committed (submitted) WO — bills bill against these
		return wo.reload()

	def _certified_mb(self, wo, qty):
		line = wo.lines[0].name
		mb = frappe.get_doc(
			{
				"doctype": "Measurement Book",
				"work_order": wo.name,
				"project": self.project,
				"date": "2026-07-05",
				"entries": [
					{
						"description": "Tiling work",
						"work_order_line": line,
						"quantity": qty,
						"is_deduction": 0,
					}
				],
			}
		).insert(ignore_permissions=True)
		mb.db_set("status", "Certified")
		return mb

	def _direct_bill(self, sub, amount=100000, retention=10, **kw):
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": sub.name,
				"project": self.project,
				"company": self.company,
				"date": "2026-07-20",
				"retention_percent": retention,
				"lines": [{"scope": "Site clearance", "this_period_amount": amount}],
				**kw,
			}
		)
		bill.insert(ignore_permissions=True)
		return bill

	# --- tests -----------------------------------------------------------
	def test_direct_bill_waterfall(self):
		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		self.assertEqual(flt(bill.gross), 100000)
		self.assertEqual(flt(bill.taxable_value), 100000)
		self.assertEqual(flt(bill.retention_amount), 10000)
		self.assertEqual(flt(bill.net_payable), 90000)

	def test_submit_generates_pi_against_the_supplier(self):
		sub = self._subcontractor()  # the subcontractor IS a Supplier
		bill = self._direct_bill(sub, amount=100000, retention=10)
		bill.submit()
		bill.reload()

		self.assertTrue(bill.purchase_invoice)
		self.assertEqual(bill.status, "Submitted")

		pi = frappe.get_doc("Purchase Invoice", bill.purchase_invoice)
		# The PI posts directly against the subcontractor Supplier — no shadow supplier.
		self.assertEqual(pi.supplier, sub.name)
		self.assertEqual(pi.subcontractor_bill, bill.name)
		# Expense recognised at FULL value (100k); retention only reduces the payable.
		self.assertEqual(flt(pi.total), 100000)
		deduct = [t for t in pi.taxes if t.add_deduct_tax == "Deduct"]
		self.assertTrue(any("Retention" in (t.description or "") for t in deduct))
		self.assertAlmostEqual(flt(pi.grand_total), 90000, places=2)

	def _service_item_on(self, stock_uom, units):
		"""Put the service item on `stock_uom` with exactly `units` in its unit table."""
		from buildsuite_core.utils.subcontract_billing import SERVICE_ITEM, ensure_service_item

		ensure_service_item()
		frappe.db.set_value("Item", SERVICE_ITEM, "stock_uom", stock_uom)
		frappe.db.delete("UOM Conversion Detail", {"parenttype": "Item", "parent": SERVICE_ITEM})
		item = frappe.get_doc("Item", SERVICE_ITEM)
		for uom in units:
			item.append("uoms", {"uom": uom, "conversion_factor": 1}).db_insert()
		return SERVICE_ITEM

	def _direct_pi_line(self, amount=25000):
		bill = self._direct_bill(self._subcontractor(), amount=amount, retention=0)
		self.assertEqual((flt(bill.lines[0].this_period_qty), flt(bill.lines[0].rate)), (1, amount))
		bill.submit()
		return frappe.get_doc("Purchase Invoice", bill.reload().purchase_invoice).items[0]

	def test_direct_bill_posts_one_unit_in_the_items_stock_unit(self):
		"""A direct line is a lump sum: it saves as qty 1 at rate = amount and posts in the service
		item's own stock unit. An item still on 'Nos' stays on 'Nos'; a direct bill doesn't move
		it to the fractional subcontract unit, which a site may not even have."""
		item = self._service_item_on("Nos", ["Nos"])
		frappe.db.delete("UOM", {"name": "Subcontract Unit"})

		line = self._direct_pi_line()
		self.assertEqual((line.uom, flt(line.qty), flt(line.rate)), ("Nos", 1, 25000))
		self.assertEqual(frappe.db.get_value("Item", item, "stock_uom"), "Nos")

	def test_direct_bill_lists_a_stock_unit_missing_from_the_items_unit_table(self):
		"""ERPNext refuses the invoice ("UOM ... not found in Item") when the item's stock unit
		isn't in its own unit table. The direct bill adds it there and posts."""
		from buildsuite_core.utils.subcontract_billing import SERVICE_UOM

		item = self._service_item_on(SERVICE_UOM, ["Nos"])

		line = self._direct_pi_line()
		self.assertEqual((line.uom, flt(line.qty)), (SERVICE_UOM, 1))
		units = frappe.get_all("UOM Conversion Detail", filters={"parent": item}, pluck="uom")
		self.assertEqual(sorted(units), sorted(["Nos", SERVICE_UOM]))

	def test_expense_account_flows_to_pi(self):
		from buildsuite_core.utils.subcontract_billing import resolve_accounts

		acct = resolve_accounts(self.company)["expense"]
		bill = self._direct_bill(self._subcontractor(), amount=50000, retention=0, expense_account=acct)
		bill.submit()
		bill.reload()
		pi = frappe.get_doc("Purchase Invoice", bill.purchase_invoice)
		self.assertTrue(all(item.expense_account == acct for item in pi.items))

	def test_direct_bill_requires_a_project(self):
		# The project anchors the accounting company, so a direct bill must have one.
		from frappe.exceptions import MandatoryError

		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": self._subcontractor().name,
				"date": "2026-07-22",
				"retention_percent": 0,
				"lines": [{"scope": "One-off charge", "this_period_amount": 5000}],
			}
		)
		self.assertRaises(MandatoryError, bill.insert, ignore_permissions=True)

	def test_make_payment_entry_creates_draft_against_pi(self):
		from buildsuite_core.api.subcontractor_bill import make_payment_entry

		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		bill.submit()
		bill.reload()
		res = make_payment_entry(bill.name)
		pe = frappe.get_doc("Payment Entry", res["payment_entry"])
		self.assertEqual(pe.docstatus, 0)  # draft — user reviews + submits in Desk
		self.assertTrue(any(r.reference_name == bill.purchase_invoice for r in pe.references))

	def test_tax_account_company_mismatch_rejected(self):
		# A tax-row account from another company must be rejected up front (the PI would post
		# to the wrong company's GL). Consistency validated on the bill, not deep in the PI.
		other = frappe.db.get_value("Company", {"name": ["!=", self.company]}, "name")
		if not other:
			self.skipTest("needs a second company")
		other_acct = frappe.db.get_value(
			"Account", {"company": other, "is_group": 0, "root_type": "Liability"}, "name"
		)
		if not other_acct:
			self.skipTest("no cross-company account available")
		bill = self._direct_bill(self._subcontractor(), amount=1000, retention=0)
		bill.append("taxes", {"charge_type": "On Net Total", "account_head": other_acct, "rate": 5})
		self.assertRaises(frappe.ValidationError, bill.save)

	def test_work_order_company_anchored_to_project(self):
		# A WO always takes its project's company, even if a different one is supplied — so the
		# inconsistency that broke PI posting can't be created in the first place.
		other = frappe.db.get_value("Company", {"name": ["!=", self.company]}, "name")
		if not other:
			self.skipTest("needs a second company")
		wo = frappe.get_doc(
			{
				"doctype": "Subcontractor Work Order",
				"subcontractor": self._subcontractor().name,
				"project": self.project,
				"company": other,  # deliberately wrong
				"date": "2026-07-01",
				"retention_percent": 5,
				"lines": [{"scope": "X", "uom": "Nos", "qty": 1, "rate": 1}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(wo.company, frappe.db.get_value("Project", self.project, "company"))

	def test_bill_company_follows_project_not_work_order(self):
		# A WO whose company has drifted from its project's must not leak that company onto
		# the bill (the PI validates the project against the company). Anchor to the project.
		other = frappe.db.get_value("Company", {"name": ["!=", self.company]}, "name")
		if not other:
			self.skipTest("needs a second company to simulate the drift")
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		# Certify the MB while the WO is still consistent with its project, THEN drift the WO's
		# company (a WO can't actually drift in normal use — it re-anchors on every save; the MB
		# guard blocks measuring a cross-company WO). The drift simulates later corruption the
		# bill must still survive by anchoring to the project.
		self._certified_mb(wo, qty=40)
		frappe.db.set_value("Subcontractor Work Order", wo.name, "company", other)  # drift
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		bill.fetch_lines()
		bill.insert(ignore_permissions=True)
		self.assertEqual(bill.company, frappe.db.get_value("Project", self.project, "company"))

	def test_submit_via_api_with_db_loaded_date(self):
		# Regression: the API submit path reloads the bill from the DB, so `date` is a
		# datetime.date — the PI's get_due_date() is strictly typed str|None and must not trip.
		from buildsuite_core.api.subcontractor_bill import submit_bill

		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		res = submit_bill(bill.name)
		self.assertTrue(res["purchase_invoice"])

	def test_pi_generation_is_idempotent(self):
		bill = self._direct_bill(self._subcontractor())
		bill.submit()
		bill.reload()
		from buildsuite_core.utils.subcontract_billing import generate_purchase_invoice

		again = generate_purchase_invoice(bill)
		self.assertEqual(again, bill.purchase_invoice)

	def test_cancel_cancels_pi(self):
		bill = self._direct_bill(self._subcontractor())
		bill.submit()
		bill.reload()
		pi = bill.purchase_invoice
		bill.cancel()
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi, "docstatus"), 2)

	def test_status_is_stored_on_submit_and_cancel(self):
		"""on_submit / on_cancel run after the document is written, so the status they set must be
		saved there: a cancelled bill was stored as "Submitted"."""
		bill = self._direct_bill(self._subcontractor())
		bill.submit()
		self.assertEqual(frappe.db.get_value("Subcontractor Bill", bill.name, "status"), "Submitted")
		bill.reload()
		bill.cancel()
		self.assertEqual(frappe.db.get_value("Subcontractor Bill", bill.name, "status"), "Cancelled")

	def test_wo_bill_derives_from_measurement_book(self):
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_mb(wo, qty=40)

		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		bill.fetch_lines()
		bill.insert(ignore_permissions=True)
		# 40 measured x 85 = 3400 gross; retention 5% = 170.
		self.assertEqual(flt(bill.gross), 3400)
		self.assertEqual(flt(bill.retention_amount), 170)
		bill.submit()
		self.assertTrue(bill.reload().purchase_invoice)

	def test_previously_billed_rolls_forward(self):
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_mb(wo, qty=40)
		b1 = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		b1.fetch_lines()
		b1.insert(ignore_permissions=True)
		b1.submit()

		# More measured (cumulative 70); RA-2 should bill only the fresh 30.
		self._certified_mb(wo, qty=30)
		b2 = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-25"})
		b2.fetch_lines()
		self.assertEqual(flt(b2.lines[0].previous_qty), 40)
		self.assertEqual(flt(b2.lines[0].this_period_qty), 30)

	def _wo_bill(self, wo):
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo.name, "date": "2026-07-20"})
		bill.fetch_lines()
		return bill.insert(ignore_permissions=True)

	def test_the_same_measured_work_cannot_be_billed_twice(self):
		"""Two drafts raised for the same measured qty (as on a live site): once one is submitted,
		the other's stale 'previously billed' must not let it through."""
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_mb(wo, qty=40)
		b1 = self._wo_bill(wo)
		b2 = self._wo_bill(wo)
		# b2 raised like the old code did: it claims the same 40, previously billed 0
		b2.lines[0].this_period_qty = 40
		b2.lines[0].previous_qty = 0
		b2.lines[0].this_period_amount = 40 * 85
		b2.save(ignore_permissions=True)
		b1.submit()
		with self.assertRaises(frappe.ValidationError):
			b2.reload().submit()
		self.assertEqual(frappe.db.get_value("Subcontractor Bill", b2.name, "docstatus"), 0)

	def test_a_second_draft_leaves_out_what_the_first_claims(self):
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_mb(wo, qty=40)
		b1 = self._wo_bill(wo)
		self.assertEqual(flt(b1.lines[0].this_period_qty), 40)
		b2 = self._wo_bill(wo)
		self.assertEqual(flt(b2.lines[0].this_period_qty), 0)  # b1 already claims the 40
		b1.reload().save(ignore_permissions=True)  # re-saving the older draft keeps its claim
		self.assertEqual(flt(b1.reload().lines[0].this_period_qty), 40)

	def test_a_bill_can_claim_what_is_still_to_bill(self):
		sub = self._subcontractor()
		wo = self._work_order(sub, qty=100, rate=85)
		self._certified_mb(wo, qty=40)
		self._wo_bill(wo).submit()
		self._certified_mb(wo, qty=30)
		b2 = self._wo_bill(wo)
		b2.submit()  # the fresh 30 only
		self.assertEqual(flt(b2.lines[0].previous_qty), 40)
		self.assertEqual(flt(b2.lines[0].this_period_qty), 30)

	def test_record_payment_reduces_outstanding(self):
		from buildsuite_core.api.subcontractor_bill import record_payment

		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		bill.submit()
		bill.reload()
		res = record_payment(bill.name, amount=50000, date="2026-07-21", mode_of_payment="Cash")
		self.assertAlmostEqual(res["payment"]["paid"], 50000, places=2)
		self.assertAlmostEqual(res["payment"]["outstanding"], 40000, places=2)

	def test_advance_adjusted_against_bill_pi(self):
		"""A subcontractor advance links to the bill's generated PI, settles the payable, is
		excluded from cash payments, and unlinks cleanly."""
		from buildsuite_core.api import subcontractor_bill as SC
		from buildsuite_core.api.supplier_bill import record_advance
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		sub = self._subcontractor()
		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(sub, amount=100000, retention=10)  # net payable 90000
		bill.submit()
		bill.reload()

		pe = record_advance(sub.name, amount=40000, date="2026-07-21", pay_from=cash, mode_of_payment="Cash")[
			"payment_entry"
		]
		self.assertEqual(len([a for a in SC.available_advances(bill.name) if a["payment_entry"] == pe]), 1)

		SC.link_advance(bill.name, pe, 30000)
		data = SC.get_bill(bill.name)
		self.assertEqual(len(data["advances"]), 1)
		self.assertAlmostEqual(data["advance_adjusted"], 30000, places=2)
		self.assertAlmostEqual(data["payment"]["paid"], 0, places=2)  # advance is not a cash payment
		self.assertEqual(len(SC.list_payments(bill.name)), 0)
		self.assertAlmostEqual(
			flt(frappe.get_doc("Purchase Invoice", bill.purchase_invoice).outstanding_amount), 60000, places=2
		)

		SC.unlink_advance(bill.name, pe)
		self.assertAlmostEqual(
			flt(frappe.get_doc("Purchase Invoice", bill.purchase_invoice).outstanding_amount), 90000, places=2
		)
		self.assertAlmostEqual(
			flt(frappe.db.get_value("Payment Entry", pe, "unallocated_amount")), 40000, places=2
		)
		self.assertEqual(len(SC.get_bill(bill.name)["advances"]), 0)

	def test_an_accountant_can_unlink_an_advance(self):
		"""Unlink works for a BuildSuite Accountant, not only Administrator: ERPNext's Unreconcile
		Payment is created with elevated rights once the bill's write check has passed."""
		from buildsuite_core.api import subcontractor_bill as SC
		from buildsuite_core.api.supplier_bill import record_advance
		from buildsuite_core.permissions.roles import ACCOUNTANT
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		sub = self._subcontractor()
		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(sub, amount=100000, retention=10)  # net payable 90000
		bill.submit()
		bill.reload()
		pe = record_advance(sub.name, amount=40000, date="2026-07-21", pay_from=cash, mode_of_payment="Cash")[
			"payment_entry"
		]
		SC.link_advance(bill.name, pe, 30000)

		user = f"sb-unlink-{frappe.generate_hash(length=6)}@example.com"
		u = frappe.get_doc(
			{"doctype": "User", "email": user, "first_name": "Accountant", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		u.add_roles(ACCOUNTANT)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(user)
		SC.unlink_advance(bill.name, pe)
		frappe.set_user("Administrator")

		self.assertAlmostEqual(
			flt(frappe.get_doc("Purchase Invoice", bill.purchase_invoice).outstanding_amount), 90000, places=2
		)
		self.assertEqual(len(SC.get_bill(bill.name)["advances"]), 0)

	def test_advance_linking_needs_a_submitted_bill(self):
		"""A draft bill has no Purchase Invoice, so it offers no advances and rejects a link."""
		from buildsuite_core.api import subcontractor_bill as SC
		from buildsuite_core.api.supplier_bill import record_advance
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		sub = self._subcontractor()
		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(sub, amount=50000, retention=0)  # draft — no PI yet
		pe = record_advance(sub.name, amount=10000, date="2026-07-21", pay_from=cash, mode_of_payment="Cash")[
			"payment_entry"
		]
		self.assertEqual(SC.available_advances(bill.name), [])
		self.assertRaises(frappe.ValidationError, SC.link_advance, bill.name, pe, 5000)

	def test_record_payment_uses_paid_from_account(self):
		from buildsuite_core.api.subcontractor_bill import list_pay_accounts, record_payment
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		# list_pay_accounts returns only Bank/Cash accounts for the company.
		accounts = list_pay_accounts(self.company)
		self.assertIn(cash, [a["name"] for a in accounts])
		self.assertTrue(all(a["account_type"] in ("Bank", "Cash") for a in accounts))

		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		bill.submit()
		bill.reload()
		res = record_payment(
			bill.name, amount=25000, date="2026-07-21", mode_of_payment="Cash", paid_from=cash
		)
		pe = frappe.get_doc("Payment Entry", res["payment_entry"])
		self.assertEqual(pe.paid_from, cash)

	def test_amend_a_cancelled_bill(self):
		from buildsuite_core.api.subcontractor_bill import amend_bill, cancel_bill, submit_bill

		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		submit_bill(bill.name)
		cancel_bill(bill.name)  # no payments → cancels
		amended = amend_bill(bill.name)
		self.assertEqual(amended["docstatus"], 0)
		self.assertEqual(amended["amended_from"], bill.name)
		self.assertNotEqual(amended["name"], bill.name)

	def test_cancel_blocked_while_payment_exists(self):
		from buildsuite_core.api.subcontractor_bill import cancel_bill, record_payment, submit_bill
		from buildsuite_core.utils.subcontract_billing import _ensure_account

		cash = _ensure_account(self.company, "Cash", "Asset", "Cash", "Current Assets")
		bill = self._direct_bill(self._subcontractor(), amount=100000, retention=10)
		submit_bill(bill.name)
		record_payment(bill.name, amount=20000, date="2026-07-21", mode_of_payment="Cash", paid_from=cash)
		self.assertRaises(frappe.ValidationError, cancel_bill, bill.name)

	def test_subcontract_actual_by_cost_code(self):
		"""Submitted bill this-period amounts roll up to the BOQ 'Actual' by cost-code group;
		a draft bill does not count."""
		from buildsuite_core.api.subcontract import subcontract_actual_by_cost_code

		sub = self._subcontractor()
		bill = frappe.get_doc(
			{
				"doctype": "Subcontractor Bill",
				"is_direct": 1,
				"subcontractor": sub.name,
				"project": self.project,
				"date": "2026-07-20",
				"retention_percent": 0,
				"lines": [{"scope": "Groundworks", "cost_code_group": "G1", "this_period_amount": 50000}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(subcontract_actual_by_cost_code(self.project).get("G1", 0), 0)  # draft
		bill.submit()
		self.assertAlmostEqual(subcontract_actual_by_cost_code(self.project).get("G1"), 50000, places=2)

	def test_bill_requires_a_submitted_work_order(self):
		# A WO bill can only be raised against a SUBMITTED work order (Phase 2 made WOs submittable).
		from buildsuite_core.api.subcontract import save_work_order

		sub = self._subcontractor()
		wo = save_work_order(
			subcontractor=sub.name,
			project=self.project,
			date="2026-07-20",
			retention_percent=5,
			lines=frappe.as_json([{"scope": "X", "uom": "Nos", "qty": 10, "rate": 100}]),
		)["name"]  # a DRAFT work order
		bill = frappe.get_doc({"doctype": "Subcontractor Bill", "work_order": wo, "date": "2026-07-21"})
		self.assertRaises(frappe.ValidationError, bill.insert, ignore_permissions=True)

	# --- Custom Fields through the bespoke save APIs ---------------------
	def _custom_field(self, doctype, fieldname):
		create_custom_fields({doctype: [{"fieldname": fieldname, "fieldtype": "Data", "label": fieldname}]})

		def drop():
			frappe.delete_doc("Custom Field", f"{doctype}-{fieldname}", force=True)
			frappe.db.commit()  # the schema change must not leak into other tests
			frappe.clear_cache(doctype=doctype)

		self.addCleanup(drop)

	def test_save_bill_carries_an_installed_apps_custom_field(self):
		import json

		from buildsuite_core.api.subcontractor_bill import get_bill, save_bill

		self._custom_field("Subcontractor Bill", "sdk_t_region")
		sub = self._subcontractor()
		out = save_bill(
			json.dumps(
				{
					"is_direct": 1,
					"subcontractor": sub.name,
					"project": self.project,
					"date": "2026-07-20",
					"retention_percent": 5,
					"lines": [{"scope": "Clearing", "amount": 1000}],
					"custom_fields": {"sdk_t_region": "North", "owner": "attacker@example.com", "gross": 1},
				}
			)
		)
		self.assertEqual(out["sdk_t_region"], "North")
		self.assertEqual(get_bill(out["name"])["sdk_t_region"], "North")
		stored = frappe.db.get_value("Subcontractor Bill", out["name"], ["owner", "gross"], as_dict=True)
		self.assertNotEqual(stored.owner, "attacker@example.com")
		self.assertNotEqual(flt(stored.gross), 1)

	def test_save_work_order_carries_an_installed_apps_custom_field(self):
		import json

		from buildsuite_core.api.subcontract import get_work_order, save_work_order

		self._custom_field("Subcontractor Work Order", "sdk_t_region")
		out = save_work_order(
			subcontractor=self._subcontractor().name,
			project=self.project,
			date="2026-07-20",
			lines=json.dumps([{"scope": "Earthwork", "qty": 10, "rate": 100}]),
			custom_fields=json.dumps({"sdk_t_region": "South", "docstatus": 1}),
		)
		self.assertEqual(out["sdk_t_region"], "South")
		self.assertEqual(get_work_order(out["name"])["sdk_t_region"], "South")
		self.assertEqual(frappe.db.get_value("Subcontractor Work Order", out["name"], "docstatus"), 0)
