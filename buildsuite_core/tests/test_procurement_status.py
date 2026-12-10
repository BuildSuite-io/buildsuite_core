# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Procurement status changes, through ERPNext's own endpoints, as the personas who use them:

- a Material Request is stopped and resumed by someone who may write it (Procurement Officer); a
  persona who may only read it (Store Keeper) is offered neither and is refused; a stopped request
  can't be ordered from;
- a Purchase Order is put on hold (the reason is required and kept as ERPNext's "Reason for hold"
  timeline comment, shown back on the order), resumed, closed and re-opened by the Procurement
  Officer; a read-only persona (PM) is offered none of it and is refused;
- a Material Request can't be saved or submitted for a Completed project, while a draft on an active
  project saves, and a request submitted before its project was completed can still be cancelled;
- the Material Request list's items summary answers only the requests asked for, with each one's
  line count and first item."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.procurement_docs import (
	get_material_request,
	get_mr_for_po,
	get_purchase_order,
	material_request_items_summary,
	save_material_request,
	set_material_request_status,
	set_purchase_order_status,
)
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class _ProcurementData(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.project = self._make_project(company=self.company)
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		self.cement = self._item("Cement")
		self.sand = self._item("Sand")

	def _make_project(self, status="Ongoing", parent=None, company=None):
		# Each project of a test needs its own name.
		self._n = frappe.generate_hash(length=6)
		return super()._make_project(status=status, parent=parent, company=company)

	def _item(self, label):
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-PS-{label}-{self._n}",
				"item_name": f"UAT {label} {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)

	def _mr(self, items=None, project=None, submit=True):
		due = add_days(nowdate(), 7)
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": self.company,
				"project": project or self.project.name,
				"schedule_date": due,
				"items": [
					{"item_code": it.name, "qty": 5, "schedule_date": due, "warehouse": self.warehouse}
					for it in (items or [self.cement])
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			mr.submit()
		return mr


class TestMaterialRequestStopResume(_ProcurementData):
	def test_procurement_officer_stops_and_resumes(self):
		mr = self._mr()
		officer = self._make_user("Procurement Officer")
		frappe.set_user(officer)

		before = get_material_request(mr.name)
		self.assertTrue(before["can_stop"])
		self.assertFalse(before["can_resume"])

		stopped = set_material_request_status(mr.name, "Stop")
		self.assertEqual(stopped["status"], "Stopped")
		self.assertFalse(stopped["can_stop"])
		self.assertTrue(stopped["can_resume"])
		self.assertNotIn("create_po", stopped["actions"])
		self.assertEqual(stopped["stopped_by"], officer)
		with self.assertRaises(frappe.ValidationError):
			get_mr_for_po(mr.name)  # nothing is ordered from a stopped request
		with self.assertRaises(frappe.ValidationError):
			set_material_request_status(mr.name, "Stop")  # already stopped

		resumed = set_material_request_status(mr.name, "Resume")
		self.assertEqual(resumed["status"], "Pending")
		self.assertTrue(resumed["can_stop"])
		self.assertIn("create_po", resumed["actions"])

	def test_read_only_persona_is_offered_nothing_and_refused(self):
		mr = self._mr()
		keeper = self._make_user("Store Keeper")
		frappe.set_user(keeper)

		out = get_material_request(mr.name)
		self.assertFalse(out["can_stop"])
		self.assertFalse(out["can_resume"])
		with self.assertRaises(frappe.PermissionError):
			set_material_request_status(mr.name, "Stop")
		frappe.set_user("Administrator")
		self.assertNotEqual(frappe.db.get_value("Material Request", mr.name, "status"), "Stopped")

	def test_a_draft_is_not_stopped(self):
		mr = self._mr(submit=False)
		self.assertFalse(get_material_request(mr.name)["can_stop"])
		with self.assertRaises(frappe.ValidationError):
			set_material_request_status(mr.name, "Stop")


class TestPurchaseOrderStatus(_ProcurementData):
	def setUp(self):
		super().setUp()
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Status Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)

	def _po(self):
		due = add_days(nowdate(), 7)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": self.project.name,
				"schedule_date": due,
				"items": [
					{
						"item_code": self.cement.name,
						"qty": 10,
						"rate": 100,
						"schedule_date": due,
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		po.submit()
		return po

	def test_hold_keeps_the_reason_and_resume_reopens_the_order(self):
		po = self._po()
		officer = self._make_user("Procurement Officer")
		frappe.set_user(officer)

		out = get_purchase_order(po.name)
		self.assertTrue(out["can_hold"])
		self.assertTrue(out["can_close"])
		self.assertFalse(out["can_resume"])
		with self.assertRaises(frappe.ValidationError):
			set_purchase_order_status(po.name, "Hold", reason="  ")  # a reason is required

		held = set_purchase_order_status(po.name, "Hold", reason="Supplier failed <b>QA</b>")
		self.assertEqual(held["status"], "On Hold")
		self.assertEqual(held["hold_reason"], "Supplier failed <b>QA</b>")
		self.assertEqual(held["held_by"], officer)
		self.assertTrue(held["can_resume"])
		self.assertFalse(held["can_hold"])
		self.assertNotIn("create_receipt", held["actions"])
		comment = frappe.get_all(
			"Comment",
			filters={
				"reference_doctype": "Purchase Order",
				"reference_name": po.name,
				"comment_type": "Comment",
			},
			pluck="content",
		)
		self.assertTrue(any(c.startswith("Reason for hold: ") for c in comment))

		resumed = set_purchase_order_status(po.name, "Resume")
		self.assertEqual(resumed["status"], "To Receive and Bill")
		self.assertIsNone(resumed["hold_reason"])
		self.assertIn("create_receipt", resumed["actions"])

	def test_close_and_reopen(self):
		po = self._po()
		frappe.set_user(self._make_user("Procurement Officer"))

		closed = set_purchase_order_status(po.name, "Close")
		self.assertEqual(closed["status"], "Closed")
		self.assertTrue(closed["can_reopen"])
		self.assertFalse(closed["can_hold"])
		self.assertFalse(closed["can_close"])
		self.assertNotIn("create_receipt", closed["actions"])
		with self.assertRaises(frappe.ValidationError):
			set_purchase_order_status(po.name, "Hold", reason="late")  # a closed order isn't held

		reopened = set_purchase_order_status(po.name, "Re-open")
		self.assertEqual(reopened["status"], "To Receive and Bill")
		self.assertFalse(reopened["can_reopen"])

	def test_held_order_can_be_closed(self):
		po = self._po()
		frappe.set_user(self._make_user("Procurement Officer"))
		set_purchase_order_status(po.name, "Hold", reason="Quality check")
		self.assertEqual(set_purchase_order_status(po.name, "Close")["status"], "Closed")

	def test_read_only_persona_is_offered_nothing_and_refused(self):
		po = self._po()
		frappe.set_user(self._make_user("Project Manager"))
		out = get_purchase_order(po.name)
		for flag in ("can_hold", "can_resume", "can_close", "can_reopen"):
			self.assertFalse(out[flag], flag)
		for action in ("Hold", "Close"):
			with self.assertRaises(frappe.PermissionError):
				set_purchase_order_status(po.name, action, reason="no")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Purchase Order", po.name, "status"), "To Receive and Bill")


class TestMaterialRequestOnClosedProject(_ProcurementData):
	def _save(self, project):
		return save_material_request(
			project=project,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json([{"item_code": self.cement.name, "qty": 5}]),
		)

	def test_completed_project_is_refused(self):
		done = self._make_project(status="Completed", company=self.company)
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save(done.name)
		self.assertIn("completed", str(ctx.exception))
		with self.assertRaises(frappe.ValidationError):
			self._mr(project=done.name, submit=False)  # the desk path too

	def test_a_line_on_a_completed_project_is_refused(self):
		done = self._make_project(status="Completed", company=self.company)
		mr = self._mr(submit=False)
		mr.append(
			"items",
			{
				"item_code": self.sand.name,
				"qty": 1,
				"schedule_date": add_days(nowdate(), 7),
				"warehouse": self.warehouse,
				"project": done.name,
			},
		)
		with self.assertRaises(frappe.ValidationError):
			mr.save(ignore_permissions=True)

	def test_draft_on_an_active_project_saves(self):
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		out = self._save(self.project.name)
		self.assertEqual(out["state"], "Draft")

	def test_submitted_request_is_cancelled_after_the_project_completes(self):
		mr = self._mr()
		project = frappe.get_doc("Project", self.project.name)
		project.project_status = "Completed"
		project.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Project", project.name, "project_status"), "Completed")

		mr.reload()
		mr.cancel()
		self.assertEqual(mr.docstatus, 2)

	def test_a_draft_is_not_submitted_once_the_project_completes(self):
		mr = self._mr(submit=False)
		frappe.db.set_value("Project", self.project.name, "project_status", "Completed")
		mr.reload()
		with self.assertRaises(frappe.ValidationError):
			mr.submit()


class TestMaterialRequestItemsSummary(_ProcurementData):
	def test_counts_and_first_item_for_the_names_asked_only(self):
		two = self._mr(items=[self.cement, self.sand], submit=False)
		one = self._mr(items=[self.sand], submit=False)
		other = self._mr(submit=False)

		out = material_request_items_summary(frappe.as_json([two.name, one.name, "MR-NOPE"]))

		self.assertEqual(set(out), {two.name, one.name})
		self.assertNotIn(other.name, out)
		self.assertEqual(out[two.name], {"count": 2, "first_item": self.cement.item_name})
		self.assertEqual(out[one.name], {"count": 1, "first_item": self.sand.item_name})
		self.assertEqual(material_request_items_summary(None), {})

	def test_a_persona_who_may_not_read_requests_is_refused(self):
		mr = self._mr(submit=False)
		frappe.set_user(self._make_user("Estimator"))
		with self.assertRaises(frappe.PermissionError):
			material_request_items_summary([mr.name])
