# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Whitelisted endpoints for the Subcontract module — Subcontractor Work Order
read/save (its SOV child table can't be written reliably via frappe.client), the
submittable lifecycle (submit / cancel / amend), and the BOQ cost-code picker used
on SOV lines. The Work Order is natively submittable: state is docstatus, not a
manual status field — Draft (0) → Submitted (1) → Cancelled (2), plus Amend."""

import frappe
from frappe import _
from frappe.utils import flt

from buildsuite_core.permissions.work_order import (
	WORK_ORDER,
	WORK_ORDER_LINE,
	blank_rates,
	can_read_rates,
)
from buildsuite_core.sdk.custom_fields import apply_custom_fields, custom_field_values
from buildsuite_core.utils.amend import amended_copy

# docstatus → the label the Vue screens show. There is no "Closed" state anymore.
_WO_STATE = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def _wo_state(doc):
	return _WO_STATE.get(doc.docstatus, "Draft")


_LINE_FIELDS = (
	"scope",
	"trade",
	"cost_code_type",
	"cost_code_group",
	"cost_code_item",
	"cost_code_label",
	"uom",
	"qty",
	"rate",
)


def _available_actions(doc):
	"""Lifecycle actions for the WO's current docstatus (mirrors the prototype):
	Draft → Edit / Submit / Delete; Submitted → Record measurement / Bill progress /
	Cancel; Cancelled → Amend / Delete."""
	if doc.docstatus == 0:
		return ["edit", "submit", "delete"]
	if doc.docstatus == 1:
		return ["record_measurement", "bill_progress", "cancel"]
	return ["amend", "delete"]


def _serialize(doc):
	"""The work order as the screens read it. Its money (Total Value, each line's Rate and Amount) is
	null for a user without the level-1 read (the site team: permissions/work_order)."""
	visible = can_read_rates()
	out = {
		**custom_field_values(doc),
		"name": doc.name,
		"subcontractor": doc.subcontractor,
		"subcontractor_name": doc.subcontractor_name,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None,
		"date": str(doc.date) if doc.date else None,
		"delivery_type": doc.delivery_type,
		"billing_basis": doc.billing_basis or "Measured Quantity",
		"retention_percent": doc.retention_percent,
		"docstatus": doc.docstatus,
		"status": _wo_state(doc),
		"amended_from": doc.get("amended_from"),
		"terms_template": doc.terms_template,
		"terms": doc.terms,
		"total_value": doc.total_value,
		"company": doc.company,
		"lines": [
			{
				"name": r.name,
				"scope": r.scope,
				"trade": r.trade,
				"cost_code_type": r.cost_code_type,
				"cost_code_group": r.cost_code_group,
				"cost_code_item": r.cost_code_item,
				"cost_code_label": r.cost_code_label,
				"uom": r.uom,
				"qty": r.qty,
				"rate": r.rate,
				"amount": r.amount,
			}
			for r in doc.lines
		],
	}
	blank_rates(out, WORK_ORDER, visible)
	for line in out["lines"]:
		blank_rates(line, WORK_ORDER_LINE, visible)
	return out


@frappe.whitelist()
def get_work_order(name: str):
	"""A Work Order with its SOV lines and the workflow actions available now."""
	doc = frappe.get_doc(WORK_ORDER, name)
	doc.check_permission("read")
	out = _serialize(doc)
	# The detail page's Subcontractor card shows the trade under the name. Read live from the
	# Supplier so a changed trade shows without re-saving the WO.
	out["subcontractor_trade"] = (
		frappe.db.get_value("Supplier", doc.subcontractor, "custom_trade") if doc.subcontractor else None
	) or ""
	out["actions"] = _available_actions(doc)
	return out


def _subcontractor_detail(supplier):
	"""Party block for the WO print view. A subcontractor is a Supplier (type=Subcontractor);
	trade + tax id live on the Supplier, contact person/phone/email on its native Contact."""
	if not supplier or not frappe.db.exists("Supplier", supplier):
		return None
	sup = frappe.db.get_value("Supplier", supplier, ["custom_trade", "tax_id"], as_dict=True) or {}
	detail = {"trade": sup.get("custom_trade"), "tax_id": sup.get("tax_id")}
	contact = frappe.get_all(
		"Contact",
		filters=[
			["Dynamic Link", "link_doctype", "=", "Supplier"],
			["Dynamic Link", "link_name", "=", supplier],
		],
		fields=["name", "first_name", "email_id", "mobile_no", "phone"],
		limit=1,
	)
	if contact:
		c = contact[0]
		detail["contact_person"] = c.first_name
		detail["email"] = c.email_id
		detail["phone"] = c.mobile_no or c.phone
	return detail


@frappe.whitelist()
def get_wo_print_data(name: str):
	"""A Work Order enriched with the party/project detail the in-app print view needs
	(subcontractor contact + tax ids, project code/client/location). Single fetch so the
	Vue print page mirrors the seeded Frappe Print Format from one payload."""
	doc = frappe.get_doc(WORK_ORDER, name)
	doc.check_permission("read")
	out = _serialize(doc)
	out["subcontractor_detail"] = _subcontractor_detail(doc.subcontractor)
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


@frappe.whitelist(methods=["POST"])
def save_work_order(
	name: str | None = None,
	subcontractor: str | None = None,
	project: str | None = None,
	date: str | None = None,
	delivery_type: str | None = None,
	billing_basis: str | None = None,
	retention_percent: str | float | None = None,
	terms_template: str | None = None,
	terms: str | None = None,
	lines: str | None = None,
	custom_fields: str | None = None,
):
	"""Create or update a Work Order (header + SOV lines). Line amounts + the total
	are computed by the controller."""
	lines = frappe.parse_json(lines) or []

	if name and frappe.db.exists(WORK_ORDER, name):
		doc = frappe.get_doc(WORK_ORDER, name)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc(WORK_ORDER)

	doc.subcontractor = subcontractor
	doc.project = project
	doc.date = date
	doc.delivery_type = delivery_type
	if billing_basis:
		doc.billing_basis = billing_basis
	if retention_percent is not None:
		doc.retention_percent = retention_percent
	doc.terms_template = terms_template
	doc.terms = terms

	doc.set("lines", [])
	for row in lines:
		doc.append("lines", {k: row.get(k) for k in _LINE_FIELDS})
	apply_custom_fields(doc, custom_fields)  # an installed app's Custom Fields (allow-listed)

	doc.save()  # create/write permission enforced by Frappe
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def submit_work_order(name: str):
	"""Submit a draft Work Order — it becomes committed cost (docstatus 1)."""
	doc = frappe.get_doc(WORK_ORDER, name)
	doc.check_permission("submit")
	doc.submit()
	return get_work_order(name)


@frappe.whitelist(methods=["POST"])
def cancel_work_order(name: str):
	"""Cancel a submitted Work Order (blocked by the controller if MBs/Bills reference it)."""
	doc = frappe.get_doc(WORK_ORDER, name)
	doc.check_permission("cancel")
	doc.cancel()
	return get_work_order(name)


@frappe.whitelist(methods=["POST"])
def amend_work_order(name: str):
	"""Amend a cancelled Work Order — a fresh editable Draft copy linked via amended_from; the
	original stays Cancelled."""
	src = frappe.get_doc(WORK_ORDER, name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled work order can be amended."))
	amended = amended_copy(src)
	amended.flags.ignore_permissions = True
	amended.insert()
	return get_work_order(amended.name)


@frappe.whitelist()
def get_wo_transitions(name: str):
	"""Lifecycle actions available for this Work Order (kept for the Vue action bar)."""
	doc = frappe.get_doc(WORK_ORDER, name)
	doc.check_permission("read")
	return _available_actions(doc)


@frappe.whitelist()
def committed_by_cost_code(project: str):
	"""Total SUBMITTED commitment for a project grouped by cost-code group — the BOQ
	'Committed' column. Combines both commitment sources: Subcontractor Work Order lines
	(committed to subcontractors) and Purchase Order lines (committed to suppliers). Only
	submitted (docstatus 1) documents count; drafts and cancelled ones are excluded."""
	if not project:
		return {}
	# The project's commitments are read whole (get_all) for whoever may read the project: its team
	# sees all of its orders (permissions/purchase_order), so the figure is theirs.
	frappe.has_permission("Project", "read", doc=project, throw=True)
	out = {}
	wos = frappe.get_all(
		WORK_ORDER,
		filters={"project": project, "docstatus": 1},
		pluck="name",
	)
	if wos:
		rows = frappe.get_all(
			"Subcontractor Work Order Line",
			filters={"parent": ["in", wos]},
			fields=["cost_code_group", "amount"],
		)
		for r in rows:
			code = r.cost_code_group or ""
			if not code:
				continue
			out[code] = out.get(code, 0) + (r.amount or 0)

	# Purchase Orders commit against the same BOQ groups (S384); fold their submitted lines in.
	from buildsuite_core.api.procurement_docs import po_committed_by_cost_code

	for code, amount in (po_committed_by_cost_code(project) or {}).items():
		out[code] = out.get(code, 0) + amount
	return out


@frappe.whitelist()
def committed_by_cost_item(project: str):
	"""Total SUBMITTED commitment for a project per BOQ item code: the BOQ 'Committed' cell on an
	item row. Same two sources as committed_by_cost_code (Subcontractor Work Order lines and
	Purchase Order lines), counting only lines coded to an item; a line coded to the group alone
	stays in the group figure. Keyed by item code, like the Actual column's by_item."""
	if not project:
		return {}
	frappe.has_permission("Project", "read", doc=project, throw=True)
	from buildsuite_core.api.procurement_docs import PURCHASE_ORDER

	out = {}
	sources = (
		(WORK_ORDER, "Subcontractor Work Order Line", "cost_code_item"),
		(PURCHASE_ORDER, "Purchase Order Item", "custom_cost_code_item"),
	)
	for parent_doctype, line_doctype, item_field in sources:
		parents = frappe.get_all(parent_doctype, filters={"project": project, "docstatus": 1}, pluck="name")
		if not parents:
			continue
		for r in frappe.get_all(
			line_doctype,
			filters={"parent": ["in", parents], item_field: ["is", "set"]},
			fields=[item_field, "amount"],
		):
			code = r.get(item_field)
			out[code] = out.get(code, 0) + flt(r.amount)
	return out


@frappe.whitelist()
def committed_for_code(project: str, group_code: str | None = None, item_code: str | None = None):
	"""The submitted documents behind one cost-code group's Committed figure — the BOQ
	'Committed' drill-down, mirroring committed_by_cost_code's two sources line by line:
	Subcontractor Work Order lines (committed to subcontractors) and Purchase Order lines
	(committed to suppliers). Returns ``{entries, total}``; each entry carries the source doctype +
	name, the party, a description, its cost-code label and the committed amount. With item_code,
	the lines coded to that BOQ item instead (the item row's drill-down, matching
	committed_by_cost_item)."""
	if not project or not (group_code or item_code):
		return {"entries": [], "total": 0}
	# As committed_by_cost_code: whoever may read the project sees what is committed on it.
	frappe.has_permission("Project", "read", doc=project, throw=True)
	from buildsuite_core.api.procurement_docs import PURCHASE_ORDER

	entries = []

	# --- Subcontractor Work Order lines -----------------------------------
	wos = frappe.get_all(
		WORK_ORDER,
		filters={"project": project, "docstatus": 1},
		fields=["name", "subcontractor_name", "subcontractor"],
	)
	wo_by_name = {w.name: w for w in wos}
	if wo_by_name:
		for line in frappe.get_all(
			"Subcontractor Work Order Line",
			filters={
				"parent": ["in", list(wo_by_name)],
				**({"cost_code_item": item_code} if item_code else {"cost_code_group": group_code}),
			},
			fields=["parent", "scope", "cost_code_item", "cost_code_label", "amount"],
		):
			wo = wo_by_name[line.parent]
			entries.append(
				{
					"source_doctype": WORK_ORDER,
					"source_name": line.parent,
					"party": wo.subcontractor_name or wo.subcontractor or "",
					"description": line.scope or "",
					"cost_code_label": line.cost_code_label or line.cost_code_item or group_code,
					"amount": flt(line.amount),
				}
			)

	# --- Purchase Order lines ---------------------------------------------
	pos = frappe.get_all(
		PURCHASE_ORDER,
		filters={"project": project, "docstatus": 1},
		fields=["name", "supplier_name", "supplier"],
	)
	po_by_name = {p.name: p for p in pos}
	if po_by_name:
		for line in frappe.get_all(
			"Purchase Order Item",
			filters={
				"parent": ["in", list(po_by_name)],
				**(
					{"custom_cost_code_item": item_code}
					if item_code
					else {"custom_cost_code_group": group_code}
				),
			},
			fields=[
				"parent",
				"item_name",
				"description",
				"custom_cost_code_item",
				"custom_cost_code_label",
				"amount",
			],
		):
			po = po_by_name[line.parent]
			entries.append(
				{
					"source_doctype": PURCHASE_ORDER,
					"source_name": line.parent,
					"party": po.supplier_name or po.supplier or "",
					"description": line.item_name or line.description or "",
					"cost_code_label": line.custom_cost_code_label
					or line.custom_cost_code_item
					or group_code,
					"amount": flt(line.amount),
				}
			)

	entries.sort(key=lambda e: e["amount"], reverse=True)
	return {"entries": entries, "total": sum(e["amount"] for e in entries)}


@frappe.whitelist()
def subcontract_actual_by_cost_code(project: str):
	"""Sum of SUBMITTED Subcontractor Bill line `this_period_amount` for a project, grouped by
	cost-code group. Feeds the BOQ 'Actual' — the subcontracted spend billed so far. It is ADDED
	to (never replaces) the task-progress actuals. Only submitted (docstatus 1) bills count."""
	if not project:
		return {}
	bills = frappe.get_all(
		"Subcontractor Bill",
		filters={"project": project, "docstatus": 1},
		pluck="name",
	)
	if not bills:
		return {}
	rows = frappe.get_all(
		"Subcontractor Bill Line",
		filters={"parent": ["in", bills]},
		fields=["cost_code_group", "this_period_amount"],
	)
	out = {}
	for r in rows:
		code = r.cost_code_group or ""
		if not code:
			continue
		out[code] = out.get(code, 0) + (r.this_period_amount or 0)
	return out


@frappe.whitelist()
def get_project_cost_codes(project: str):
	"""BOQ groups + items for a project, as pickable cost codes for SOV lines, for anyone who may
	read the project (the cost-code pickers on every form that codes a line to the estimate)."""
	if not project:
		return []
	frappe.has_permission("Project", "read", doc=project, throw=True)
	return project_cost_codes(project)


def project_cost_codes(project):
	"""The project's cost codes, with no permission check: for server-side validation of a
	document being saved (a code must be on the estimate), which reads no data back to the user.

	Only APPROVED BOQs count — a Work Order must not be costed against a draft/submitted
	(unapproved) BOQ line."""
	if not project:
		return []
	boqs = frappe.get_all("BOQ", filters={"project": project, "status": "Approved"}, pluck="name")
	if not boqs:
		return []

	# group name by (boq, code) so items can show their group.
	groups = frappe.get_all("BOQ Group", filters={"boq": ["in", boqs]}, fields=["name", "code", "group_name"])
	group_code_by_name = {g.name: g.code for g in groups}

	out = []
	for g in sorted(groups, key=lambda g: g.code or ""):
		out.append(
			{
				"type": "Group",
				"group_code": g.code,
				"item_code": "",
				"label": f"{g.code} · {g.group_name}",
			}
		)
	items = frappe.get_all(
		"BOQ Item",
		filters={"boq": ["in", boqs]},
		fields=["code", "description", "boq_group"],
		order_by="code asc",
	)
	for it in items:
		desc = (it.description or "")[:50]
		out.append(
			{
				"type": "Item",
				"group_code": group_code_by_name.get(it.boq_group, ""),
				"item_code": it.code,
				"label": f"{it.code} · {desc}",
			}
		)
	return out


# ---------------------------------------------------------------------------
# Measurement Book — site measurements against a Work Order's SOV lines. Each
# entry records Nos x L x B x D -> quantity (or a directly-typed quantity), with
# deduction rows subtracting. Certified books are the source of measured-to-date.
# ---------------------------------------------------------------------------

MEASUREMENT_BOOK = "Measurement Book"

_MB_ENTRY_FIELDS = (
	"description",
	"work_order_line",
	"cost_code_type",
	"cost_code_group",
	"cost_code_item",
	"cost_code_label",
	"uom",
	"nos",
	"length",
	"breadth",
	"depth",
	"quantity",
	"is_deduction",
	"source_manpower_rows",
)


def _serialize_mb(doc):
	# Project name + the WO's subcontractor / delivery type surface on the MB
	# header (second line + the Project and Work Order summary cards).
	project_name = frappe.db.get_value("Project", doc.project, "project_name") if doc.project else None
	wo = (
		frappe.db.get_value(
			WORK_ORDER, doc.work_order, ["subcontractor", "subcontractor_name", "delivery_type"], as_dict=True
		)
		if doc.work_order
		else None
	) or {}
	return {
		**custom_field_values(doc),
		"name": doc.name,
		"work_order": doc.work_order,
		"project": doc.project,
		"project_name": project_name,
		"subcontractor": wo.get("subcontractor"),
		"subcontractor_name": wo.get("subcontractor_name"),
		"delivery_type": wo.get("delivery_type"),
		"date": str(doc.date) if doc.date else None,
		"measured_by": doc.measured_by,
		"certified_by": doc.certified_by,
		"status": doc.status,
		"remarks": doc.remarks,
		"measured_total": doc.measured_total,
		"company": doc.company,
		"entries": [
			{
				"name": r.name,
				"description": r.description,
				"work_order_line": r.work_order_line,
				"cost_code_type": r.cost_code_type,
				"cost_code_group": r.cost_code_group,
				"cost_code_item": r.cost_code_item,
				"cost_code_label": r.cost_code_label,
				"uom": r.uom,
				"nos": r.nos,
				"length": r.length,
				"breadth": r.breadth,
				"depth": r.depth,
				"quantity": r.quantity,
				"is_deduction": r.is_deduction,
				"source_manpower_rows": r.source_manpower_rows,
			}
			for r in doc.entries
		],
	}


@frappe.whitelist()
def get_work_order_lines(work_order: str):
	"""A Work Order's SOV lines (id + scope + stored cost code + uom) — used to
	pick which line a measurement entry is against, and to default its code/uom."""
	if not work_order:
		return []
	doc = frappe.get_doc(WORK_ORDER, work_order)
	doc.check_permission("read")
	return [
		{
			"name": r.name,
			"scope": r.scope,
			"trade": r.trade,
			"cost_code_type": r.cost_code_type,
			"cost_code_group": r.cost_code_group,
			"cost_code_item": r.cost_code_item,
			"cost_code_label": r.cost_code_label,
			"uom": r.uom,
		}
		for r in doc.lines
	]


@frappe.whitelist()
def get_measurement_book(name: str):
	"""A Measurement Book with its entries + the parent WO's lines (for labels)."""
	doc = frappe.get_doc(MEASUREMENT_BOOK, name)
	doc.check_permission("read")
	out = _serialize_mb(doc)
	out["wo_lines"] = get_work_order_lines(doc.work_order) if doc.work_order else []
	return out


@frappe.whitelist(methods=["POST"])
def save_measurement_book(
	name: str | None = None,
	work_order: str | None = None,
	project: str | None = None,
	date: str | None = None,
	measured_by: str | None = None,
	remarks: str | None = None,
	entries: str | None = None,
	custom_fields: str | None = None,
):
	"""Create or update a Measurement Book (header + entries). Only Draft books
	are editable — Certified books feed billed quantity, so editing is blocked."""
	entries = frappe.parse_json(entries) or []

	if name and frappe.db.exists(MEASUREMENT_BOOK, name):
		doc = frappe.get_doc(MEASUREMENT_BOOK, name)
		doc.check_permission("write")
		if doc.status != "Draft":
			frappe.throw(_("Only Draft measurement books can be edited. Revert to Draft first."))
	else:
		doc = frappe.new_doc(MEASUREMENT_BOOK)

	doc.work_order = work_order
	doc.project = project
	doc.date = date
	doc.measured_by = measured_by
	doc.remarks = remarks

	doc.set("entries", [])
	for row in entries:
		doc.append("entries", {k: row.get(k) for k in _MB_ENTRY_FIELDS})

	apply_custom_fields(doc, custom_fields)  # an installed app's Custom Fields (allow-listed)
	doc.save()
	return _serialize_mb(doc)


@frappe.whitelist()
def certify_measurement_book(name: str):
	"""Certify a Draft measurement book — stamps the certifier and locks it."""
	doc = frappe.get_doc(MEASUREMENT_BOOK, name)
	doc.check_permission("write")
	if doc.status == "Certified":
		return _serialize_mb(doc)
	doc.status = "Certified"
	doc.certified_by = frappe.session.user
	doc.save()
	return _serialize_mb(doc)


@frappe.whitelist(methods=["POST"])
def revert_measurement_book(name: str):
	"""Send a Certified measurement book back to Draft (clears the certifier). Refused once a
	submitted Subcontractor Bill has billed what it measured (see `_bills_consuming_mb`)."""
	doc = frappe.get_doc(MEASUREMENT_BOOK, name)
	doc.check_permission("write")
	if doc.status == "Certified":
		billed_on = _bills_consuming_mb(doc)
		if billed_on:
			frappe.throw(
				_("This measurement is already billed on {0} - cancel the bill first.").format(
					", ".join(billed_on)
				),
				title=_("Already billed"),
			)
	doc.status = "Draft"
	doc.certified_by = None
	doc.save()
	return _serialize_mb(doc)


def _bills_consuming_mb(mb):
	"""The SUBMITTED Subcontractor Bills that have consumed this certified measurement book.

	A bill consumes an MB in one of two ways:
	- a manpower (man-day) bill is raised FROM one MB and names it in `source_measurement_book`;
	- a measured-quantity bill claims, per SOV line, up to the work order's certified
	  measured-to-date (the sum over ALL its certified MBs) less what earlier bills billed. It
	  does not record which MB it drew on, so the MB counts as consumed when sending it back to
	  Draft would leave a line's measured-to-date below what submitted bills have billed on it.
	  Those bills (the ones claiming quantity on such a line) are returned.
	Cancelled and draft bills never count."""
	bill = frappe.qb.DocType("Subcontractor Bill")
	billed = set(
		frappe.get_all(
			"Subcontractor Bill",
			filters={"source_measurement_book": mb.name, "docstatus": 1},
			pluck="name",
		)
	)
	if mb.work_order:
		this_mb = {}
		for e in mb.entries:
			if e.work_order_line:
				this_mb[e.work_order_line] = this_mb.get(e.work_order_line, 0) + (
					-1 if e.is_deduction else 1
				) * flt(e.quantity)
		lines = [k for k, v in this_mb.items() if v > 0]
		if lines:
			measured = get_wo_measurements(mb.work_order).get("measured_by_line", {})
			line = frappe.qb.DocType("Subcontractor Bill Line")
			rows = (
				frappe.qb.from_(line)
				.join(bill)
				.on(bill.name == line.parent)
				.select(bill.name, line.work_order_line, line.this_period_qty)
				.where(bill.work_order == mb.work_order)
				.where(bill.docstatus == 1)
				.where(line.parenttype == "Subcontractor Bill")
				.where(line.work_order_line.isin(lines))
				.where(line.this_period_qty > 0)
				.run(as_dict=True)
			)
			billed_qty = {}
			for r in rows:
				billed_qty[r.work_order_line] = billed_qty.get(r.work_order_line, 0) + flt(r.this_period_qty)
			short = {
				ln for ln in lines if billed_qty.get(ln, 0) > flt(measured.get(ln, 0)) - this_mb[ln] + 1e-9
			}
			billed |= {r.name for r in rows if r.work_order_line in short}
	return sorted(billed)


@frappe.whitelist()
def get_wo_measurements(work_order: str):
	"""Measurement Books against a Work Order + certified measured-to-date per SOV
	line. Powers the WO detail's Measurements tab and its 'measured to date' column."""
	if not work_order:
		return {"books": [], "measured_by_line": {}}

	books = frappe.get_all(
		MEASUREMENT_BOOK,
		filters={"work_order": work_order},
		fields=["name", "date", "status", "measured_total"],
		order_by="date desc",
	)
	entry_counts = {}
	measured_by_line = {}
	for b in books:
		rows = frappe.get_all(
			"Measurement Book Entry",
			filters={"parent": b.name},
			fields=["work_order_line", "quantity", "is_deduction"],
		)
		entry_counts[b.name] = len(rows)
		if b.status != "Certified":
			continue
		for r in rows:
			line = r.work_order_line or ""
			signed = (-1 if r.is_deduction else 1) * (r.quantity or 0)
			measured_by_line[line] = measured_by_line.get(line, 0) + signed

	for b in books:
		b["entries_count"] = entry_counts.get(b.name, 0)

	return {"books": books, "measured_by_line": measured_by_line}


@frappe.whitelist()
def get_wo_billed_by_line(work_order: str):
	"""Billed-to-date per SOV line of a Work Order: the sum of `this_period_amount` on the lines
	of its SUBMITTED Subcontractor Bills (drafts haven't billed anything yet, cancelled ones
	billed nothing). Only bills the caller may read count. Powers the WO detail's Billed and
	% Complete columns."""
	frappe.get_doc(WORK_ORDER, work_order).check_permission("read")
	if not frappe.has_permission("Subcontractor Bill", "read"):
		return {}  # e.g. the Estimator reads work orders but no bills: nothing billed to show
	bills = frappe.get_list(
		"Subcontractor Bill",
		filters={"work_order": work_order, "docstatus": 1},
		pluck="name",
	)
	if not bills:
		return {}
	line = frappe.qb.DocType("Subcontractor Bill Line")
	rows = (
		frappe.qb.from_(line)
		.select(line.work_order_line, line.this_period_amount)
		.where(line.parenttype == "Subcontractor Bill")
		.where(line.parent.isin(bills))
		.run(as_dict=True)
	)
	out = {}
	for r in rows:
		if r.work_order_line:
			out[r.work_order_line] = out.get(r.work_order_line, 0) + flt(r.this_period_amount)
	return out


# ---------------------------------------------------------------------------
# Subcontractor master CRUD — a subcontractor is a native ERPNext Supplier tagged
# supplier_type="Subcontractor". Trade + tax id live on the Supplier; contact person /
# phone / email live on its native Contact (via utils.party). These endpoints own the
# join so the Vue master screens read/write all of it in one call.
# ---------------------------------------------------------------------------
from buildsuite_core.utils.party import primary_contact, upsert_primary_contact

SUBCONTRACTOR_TYPE = "Subcontractor"


def _serialize_subcontractor(sup):
	contact = primary_contact("Supplier", sup.name)
	return {
		"name": sup.name,
		"subcontractor_name": sup.supplier_name,
		"trade": sup.get("custom_trade") or "",
		"tax_id": sup.get("tax_id") or "",
		"status": "Inactive" if sup.get("disabled") else "Active",
		"contact_person": contact["contact_person"],
		"phone": contact["phone"],
		"email": contact["email"],
	}


@frappe.whitelist()
def list_subcontractors():
	"""All subcontractor Suppliers with their trade, tax id and primary-contact details.
	Suppliers are global parties (no company field), so the list is never company-scoped."""
	rows = frappe.get_all(
		"Supplier",
		filters={"supplier_type": SUBCONTRACTOR_TYPE},
		fields=["name", "supplier_name", "custom_trade", "tax_id", "disabled"],
		order_by="supplier_name asc",
		limit_page_length=0,
	)
	return [_serialize_subcontractor(frappe._dict(r)) for r in rows]


@frappe.whitelist()
def get_subcontractor(name: str):
	sup = frappe.get_doc("Supplier", name)
	sup.check_permission("read")
	return _serialize_subcontractor(sup)


@frappe.whitelist(methods=["POST"])
def create_subcontractor(
	subcontractor_name: str,
	trade: str | None = None,
	tax_id: str | None = None,
	status: str = "Active",
	contact_person: str | None = None,
	phone: str | None = None,
	email: str | None = None,
	custom_fields: str | None = None,
):
	doc = frappe.new_doc("Supplier")
	doc.supplier_name = (subcontractor_name or "").strip()
	doc.supplier_type = SUBCONTRACTOR_TYPE
	doc.supplier_group = SUBCONTRACTOR_TYPE
	doc.custom_trade = trade
	doc.tax_id = tax_id
	doc.disabled = 1 if status == "Inactive" else 0
	apply_custom_fields(doc, custom_fields)  # an installed app's Custom Fields (allow-listed)
	doc.insert()
	upsert_primary_contact("Supplier", doc.name, doc.supplier_name, contact_person, phone, email)
	return _serialize_subcontractor(doc)


@frappe.whitelist(methods=["POST"])
def update_subcontractor(
	name: str,
	subcontractor_name: str | None = None,
	trade: str | None = None,
	tax_id: str | None = None,
	status: str | None = None,
	contact_person: str | None = None,
	phone: str | None = None,
	email: str | None = None,
):
	doc = frappe.get_doc("Supplier", name)
	doc.check_permission("write")
	if subcontractor_name is not None:
		doc.supplier_name = subcontractor_name.strip()
	if trade is not None:
		doc.custom_trade = trade
	if tax_id is not None:
		doc.tax_id = tax_id
	if status is not None:
		doc.disabled = 1 if status == "Inactive" else 0
	doc.save()
	upsert_primary_contact("Supplier", doc.name, doc.supplier_name, contact_person, phone, email)
	return _serialize_subcontractor(doc)


@frappe.whitelist()
def measurement_book_entry_counts():
	"""Entry count per Measurement Book, for the list view's Entries column. Scoped to the
	MBs the user can read (child rows aren't directly listable by non-admins)."""
	mbs = frappe.get_list("Measurement Book", pluck="name", limit_page_length=0)
	if not mbs:
		return {}
	rows = frappe.get_all(
		"Measurement Book Entry",
		filters={"parenttype": "Measurement Book", "parent": ["in", mbs]},
		fields=["parent"],
		limit_page_length=0,
	)
	out = {}
	for r in rows:
		out[r.parent] = out.get(r.parent, 0) + 1
	return out


@frappe.whitelist(methods=["POST"])
def send_back_measurement_book(name: str, reason: str):
	"""Return a Draft measurement book to whoever measured it, with a reason. It stays Draft (it
	has no submitted state); the reason is on its timeline and on their to-do list."""
	from buildsuite_core.utils.send_back import record_send_back, require_reason

	reason = require_reason(reason)
	doc = frappe.get_doc(MEASUREMENT_BOOK, name)
	doc.check_permission("write")
	if doc.status != "Draft":
		frappe.throw(_("Only a Draft measurement book can be sent back."))
	record_send_back(doc, reason, doc.measured_by or doc.owner, _("Measurement book"))
	return _serialize_mb(doc)
