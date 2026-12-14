# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""A supplier's email lives on its primary Contact and survives a reload: the Suppliers master
(api/suppliers), the Subcontractor master (api/subcontract), and a request for quotation whose
supplier row carries an email typed by hand (api/rfq)."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import rfq, subcontract
from buildsuite_core.api import suppliers as api
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class TestSupplierEmail(_PersonaBase):
	def setUp(self):
		# Registered before the base class's rollback, so it runs after it: the setter below is
		# rolled back, and the cached meta must not keep it for the next test or another process.
		self.addCleanup(frappe.clear_cache, doctype="Request for Quotation Supplier")
		super().setUp()
		# The property setters a migrate writes (this one is new), applied inside the test.
		from buildsuite_core.custom_property_list.property_field import get_property_setters
		from buildsuite_core.utils.property_setter import ensure_property_setter

		for ps in get_property_setters():
			if ps["doctype"] == "Request for Quotation Supplier":
				ensure_property_setter(ps)
		frappe.clear_cache(doctype="Request for Quotation Supplier")
		frappe.set_user(self._make_user("Procurement Officer"))

	def _row(self, supplier):
		return next(r for r in api.list_suppliers() if r["id"] == supplier)

	def test_regular_supplier_email_is_kept_and_updated(self):
		out = api.create_supplier(
			f"UAT Email Supplier {self._n}", "Company", email="sales@first.example", phone="9800000001"
		)
		row = self._row(out["name"])
		self.assertEqual(row["email"], "sales@first.example")

		api.update_supplier(out["name"], email="orders@second.example")
		self.assertEqual(self._row(out["name"])["email"], "orders@second.example")

		# The supplier itself points at that Contact, as ERPNext does.
		sup = frappe.db.get_value(
			"Supplier", out["name"], ["supplier_primary_contact", "email_id"], as_dict=True
		)
		self.assertTrue(sup.supplier_primary_contact)
		self.assertEqual(sup.email_id, "orders@second.example")

	def test_email_alone_on_a_supplier_without_a_contact(self):
		out = api.create_supplier(f"UAT Email Only {self._n}", "Company")
		self.assertEqual(self._row(out["name"])["email"], "")
		api.update_supplier(out["name"], email="only@email.example")
		self.assertEqual(self._row(out["name"])["email"], "only@email.example")

	def test_subcontractor_email_still_works(self):
		sub = subcontract.create_subcontractor(f"UAT Sub {self._n}", email="site@sub.example")
		self.assertEqual(subcontract.get_subcontractor(sub["name"])["email"], "site@sub.example")
		subcontract.update_subcontractor(sub["name"], email="new@sub.example")
		self.assertEqual(subcontract.get_subcontractor(sub["name"])["email"], "new@sub.example")
		self.assertEqual(frappe.db.get_value("Supplier", sub["name"], "email_id"), "new@sub.example")

	def test_rfq_keeps_an_email_typed_on_a_supplier_row(self):
		frappe.set_user("Administrator")
		project = self._make_project().name
		item = (
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"UAT-Email-{self._n}",
					"item_name": f"UAT Email {self._n}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		# One supplier whose Contact has no email, one whose Contact has another email.
		bare = api.create_supplier(f"UAT RFQ Bare {self._n}", contact_person="Ravi")["name"]
		other = api.create_supplier(f"UAT RFQ Other {self._n}", email="old@other.example")["name"]

		officer = self._make_user("Procurement Officer")
		frappe.set_user(officer)
		out = rfq.save_request_for_quotation(
			project=project,
			schedule_date=add_days(nowdate(), 14),
			subject="Request for Quotation: email kept",
			suppliers=frappe.as_json(
				[
					{"supplier": bare, "contact_person": "Ravi", "email_id": "ravi@bare.example"},
					{"supplier": other, "contact_person": "", "email_id": "typed@other.example"},
				]
			),
			items=frappe.as_json([{"item_code": item, "qty": 5}]),
		)
		reloaded = {s["supplier"]: s for s in rfq.get_request_for_quotation(out["name"])["suppliers"]}
		self.assertEqual(reloaded[bare]["email_id"], "ravi@bare.example")
		self.assertEqual(reloaded[other]["email_id"], "typed@other.example")
		self.assertTrue(reloaded[other]["differs_from_master"])

		# Saved again (a draft edit) it is still kept, and the send path uses the row's email.
		rfq.save_request_for_quotation(
			name=out["name"],
			project=project,
			schedule_date=add_days(nowdate(), 14),
			subject="Request for Quotation: email kept",
			suppliers=frappe.as_json(list(reloaded.values())),
			items=frappe.as_json([{"item_code": item, "qty": 5}]),
		)
		doc = frappe.get_doc("Request for Quotation", out["name"])
		row = next(r for r in doc.suppliers if r.supplier == other)
		self.assertEqual(row.email_id, "typed@other.example")
		self.assertEqual(rfq._rfq_email(doc, row)["to"], "typed@other.example")

		# Corrected after submit, on a row whose supplier has a Contact, it is kept too.
		rfq.submit_request_for_quotation(out["name"])
		rfq.set_rfq_supplier_contact(out["name"], bare, email_id="ravi.k@bare.example")
		reloaded = {s["supplier"]: s for s in rfq.get_request_for_quotation(out["name"])["suppliers"]}
		self.assertEqual(reloaded[bare]["email_id"], "ravi.k@bare.example")

		# Saving it back to the supplier goes through the same Contact logic.
		rfq.save_rfq_contact_to_supplier(out["name"], other)
		self.assertEqual(self._row(other)["email"], "typed@other.example")
