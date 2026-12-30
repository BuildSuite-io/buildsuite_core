# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Material Consumption — a Stock Entry whose purpose is "Material Issue".

The purpose, not the Stock Entry Type: a site may add its own type (e.g. "Site Issue") with the
Material Issue purpose, and those entries are consumption too.

Draft -> Submit -> Cancel -> Amend. Submitting is what moves the stock. When a
site configures a Frappe Workflow for Stock Entry, submit and cancel refuse here
and its transitions take over — see api/workflow.py.

The store is derived from the project, never sent by the client: Warehouse
carries a `project` link and `create_warehouse_for_project` builds one per
project. Same rule the Desk client scripts follow.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from buildsuite_core.sdk.custom_fields import apply_custom_fields, custom_field_values
from buildsuite_core.utils import cost_code
from buildsuite_core.utils.amend import amended_copy
from buildsuite_core.utils.consumption_account import apply_consumption_account
from buildsuite_core.utils.expense_booking import books_on_invoice, refuse_issue_by_hand
from buildsuite_core.utils.list_filters import parse_list_filters
from buildsuite_core.utils.project import default_company
from buildsuite_core.utils.stock_entry import get_warehouse_from_project

STOCK_ENTRY = "Stock Entry"
MATERIAL_ISSUE = "Material Issue"

DOCSTATUS_BY_STATUS = {"Draft": 0, "Submitted": 1, "Cancelled": 2}

# No rate, and no uom: ERPNext fills uom from the item, and a client-sent one
# would scale transfer_qty by its conversion factor.
_ITEM_FIELDS = ("item_code", "qty")


@frappe.whitelist()
def get_site_stock(project: str) -> dict:
	"""Items on hand at a project's store.

	`actual_qty`, not `projected_qty` — material on order cannot be issued.
	"""
	# A non-string arrives from JSON as a Frappe operator filter and would select
	# another project's store.
	warehouse = get_warehouse_from_project(project) if isinstance(project, str) and project else None
	if not warehouse:
		# Projects predating the warehouse hook have none — the form explains it.
		return {"warehouse": None, "rows": [], "today": nowdate()}

	# get_list for Warehouse user permissions; its page length defaults to 20.
	rows = frappe.get_list(
		"Bin",
		filters={"warehouse": warehouse, "actual_qty": [">", 0]},
		fields=["item_code", "item_code.item_name", "actual_qty as available", "stock_uom as uom"],
		order_by="item_code asc",
		limit_page_length=0,
	)
	whole = _whole_number_uoms(r.uom for r in rows)
	for r in rows:
		r.whole_number = r.uom in whole
	# `today` is the site's day: the latest posting date a consumption may take.
	# `books_on_invoice`: this project's bills book its material, so nothing is issued by hand.
	return {
		"warehouse": warehouse,
		"rows": rows,
		"today": nowdate(),
		"books_on_invoice": books_on_invoice(project),
	}


def _whole_number_uoms(uoms) -> set:
	"""The UOMs among these marked "Must be Whole Number" (a quantity in them cannot be a fraction)."""
	from buildsuite_core.utils.uom import whole_number_uoms

	return whole_number_uoms(uoms)


@frappe.whitelist()
def get_material_consumption(name: str) -> dict:
	"""One entry with its items — a list read would not return child rows."""
	doc = _material_issue(name)
	doc.check_permission("read")  # get_doc does not check; only get_list does
	return _serialize(doc)


@frappe.whitelist()
def list_material_consumption(
	start: int = 0,
	page_length: int = 10,
	search: str | None = None,
	project: str | None = None,
	filters: str | None = None,
	status: str | None = None,
) -> dict:
	"""One page of Material Issue entries + total_count for the pager. `filters` is the list's dynamic
	Add-filter tuples (JSON), applied on top of the Material Issue scope; `status` is Draft,
	Submitted or Cancelled. The search matches the entry's id, its remarks or any of its items.

	Company: an entry's company follows its project, so a list read for one project is not
	company-scoped (the project already pins the company; scoping it to the working company would
	hide every entry of a project under another company). Without a project, the list is scoped to
	the working company while company awareness is on, like every company-aware list."""
	from buildsuite_core.utils.project import company_scope

	filter_list = parse_list_filters(filters)
	filter_list.append(["purpose", "=", MATERIAL_ISSUE])
	if project and isinstance(project, str):
		filter_list.append(["project", "=", project])
	else:
		scope = company_scope()
		if scope:
			filter_list.append(["company", "=", scope])
	if isinstance(status, str) and status in DOCSTATUS_BY_STATUS:
		filter_list.append(["docstatus", "=", DOCSTATUS_BY_STATUS[status]])
	if search and isinstance(search, str) and search.strip():
		filter_list.append(["name", "in", _names_matching(search.strip(), filter_list) or [""]])

	fields = [
		"name",
		"posting_date",
		"project",
		"from_warehouse",
		"owner",
		"docstatus",
		"custom_cost_code_label as cost_code_label",
	]
	if frappe.get_meta(STOCK_ENTRY).has_field("workflow_state"):
		fields.append("workflow_state")  # a site's approval workflow names the state
	rows = frappe.get_list(
		STOCK_ENTRY,
		filters=filter_list,
		fields=fields,
		order_by="posting_date desc, name desc",
		start=cint(start),
		page_length=cint(page_length),
	)
	total_count = frappe.get_list(
		STOCK_ENTRY,
		filters=filter_list,
		fields=[{"COUNT": "name", "as": "count"}],
	)[0].count

	_attach_items(rows)
	return {"rows": rows, "total_count": total_count}


def _names_matching(text: str, filter_list: list) -> list:
	"""Entries in scope whose id, remarks or one of whose items matches `text`."""
	like = f"%{text}%"
	names = set(
		frappe.get_list(
			STOCK_ENTRY,
			filters=filter_list,
			or_filters=[["name", "like", like], ["remarks", "like", like]],
			pluck="name",
			limit_page_length=0,
		)
	)
	# The items' parents, kept to the entries in scope by the outer read (frappe.get_list).
	names.update(
		frappe.get_all(
			"Stock Entry Detail",
			or_filters=[["item_code", "like", like], ["item_name", "like", like]],
			pluck="parent",
			parent_doctype=STOCK_ENTRY,
		)
	)
	return list(names)


@frappe.whitelist(methods=["POST"])
def save_material_consumption(
	project: str | None = None,
	items: str | None = None,
	cost_code: str | None = None,
	name: str | None = None,
	custom_fields: str | None = None,
	posting_date: str | None = None,
) -> dict:
	"""Create or update a draft Material Issue. Saving never submits it: posting is a separate
	step (submit_material_consumption, or the workflow's action).

	`posting_date` is optional: the day the material was used, today or earlier (a future day is
	refused, as ERPNext refuses one on a Purchase Receipt). A date given is kept (ERPNext's "Edit
	Posting Date and Time"); without one, Stock Entry posts on the day it is submitted. Whether
	that day is still open (Stock Settings' frozen date, back-dating role) is ERPNext's check on
	submit. A quantity in a UOM marked "Must be Whole Number" cannot be a fraction: ERPNext checks
	it on save (validate_uom_is_integer)."""
	rows = _parse_items(items)
	date = _posting_date(posting_date)
	if not project or not isinstance(project, str):
		frappe.throw(_("Project is required."))
	refuse_issue_by_hand(project)
	if not rows:
		frappe.throw(_("Add at least one item."))

	warehouse = get_warehouse_from_project(project)
	if not warehouse:
		frappe.throw(_("This project has no store, so nothing can be issued from it."))

	if name:
		if not frappe.db.exists(STOCK_ENTRY, name):
			# A stale id would otherwise create a second entry.
			frappe.throw(_("Consumption {0} no longer exists.").format(name))
		doc = _material_issue(name)
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft can be edited."))
	else:
		doc = frappe.new_doc(STOCK_ENTRY)
		doc.stock_entry_type = MATERIAL_ISSUE

	doc.project = project
	# The project's company, not the user's default — the store was created under
	# the project's company, and a mismatch fails validation on a multi-company site.
	doc.company = frappe.db.get_value("Project", project, "company") or default_company()
	doc.from_warehouse = warehouse
	if date:
		doc.set_posting_time = 1
		doc.posting_date = date
	_apply_cost_code(doc, cost_code)

	doc.set("items", [])
	for row in rows:
		doc.append("items", {**{k: row.get(k) for k in _ITEM_FIELDS}, "s_warehouse": warehouse})

	# The cost goes to the site consumption account, not ERPNext's Stock Adjustment fallback.
	apply_consumption_account(doc)
	apply_custom_fields(doc, custom_fields)  # an installed app's Custom Fields (allow-listed)
	doc.save()
	return _serialize(doc)


def _posting_date(value):
	"""The posting date asked for, or None. A date that does not parse, or a future one, is refused."""
	if not value:
		return None
	if not isinstance(value, str):
		frappe.throw(_("Invalid posting date."))
	try:
		date = getdate(value)
	except (ValueError, frappe.ValidationError):
		frappe.throw(_("Invalid posting date."))
	if date > getdate(nowdate()):
		frappe.throw(_("Posting Date cannot be future date"))
	return date


def _guard_workflow():
	"""An active workflow owns submit and cancel; stop these endpoints bypassing it."""
	from buildsuite_core.api.workflow import workflow_active

	if workflow_active(STOCK_ENTRY):
		frappe.throw(_("Stock Entry is governed by a workflow — use a workflow action."))


@frappe.whitelist(methods=["POST"])
def submit_material_consumption(name: str) -> dict:
	"""Post the issue. ERPNext rejects it here if the store holds too little."""
	_guard_workflow()
	doc = _material_issue(name)
	# A draft saved before the consumption account existed still holds Stock Adjustment.
	apply_consumption_account(doc)
	doc.submit()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def cancel_material_consumption(name: str) -> dict:
	"""Reverse a posted issue — the quantities go back to the store."""
	_guard_workflow()
	doc = _material_issue(name)
	doc.cancel()
	return _serialize(doc)


@frappe.whitelist(methods=["POST"])
def amend_material_consumption(name: str) -> dict:
	"""A draft copy of a cancelled issue; the original stays cancelled."""
	src = _material_issue(name)
	src.check_permission("amend")
	if src.docstatus != 2:
		frappe.throw(_("Only a cancelled entry can be amended."))
	if frappe.db.exists(STOCK_ENTRY, {"amended_from": name}):
		frappe.throw(_("This entry is already amended."))

	amended = amended_copy(src)
	apply_consumption_account(amended)  # an entry posted before the fix carries Stock Adjustment
	amended.insert()
	return _serialize(amended)


def _material_issue(name: str):
	"""Load a Stock Entry, refusing any whose purpose is not Material Issue (whatever its type)."""
	doc = frappe.get_doc(STOCK_ENTRY, name)
	if doc.purpose != MATERIAL_ISSUE:
		frappe.throw(_("{0} is not a Material Issue.").format(name))
	return doc


def _serialize(doc) -> dict:
	whole = _whole_number_uoms(r.uom for r in doc.items)
	return {
		**custom_field_values(doc),
		"name": doc.name,
		"project": doc.project,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name"),
		"posting_date": str(doc.posting_date) if doc.posting_date else None,
		"set_posting_time": cint(doc.get("set_posting_time")),
		"purpose": doc.purpose,
		"stock_entry_type": doc.stock_entry_type,
		"from_warehouse": doc.from_warehouse,
		"company": doc.company,
		"workflow_state": doc.get("workflow_state"),
		"owner_name": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"owner": doc.owner,
		"docstatus": doc.docstatus,
		"amended_from": doc.amended_from,
		"source_bill": doc.get("custom_source_bill"),
		# Made when the project changed how it books; cancelled only once it has changed back.
		"locked_at_switch": bool(cint(doc.get("custom_booked_at_switch")) and books_on_invoice(doc.project)),
		"booked_at_switch": cint(doc.get("custom_booked_at_switch")),
		"source_entry": doc.get("custom_source_entry"),
		"cost_code_type": doc.get("custom_cost_code_type"),
		"cost_code_group": doc.get("custom_cost_code_group"),
		"cost_code_item": doc.get("custom_cost_code_item"),
		"cost_code_label": doc.get("custom_cost_code_label"),
		"items": [
			{
				"item_code": r.item_code,
				"item_name": r.item_name,
				"qty": r.qty,
				"uom": r.uom,
				"whole_number": r.uom in whole,
			}
			for r in doc.items
		],
	}


def _parse_items(payload) -> list:
	"""A JSON object parses to a truthy _dict and would iterate its keys."""
	rows = frappe.parse_json(payload) or []
	if not isinstance(rows, list):
		frappe.throw(_("Expected a list of items."))

	rows = [r for r in rows if r and r.get("item_code")]
	if any(flt(r.get("qty")) <= 0 for r in rows):
		frappe.throw(_("Every item needs a quantity above zero."))
	return rows


def _apply_cost_code(doc, payload) -> None:
	"""Flatten the picker's selection. The group is kept even for an item pick,
	so cost rolls up either way."""
	cc = frappe.parse_json(payload) if payload else None
	doc.update(cost_code.to_fields(cc if isinstance(cc, dict) else None, "custom_"))


def _attach_items(rows: list) -> None:
	"""Stamp each entry with its items — one query for the page.

	`parent_doctype` is required; this Frappe version rejects `parent=`.
	"""
	if not rows:
		return

	lines = frappe.get_all(
		"Stock Entry Detail",
		filters={"parent": ["in", [r.name for r in rows]]},
		fields=["parent", "item_name", "item_code", "qty", "uom"],
		order_by="idx asc",
		parent_doctype=STOCK_ENTRY,
	)
	by_parent: dict[str, list[dict]] = {}
	for line in lines:
		by_parent.setdefault(line.parent, []).append(
			{"label": line.item_name or line.item_code, "qty": line.qty, "uom": line.uom}
		)
	for row in rows:
		row.items = by_parent.get(row.name, [])
