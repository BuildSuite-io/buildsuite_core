# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field deliveries (api.field_deliveries), as the personas who use them:

- the project's open purchase orders are the ones the project home's Deliveries tile counts (an
  order on hold, a draft and another project's order are left out), earliest expected first;
- the site team read purchase orders (as on the desk) and see and confirm their project's
  deliveries as themselves, also when the supplier and the company have a billing address and a
  contact: the receipt is built like the desk's and is theirs, and once posted the order leaves the
  list; someone off the project's team, or who may not read orders, is refused;
- the list searches, filters and sorts on the server: latest expected first, undated after;
- a receipt takes no more than ERPNext's over-receipt rule allows (a stock item: the ordered
  quantity plus the Item's or Stock Settings' allowance; a non-stock item and someone with the
  over-receive role: no limit), the same as ERPNext when the receipt is posted, and a fully
  received line no more;
- something that arrived without a purchase order becomes a draft Purchase Receipt on the project,
  for the office; a persona who may only read receipts is refused;
- the pickers for that form search suppliers and items with the person's own access."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.field import get_project
from buildsuite_core.api.field_deliveries import (
	capture_unmatched_delivery,
	confirm_delivery,
	count_open_deliveries,
	get_deliveries,
	get_delivery,
	search_delivery_masters,
)
from buildsuite_core.api.procurement_docs import save_purchase_receipt, submit_purchase_receipt
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class _DeliveryData(_PersonaBase):
	def setUp(self):
		super().setUp()
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Field Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-FIELD-{self._n}",
				"item_name": f"UAT Field Cement {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		self.project = self._make_project(company=self.company)

	def _make_project(self, status="Ongoing", parent=None, company=None):
		# Each project of a test needs its own name.
		self._n = frappe.generate_hash(length=6)
		return super()._make_project(status=status, parent=parent, company=company)

	def _po(self, project=None, days=7, submit=True, qty=10, item=None):
		due = add_days(nowdate(), days)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": project or self.project.name,
				"schedule_date": due,
				"items": [
					{
						"item_code": item or self.item.name,
						"qty": qty,
						"rate": 100,
						"schedule_date": due,
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po

	def _pm(self):
		pm = self._make_user("Project Manager")
		frappe.db.set_value("Project", self.project.name, "project_manager", pm)
		return pm

	def _on_team(self, persona):
		user = self._make_user(persona)
		doc = frappe.get_doc("Project", self.project.name)
		doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)
		return user


class TestFieldDeliveries(_DeliveryData):
	def test_open_orders_match_the_project_tile(self):
		later = self._po(days=9)
		sooner = self._po(days=2)
		held = self._po()
		held.update_status("On Hold")
		self._po(submit=False)  # a draft is not on its way
		self._po(project=self._make_project(company=self.company).name)  # another project's
		pm = self._pm()

		frappe.set_user(pm)
		out = get_deliveries(self.project.name)
		names = [o["name"] for o in out["rows"]]
		self.assertEqual(names, [later.name, sooner.name])  # the latest expected first
		self.assertEqual(len(names), get_project(self.project.name)["tiles"]["deliveries"])
		self.assertEqual(len(names), count_open_deliveries(self.project.name))
		first = out["rows"][1]
		self.assertEqual(first["item_count"], 1)
		self.assertEqual(first["first_item"], self.item.item_name)
		self.assertEqual(first["per_received"], 0)

	def test_the_open_orders_come_a_page_at_a_time(self):
		"""Pages do not overlap, has_more and total are right, and an order with no expected date
		comes after every dated one, across the page boundary."""
		dated = [self._po(days=d) for d in (3, 1, 2)]
		undated = self._po(days=9)
		frappe.db.set_value("Purchase Order", undated.name, "schedule_date", None)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)

		seen = []
		for start in range(4):
			page = get_deliveries(self.project.name, start=start, page_length=1, sort="soonest")
			self.assertEqual(page["total"], 4)
			self.assertEqual(page["has_more"], start < 3)
			self.assertEqual(len(page["rows"]), 1)
			seen += [o["name"] for o in page["rows"]]
		self.assertEqual(seen, [dated[1].name, dated[2].name, dated[0].name, undated.name])
		self.assertEqual(count_open_deliveries(self.project.name), 4)
		page = get_deliveries(self.project.name, start=2, page_length=20, sort="soonest")
		self.assertEqual([o["name"] for o in page["rows"]], seen[2:])
		self.assertFalse(page["has_more"])

	def test_a_capped_typeahead_says_there_is_more(self):
		frappe.set_user(self._make_user("Foreman / Supervisor"))
		tag = frappe.generate_hash(length=8)
		for i in range(11):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": f"UAT-TA-{tag}-{i:02d}",
					"item_name": f"Typeahead {tag} {i:02d}",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
				}
			).insert(ignore_permissions=True)
		hits = search_delivery_masters("Item", tag)
		self.assertEqual(len(hits["rows"]), 10)
		self.assertTrue(hits["has_more"])
		# Typing more narrows to the one past the cap.
		hits = search_delivery_masters("Item", f"{tag} 10")
		self.assertEqual([r["value"] for r in hits["rows"]], [f"UAT-TA-{tag}-10"])
		self.assertFalse(hits["has_more"])

	def test_the_site_team_sees_their_projects_open_orders(self):
		sooner, later = self._po(days=2), self._po(days=9)
		self._po(submit=False)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		self.assertTrue(frappe.has_permission("Purchase Order", "read"))
		self.assertFalse(frappe.has_permission("Purchase Order", "write"))
		names = [o["name"] for o in get_deliveries(self.project.name, sort="soonest")["rows"]]
		self.assertEqual(names, [sooner.name, later.name])
		self.assertEqual(count_open_deliveries(self.project.name), 2)

	def test_the_site_team_confirms_a_delivery_as_themselves(self):
		po = self._po(qty=4)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		order = get_delivery(po.name)
		self.assertFalse(order["blocked"])
		self.assertNotIn("grand_total", order)
		line = order["items"][0]
		self.assertEqual((line["qty"], line["received_qty"], line["remaining"]), (4, 0, 4))

		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 3, "purchase_order_item": line["name"]}]
			),
		)
		self.assertEqual(frappe.session.user, engineer)
		doc = frappe.get_doc("Purchase Receipt", pr["name"])
		self.assertEqual(doc.owner, engineer)
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(doc.project, self.project.name)
		self.assertEqual(doc.items[0].purchase_order, po.name)
		self.assertEqual(doc.items[0].qty, 3)
		# A draft does not count as delivered; once posted, the rest is still to come.
		self.assertIn(po.name, [o["name"] for o in get_deliveries(self.project.name)["rows"]])
		submit_purchase_receipt(pr["name"])
		self.assertEqual(get_delivery(po.name)["items"][0]["remaining"], 1)

		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 1, "purchase_order_item": line["name"]}]
			),
		)
		submit_purchase_receipt(pr["name"])
		self.assertNotIn(po.name, [o["name"] for o in get_deliveries(self.project.name)["rows"]])

	def test_a_site_engineer_off_the_team_is_refused(self):
		po = self._po()
		frappe.set_user(self._make_user("Site Engineer"))
		self.assertIsNone(count_open_deliveries(self.project.name))
		with self.assertRaises(frappe.PermissionError):
			get_deliveries(self.project.name)
		with self.assertRaises(frappe.PermissionError):
			get_delivery(po.name)
		with self.assertRaises(frappe.PermissionError):
			confirm_delivery(po.name, frappe.as_json([{"item_code": self.item.name, "received_qty": 1}]))

	def test_someone_who_may_not_read_orders_is_refused(self):
		po = self._po()
		frappe.set_user(self._on_team("Estimator"))
		self.assertFalse(frappe.has_permission("Purchase Order", "read"))
		self.assertFalse(frappe.has_permission("Purchase Receipt", "create"))
		self.assertIsNone(count_open_deliveries(self.project.name))
		with self.assertRaises(frappe.PermissionError):
			get_delivery(po.name)
		with self.assertRaises(frappe.PermissionError):
			confirm_delivery(po.name, frappe.as_json([{"item_code": self.item.name, "received_qty": 1}]))

	def test_unmatched_delivery_is_a_draft_receipt_on_the_project(self):
		# The site team captures it (the PM only reads receipts).
		pm = self._on_team("Site Engineer")
		frappe.set_user(pm)
		out = capture_unmatched_delivery(
			self.project.name,
			self.supplier.name,
			frappe.as_json(
				[{"item_code": self.item.name, "qty": 3}, {"item_code": self.item.name, "qty": 0}]
			),
		)
		pr = frappe.get_doc("Purchase Receipt", out["name"])
		self.assertEqual(pr.docstatus, 0)
		self.assertEqual(pr.supplier, self.supplier.name)
		self.assertEqual(pr.project, self.project.name)
		self.assertEqual(pr.company, self.project.company or self.company)
		self.assertEqual(len(pr.items), 1)
		self.assertEqual(pr.items[0].qty, 3)
		self.assertFalse(pr.items[0].purchase_order)
		self.assertEqual(pr.owner, pm)

	def test_unmatched_delivery_needs_a_supplier_and_an_item(self):
		frappe.set_user(self._on_team("Site Engineer"))
		with self.assertRaises(frappe.ValidationError):
			capture_unmatched_delivery(
				self.project.name, "", frappe.as_json([{"item_code": self.item.name, "qty": 1}])
			)
		with self.assertRaises(frappe.ValidationError):
			capture_unmatched_delivery(self.project.name, self.supplier.name, "[]")

	def test_the_pm_reads_deliveries_but_records_none(self):
		po = self._po()
		frappe.set_user(self._pm())
		self.assertEqual(count_open_deliveries(self.project.name), 1)
		self.assertEqual(get_delivery(po.name)["name"], po.name)
		self.assertTrue(frappe.has_permission("Purchase Receipt", "read"))
		for ptype in ("create", "write", "submit", "cancel", "delete"):
			self.assertFalse(frappe.has_permission("Purchase Receipt", ptype), ptype)
		with self.assertRaises(frappe.PermissionError):
			confirm_delivery(po.name, frappe.as_json([{"item_code": self.item.name, "received_qty": 1}]))
		with self.assertRaises(frappe.PermissionError):
			capture_unmatched_delivery(
				self.project.name,
				self.supplier.name,
				frappe.as_json([{"item_code": self.item.name, "qty": 1}]),
			)

	def test_a_reader_of_receipts_may_not_capture_one(self):
		director = self._make_user("Director / Owner")
		frappe.set_user(director)
		with self.assertRaises(frappe.PermissionError):
			capture_unmatched_delivery(
				self.project.name,
				self.supplier.name,
				frappe.as_json([{"item_code": self.item.name, "qty": 1}]),
			)

	def test_pickers_search_suppliers_and_items(self):
		frappe.set_user(self._make_user("Foreman / Supervisor"))
		items = search_delivery_masters("Item", f"Field Cement {self.item.name[-6:]}")
		self.assertIn(self.item.name, [r["value"] for r in items["rows"]])
		self.assertFalse(items["has_more"])
		suppliers = search_delivery_masters("Supplier", self.supplier.supplier_name)
		self.assertIn(self.supplier.name, [r["value"] for r in suppliers["rows"]])
		with self.assertRaises(frappe.PermissionError):
			search_delivery_masters("User", "a")


class TestDeliveryPhotos(_DeliveryData):
	"""The photos taken while confirming a delivery go up as the Field app sends them (Frappe's
	upload_file, as the person, private, attached to the receipt they just made) and show on the
	web's purchase receipt page (prototype S498) for whoever may read the receipt."""

	def _upload(self, receipt, filename):
		"""Frappe's upload_file, as the Field app calls it (photos.js uploadSitePhoto)."""
		import io

		from frappe.handler import upload_file
		from PIL import Image
		from werkzeug.test import EnvironBuilder
		from werkzeug.wrappers import Request

		jpeg = io.BytesIO()
		Image.new("RGB", (4, 4), "grey").save(jpeg, "JPEG")
		jpeg.seek(0)
		previous = (getattr(frappe.local, "request", None), frappe.local.form_dict)
		builder = EnvironBuilder(method="POST", data={"file": (jpeg, filename)})
		try:
			frappe.local.request = Request(builder.get_environ())
			frappe.local.form_dict = frappe._dict(is_private="1", doctype="Purchase Receipt", docname=receipt)
			return upload_file()
		finally:
			builder.close()
			frappe.local.request, frappe.local.form_dict = previous

	def _drop(self, files):
		# The File rows roll back, their bytes on disk do not: delete them (which removes both).
		frappe.set_user("Administrator")
		for f in files:
			frappe.delete_doc("File", f.name, force=True, ignore_permissions=True)

	def test_photos_attach_to_the_confirmed_receipt_and_show_on_it(self):
		from buildsuite_core.api.procurement_docs import get_purchase_receipt_photos

		po = self._po(qty=4)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		line = get_delivery(po.name)["items"][0]
		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 4, "purchase_order_item": line["name"]}]
			),
		)["name"]
		files = [self._upload(pr, f"challan-{self._n}.jpg"), self._upload(pr, f"goods-{self._n}.jpg")]
		self.addCleanup(self._drop, files)
		self.assertEqual(frappe.session.user, engineer)
		for f in files:
			self.assertEqual((f.attached_to_doctype, f.attached_to_name), ("Purchase Receipt", pr))
			self.assertTrue(f.is_private)
			self.assertEqual(f.owner, engineer)

		photos = get_purchase_receipt_photos(pr)
		self.assertEqual([p.name for p in photos], [f.name for f in files])
		# Still there once the receipt is posted.
		submit_purchase_receipt(pr)
		self.assertEqual(len(get_purchase_receipt_photos(pr)), 2)

		# The office (the project's PM, who reads receipts) sees them; someone who may not read
		# receipts gets nothing.
		frappe.set_user(self._pm())
		self.assertEqual(len(get_purchase_receipt_photos(pr)), 2)
		frappe.set_user(self._on_team("Estimator"))
		self.assertFalse(frappe.has_permission("Purchase Receipt", "read"))
		with self.assertRaises(frappe.PermissionError):
			get_purchase_receipt_photos(pr)

	def test_someone_who_only_reads_receipts_may_not_attach_to_one(self):
		po = self._po(qty=4)
		frappe.set_user(self._on_team("Site Engineer"))
		line = get_delivery(po.name)["items"][0]
		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 1, "purchase_order_item": line["name"]}]
			),
		)["name"]
		# The PM only reads receipts, so may not attach to one (Frappe's upload_file needs write).
		frappe.set_user(self._pm())
		self.assertFalse(frappe.has_permission("Purchase Receipt", "write", doc=pr))
		with self.assertRaises(frappe.PermissionError):
			self._upload(pr, f"stray-{self._n}.jpg")
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": pr}))


class TestDeliveryReceiptRules(_DeliveryData):
	"""The receipt as ERPNext would take it: addresses and contacts filled as the person, and no
	more than the over-receipt allowance."""

	def _address(self, title, link_doctype, link_name, **extra):
		return frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": title,
				"address_type": "Billing",
				"address_line1": "1 Site Road",
				"city": "Lagos",
				"country": frappe.db.get_value("Company", self.company, "country") or "Nigeria",
				"is_primary_address": 1,
				"links": [{"link_doctype": link_doctype, "link_name": link_name}],
				**extra,
			}
		).insert(ignore_permissions=True)

	def _confirm(self, po, qty):
		line = get_delivery(po.name)["items"][0]
		return confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": line["item_code"], "received_qty": qty, "purchase_order_item": line["name"]}]
			),
		)

	def _desk_draft(self, po, qty):
		"""A draft receipt saved on the desk, which leaves the over-receipt rule to ERPNext."""
		line = po.items[0]
		return save_purchase_receipt(
			purchase_order=po.name,
			items=frappe.as_json(
				[{"item_code": line.item_code, "received_qty": qty, "purchase_order_item": line.name}]
			),
		)["name"]

	def _non_stock_item(self):
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-FIELD-NS-{self._n}",
				"item_name": f"UAT Field Labour {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)

	def _allowance(self, pct, item=None):
		if item is None:
			frappe.db.set_single_value("Stock Settings", "over_delivery_receipt_allowance", pct)
		else:
			frappe.db.set_value("Item", item, "over_delivery_receipt_allowance", pct)
		frappe.clear_document_cache("Item", self.item.name)

	def setUp(self):
		super().setUp()
		self._allowance(0)
		frappe.db.set_single_value("Stock Settings", "role_allowed_to_over_deliver_receive", None)

	def test_a_site_engineer_confirms_with_billing_addresses_and_a_contact(self):
		"""ERPNext renders the supplier's and the company's address and reads the supplier's contact
		with the person's own permission; a pick-only rule on Address refused the receipt."""
		self._address(f"UAT Co {self._n}", "Company", self.company, is_your_company_address=1)
		self._address(f"UAT Sup {self._n}", "Supplier", self.supplier.name)
		frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": f"UAT Rep {self._n}",
				"is_primary_contact": 1,
				"links": [{"link_doctype": "Supplier", "link_name": self.supplier.name}],
			}
		).insert(ignore_permissions=True)
		po = self._po(qty=4)
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)

		pr = self._confirm(po, 4)

		doc = frappe.get_doc("Purchase Receipt", pr["name"])
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(doc.owner, engineer)
		self.assertEqual(doc.items[0].qty, 4)
		self.assertTrue(doc.supplier_address)
		self.assertTrue(doc.contact_person)
		# The desk's receipt form saves the same way for them.
		desk = save_purchase_receipt(
			purchase_order=po.name,
			items=frappe.as_json(
				[
					{
						"item_code": self.item.name,
						"received_qty": 2,
						"purchase_order_item": doc.items[0].purchase_order_item,
					}
				]
			),
		)
		self.assertEqual(frappe.get_doc("Purchase Receipt", desk["name"]).owner, engineer)

	def test_over_receipt_is_refused(self):
		po = self._po(qty=10)
		frappe.set_user(self._on_team("Site Engineer"))
		line = get_delivery(po.name)["items"][0]
		self.assertEqual(line["receivable"], 10)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._confirm(po, 11)
		self.assertIn("Over Receipt/Delivery Allowance", str(caught.exception))
		self.assertEqual(self._confirm(po, 10)["purchase_order"], po.name)

	def test_the_allowance_lets_a_little_more_in(self):
		self._allowance(10)  # Stock Settings: 10% over the ordered quantity
		po = self._po(qty=10)
		frappe.set_user(self._on_team("Site Engineer"))
		self.assertEqual(get_delivery(po.name)["items"][0]["receivable"], 11)
		self._confirm(po, 11)
		with self.assertRaises(frappe.ValidationError):
			self._confirm(po, 12)

	def test_the_items_own_allowance_wins(self):
		self._allowance(50)
		self._allowance(20, item=self.item.name)
		po = self._po(qty=10)
		frappe.set_user(self._on_team("Site Engineer"))
		self.assertEqual(get_delivery(po.name)["items"][0]["receivable"], 12)
		with self.assertRaises(frappe.ValidationError):
			self._confirm(po, 13)
		self._confirm(po, 12)

	def test_erpnext_refuses_the_same_over_receipt_when_it_is_posted(self):
		"""The phone's check is ERPNext's own: a desk draft of 11 against 10 saves (ERPNext checks on
		posting), and posting it is refused for the same reason the phone refuses it on saving."""
		po = self._po(qty=10)
		frappe.set_user(self._on_team("Site Engineer"))
		draft = self._desk_draft(po, 11)
		with self.assertRaises(frappe.ValidationError) as caught:
			submit_purchase_receipt(draft)
		self.assertIn("Over Receipt/Delivery Allowance", str(caught.exception))

	def test_a_non_stock_line_is_not_limited_as_in_erpnext(self):
		"""ERPNext checks over-receipt on stock items only, so a non-stock line takes more than was
		ordered on the phone too, and ERPNext posts it."""
		labour = self._non_stock_item()
		po = self._po(qty=10, item=labour.name)
		frappe.set_user(self._on_team("Site Engineer"))
		self.assertIsNone(get_delivery(po.name)["items"][0]["receivable"])
		pr = self._confirm(po, 11)
		self.assertEqual(frappe.get_doc("Purchase Receipt", pr["name"]).items[0].received_qty, 11)
		# ERPNext agrees: posting it is not refused.
		submit_purchase_receipt(pr["name"])
		self.assertEqual(frappe.db.get_value("Purchase Receipt", pr["name"], "docstatus"), 1)

	def test_the_over_receive_role_is_not_limited(self):
		"""Someone with the role Stock Settings lets over-receive has no limit, as in ERPNext."""
		role = frappe.get_doc({"doctype": "Role", "role_name": f"UAT Over Receive {self._n}"}).insert(
			ignore_permissions=True
		)
		frappe.db.set_single_value("Stock Settings", "role_allowed_to_over_deliver_receive", role.name)
		po = self._po(qty=10)
		engineer = self._on_team("Site Engineer")
		frappe.get_doc("User", engineer).add_roles(role.name)
		frappe.set_user(engineer)
		self.assertIsNone(get_delivery(po.name)["items"][0]["receivable"])
		pr = self._confirm(po, 15)
		self.assertEqual(frappe.get_doc("Purchase Receipt", pr["name"]).items[0].received_qty, 15)

	def test_a_fully_received_line_stays_blocked(self):
		self._allowance(10)
		other = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-FIELD-B-{self._n}",
				"item_name": f"UAT Field Sand {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)
		po = self._po(qty=4, submit=False)
		po.append(
			"items",
			{
				"item_code": other.name,
				"qty": 5,
				"rate": 50,
				"schedule_date": po.schedule_date,
				"warehouse": self.warehouse,
			},
		)
		po.save(ignore_permissions=True)
		po.submit()
		engineer = self._on_team("Site Engineer")
		frappe.set_user(engineer)
		first = get_delivery(po.name)["items"][0]
		pr = confirm_delivery(
			po.name,
			frappe.as_json(
				[{"item_code": self.item.name, "received_qty": 4, "purchase_order_item": first["name"]}]
			),
		)
		submit_purchase_receipt(pr["name"])

		lines = get_delivery(po.name)["items"]
		self.assertEqual((lines[0]["remaining"], lines[0]["receivable"]), (0, 0))
		self.assertEqual(lines[1]["receivable"], 5.5)
		# More of the received line is not taken: it is not in the receipt at all.
		with self.assertRaises(frappe.ValidationError):
			confirm_delivery(
				po.name,
				frappe.as_json(
					[{"item_code": self.item.name, "received_qty": 1, "purchase_order_item": first["name"]}]
				),
			)

	def test_the_list_searches_filters_and_sorts_on_the_server(self):
		overdue = self._po(days=1)
		# An order's expected date cannot be set in the past; one that has passed is overdue.
		frappe.db.set_value("Purchase Order", overdue.name, "schedule_date", add_days(nowdate(), -3))
		this_week = self._po(days=2)
		later = self._po(days=20)
		undated = self._po(days=30)
		frappe.db.set_value("Purchase Order", undated.name, "schedule_date", None)
		frappe.db.set_value("Purchase Order", later.name, "per_received", 40)
		frappe.set_user(self._on_team("Site Engineer"))

		def names(**kw):
			return [o["name"] for o in get_deliveries(self.project.name, **kw)["rows"]]

		self.assertEqual(names(), [later.name, this_week.name, overdue.name, undated.name])
		self.assertEqual(names(sort="soonest"), [overdue.name, this_week.name, later.name, undated.name])
		self.assertEqual(names(status_filter="overdue"), [overdue.name])
		self.assertEqual(names(status_filter="week"), [this_week.name])
		self.assertEqual(names(status_filter="partly"), [later.name])
		page = get_deliveries(self.project.name, search=this_week.name)
		self.assertEqual(([o["name"] for o in page["rows"]], page["total"]), ([this_week.name], 1))
		self.assertEqual(len(names(search=self.supplier.supplier_name)), 4)
		self.assertEqual(names(search="no-such-order-xyz"), [])
