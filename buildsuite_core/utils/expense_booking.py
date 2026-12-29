# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""When a project's material cost is booked: on consumption, or on the supplier's bill.

	On Consumption        material is stock at the site until a Material Issue says it was used; the
	                      issue books the cost (api/material_consumption.py). The default.
	On Purchase Invoice   nobody records consumption. Submitting the bill books the cost: BuildSuite
	                      issues the billed quantity from the store in the same step.

ERPNext keeps stock and accounts together, so a bill cannot simply charge the project and leave the
stock standing. The cost is therefore always a Material Issue; in the second mode BuildSuite makes it.
Those entries name what made them (custom_source_bill / custom_source_entry), are never edited or
cancelled on their own, and are reversed by a Material Receipt whose rows name the issue row they
reverse (custom_reversed_row), so a quantity can't be reversed twice.

The site setting is the default for NEW projects. Each project keeps its own mode, stamped when it is
made, so changing the setting never changes how a running project books cost.

What happens on such a project:
	bill, material not received    the bill receives it into the project's store, then it is issued
	bill, material received        the billed quantity is issued from where it was received
	received, not billed           stays in stock, waiting for its bill; moved to another such project
	                               before the bill comes, the bill charges that project
	debit note (return)            the returned quantity is put back in stock and leaves with the return
	stock arriving another way     (a transfer from a central store, a Material Receipt) is issued on
	                               arrival: no bill for this project will follow
	moving material already booked a Material Transfer ticked "Move material already booked": the
	                               quantity comes back into stock at the rate it was booked, moves,
	                               and is issued to the other project when that one books on the bill
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime

from buildsuite_core.utils.consumption_account import apply_consumption_account
from buildsuite_core.utils.stock_entry import get_warehouse_from_project

ON_CONSUMPTION = "On Consumption"
ON_INVOICE = "On Purchase Invoice"
MODES = (ON_CONSUMPTION, ON_INVOICE)

SETTINGS = "BuildSuite Core Settings"
SETTINGS_FIELD = "project_expense_booking"
PROJECT_FIELD = "custom_expense_booking"

STOCK_ENTRY = "Stock Entry"
DETAIL = "Stock Entry Detail"
PI = "Purchase Invoice"
ISSUE = "Material Issue"
RECEIPT = "Material Receipt"
TRANSFER = "Material Transfer"

COST_CODE_FIELDS = (
	"custom_cost_code_type",
	"custom_cost_code_group",
	"custom_cost_code_item",
	"custom_cost_code_label",
)
_TOLERANCE = 1e-6


# --------------------------------------------------------------------------- #
# The mode
# --------------------------------------------------------------------------- #
def site_default() -> str:
	"""The mode a new project starts with."""
	return frappe.get_cached_doc(SETTINGS).get(SETTINGS_FIELD) or ON_CONSUMPTION


def project_mode(project: str | None) -> str:
	"""How this project books material cost. A project made before the setting has no value: On
	Consumption, as it always worked."""
	# has_field: a site mid-upgrade, before the custom field syncs.
	if not project or not frappe.get_meta("Project").has_field(PROJECT_FIELD):
		return ON_CONSUMPTION
	return frappe.db.get_value("Project", project, PROJECT_FIELD) or ON_CONSUMPTION


def books_on_invoice(project: str | None) -> bool:
	return project_mode(project) == ON_INVOICE


def set_on_insert(doc, method=None):
	"""before_insert for Project: a sub-project follows its parent, any other project the setting."""
	if doc.get(PROJECT_FIELD):
		return
	parent = doc.get("parent_project")
	doc.set(PROJECT_FIELD, project_mode(parent) if parent else site_default())


def validate_mode_change(doc, method=None):
	"""validate for Project: the mode is fixed once material has moved or been billed, or part of the
	cost would be booked one way and part the other."""
	if doc.is_new():
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	if (before.get(PROJECT_FIELD) or ON_CONSUMPTION) == (doc.get(PROJECT_FIELD) or ON_CONSUMPTION):
		return
	if _has_material_transactions(doc.name):
		frappe.throw(
			_(
				"{0} already has material received, billed or used, so when its material cost is booked can no longer be changed."
			).format(doc.get("project_name") or doc.name)
		)


def _has_material_transactions(project: str) -> bool:
	stores = frappe.get_all("Warehouse", filters={"project": project}, pluck="name")
	if stores and frappe.db.exists("Stock Ledger Entry", {"warehouse": ["in", stores], "is_cancelled": 0}):
		return True
	if frappe.db.exists("Stock Ledger Entry", {"project": project, "is_cancelled": 0}):
		return True
	bills = frappe.get_all(
		"Purchase Invoice Item",
		filters={"project": project, "docstatus": 1},
		pluck="item_code",
		distinct=True,
	)
	return any(_is_stock_item(item) for item in bills if item)


# --------------------------------------------------------------------------- #
# Purchase Invoice
# --------------------------------------------------------------------------- #
def prepare_bill(doc, method=None):
	"""before_validate for Purchase Invoice: decide whether the bill also receives its material.
	A bill of material nobody has received does (Update Stock, into the project's store); a bill of
	material already received does not. ERPNext has one switch for the whole bill, so a bill that is
	part one and part the other is refused when it is submitted."""
	if doc.get("is_return"):
		return  # a debit note keeps the switch of the bill it returns
	rows = _booked_rows(doc)
	if not rows:
		return

	to_receive, partly = [], []
	for row in rows:
		left = _received_not_billed(row, doc.name)
		if left >= flt(row.qty) - _TOLERANCE:
			continue
		(partly if left > _TOLERANCE else to_receive).append((row, left))

	doc.update_stock = 0
	submitting = doc.docstatus == 1
	if partly:
		if submitting:
			row, left = partly[0]
			frappe.throw(
				_(
					"Row {0}: only {1} {2} of {3} has been received and not yet billed. Record the receipt of the rest, or bill the received quantity only."
				).format(row.idx, _qty(left), row.uom or "", row.item_name or row.item_code)
			)
		return
	if not to_receive:
		return

	booked = {id(r) for r in rows}
	others = [r for r in doc.items if id(r) not in booked and _is_stock_item(r.item_code)]
	if len(to_receive) < len(rows) or others:
		if submitting:
			row = to_receive[0][0]
			frappe.throw(
				_(
					"Row {0}: {1} has not been received, but other material on this bill has, or is for a project or store that books it differently. Record its receipt first, or put it on a separate bill."
				).format(row.idx, row.item_name or row.item_code)
			)
		return

	doc.update_stock = 1
	for row, _left in to_receive:
		row.warehouse = _store(_row_project(doc, row))


def book_bill(doc, method=None):
	"""on_submit for Purchase Invoice: issue the billed material to its project."""
	if doc.get("is_return"):
		return  # reverse_returned_material did its part before the return moved the stock
	groups: dict[tuple, list] = {}
	posted = _posted(doc)
	used: dict = {}  # taken by this bill's earlier lines, not yet in the Bin
	for row in _booked_rows(doc):
		project, code = _row_project(doc, row), _po_line_cost_code(row)
		qty = _billed_stock_qty(row)
		if cint(doc.update_stock):
			parts = [_part(project, row.warehouse, qty, code)]
		else:
			warehouse, received_on = _where_received(row, project)
			parts = _where_it_is_now(row, project, warehouse, qty, code, used)
			# A bill dated before the material arrived: it can only leave the store once it is there.
			posted = max(posted, received_on) if received_on else posted
		for part in parts:
			groups.setdefault((part.project, part.code), []).append(
				{
					"item_code": row.item_code,
					"qty": part.qty,
					"s_warehouse": part.warehouse,
					"cost_center": row.cost_center,
					"allow_zero_valuation_rate": 0 if flt(row.rate) else 1,
					"custom_moved_row": part.moved_row,
				}
			)
	for (project, code), rows in groups.items():
		_post(ISSUE, project, doc.company, posted, rows, code, {"custom_source_bill": doc.name})


def reverse_returned_material(doc, method=None):
	"""before_submit for a debit note: the returned quantity comes off the project's cost and back into
	the store, from where the return (this note, or a Purchase Receipt return) takes it out."""
	if not doc.get("is_return") or not doc.get("return_against"):
		return
	needs: dict[str, dict] = {}
	for row in _booked_rows(doc):
		qty = _billed_stock_qty(row)
		if qty > _TOLERANCE:
			by_item = needs.setdefault(_row_project(doc, row), {})
			by_item[row.item_code] = by_item.get(row.item_code, 0) + qty
	posted = _posted(doc)
	for project, by_item in needs.items():
		# A bill from before this mode booked nothing here, so there is nothing to take back.
		if frappe.db.exists(
			STOCK_ENTRY, {"custom_source_bill": doc.return_against, "project": project, "docstatus": 1}
		):
			_reverse(
				project, by_item, doc.company, posted, {"custom_source_bill": doc.name}, doc.return_against
			)


def unbook_bill(doc, method=None):
	"""before_cancel for Purchase Invoice: the material goes back in stock before the bill takes it
	out again."""
	_cancel_made_by("custom_source_bill", doc.name, ISSUE)


def unreverse_returned_material(doc, method=None):
	"""on_cancel for a debit note: the return has put its quantity back in stock; book it again."""
	_cancel_made_by("custom_source_bill", doc.name, RECEIPT)


def _booked_rows(doc) -> list:
	"""The bill's lines that book material cost here: stock items for a project in this mode. A
	drop-shipped line never enters stock: ERPNext charges it to the project itself."""
	return [
		row
		for row in doc.get("items")
		if row.item_code
		and books_on_invoice(_row_project(doc, row))
		and _is_stock_item(row.item_code)
		and not (
			row.get("po_detail")
			and frappe.db.get_value("Purchase Order Item", row.po_detail, "delivered_by_supplier")
		)
	]


def _row_project(doc, row) -> str | None:
	return row.get("project") or doc.get("project")


def _is_stock_item(item_code: str) -> bool:
	item = frappe.get_cached_value("Item", item_code, ["is_stock_item", "is_fixed_asset"], as_dict=True)
	return bool(item and item.is_stock_item and not item.is_fixed_asset)


def _received_not_billed(row, bill: str | None) -> float:
	"""How much of a bill line (in its own UOM) has arrived and is not on another submitted bill."""
	if row.get("purchase_receipt"):
		return flt(row.qty)  # ERPNext holds the bill to what the receipt has
	if not row.get("po_detail"):
		return 0.0
	received = flt(frappe.db.get_value("Purchase Order Item", row.po_detail, "received_qty"))
	billed = sum(
		flt(q)
		for q in frappe.get_all(
			"Purchase Invoice Item",
			filters={"po_detail": row.po_detail, "docstatus": 1, "parent": ["!=", bill or ""]},
			pluck="qty",
		)
	)
	return max(received - billed, 0.0)


def _where_received(row, project: str) -> tuple:
	"""(warehouse, when) of the latest receipt of a bill line."""
	filters = (
		{"name": row.pr_detail}
		if row.get("pr_detail")
		else {"purchase_order_item": row.get("po_detail"), "docstatus": 1, "qty": [">", 0]}
	)
	line = frappe.get_all(
		"Purchase Receipt Item",
		filters=filters,
		fields=["parent", "warehouse"],
		order_by="creation desc",
		limit=1,
	)
	if not line:
		return _store(project), None
	return line[0].warehouse, _posted(
		frappe.db.get_value(
			"Purchase Receipt", line[0].parent, ["posting_date", "posting_time"], as_dict=True
		)
	)


def _part(project, warehouse, qty, code, moved_row=None):
	return frappe._dict(project=project, warehouse=warehouse, qty=qty, code=code, moved_row=moved_row)


def _where_it_is_now(row, project, warehouse, qty, code, used) -> list:
	"""Where a billed quantity is, and so which project it is charged to. Normally where it was
	received. What has left there since, before its bill came, went by transfer:

		to another project in this mode   it is charged to that project, from its store
		anywhere else                     it is that store's stock now, or was booked on arrival;
		                                  nothing more to book
	"""
	key = (warehouse, row.item_code)
	on_hand = flt(
		frappe.db.get_value("Bin", {"item_code": row.item_code, "warehouse": warehouse}, "actual_qty")
	) - used.get(key, 0)
	here = min(qty, max(on_hand, 0.0))
	parts = []
	if here > _TOLERANCE:
		used[key] = used.get(key, 0) + here
		parts.append(_part(project, warehouse, here, code))
	missing = qty - here
	for moved in _moved_unbilled(warehouse, row.item_code) if missing > _TOLERANCE else []:
		take = min(missing, moved.left - used.get(moved.name, 0))
		if take <= _TOLERANCE:
			continue
		used[moved.name] = used.get(moved.name, 0) + take
		missing -= take
		target = _store_project(moved.t_warehouse)
		if books_on_invoice(target) and not moved.booked:
			its_code = tuple(moved.get(f) or "" for f in COST_CODE_FIELDS)
			parts.append(_part(target, moved.t_warehouse, take, its_code, moved.name))
		if missing <= _TOLERANCE:
			break
	if missing > _TOLERANCE:
		# Not explained by a transfer: let ERPNext refuse it, naming the item and the warehouse.
		parts.append(_part(project, warehouse, missing, code))
	return parts


def _moved_unbilled(warehouse, item_code) -> list:
	"""Transfers of an item out of a warehouse, other than of material already booked, newest first:
	`left` is what no bill has charged yet, `booked` whether it was booked when it arrived."""
	entry, detail = frappe.qb.DocType(STOCK_ENTRY), frappe.qb.DocType(DETAIL)
	rows = (
		frappe.qb.from_(detail)
		.join(entry)
		.on(entry.name == detail.parent)
		.select(
			detail.name,
			detail.parent,
			detail.t_warehouse,
			detail.transfer_qty,
			*[entry[f] for f in COST_CODE_FIELDS],
		)
		.where(entry.docstatus == 1)
		.where(entry.purpose == TRANSFER)
		.where(entry.custom_move_booked == 0)
		.where(detail.s_warehouse == warehouse)
		.where(detail.item_code == item_code)
		.orderby(entry.posting_date, order=frappe.qb.desc)
		.orderby(entry.creation, order=frappe.qb.desc)
	).run(as_dict=True)
	charged = _sum_by_link("custom_moved_row", [r.name for r in rows])
	for r in rows:
		r.left = flt(r.transfer_qty) - charged.get(r.name, 0)
		r.booked = bool(
			frappe.db.exists(STOCK_ENTRY, {"custom_source_entry": r.parent, "purpose": ISSUE, "docstatus": 1})
		)
	return rows


def _billed_stock_qty(row) -> float:
	return abs(flt(row.stock_qty) or flt(row.qty) * (flt(row.conversion_factor) or 1))


def _po_line_cost_code(row) -> tuple:
	"""The cost code of the purchase order line a bill line is for (empty for a direct bill)."""
	code = (
		frappe.db.get_value("Purchase Order Item", row.po_detail, COST_CODE_FIELDS)
		if row.get("po_detail")
		else None
	)
	return tuple(c or "" for c in code) if code else ("",) * len(COST_CODE_FIELDS)


# --------------------------------------------------------------------------- #
# Stock Entry
# --------------------------------------------------------------------------- #
def validate_stock_entry(doc, method=None):
	"""validate for Stock Entry: consumption is not recorded by hand on a project whose bills book it,
	and only a transfer out of such a project can move material already booked."""
	if doc.flags.made_by_expense_booking:
		return
	if doc.purpose == ISSUE:
		for row in doc.items:
			refuse_issue_by_hand(_store_project(row.s_warehouse))
	if not cint(doc.get("custom_move_booked")):
		return
	if doc.purpose != TRANSFER:
		doc.custom_move_booked = 0
		return
	for row in doc.items:
		source = _store_project(row.s_warehouse)
		if not books_on_invoice(source):
			frappe.throw(
				_(
					"Row {0}: only a project that books material cost on the supplier's bill has material already booked to move."
				).format(row.idx)
			)
		if _store_project(row.t_warehouse) == source:
			frappe.throw(_("Row {0}: the material is already on that project.").format(row.idx))


def refuse_issue_by_hand(project: str | None) -> None:
	"""Consumption recorded on such a project would book its material twice."""
	if books_on_invoice(project):
		frappe.throw(
			_(
				"{0} books material cost when the supplier's bill is submitted, so its material is not issued by hand."
			).format(frappe.db.get_value("Project", project, "project_name") or project)
		)


def take_back_moved_material(doc, method=None):
	"""before_submit for Stock Entry: a transfer of material already booked first brings it back into
	the source store, off that project's cost."""
	if doc.flags.made_by_expense_booking or not cint(doc.get("custom_move_booked")):
		return
	needs: dict[str, dict] = {}
	warehouses = {}
	for row in doc.items:
		project = _store_project(row.s_warehouse)
		by_item = needs.setdefault(project, {})
		by_item[row.item_code] = by_item.get(row.item_code, 0) + _stock_qty(row)
		warehouses[(project, row.item_code)] = row.s_warehouse
	for project, by_item in needs.items():
		_reverse(
			project,
			by_item,
			doc.company,
			_posted(doc),
			{"custom_source_entry": doc.name},
			warehouses={item: warehouses[(project, item)] for item in by_item},
		)


def book_arrival(doc, method=None):
	"""on_submit for Stock Entry: material arriving at a project in this mode other than through its
	supplier is booked now, since no bill for it will follow. The exception is material moving, not yet
	billed, from another project in this mode: it waits for its bill at the new site."""
	if doc.flags.made_by_expense_booking or doc.purpose not in (TRANSFER, RECEIPT):
		return
	groups: dict[str, list] = {}
	for row in doc.items:
		project = _store_project(row.t_warehouse)
		if not books_on_invoice(project):
			continue
		if (
			doc.purpose == TRANSFER
			and not cint(doc.get("custom_move_booked"))
			and books_on_invoice(_store_project(row.s_warehouse))
		):
			continue
		groups.setdefault(project, []).append(
			{
				"item_code": row.item_code,
				"qty": _stock_qty(row),
				"s_warehouse": row.t_warehouse,
				"cost_center": row.cost_center,
				"allow_zero_valuation_rate": 0 if flt(row.valuation_rate) else 1,
			}
		)
	code = tuple(doc.get(f) or "" for f in COST_CODE_FIELDS)
	for project, rows in groups.items():
		_post(ISSUE, project, doc.company, _posted(doc), rows, code, {"custom_source_entry": doc.name})


def before_cancel_stock_entry(doc, method=None):
	"""An entry BuildSuite made goes with what made it; one a person made first takes back what it
	booked at the destination."""
	if doc.flags.made_by_expense_booking:
		return
	source = doc.get("custom_source_bill") or doc.get("custom_source_entry")
	if source:
		frappe.throw(
			_("{0} was made by {1}. Cancel {1} instead, and this is cancelled with it.").format(
				doc.name, source
			)
		)
	_cancel_made_by("custom_source_entry", doc.name, ISSUE)


def on_cancel_stock_entry(doc, method=None):
	"""The transfer is undone and its quantity is back at the source: book it there again."""
	if not doc.flags.made_by_expense_booking:
		_cancel_made_by("custom_source_entry", doc.name, RECEIPT)


def _store_project(warehouse: str | None) -> str | None:
	return frappe.get_cached_value("Warehouse", warehouse, "project") if warehouse else None


def _stock_qty(row) -> float:
	return flt(row.transfer_qty) or flt(row.qty) * (flt(row.conversion_factor) or 1)


def _posted(doc):
	return get_datetime(f"{doc.posting_date} {doc.posting_time or '00:00:00'}")


# --------------------------------------------------------------------------- #
# What is booked, and taking it back
# --------------------------------------------------------------------------- #
def booked_rows(project: str, items=None, bill: str | None = None, lock: bool = False) -> list:
	"""The project's material booked without a consumption entry and not taken back since: one row per
	issue line, `left` in stock UOM, newest first (what is still lying at a site is most likely the
	latest delivery)."""
	entry, detail = frappe.qb.DocType(STOCK_ENTRY), frappe.qb.DocType(DETAIL)
	query = (
		frappe.qb.from_(detail)
		.join(entry)
		.on(entry.name == detail.parent)
		.select(
			detail.name,
			detail.item_code,
			detail.item_name,
			detail.stock_uom,
			detail.transfer_qty,
			detail.basic_rate,
			detail.s_warehouse,
			detail.expense_account,
			detail.cost_center,
			*[entry[f] for f in COST_CODE_FIELDS],
		)
		.where(entry.docstatus == 1)
		.where(entry.purpose == ISSUE)
		.where(entry.project == project)
		.where((entry.custom_source_bill != "") | (entry.custom_source_entry != ""))
		.orderby(entry.posting_date, order=frappe.qb.desc)
		.orderby(entry.creation, order=frappe.qb.desc)
		.orderby(detail.idx)
	)
	if items is not None:
		query = query.where(detail.item_code.isin(list(items) or [""]))
	if bill:
		query = query.where(entry.custom_source_bill == bill)
	if lock:
		query = query.for_update()
	rows = query.run(as_dict=True)
	taken = _taken_back([r.name for r in rows])
	for r in rows:
		r.left = flt(r.transfer_qty) - taken.get(r.name, 0)
	return [r for r in rows if r.left > _TOLERANCE]


def _taken_back(issue_rows: list) -> dict:
	"""{issue row: quantity reversed by submitted receipts}."""
	return _sum_by_link("custom_reversed_row", issue_rows)


def _sum_by_link(field, names: list) -> dict:
	"""{row named in `field`: the quantity of the submitted rows naming it}."""
	out: dict[str, float] = {}
	if names:
		for r in frappe.get_all(
			DETAIL,
			filters={field: ["in", names], "docstatus": 1},
			fields=[field, "transfer_qty"],
			parent_doctype=STOCK_ENTRY,
		):
			out[r[field]] = out.get(r[field], 0) + flt(r.transfer_qty)
	return out


def _reverse(project, by_item, company, posted, source, bill=None, warehouses=None):
	"""Take quantities off the project's booked cost and back into stock, at the rate, account and cost
	code each was booked with."""
	groups: dict[tuple, list] = {}
	remaining = dict(by_item)
	for r in booked_rows(project, items=by_item, bill=bill, lock=True):
		take = min(r.left, remaining[r.item_code])
		if take <= _TOLERANCE:
			continue
		remaining[r.item_code] -= take
		groups.setdefault(tuple(r.get(f) or "" for f in COST_CODE_FIELDS), []).append(
			{
				"item_code": r.item_code,
				"qty": take,
				"t_warehouse": (warehouses or {}).get(r.item_code) or r.s_warehouse,
				"basic_rate": flt(r.basic_rate),
				"set_basic_rate_manually": 1,
				"allow_zero_valuation_rate": 0 if flt(r.basic_rate) else 1,
				"expense_account": r.expense_account,
				"cost_center": r.cost_center,
				"custom_reversed_row": r.name,
			}
		)
	for item, short in remaining.items():
		if short > _TOLERANCE:
			frappe.throw(
				_("Only {0} of {1} is booked to {2} and still there; {3} was asked for.").format(
					_qty(by_item[item] - short),
					frappe.get_cached_value("Item", item, "item_name") or item,
					frappe.db.get_value("Project", project, "project_name") or project,
					_qty(by_item[item]),
				)
			)
	for code, rows in groups.items():
		_post(RECEIPT, project, company, posted, rows, code, source)


def _post(purpose, project, company, posted, rows, code, source):
	"""Make and submit one stock entry. It follows from a document the person was allowed to submit, so
	it does not ask for their Stock Entry rights (an accountant has none)."""
	from buildsuite_core.api.workflow import submitted_state

	doc = frappe.new_doc(STOCK_ENTRY)
	doc.update(
		{
			"stock_entry_type": purpose,
			"purpose": purpose,
			"company": company,
			"project": project,
			"set_posting_time": 1,
			"posting_date": posted.date(),
			"posting_time": posted.time(),
			**source,
			**dict(zip(COST_CODE_FIELDS, code, strict=True)),
		}
	)
	for row in rows:
		uom = frappe.get_cached_value("Item", row["item_code"], "stock_uom")
		doc.append("items", {**row, "uom": uom, "stock_uom": uom, "conversion_factor": 1, "project": project})
	apply_consumption_account(doc)
	# The approval was given on the source document (as for a Subcontractor Bill's invoice).
	state = submitted_state(STOCK_ENTRY)
	if state:
		doc.workflow_state = state
	doc.flags.ignore_permissions = True
	doc.flags.made_by_expense_booking = True
	doc.insert()
	doc.submit()
	return doc.name


def _cancel_made_by(field, name, purpose):
	"""Cancel the entries a document made, newest first; refused while their material has moved on."""
	if not frappe.get_meta(STOCK_ENTRY).has_field(field):
		return
	for entry in frappe.get_all(
		STOCK_ENTRY,
		filters={field: name, "purpose": purpose, "docstatus": 1},
		pluck="name",
		order_by="creation desc",
	):
		doc = frappe.get_doc(STOCK_ENTRY, entry)
		if purpose == ISSUE:
			_refuse_if_taken_back(doc, name)
		doc.flags.ignore_permissions = True
		doc.flags.made_by_expense_booking = True
		doc.cancel()


def _refuse_if_taken_back(doc, source):
	taken = _taken_back([r.name for r in doc.items])
	if not taken:
		return
	row = frappe.get_all(
		DETAIL,
		filters={"custom_reversed_row": ["in", list(taken)], "docstatus": 1},
		pluck="parent",
		limit=1,
		parent_doctype=STOCK_ENTRY,
	)[0]
	by = frappe.db.get_value(STOCK_ENTRY, row, ["custom_source_entry", "custom_source_bill"], as_dict=True)
	frappe.throw(
		_("Material from {0} was moved or returned by {1}. Cancel {1} first.").format(
			source, by.custom_source_entry or by.custom_source_bill
		)
	)


def _store(project: str) -> str:
	store = get_warehouse_from_project(project)
	if not store:
		frappe.throw(
			_("{0} has no store to receive material into.").format(
				frappe.db.get_value("Project", project, "project_name") or project
			)
		)
	return store


def _qty(value) -> str:
	return frappe.format(flt(value, 3), {"fieldtype": "Float"})


def reversed_cost(project: str) -> float:
	"""Material cost taken back off the project. ERPNext's own Consumed Material Cost leaves every
	Material Receipt out, so it would not go down (overrides.project)."""
	if not frappe.get_meta(DETAIL).has_field("custom_reversed_row"):
		return 0.0
	return sum(
		flt(a)
		for a in frappe.get_all(
			DETAIL,
			filters={"project": project, "docstatus": 1, "custom_reversed_row": ["is", "set"]},
			pluck="basic_amount",
			parent_doctype=STOCK_ENTRY,
		)
	)
