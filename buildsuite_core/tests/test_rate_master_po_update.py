# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Tests for updating Construction Rate Masters from a submitted Purchase Order
(api/rate_master.update_rates_from_po + get_po_rate_updates): the endpoint only accepts a real,
submitted, readable PO, Rate Masters linked to that PO's items, and the PO line's own rate."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import rate_master as rm_api
from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.project import _ensure_team_member


class TestRateMasterUpdateFromPo(BuildSuiteTestCase):
	def _make_persona_user(self, persona, prefix):
		email = f"{prefix}-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": prefix.upper(),
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		return email

	def _supplier(self):
		return frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)

	def _item(self, rate_master=None):
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-ITEM-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "UAT Stock Item",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"custom_rate_master": rate_master,
			}
		).insert(ignore_permissions=True)

	def _po(self, lines, submit=True):
		"""A PO with [(item_code, rate), ...] lines, submitted unless submit=False."""
		due = add_days(nowdate(), 7)
		wh = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self._supplier().name,
				"company": self.company,
				"project": self._make_project(company=self.company).name,
				"schedule_date": due,
				"items": [
					{"item_code": code, "qty": 1, "rate": rate, "schedule_date": due, "warehouse": wh}
					for code, rate in lines
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def _update(self, po_name, rm_name, rate):
		return rm_api.update_rates_from_po(
			purchase_order=po_name, updates=[{"rate_master": rm_name, "new_rate": rate}]
		)

	# --- refusals ---------------------------------------------------------
	def test_made_up_po_is_refused(self):
		rm = self._make_rate_master(rate=100)
		with self.assertRaises(frappe.DoesNotExistError):
			self._update("PO-DOES-NOT-EXIST-XYZ", rm.name, 150)
		self.assertEqual(frappe.db.get_value("Construction Rate Master", rm.name, "current_rate"), 100)

	def test_draft_po_is_refused(self):
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 150)], submit=False)
		with self.assertRaises(frappe.ValidationError):
			self._update(po.name, rm.name, 150)
		self.assertEqual(frappe.db.get_value("Construction Rate Master", rm.name, "current_rate"), 100)

	def test_rate_master_not_on_po_is_refused(self):
		on_po = self._make_rate_master(rate=100)
		other = self._make_rate_master(rate=100)
		item = self._item(rate_master=on_po.name)
		po = self._po([(item.name, 150)])
		with self.assertRaises(frappe.ValidationError):
			self._update(po.name, other.name, 150)
		self.assertEqual(frappe.db.get_value("Construction Rate Master", other.name, "current_rate"), 100)

	def test_rate_not_matching_the_line_is_refused(self):
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 150)])
		with self.assertRaises(frappe.ValidationError):
			self._update(po.name, rm.name, 999)
		self.assertEqual(frappe.db.get_value("Construction Rate Master", rm.name, "current_rate"), 100)

	def test_one_bad_row_refuses_the_whole_batch(self):
		good = self._make_rate_master(rate=100)
		item = self._item(rate_master=good.name)
		po = self._po([(item.name, 150)])
		with self.assertRaises(frappe.ValidationError):
			rm_api.update_rates_from_po(
				purchase_order=po.name,
				updates=[
					{"rate_master": good.name, "new_rate": 150},
					{"rate_master": good.name, "new_rate": 1},
				],
			)
		self.assertEqual(frappe.db.get_value("Construction Rate Master", good.name, "current_rate"), 100)

	def test_non_governance_roles_are_refused(self):
		rm = self._make_rate_master(rate=100)
		po = self._po([(self._item(rate_master=rm.name).name, 150)])
		for persona, prefix in (("Foreman / Supervisor", "fm"), ("Store Keeper", "sk")):
			frappe.set_user(self._make_persona_user(persona, prefix))
			try:
				with self.assertRaises(frappe.PermissionError, msg=persona):
					self._update(po.name, rm.name, 150)
			finally:
				frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Construction Rate Master", rm.name, "current_rate"), 100)

	def test_caller_without_po_read_is_refused(self):
		# The QS holds a rate-update role and reads Purchase Orders on their own projects only: a QS
		# on another project's team cannot read this order, so cannot update rates from it.
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 150)])
		user = self._make_persona_user("Quantity Surveyor", "qs")
		self._n = frappe.generate_hash(length=6)  # another project
		_ensure_team_member(self._make_project(company=self.company).name, user)
		frappe.set_user(user)
		try:
			self.assertFalse(frappe.has_permission("Purchase Order", "read", doc=po.name))
			self.assertNotIn(po.name, frappe.get_list("Purchase Order", pluck="name", limit_page_length=0))
			with self.assertRaises(frappe.PermissionError):
				self._update(po.name, rm.name, 150)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Construction Rate Master", rm.name, "current_rate"), 100)

	def test_qs_updates_rates_from_a_po_they_read(self):
		# The QS reads (never writes) the orders of their projects and updates a Rate Master linked to
		# an item on a submitted one, as themselves.
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 140)])
		user = self._make_persona_user("Quantity Surveyor", "qs")
		_ensure_team_member(po.project, user)
		frappe.set_user(user)
		try:
			self.assertTrue(frappe.has_permission("Purchase Order", "read", doc=po.name))
			self.assertIn(po.name, frappe.get_list("Purchase Order", pluck="name", limit_page_length=0))
			for ptype in ("write", "create", "submit", "cancel", "delete"):
				self.assertFalse(frappe.has_permission("Purchase Order", ptype, doc=po.name), ptype)
			self.assertTrue(rm_api.get_po_rate_updates(po.name)["rows"])
			self.assertEqual(self._update(po.name, rm.name, 140), [rm.name])
		finally:
			frappe.set_user("Administrator")
		rm.reload()
		self.assertEqual(rm.current_rate, 140)
		row = rm.rate_history[-1]
		self.assertEqual(row.changed_by, user)
		self.assertEqual(row.purchase_order, po.name)

	# --- applied updates --------------------------------------------------
	def test_valid_update_records_history_with_the_po(self):
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 150)])
		self.assertEqual(self._update(po.name, rm.name, 150), [rm.name])
		rm.reload()
		self.assertEqual(rm.current_rate, 150)
		self.assertEqual(rm.previous_rate, 100)
		row = rm.rate_history[-1]
		self.assertEqual(row.reason, "Purchase-driven")
		self.assertEqual(row.purchase_order, po.name)
		self.assertEqual(row.supplier, po.supplier)

	def test_rate_update_roles_can_update_as_themselves(self):
		# Procurement Officer (read-only on the Rate Master form: the controlled exception) and PM
		# update a Rate Master from a PO they can read, and the history records them, not
		# Administrator.
		for persona, prefix in (("Procurement Officer", "proc"), ("Project Manager", "pm")):
			self._n = frappe.generate_hash(length=6)  # fresh project / supplier names per pass
			rm = self._make_rate_master(rate=100)
			po = self._po([(self._item(rate_master=rm.name).name, 130)])
			user = self._make_persona_user(persona, prefix)
			frappe.set_user(user)
			try:
				if persona == "Procurement Officer":
					self.assertFalse(frappe.has_permission("Construction Rate Master", "write"))
				self.assertTrue(rm_api.get_po_rate_updates(po.name)["rows"], persona)
				self.assertEqual(self._update(po.name, rm.name, 130), [rm.name], persona)
			finally:
				frappe.set_user("Administrator")
			rm.reload()
			self.assertEqual(rm.current_rate, 130, persona)
			row = rm.rate_history[-1]
			self.assertEqual(row.changed_by, user, persona)
			self.assertEqual(row.purchase_order, po.name, persona)
			self.assertEqual(row.supplier, po.supplier, persona)

	def test_decrease_is_applied(self):
		rm = self._make_rate_master(rate=100)
		item = self._item(rate_master=rm.name)
		po = self._po([(item.name, 80)])
		self.assertEqual(self._update(po.name, rm.name, 80), [rm.name])
		rm.reload()
		self.assertEqual(rm.current_rate, 80)
		self.assertEqual(rm.rate_history[-1].purchase_order, po.name)

	# --- the SPA's "Update rate master?" step ------------------------------
	def test_po_rate_updates_lists_increases_and_decreases(self):
		up_big = self._make_rate_master(rate=100)
		down_small = self._make_rate_master(rate=100)
		unchanged = self._make_rate_master(rate=100)
		po = self._po(
			[
				(self._item(rate_master=up_big.name).name, 120),  # +20% -> ticked
				(self._item(rate_master=down_small.name).name, 97),  # -3% -> listed, not ticked
				(self._item(rate_master=unchanged.name).name, 100),  # same -> not listed
				(self._item().name, 50),  # no Rate Master -> not listed
			]
		)
		res = rm_api.get_po_rate_updates(po.name)
		self.assertTrue(res["can_update"])
		rows = {r["rate_master"]: r for r in res["rows"]}
		self.assertEqual(set(rows), {up_big.name, down_small.name})
		self.assertEqual(rows[up_big.name]["new_rate"], 120)
		self.assertEqual(rows[up_big.name]["change_pct"], 20)
		self.assertTrue(rows[up_big.name]["selected"])
		self.assertEqual(rows[down_small.name]["change_pct"], -3)
		self.assertFalse(rows[down_small.name]["selected"])

	def test_po_rate_updates_offers_nothing_to_a_non_updater(self):
		rm = self._make_rate_master(rate=100)
		po = self._po([(self._item(rate_master=rm.name).name, 150)])
		frappe.set_user(self._make_persona_user("Store Keeper", "sk"))
		try:
			res = rm_api.get_po_rate_updates(po.name)
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(res["can_update"])
		self.assertEqual(res["rows"], [])
