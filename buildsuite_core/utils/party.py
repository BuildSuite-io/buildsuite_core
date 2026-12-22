# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Shared helpers for the Project Finance party masters (Customer / Supplier).

A party's contact person / phone / email live on a native ERPNext **Contact**
(linked via Dynamic Link), not on the party doc itself — so both masters read and
upsert a single primary Contact through here. Unallocated advance (advance held for
a customer, advance paid to a supplier) is the sum of that party's submitted Payment
Entries' `unallocated_amount`."""

import frappe
from frappe.utils import flt

PE = "Payment Entry"


# The party's own pointer to its primary Contact (ERPNext fetches the party's email_id and
# mobile_no from it, and its Desk form, prints and new documents read them from there).
_PRIMARY_CONTACT_FIELD = {"Supplier": "supplier_primary_contact", "Customer": "customer_primary_contact"}


def _primary_contact_field(doctype):
	field = _PRIMARY_CONTACT_FIELD.get(doctype)
	return field if field and frappe.get_meta(doctype).has_field(field) else None


def _linked_contacts(doctype, name):
	return frappe.get_all(
		"Contact",
		filters=[
			["Dynamic Link", "link_doctype", "=", doctype],
			["Dynamic Link", "link_name", "=", name],
		],
		fields=["name", "first_name", "mobile_no", "phone", "email_id", "is_primary_contact"],
		order_by="creation asc",
	)


def primary_contact(doctype, name):
	"""The party's primary Contact as {contact_person, phone, email}: the one the party points at
	(supplier_primary_contact / customer_primary_contact), else the Contact marked primary, else
	the first linked one. The same Contact upsert_primary_contact writes, so a reload shows the
	saved values."""
	rows = _linked_contacts(doctype, name)
	if not rows:
		return {"contact_person": "", "phone": "", "email": ""}
	field = _primary_contact_field(doctype)
	pointer = frappe.db.get_value(doctype, name, field) if field else None
	c = (
		next((r for r in rows if r.name == pointer), None)
		or next((r for r in rows if r.is_primary_contact), None)
		or rows[0]
	)
	return {
		"contact_person": c.first_name or "",
		"phone": c.mobile_no or c.phone or "",
		"email": c.email_id or "",
		"_name": c.name,
	}


def upsert_primary_contact(doctype, name, party_display, contact_person, phone, email):
	"""Create or update the party's primary Contact. No-op when nothing was supplied.

	Callers check write on the party first: the Contact is part of the party's master record, so it
	is saved under that check. Whoever edits a supplier sees the whole supplier list but its
	contacts only through their projects (permissions/project_scope): saving the Contact as the
	person would refuse a PM or QS editing a supplier off their projects. Listed in the permission
	exceptions inventory."""
	contact_person = (contact_person or "").strip()
	phone = (phone or "").strip()
	email = (email or "").strip()
	if not (contact_person or phone or email):
		return

	existing = primary_contact(doctype, name)
	doc = frappe.get_doc("Contact", existing["_name"]) if existing.get("_name") else frappe.new_doc("Contact")
	doc.first_name = contact_person or party_display
	doc.is_primary_contact = 1
	if doc.is_new():
		doc.append("links", {"link_doctype": doctype, "link_name": name})

	# Phone / email live in child tables; reset the primary and re-add so edits stick.
	if phone:
		doc.set("phone_nos", [])
		doc.add_phone(phone, is_primary_mobile_no=1, is_primary_phone=1)
	if email:
		doc.set("email_ids", [])
		doc.add_email(email, is_primary=1)

	doc.flags.ignore_permissions = True
	doc.save()
	_point_party_at(doctype, name, doc)


def _point_party_at(doctype, name, contact):
	"""Set the party's primary-contact link and the email / mobile ERPNext fetches from it, as
	ERPNext's own Supplier.create_primary_contact does (db_set). The party's fetched copies only
	refresh when the party is saved, so they are written here after the Contact changes."""
	field = _primary_contact_field(doctype)
	if not field:
		return
	meta = frappe.get_meta(doctype)
	values = {field: contact.name}
	if meta.has_field("email_id"):
		values["email_id"] = contact.email_id or ""
	if meta.has_field("mobile_no"):
		values["mobile_no"] = contact.mobile_no or ""
	current = frappe.db.get_value(doctype, name, list(values), as_dict=True) or {}
	if any((current.get(k) or "") != (v or "") for k, v in values.items()):
		frappe.db.set_value(doctype, name, values)


def can_read_advances(user=None):
	"""Whether the user may see a party's open advance: it is read from Payment Entries."""
	return bool(frappe.has_permission(PE, "read", user=user))


def unallocated_advance(party_type, party, company=None):
	"""Sum of submitted Payment Entry `unallocated_amount` for the party (its open advance)."""
	from frappe.query_builder.functions import Sum

	pe = frappe.qb.DocType(PE)
	q = (
		frappe.qb.from_(pe)
		.select(Sum(pe.unallocated_amount))
		.where((pe.docstatus == 1) & (pe.party_type == party_type) & (pe.party == party))
	)
	if company:
		q = q.where(pe.company == company)
	return flt(q.run()[0][0])
