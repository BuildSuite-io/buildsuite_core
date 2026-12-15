# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted CRUD + lifecycle for the three in-app procurement documents —
Material Request, Purchase Order and Purchase Receipt. Each carries a child
`items` table that can't go through the generic data adapter, so the Vue
procurement surface reads/writes them here. All three are natively submittable:
state IS the docstatus — Draft (0) → Submitted (1) → Cancelled (2), plus Amend.

Company is anchored to the project (never the user default); a Material Request
has no parent project in ERPNext, so we treat the request as single-project and
stamp that project on every item line, deriving the request's project back from
its lines for display."""

import html

import frappe
from frappe import _
from frappe.utils import escape_html, flt, getdate, nowdate, strip_html_tags

from buildsuite_core.utils.amend import amended_copy
from buildsuite_core.utils.procurement_workflow import HOLD_REASON_PREFIX, governs_status
from buildsuite_core.utils.project import default_company

MATERIAL_REQUEST = "Material Request"
PURCHASE_ORDER = "Purchase Order"
PURCHASE_RECEIPT = "Purchase Receipt"

# docstatus → the lifecycle label the Vue screens show.
_DOCSTATE = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def _state(doc):
	return _DOCSTATE.get(doc.docstatus, "Draft")


def _company_for(project=None):
	"""Company anchored to the project; fall back to the single default company."""
	if project:
		return frappe.db.get_value("Project", project, "company") or default_company()
	return default_company()


def _project_name(project):
	return frappe.db.get_value("Project", project, "project_name") if project else None


def _company_currency(company):
	return frappe.get_cached_value("Company", company, "default_currency") if company else None


# ==========================================================================
# Material Request
# ==========================================================================


def _mr_project(doc):
	"""The request's project. This app adds a mandatory parent `project` custom field
	to Material Request; fall back to a line's project for any legacy row without it."""
	if doc.get("project"):
		return doc.project
	return next((it.project for it in doc.items if it.project), None)


def _serialize_mr(doc):
	project = _mr_project(doc)
	return {
		"name": doc.name,
		"project": project,
		"project_name": _project_name(project),
		"material_request_type": doc.material_request_type,
		"transaction_date": str(doc.transaction_date) if doc.transaction_date else None,
		"schedule_date": str(doc.schedule_date) if doc.schedule_date else None,
		"requested_by": doc.owner,
		"docstatus": doc.docstatus,
		"state": _state(doc),
		"status": doc.status,
		"amended_from": doc.get("amended_from"),
		"per_ordered": flt(doc.per_ordered),
		"company": doc.company,
		"total": sum(flt(it.qty) * flt(it.rate) for it in doc.items),
		"items": [
			{
				"name": it.name,
				"item_code": it.item_code,
				"item_name": it.item_name,
				"description": it.description,
				"qty": flt(it.qty),
				"uom": it.uom,
				"rate": flt(it.rate),
				"amount": flt(it.qty) * flt(it.rate),
				"project": it.project,
				"ordered_qty": flt(it.ordered_qty),
				"cost_code": _po_cost_code_obj(it),
			}
			for it in doc.items
		],
	}


def _mr_actions(doc):
	if doc.docstatus == 0:
		return ["edit", "submit", "delete"]
	if doc.docstatus == 1:
		actions = ["cancel"]
		if flt(doc.per_ordered) < 100 and doc.status != "Stopped":
			actions.insert(0, "create_po")
		return actions
	return ["amend", "delete"]


@frappe.whitelist()
def get_material_request(name: str):
	doc = frappe.get_doc(MATERIAL_REQUEST, name)
	doc.check_permission("read")
	out = _serialize_mr(doc)
	out["actions"] = _mr_actions(doc)
	# Requests for quotation raised from this request (empty for a role that may not read them).
	from buildsuite_core.api.rfq import rfqs_for_material_request

	out["rfqs"] = rfqs_for_material_request(doc.name)
	out.update(_mr_status_actions(doc))
	return out


def _last_status_comment(doctype, name, comment_type, startswith=None):
	"""The newest timeline comment of `comment_type` on the document (its text, who, when)."""
	filters = {"reference_doctype": doctype, "reference_name": name, "comment_type": comment_type}
	if startswith:
		filters["content"] = ["like", f"{startswith}%"]
	rows = frappe.get_all(
		"Comment",
		filters=filters,
		fields=["content", "owner", "creation"],
		order_by="creation desc",
		limit=1,
	)
	return rows[0] if rows else None


def _mr_status_actions(doc):
	"""Stop / Resume (ERPNext's Material Request update_status): offered on a submitted request to
	whoever may write it, which is what ERPNext's own endpoint checks. Stop is ERPNext's rule:
	not stopped and not yet fully received. While the request's workflow has a Stopped state, its
	own Stop / Resume actions do this instead (`workflow_status`) and none is offered here."""
	governed = governs_status(MATERIAL_REQUEST)
	may_write = frappe.has_permission(MATERIAL_REQUEST, "write", doc)
	may_write = doc.docstatus == 1 and bool(may_write) and not governed
	stopped = doc.status == "Stopped"
	out = {
		"workflow_status": governed,
		"can_stop": may_write and not stopped and flt(doc.per_received) < 100,
		"can_resume": may_write and stopped,
		"stopped_by": None,
		"stopped_at": None,
	}
	if stopped:
		# ERPNext leaves a status label on the timeline when it stops the request.
		label = _last_status_comment(MATERIAL_REQUEST, doc.name, "Label")
		if label:
			out["stopped_by"] = label.owner
			out["stopped_at"] = str(label.creation)
	return out


def _refuse_when_workflow_governs(doctype):
	"""BuildSuite's own status endpoints are the fallback for a site with the workflow switched off."""
	if governs_status(doctype):
		frappe.throw(
			_("{0} is governed by a workflow: use its actions.").format(_(doctype)),
			title=_("Workflow"),
		)


# action -> the status ERPNext's update_status takes (its desk re-opens with "Submitted").
_MR_STATUS_CHANGES = {"Stop": "Stopped", "Resume": "Submitted"}


@frappe.whitelist(methods=["POST"])
def set_material_request_status(name: str, action: str):
	"""Stop a submitted request, or Resume a stopped one, through ERPNext's own
	material_request.update_status (which checks write permission on the request)."""
	doc = frappe.get_doc(MATERIAL_REQUEST, name)
	doc.check_permission("write")
	_refuse_when_workflow_governs(MATERIAL_REQUEST)
	if action not in _MR_STATUS_CHANGES:
		frappe.throw(_("Unknown action {0}.").format(action))
	flags = _mr_status_actions(doc)
	if not flags["can_stop" if action == "Stop" else "can_resume"]:
		frappe.throw(_("{0} is {1}: it can't be changed that way.").format(doc.name, _(doc.status)))
	from erpnext.stock.doctype.material_request.material_request import update_status

	update_status(doc.name, _MR_STATUS_CHANGES[action])
	return get_material_request(doc.name)


@frappe.whitelist()
def material_request_items_summary(names: str | list | None = None):
	"""{request: {"count": lines, "first_item": name}} for the requests a list page is showing, in
	one query. Only the requests the user may read are answered."""
	frappe.has_permission(MATERIAL_REQUEST, "read", throw=True)
	names = frappe.parse_json(names) if isinstance(names, str) else names
	names = [n for n in (names or []) if isinstance(n, str)][:500]
	if not names:
		return {}
	readable = frappe.get_list(
		MATERIAL_REQUEST, filters={"name": ["in", names]}, pluck="name", limit_page_length=0
	)
	out = {n: {"count": 0, "first_item": ""} for n in readable}
	if not readable:
		return out
	for row in frappe.get_all(
		"Material Request Item",
		filters={"parent": ["in", readable], "parenttype": MATERIAL_REQUEST},
		fields=["parent", "item_code", "item_name"],
		order_by="parent, idx",
	):
		entry = out[row.parent]
		if not entry["count"]:
			entry["first_item"] = row.item_name or row.item_code
		entry["count"] += 1
	return out


@frappe.whitelist(methods=["POST"])
def save_material_request(
	name: str | None = None,
	project: str | None = None,
	schedule_date: str | None = None,
	items: str | None = None,
):
	"""Create / update a draft Material Request (Purchase type). One project for the
	whole request, stamped on every line + used to anchor the company."""
	items = frappe.parse_json(items) or []
	if not project:
		frappe.throw(_("Pick a project for the request."))

	if name and frappe.db.exists(MATERIAL_REQUEST, name):
		doc = frappe.get_doc(MATERIAL_REQUEST, name)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc(MATERIAL_REQUEST)
		doc.material_request_type = "Purchase"

	doc.company = _company_for(project)
	doc.project = project  # mandatory parent custom field on Material Request in this app
	doc.transaction_date = doc.transaction_date or nowdate()
	doc.schedule_date = schedule_date or doc.schedule_date

	# ERPNext requires a target warehouse on stock lines; the prototype has no
	# warehouse UI, so default to the project's site store (or the company default).
	default_wh = _default_warehouse(doc.company, project)
	doc.set("items", [])
	for row in items:
		if not row.get("item_code") or flt(row.get("qty")) <= 0:
			continue
		doc.append(
			"items",
			{
				"item_code": row.get("item_code"),
				"qty": flt(row.get("qty")),
				"uom": row.get("uom") or None,
				"rate": flt(row.get("rate")),
				"description": row.get("description") or None,
				"schedule_date": row.get("schedule_date") or schedule_date or nowdate(),
				"warehouse": default_wh,
				"project": project,
				**_po_cost_code_fields(row.get("cost_code")),
			},
		)
	if not doc.get("items"):
		frappe.throw(_("Add at least one item with a quantity."))

	doc.save()
	return _serialize_mr(doc)


def _guard_workflow(doctype, label):
	"""Once an active Frappe Workflow governs `doctype`, its lifecycle must flow through the
	workflow (buildsuite_core.api.workflow.apply_action), not these direct docstatus endpoints —
	otherwise docstatus and workflow_state drift apart. The Vue detail views already route to the
	workflow when one is active (useWorkflow); this is the server-side backstop for a direct call."""
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(doctype):
		frappe.throw(_("{0} is governed by a workflow — use a workflow action.").format(label))


@frappe.whitelist(methods=["POST"])
def submit_material_request(name: str):
	_guard_workflow(MATERIAL_REQUEST, _("Material Request"))
	doc = frappe.get_doc(MATERIAL_REQUEST, name)
	doc.check_permission("submit")
	doc.submit()
	return get_material_request(name)


@frappe.whitelist(methods=["POST"])
def cancel_material_request(name: str):
	_guard_workflow(MATERIAL_REQUEST, _("Material Request"))
	doc = frappe.get_doc(MATERIAL_REQUEST, name)
	doc.check_permission("cancel")
	doc.cancel()
	return get_material_request(name)


@frappe.whitelist(methods=["POST"])
def amend_material_request(name: str):
	src = frappe.get_doc(MATERIAL_REQUEST, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled request can be amended."))
	amended = amended_copy(src)
	amended.insert()
	return get_material_request(amended.name)


@frappe.whitelist(methods=["POST"])
def delete_material_request(name: str):
	frappe.delete_doc(MATERIAL_REQUEST, name)
	return {"ok": True}


# ==========================================================================
# Purchase Order
# ==========================================================================


def _po_cost_code_fields(cost_code):
	"""Flatten the picker's cost-code object → the four custom_cost_code_* line fields on
	Purchase Order Item (an ERPNext child, so the fields carry the custom_ prefix). Mirrors
	expense_entry._cost_code_fields; accepts {type, group_code, item_code, label} or None."""
	if not cost_code or not isinstance(cost_code, dict):
		return {
			"custom_cost_code_type": "",
			"custom_cost_code_group": "",
			"custom_cost_code_item": "",
			"custom_cost_code_label": "",
		}
	return {
		"custom_cost_code_type": "Item" if cost_code.get("type") == "item" else "Group",
		"custom_cost_code_group": cost_code.get("group_code") or "",
		"custom_cost_code_item": cost_code.get("item_code") or "",
		"custom_cost_code_label": cost_code.get("label") or "",
	}


def _po_cost_code_obj(it):
	"""Rebuild the picker object from a line's stored custom_cost_code_* fields (inverse of
	_po_cost_code_fields), or None when the line commits against no cost code."""
	if not it.get("custom_cost_code_label"):
		return None
	return {
		"type": (it.get("custom_cost_code_type") or "").lower(),
		"group_code": it.get("custom_cost_code_group") or "",
		"item_code": it.get("custom_cost_code_item") or None,
		"label": it.get("custom_cost_code_label") or "",
	}


def _site_contact(user):
	"""The PO's site contact with their name and mobile. Read here rather than by the SPA: users
	who aren't admins can list Users but don't get their mobile numbers."""
	if not user:
		return None
	row = frappe.db.get_value("User", user, ["full_name", "mobile_no"], as_dict=True)
	if not row:
		return None
	return {"user": user, "full_name": row.full_name or user, "mobile_no": row.mobile_no or ""}


def _serialize_po(doc):
	return {
		"name": doc.name,
		"supplier": doc.supplier,
		"supplier_name": doc.supplier_name,
		"project": doc.project,
		"project_name": _project_name(doc.project),
		"transaction_date": str(doc.transaction_date) if doc.transaction_date else None,
		"schedule_date": str(doc.schedule_date) if doc.schedule_date else None,
		"currency": doc.currency,
		"grand_total": flt(doc.grand_total),
		"total": flt(doc.total),
		"total_taxes_and_charges": flt(doc.total_taxes_and_charges),
		"taxes_and_charges": doc.taxes_and_charges or "",
		"taxes": [
			{
				"charge_type": t.charge_type,
				"account_head": t.account_head,
				"description": t.description,
				"rate": flt(t.rate),
				"tax_amount": flt(t.tax_amount),
				"row_id": t.row_id,
				"category": t.category,
				"add_deduct_tax": t.add_deduct_tax,
			}
			for t in doc.get("taxes") or []
		],
		# The supplier quotation the order was raised from, when it was (the line link is ERPNext's).
		"supplier_quotation": next(
			(it.supplier_quotation for it in doc.items if it.supplier_quotation), None
		),
		"per_received": flt(doc.per_received),
		"per_billed": flt(doc.per_billed),
		"docstatus": doc.docstatus,
		"state": _state(doc),
		"status": doc.status,
		"amended_from": doc.get("amended_from"),
		"terms": doc.terms,
		"tc_name": doc.tc_name,
		"company": doc.company,
		"site_contact": _site_contact(doc.get("custom_site_contact")),
		"items": [
			{
				"name": it.name,
				"item_code": it.item_code,
				"item_name": it.item_name,
				"description": it.description,
				"qty": flt(it.qty),
				"uom": it.uom,
				"rate": flt(it.rate),
				"amount": flt(it.amount),
				"received_qty": flt(it.received_qty),
				"warehouse": it.warehouse,
				"project": it.project,
				"cost_code": _po_cost_code_obj(it),
				"material_request": it.material_request,
				"material_request_item": it.material_request_item,
				"supplier_quotation": it.supplier_quotation,
				"supplier_quotation_item": it.supplier_quotation_item,
			}
			for it in doc.items
		],
	}


def _po_actions(doc):
	if doc.docstatus == 0:
		return ["edit", "submit", "delete"]
	if doc.docstatus == 1:
		actions = ["cancel"]
		if flt(doc.per_received) < 100 and doc.status not in ("On Hold", "Closed"):
			actions.insert(0, "create_receipt")
		return actions
	return ["amend", "delete"]


@frappe.whitelist()
def get_purchase_order(name: str):
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	doc.check_permission("read")
	out = _serialize_po(doc)
	out["actions"] = _po_actions(doc)
	# Something left to bill (received less billed, or ordered less billed with nothing received),
	# counting draft bills too — the PO page offers "+ Create supplier bill" only then.
	from buildsuite_core.api.supplier_bill import has_billable_quantity

	out["billable"] = has_billable_quantity(doc)
	out.update(_po_status_actions(doc))
	return out


def _po_status_actions(doc):
	"""Hold / Resume / Close / Re-open, as ERPNext's desk offers them on a submitted order. ERPNext's
	update_status (hold, resume) checks submit on the order; close_or_unclose_purchase_orders also
	checks write on Purchase Order. While the order's workflow has On Hold / Closed states, its own
	actions do this instead (`workflow_status`) and none is offered here; the hold reason still is."""
	governed = governs_status(PURCHASE_ORDER)
	may_submit = frappe.has_permission(PURCHASE_ORDER, "submit", doc)
	may_submit = doc.docstatus == 1 and bool(may_submit) and not governed
	may_write = frappe.has_permission(PURCHASE_ORDER, "write")
	may_close = may_submit and bool(may_write)
	open_qty = flt(doc.per_received) < 100 or flt(doc.per_billed) < 100
	status = doc.status
	out = {
		"workflow_status": governed,
		"can_hold": may_submit and open_qty and status not in ("On Hold", "Closed", "Delivered"),
		"can_resume": may_submit and status == "On Hold",
		"can_close": may_close and open_qty and status != "Closed",
		"can_reopen": may_close and status == "Closed",
		"hold_reason": None,
		"held_by": None,
		"held_at": None,
	}
	if status == "On Hold":
		comment = _last_status_comment(PURCHASE_ORDER, doc.name, "Comment", HOLD_REASON_PREFIX)
		if comment:
			text = html.unescape(strip_html_tags(comment.content or ""))
			out["hold_reason"] = text[len(HOLD_REASON_PREFIX) :].strip()
			out["held_by"] = comment.owner
			out["held_at"] = str(comment.creation)
	return out


def _erpnext_po_update_status(status, name):
	try:
		from erpnext.buying.doctype.purchase_order.purchase_order import update_status
	except ImportError:  # older ERPNext: the controller method, after the same permission check
		doc = frappe.get_doc(PURCHASE_ORDER, name)
		doc.check_permission("submit")
		doc.update_status(status)
		return
	update_status(status, name)


def _erpnext_po_close_or_unclose(name, status):
	try:
		from erpnext.buying.doctype.purchase_order.purchase_order import close_or_unclose_purchase_orders
	except ImportError:  # older ERPNext: update_status takes Closed / Submitted too
		_erpnext_po_update_status(status, name)
		return
	close_or_unclose_purchase_orders(frappe.as_json([name]), status)


@frappe.whitelist(methods=["POST"])
def set_purchase_order_status(name: str, action: str, reason: str | None = None):
	"""Hold (reason required, kept as ERPNext's "Reason for hold" timeline comment), Resume, Close
	or Re-open a submitted order, through ERPNext's own purchase_order endpoints."""
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	doc.check_permission("submit")
	_refuse_when_workflow_governs(PURCHASE_ORDER)
	flags = _po_status_actions(doc)
	allowed = {"Hold": "can_hold", "Resume": "can_resume", "Close": "can_close", "Re-open": "can_reopen"}
	if action not in allowed:
		frappe.throw(_("Unknown action {0}.").format(action))
	if not flags[allowed[action]]:
		frappe.throw(_("{0} is {1}: it can't be changed that way.").format(doc.name, _(doc.status)))

	if action == "Hold":
		reason = (reason or "").strip()
		if not reason:
			frappe.throw(_("Say why the order is on hold."))
		doc.add_comment("Comment", HOLD_REASON_PREFIX + escape_html(reason))
		_erpnext_po_update_status("On Hold", doc.name)
	elif action == "Resume":
		# ERPNext's desk resumes with "Draft": the status is then worked out again from the order.
		_erpnext_po_update_status("Draft", doc.name)
	elif action == "Close":
		_erpnext_po_close_or_unclose(doc.name, "Closed")
	else:
		_erpnext_po_close_or_unclose(doc.name, "Submitted")
	return get_purchase_order(doc.name)


def _supplier_detail(supplier):
	"""Party block for the PO print view — tax id on the Supplier, contact
	person/phone/email on its native Contact (mirrors _subcontractor_detail)."""
	if not supplier or not frappe.db.exists("Supplier", supplier):
		return None
	detail = {"tax_id": frappe.db.get_value("Supplier", supplier, "tax_id")}
	contact = frappe.get_all(
		"Contact",
		filters=[
			["Dynamic Link", "link_doctype", "=", "Supplier"],
			["Dynamic Link", "link_name", "=", supplier],
		],
		fields=["first_name", "email_id", "mobile_no", "phone"],
		limit=1,
	)
	if contact:
		c = contact[0]
		detail["contact_person"] = c.first_name
		detail["email"] = c.email_id
		detail["phone"] = c.mobile_no or c.phone
	return detail


@frappe.whitelist()
def get_po_print_data(name: str):
	"""A Purchase Order enriched with the party/project detail the in-app print view
	needs (supplier contact + tax id, project code/location). Single fetch so the Vue
	print page mirrors the seeded Frappe Print Format from one payload."""
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	doc.check_permission("read")
	out = _serialize_po(doc)
	out["supplier_detail"] = _supplier_detail(doc.supplier)
	out["project_detail"] = (
		frappe.db.get_value(
			"Project",
			doc.project,
			["custom_project_id", "customer", "location"],
			as_dict=True,
		)
		if doc.project
		else None
	)
	return out


@frappe.whitelist()
def get_mr_for_po(material_request: str):
	"""Prefill payload for a PO raised from an approved Material Request — the
	request's project and its still-to-order lines (qty net of already-ordered)."""
	doc = frappe.get_doc(MATERIAL_REQUEST, material_request)
	doc.check_permission("read")
	if doc.status == "Stopped":
		frappe.throw(_("{0} is stopped: resume the request before ordering from it.").format(doc.name))
	project = _mr_project(doc)
	lines = []
	for it in doc.items:
		remaining = flt(it.qty) - flt(it.ordered_qty)
		if remaining <= 0:
			continue
		lines.append(
			{
				"item_code": it.item_code,
				"item_name": it.item_name,
				"description": it.description,
				"qty": remaining,
				"uom": it.uom,
				"rate": flt(it.rate),
				"cost_code": _po_cost_code_obj(it),
				"material_request_item": it.name,
			}
		)
	return {
		"material_request": doc.name,
		"project": project,
		"project_name": _project_name(project),
		"lines": lines,
	}


@frappe.whitelist(methods=["POST"])
def save_purchase_order(
	name: str | None = None,
	supplier: str | None = None,
	project: str | None = None,
	transaction_date: str | None = None,
	schedule_date: str | None = None,
	items: str | None = None,
	terms: str | None = None,
	tc_name: str | None = None,
	material_request: str | None = None,
	supplier_quotation: str | None = None,
	site_contact: str | None = None,
	taxes_and_charges: str | None = None,
	taxes: str | list | None = None,
):
	"""Create / update a draft Purchase Order. Rate is entered by hand (single
	company currency, conversion 1); line amounts are computed by the controller.

	`transaction_date` is the order's own date: today unless the order was placed earlier, never
	a day still to come. `supplier_quotation` names the quotation a NEW order is raised from: its
	lines carry the quotation line links (api.rfq counts what is ordered from the quotation through
	them) and the order starts with the taxes the supplier quoted.

	`terms` is the PO's own Terms & conditions (rich text, copied from a Terms and Conditions
	template or typed) and `tc_name` the template it came from. Left out (None), the PO keeps the
	terms it has; an empty string clears them.

	`site_contact` is the optional User printed on the PO with their mobile. Likewise, None keeps
	it and an empty string clears it.

	`taxes` are the order's Taxes and Charges rows and `taxes_and_charges` the Purchase Taxes and
	Charges Template they came from. Left out (None), an order keeps the taxes it has, and a new
	one starts with the quotation's taxes or else the company's default template (see
	po_tax_defaults); an empty list clears them."""
	items = frappe.parse_json(items) or []
	if not supplier:
		frappe.throw(_("Pick a supplier."))
	if not project:
		frappe.throw(_("Pick a project."))
	if transaction_date and getdate(transaction_date) > getdate(nowdate()):
		frappe.throw(_("The order date cannot be in the future."))

	is_new = not (name and frappe.db.exists(PURCHASE_ORDER, name))
	if not is_new:
		doc = frappe.get_doc(PURCHASE_ORDER, name)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc(PURCHASE_ORDER)

	company = _company_for(project)
	# Supplier is a global ERPNext party — usable across companies (no cross-company guard).
	doc.supplier = supplier
	doc.company = company
	doc.currency = _company_currency(company)
	doc.conversion_rate = 1
	doc.project = project
	doc.transaction_date = transaction_date or doc.transaction_date or nowdate()
	doc.schedule_date = schedule_date or doc.schedule_date
	if terms is not None:
		doc.terms = terms
		doc.tc_name = tc_name or None
	if site_contact is not None:
		if site_contact and not frappe.db.get_value("User", site_contact, "enabled"):
			frappe.throw(_("Pick an active user as the site contact."))
		doc.custom_site_contact = site_contact or None

	# Stock lines need a delivery warehouse (see save_material_request); default it to the
	# project's site store (or the company default).
	default_wh = _default_warehouse(company, project)
	doc.set("items", [])
	for row in items:
		if not row.get("item_code") or flt(row.get("qty")) <= 0:
			continue
		doc.append(
			"items",
			{
				"item_code": row.get("item_code"),
				"qty": flt(row.get("qty")),
				"uom": row.get("uom") or None,
				"rate": flt(row.get("rate")),
				"description": row.get("description") or None,
				"schedule_date": row.get("schedule_date") or schedule_date or nowdate(),
				"warehouse": default_wh,
				"project": project,
				# ERPNext rolls the ordered qty (and so the request's status) up to the
				# Material Request through the line link, not the request name alone.
				"material_request": row.get("material_request") or material_request or None,
				"material_request_item": row.get("material_request_item") or None,
				# The Supplier Quotation line it was ordered from: api.rfq counts what is already
				# ordered from a quotation through this link (ERPNext keeps no such total).
				"supplier_quotation": row.get("supplier_quotation") or None,
				"supplier_quotation_item": row.get("supplier_quotation_item") or None,
				**_po_cost_code_fields(row.get("cost_code")),
			},
		)
	if not doc.get("items"):
		frappe.throw(_("Add at least one item with a quantity."))

	if taxes is not None:
		_set_po_taxes(doc, taxes_and_charges, frappe.parse_json(taxes) or [])
	elif is_new and supplier_quotation:
		from buildsuite_core.api.rfq import copy_sq_taxes_to_po

		copy_sq_taxes_to_po(doc, supplier_quotation)
	elif is_new:
		template = _default_purchase_tax_template(company)
		_set_po_taxes(doc, template, _purchase_tax_template_rows(template))

	doc.save()
	return _serialize_po(doc)


_TAX_ROW_FIELDS = (
	"charge_type",
	"account_head",
	"description",
	"rate",
	"tax_amount",
	"row_id",
	"category",
	"add_deduct_tax",
)


def _default_purchase_tax_template(company):
	"""The company's default Purchase Taxes and Charges Template (ERPNext's `is_default`), if any."""
	if not company:
		return None
	return frappe.db.get_value(
		"Purchase Taxes and Charges Template", {"company": company, "is_default": 1, "disabled": 0}
	)


def _purchase_tax_template_rows(template):
	if not template:
		return []
	return frappe.get_all(
		"Purchase Taxes and Charges",
		filters={"parent": template, "parenttype": "Purchase Taxes and Charges Template"},
		fields=list(_TAX_ROW_FIELDS),
		order_by="idx",
	)


def _set_po_taxes(doc, template, rows):
	"""Replace the order's Taxes and Charges. A template must belong to the order's company; a row
	with no tax account is skipped."""
	if template:
		tpl_company = frappe.db.get_value("Purchase Taxes and Charges Template", template, "company")
		if not tpl_company:
			frappe.throw(_("Tax template {0} does not exist.").format(template))
		if tpl_company != doc.company:
			frappe.throw(_("Tax template {0} belongs to another company.").format(template))
	doc.taxes_and_charges = template or None
	doc.set("taxes", [])
	for row in rows:
		if not row.get("account_head"):
			continue
		doc.append(
			"taxes",
			{
				"charge_type": row.get("charge_type") or "On Net Total",
				"account_head": row.get("account_head"),
				"description": row.get("description") or row.get("account_head"),
				"rate": flt(row.get("rate")),
				"tax_amount": flt(row.get("tax_amount")) if row.get("charge_type") == "Actual" else 0,
				"row_id": row.get("row_id") or None,
				"category": row.get("category") or "Total",
				"add_deduct_tax": row.get("add_deduct_tax") or "Add",
			},
		)


@frappe.whitelist()
def po_tax_defaults(project: str | None = None, template: str | None = None):
	"""The taxes a new order starts with: the rows of `template` when given, else the company's
	default Purchase Taxes and Charges Template (none when the company has no default). Also the
	order's company, the project's."""
	if not (
		frappe.has_permission(PURCHASE_ORDER, "create") or frappe.has_permission(PURCHASE_ORDER, "write")
	):
		frappe.throw(_("You are not permitted to raise purchase orders."), frappe.PermissionError)
	company = _company_for(project)
	if template:
		if frappe.db.get_value("Purchase Taxes and Charges Template", template, "company") != company:
			frappe.throw(_("Tax template {0} belongs to another company.").format(template))
	else:
		template = _default_purchase_tax_template(company)
	return {
		# The order's company (the project's): the form offers only its templates and tax accounts.
		"company": company,
		"taxes_and_charges": template or "",
		"taxes": [
			{**r, "rate": flt(r.rate), "tax_amount": flt(r.tax_amount)}
			for r in _purchase_tax_template_rows(template)
		],
	}


@frappe.whitelist(methods=["POST"])
def submit_purchase_order(name: str):
	_guard_workflow(PURCHASE_ORDER, _("Purchase Order"))
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	doc.check_permission("submit")
	doc.submit()
	return get_purchase_order(name)


@frappe.whitelist(methods=["POST"])
def cancel_purchase_order(name: str):
	_guard_workflow(PURCHASE_ORDER, _("Purchase Order"))
	doc = frappe.get_doc(PURCHASE_ORDER, name)
	doc.check_permission("cancel")
	doc.cancel()
	return get_purchase_order(name)


@frappe.whitelist(methods=["POST"])
def amend_purchase_order(name: str):
	src = frappe.get_doc(PURCHASE_ORDER, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled order can be amended."))
	amended = amended_copy(src)
	amended.insert()
	return get_purchase_order(amended.name)


def po_committed_by_cost_code(project: str):
	"""Sum of SUBMITTED Purchase Order line amounts for a project, grouped by cost-code group.
	Feeds the BOQ 'Committed' column alongside subcontractor work orders — a submitted PO is
	money committed to a supplier against that BOQ group. Only submitted (docstatus 1) orders
	count; drafts and cancelled orders are excluded. POs are single company currency
	(conversion 1), so the line `amount` is already in company currency."""
	if not project:
		return {}
	pos = frappe.get_all(
		PURCHASE_ORDER,
		filters={"project": project, "docstatus": 1},
		pluck="name",
	)
	if not pos:
		return {}
	rows = frappe.get_all(
		"Purchase Order Item",
		filters={"parent": ["in", pos]},
		fields=["custom_cost_code_group", "amount"],
	)
	out = {}
	for r in rows:
		code = r.custom_cost_code_group or ""
		if not code:
			continue
		out[code] = out.get(code, 0) + (r.amount or 0)
	return out


@frappe.whitelist()
def po_uncoded_committed(project: str):
	"""Money on SUBMITTED Purchase Order lines of a project that carry no cost code, so are in no
	BOQ group's Committed (po_committed_by_cost_code). A cost code is optional on a PO line
	(general consumables have no place in the estimate), so the BOQ states this remainder
	rather than dropping it silently."""
	if not project:
		return 0
	frappe.has_permission("Project", "read", doc=project, throw=True)
	pos = frappe.get_all(PURCHASE_ORDER, filters={"project": project, "docstatus": 1}, pluck="name")
	if not pos:
		return 0
	rows = frappe.get_all(
		"Purchase Order Item",
		filters={"parent": ["in", pos], "custom_cost_code_group": ["is", "not set"]},
		fields=["amount"],
	)
	return flt(sum(flt(r.amount) for r in rows))


@frappe.whitelist(methods=["POST"])
def delete_purchase_order(name: str):
	frappe.delete_doc(PURCHASE_ORDER, name)
	return {"ok": True}


# ==========================================================================
# Purchase Receipt — derived from a submitted Purchase Order
# ==========================================================================


def _make_purchase_receipt(source_po):
	"""ERPNext's PO → Purchase Receipt mapper. Its module moved in newer ERPNext
	(deployed prod may still carry the old location), so import defensively."""
	try:
		from erpnext.buying.doctype.purchase_order.mapper import make_purchase_receipt
	except ImportError:
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
	return make_purchase_receipt(source_po)


def _default_warehouse(company=None, project=None):
	"""A receiving/target warehouse for stock lines — ERPNext requires one on every stock line.
	Prefer the project's own site store (create_warehouse_for_project builds a "<Project> Store"
	per project), so goods land in the project's warehouse rather than a shared default; then
	Stock Settings' default, else the company's first non-group warehouse. Each candidate is kept
	only if it belongs to `company`, so a picker/default never crosses companies."""
	if project:
		from buildsuite_core.utils.stock_entry import get_warehouse_from_project

		wh = get_warehouse_from_project(project)
		if wh and (not company or frappe.db.get_value("Warehouse", wh, "company") == company):
			return wh
	wh = frappe.db.get_single_value("Stock Settings", "default_warehouse")
	if wh and (not company or frappe.db.get_value("Warehouse", wh, "company") == company):
		return wh
	filters = {"is_group": 0, "disabled": 0}
	if company:
		filters["company"] = company
	return frappe.db.get_value("Warehouse", filters, "name")


def _serialize_pr(doc, ordered_by_poi=None):
	ordered_by_poi = ordered_by_poi or {}
	return {
		"name": doc.get("name"),
		"supplier": doc.supplier,
		"supplier_name": doc.supplier_name,
		"project": doc.project,
		"project_name": _project_name(doc.project),
		"posting_date": str(doc.posting_date) if doc.posting_date else None,
		"currency": doc.currency,
		"grand_total": flt(doc.grand_total),
		"per_billed": flt(doc.per_billed),
		"docstatus": doc.docstatus or 0,
		"state": _state(doc),
		"status": doc.get("status") or "Draft",
		"amended_from": doc.get("amended_from"),
		"purchase_order": next((it.purchase_order for it in doc.items if it.purchase_order), None),
		"warehouse": doc.get("set_warehouse")
		or next((it.warehouse for it in doc.items if it.warehouse), None),
		"company": doc.company,
		"items": [
			{
				"name": it.get("name"),
				"item_code": it.item_code,
				"item_name": it.item_name,
				"uom": it.uom,
				"rate": flt(it.rate),
				"received_qty": flt(it.received_qty),
				"ordered_qty": flt(ordered_by_poi.get(it.purchase_order_item, 0)),
				"amount": flt(it.amount),
				"warehouse": it.warehouse,
				"purchase_order": it.purchase_order,
				"purchase_order_item": it.purchase_order_item,
			}
			for it in doc.items
		],
	}


def _ordered_map(items):
	"""PO-item name → its ordered qty, for the 'ordered' column on the receipt form."""
	poi_names = [it.purchase_order_item for it in items if it.purchase_order_item]
	if not poi_names:
		return {}
	rows = frappe.get_all("Purchase Order Item", filters={"name": ["in", poi_names]}, fields=["name", "qty"])
	return {r.name: flt(r.qty) for r in rows}


@frappe.whitelist()
def get_open_purchase_orders():
	"""Submitted POs still awaiting delivery — the pick-list for a new receipt."""
	rows = frappe.get_list(
		PURCHASE_ORDER,
		filters=[
			["docstatus", "=", 1],
			["per_received", "<", 100],
			["status", "not in", ["Closed", "On Hold"]],
		],
		fields=["name", "supplier", "supplier_name", "project", "schedule_date", "grand_total"],
		order_by="transaction_date desc",
	)
	for r in rows:
		r["project_name"] = _project_name(r.project)
	return rows


@frappe.whitelist()
def get_receipt_draft(purchase_order: str):
	"""Build (unsaved) a receipt from a PO so the form shows the remaining-to-receive
	lines, pre-filled with warehouse + PO rate. Nothing is persisted until save."""
	try:
		target = _make_purchase_receipt(purchase_order)
	except Exception as e:  # fully received / closed / permission
		frappe.throw(_("Can't receive against {0}: {1}").format(purchase_order, str(e)))
	# Default to the project's site store, not whatever generic warehouse the PO line carried,
	# so a project's goods land in its own store. The user can still change it on the form.
	default_wh = _default_warehouse(target.company, target.get("project"))
	if default_wh:
		target.set_warehouse = default_wh
	for it in target.items:
		it.warehouse = default_wh or it.warehouse
		# Default the editable received qty to the still-outstanding quantity.
		it.received_qty = flt(it.received_qty) or flt(it.qty)
	return _serialize_pr(target, _ordered_map(target.items))


def _apply_receipt_lines(doc, lines, warehouse=None):
	"""Set each line's received qty from the payload; stamp a warehouse (chosen, else
	the line's own, else the company default) since stock lines require one; drop lines
	left at zero."""
	by_poi = {l.get("purchase_order_item"): l for l in lines if l.get("purchase_order_item")}
	by_item = {}
	for l in lines:
		by_item.setdefault(l.get("item_code"), l)
	# The chosen warehouse wins; otherwise default to the project's site store (over any stale
	# warehouse the PO line carried), then the company default.
	fallback = warehouse or _default_warehouse(doc.company, doc.get("project"))
	for it in doc.items:
		match = by_poi.get(it.purchase_order_item) or by_item.get(it.item_code)
		qty = flt(match.get("received_qty")) if match else 0
		it.received_qty = qty
		it.qty = qty
		it.rejected_qty = 0
		it.warehouse = warehouse or fallback or it.warehouse
	doc.set("items", [it for it in doc.items if flt(it.received_qty) > 0])


@frappe.whitelist(methods=["POST"])
def save_purchase_receipt(
	name: str | None = None,
	purchase_order: str | None = None,
	posting_date: str | None = None,
	warehouse: str | None = None,
	items: str | None = None,
):
	"""Create / update a draft Purchase Receipt against a PO. New receipts are seeded
	from the PO mapper (warehouse, rate, links); the entered received quantities and
	the chosen receiving warehouse are applied and zero lines dropped."""
	lines = frappe.parse_json(items) or []

	if name and frappe.db.exists(PURCHASE_RECEIPT, name):
		doc = frappe.get_doc(PURCHASE_RECEIPT, name)
		doc.check_permission("write")
	elif purchase_order:
		doc = _make_purchase_receipt(purchase_order)
	else:
		frappe.throw(_("Pick a purchase order to receive against."))

	if warehouse:
		doc.set_warehouse = warehouse
	_apply_receipt_lines(doc, lines, warehouse)
	if not doc.get("items"):
		frappe.throw(_("Enter at least one received quantity."))
	doc.posting_date = posting_date or doc.get("posting_date") or nowdate()
	doc.set_posting_time = 1

	doc.save()
	return _serialize_pr(doc, _ordered_map(doc.items))


@frappe.whitelist()
def receipt_purchase_orders(names: str | list | None = None):
	"""{receipt: [purchase orders]} for the receipts the list is showing: ERPNext keeps the PO on
	each receipt LINE (a receipt can take lines from several orders), not on the receipt. Only the
	receipts the user may read are answered; a receipt with no PO maps to []."""
	names = frappe.parse_json(names) if isinstance(names, str) else names
	names = [n for n in (names or []) if isinstance(n, str)][:500]
	if not names:
		return {}
	readable = frappe.get_list(
		PURCHASE_RECEIPT, filters={"name": ["in", names]}, pluck="name", limit_page_length=0
	)
	out = {n: [] for n in readable}
	if not readable:
		return out
	for row in frappe.get_all(
		"Purchase Receipt Item",
		filters={"parent": ["in", readable], "parenttype": PURCHASE_RECEIPT},
		fields=["parent", "purchase_order"],
		order_by="parent, idx",
	):
		if row.purchase_order and row.purchase_order not in out[row.parent]:
			out[row.parent].append(row.purchase_order)
	return out


@frappe.whitelist()
def get_purchase_receipt(name: str):
	doc = frappe.get_doc(PURCHASE_RECEIPT, name)
	doc.check_permission("read")
	out = _serialize_pr(doc, _ordered_map(doc.items))
	if doc.docstatus == 0:
		out["actions"] = ["edit", "submit", "delete"]
	elif doc.docstatus == 1:
		out["actions"] = ["cancel"]
	else:
		out["actions"] = ["amend", "delete"]
	return out


_PHOTO_EXTS = frozenset(("jpg", "jpeg", "png", "gif", "webp", "bmp", "avif", "heic"))


def _is_image(file_url: str | None) -> bool:
	return (file_url or "").split("?")[0].rsplit(".", 1)[-1].lower() in _PHOTO_EXTS


@frappe.whitelist()
def get_purchase_receipt_photos(name: str) -> list[dict]:
	"""The photos taken on site when the delivery was confirmed (prototype S498): the receipt's image
	Files, oldest first, for the web's purchase receipt page. Only for someone who may read the
	receipt; the Files are then read with their own permissions (frappe.get_list)."""
	frappe.get_doc(PURCHASE_RECEIPT, name).check_permission("read")
	files = frappe.get_list(
		"File",
		filters={"attached_to_doctype": PURCHASE_RECEIPT, "attached_to_name": name, "is_folder": 0},
		fields=["name", "file_name", "file_url", "file_size", "owner", "creation"],
		order_by="creation asc",
		limit=100,
	)
	return [f for f in files if _is_image(f.file_url)]


@frappe.whitelist(methods=["POST"])
def submit_purchase_receipt(name: str):
	_guard_workflow(PURCHASE_RECEIPT, _("Purchase Receipt"))
	doc = frappe.get_doc(PURCHASE_RECEIPT, name)
	doc.check_permission("submit")
	doc.submit()
	return get_purchase_receipt(name)


@frappe.whitelist(methods=["POST"])
def cancel_purchase_receipt(name: str):
	_guard_workflow(PURCHASE_RECEIPT, _("Purchase Receipt"))
	doc = frappe.get_doc(PURCHASE_RECEIPT, name)
	doc.check_permission("cancel")
	doc.cancel()
	return get_purchase_receipt(name)


@frappe.whitelist(methods=["POST"])
def amend_purchase_receipt(name: str):
	src = frappe.get_doc(PURCHASE_RECEIPT, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled receipt can be amended."))
	amended = amended_copy(src)
	amended.insert()
	return get_purchase_receipt(amended.name)


@frappe.whitelist(methods=["POST"])
def delete_purchase_receipt(name: str):
	frappe.delete_doc(PURCHASE_RECEIPT, name)
	return {"ok": True}
