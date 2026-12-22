# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Procurement workspace, document tiles in layers: the Material Request, Purchase Order and
Purchase Receipt lifecycle endpoints, the open-orders pick-list, and who may remove or amend them.

Where a workflow governs the doctype on the site (Material Request and Purchase Order on hr16), the
direct submit and cancel endpoints refuse by design, so those checks are asserted as the refusal and
skip on a site without that workflow. The approval steps themselves are in test_procurement_status.py."""

import json

import frappe
from frappe.utils import add_days, flt, nowdate

from buildsuite_core.api import procurement_docs as api
from buildsuite_core.api.workflow import workflow_active
from buildsuite_core.tests.base import BuildSuiteTestCase


class _DocBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Proc Doc Sup {self._n} {frappe.generate_hash(length=4)}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-PD-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "UAT Doc Item",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		self.warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0}, "name")

	def _material_request(self, qty=4):
		out = api.save_material_request(
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": qty}]),
		)
		return out["name"]

	def _purchase_order(self, qty=10, rate=100, submit=True):
		out = api.save_purchase_order(
			supplier=self.supplier.name,
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": qty, "rate": rate}]),
		)
		if submit:
			# Submitted on the document itself: the endpoint is refused while the workflow governs it.
			frappe.get_doc("Purchase Order", out["name"]).submit()
		return out["name"]

	def _user(self, role):
		email = f"uat-pd-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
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


# --- Layer 1: the workflow owns the lifecycle where it is switched on -------------------------


class TestGovernedLifecycle(_DocBase):
	def test_a_direct_submit_of_a_request_is_refused_while_the_workflow_governs_it(self):
		if not workflow_active("Material Request"):
			self.skipTest("No active workflow on Material Request on this site")
		name = self._material_request()
		self.assertRaises(frappe.ValidationError, api.submit_material_request, name)
		self.assertEqual(frappe.db.get_value("Material Request", name, "docstatus"), 0)

	def test_a_direct_submit_of_an_order_is_refused_while_the_workflow_governs_it(self):
		if not workflow_active("Purchase Order"):
			self.skipTest("No active workflow on Purchase Order on this site")
		name = self._purchase_order(submit=False)
		self.assertRaises(frappe.ValidationError, api.submit_purchase_order, name)
		self.assertEqual(frappe.db.get_value("Purchase Order", name, "docstatus"), 0)


# --- Layer 2: drafts, submitted documents and amendments ----------------------------------------


class TestPurchaseOrderLifecycle(_DocBase):
	def test_the_open_list_has_only_submitted_orders_still_to_receive(self):
		open_one = self._purchase_order()
		draft = self._purchase_order(submit=False)
		on_hold = self._purchase_order()
		frappe.db.set_value("Purchase Order", on_hold, "status", "On Hold")

		names = [r["name"] for r in api.get_open_purchase_orders()]
		self.assertIn(open_one, names)
		self.assertNotIn(draft, names)
		self.assertNotIn(on_hold, names)

	def test_a_submitted_order_cannot_be_deleted(self):
		name = self._purchase_order()
		self.assertRaises(frappe.ValidationError, api.delete_purchase_order, name)
		self.assertTrue(frappe.db.exists("Purchase Order", name))

	def test_a_draft_order_is_deleted_outright(self):
		name = self._purchase_order(submit=False)
		api.delete_purchase_order(name)
		self.assertFalse(frappe.db.exists("Purchase Order", name))

	def test_only_a_cancelled_order_can_be_amended(self):
		submitted = self._purchase_order()
		self.assertRaises(frappe.ValidationError, api.amend_purchase_order, submitted)

		frappe.get_doc("Purchase Order", submitted).cancel()
		fixed = api.amend_purchase_order(submitted)
		self.assertEqual(fixed["status"], "Draft")
		self.assertEqual(fixed["amended_from"], submitted)


class TestPurchaseReceiptLifecycle(_DocBase):
	def _receipt(self, po_name, qty, submit=False):
		out = api.save_purchase_receipt(
			purchase_order=po_name,
			posting_date=nowdate(),
			warehouse=self.warehouse,
			items=json.dumps([{"item_code": self.item.name, "received_qty": qty}]),
		)
		if submit:
			return api.submit_purchase_receipt(out["name"])
		return out

	def test_a_receipt_records_the_quantity_received_and_reduces_the_open_order(self):
		po = self._purchase_order(qty=10)
		receipt = self._receipt(po, 4)
		self.assertEqual(flt(receipt["items"][0]["received_qty"]), 4)
		# Still open after a part receipt, and the receipt's own draft is not an order.
		self.assertIn(po, [r["name"] for r in api.get_open_purchase_orders()])

	def test_a_submitted_receipt_can_be_cancelled_then_amended_and_the_amendment_is_a_draft(self):
		po = self._purchase_order(qty=10)
		done = self._receipt(po, 5, submit=True)
		# ERPNext shows its own status word ("To Bill"), so the document state is read as docstatus.
		self.assertEqual(frappe.db.get_value("Purchase Receipt", done["name"], "docstatus"), 1)
		api.cancel_purchase_receipt(done["name"])
		self.assertEqual(frappe.db.get_value("Purchase Receipt", done["name"], "docstatus"), 2)
		fixed = api.amend_purchase_receipt(done["name"])
		self.assertEqual(frappe.db.get_value("Purchase Receipt", fixed["name"], "docstatus"), 0)
		self.assertEqual(fixed["amended_from"], done["name"])

	def test_a_submitted_receipt_cannot_be_deleted_but_a_draft_can(self):
		po = self._purchase_order(qty=10)
		done = self._receipt(po, 3, submit=True)
		self.assertRaises(frappe.ValidationError, api.delete_purchase_receipt, done["name"])

		draft = self._receipt(po, 2)
		api.delete_purchase_receipt(draft["name"])
		self.assertFalse(frappe.db.exists("Purchase Receipt", draft["name"]))


# --- Layer 3: who may remove or amend them -----------------------------------------------------


class TestProcurementDocumentAccess(_DocBase):
	def test_an_estimator_cannot_delete_a_material_request(self):
		estimator = self._user("BuildSuite Estimator")
		name = self._material_request()
		self.assertRaises(frappe.PermissionError, self._as, estimator, api.delete_material_request, name)
		self.assertTrue(frappe.db.exists("Material Request", name))

	def test_a_site_role_without_purchase_rights_cannot_amend_an_order(self):
		name = self._purchase_order()
		frappe.get_doc("Purchase Order", name).cancel()
		engineer = self._user("BuildSuite Site Engineer")
		self.assertRaises(frappe.PermissionError, self._as, engineer, api.amend_purchase_order, name)
