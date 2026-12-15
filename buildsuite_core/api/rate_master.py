import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from buildsuite_core.utils.list_filters import parse_list_filters


@frappe.whitelist()
def list_rate_masters(
	start: int = 0,
	page_length: int = 10,
	search: str | None = None,
	category: str | None = None,
	with_counts: bool = False,
	filters: str | None = None,
):
	"""One page of rate masters + total_count (filtered, for the pager). When
	with_counts is set, also the global total and per-category counts (KPI cards). `filters` is the
	list's dynamic Add-filter tuples (JSON), applied on top of the category + search."""
	# Rate masters are a shared, company-agnostic catalog — no company scoping.
	filter_list = parse_list_filters(filters)
	if category:
		filter_list.append(["category", "=", category])
	or_filters = None
	if search:
		or_filters = [
			["rate_code", "like", f"%{search}%"],
			["rate_name", "like", f"%{search}%"],
		]

	rows = frappe.get_list(
		"Construction Rate Master",
		filters=filter_list,
		or_filters=or_filters,
		fields=[
			"name",
			"rate_code",
			"rate_name",
			"category",
			"uom",
			"current_rate",
			"previous_rate",
			"effective_date",
			"modified_by",
		],
		order_by="modified desc",
		start=cint(start),
		page_length=cint(page_length),
	)
	total_count = frappe.get_list(
		"Construction Rate Master",
		filters=filter_list,
		or_filters=or_filters,
		fields=[{"COUNT": "name", "as": "count"}],
	)[0].count

	result = {"rows": rows, "total_count": total_count}

	# Global counts (whole catalog) change only on add/edit/delete, not on paging or
	# search — so the client asks for them once on load + after mutations, not per page.
	if cint(with_counts):
		cat_rows = frappe.get_list(
			"Construction Rate Master",
			fields=["category", {"COUNT": "name", "as": "count"}],
			group_by="category",
		)
		result["total"] = sum(r.count for r in cat_rows)
		result["category_counts"] = {r.category: r.count for r in cat_rows}

	return result


@frappe.whitelist()
def get_rate_update_threshold() -> float:
	"""PO-submit rate-prompt threshold (%) from Core Settings; 5.0 if unset."""
	raw = frappe.db.get_single_value("BuildSuite Core Settings", "rate_master_update_threshold")
	return flt(raw) if raw else 5.0


def can_update_rate_masters() -> bool:
	"""Whether the session user may confirm a Rate Master update from a submitted PO: any
	rate-update governance role (PERM-013). Deliberately role-based, not Rate Master write: the
	Procurement Officer, PM and QS update rates from a PO without edit access to the Rate Master
	form (see update_rates_from_po for the controlled exception)."""
	from buildsuite_core.permissions.setup import RATE_UPDATE_GOVERNANCE_ROLES

	return bool(set(frappe.get_roles()) & set(RATE_UPDATE_GOVERNANCE_ROLES))


@frappe.whitelist()
def get_rate_update_context() -> dict:
	"""What the Desk PO form needs for its submit-time rate prompt: the tick threshold (%) and
	whether this user may update Rate Masters at all (no prompt otherwise)."""
	return {"threshold": get_rate_update_threshold(), "can_update": can_update_rate_masters()}


def _rate_precision() -> int:
	return cint(frappe.get_precision("Purchase Order Item", "rate")) or 2


def _po_rate_master_lines(po) -> dict:
	"""{rate_master: {"items": [item_code, ...], "rates": [line rate, ...]}} for a PO's lines.

	The Rate Master is read off the line's Item master (Item.custom_rate_master), not the PO
	line's own editable link, so a line can only ever vouch for its own item's Rate Master. A
	line's rate is taken as-is (no UOM conversion), as the PO-submit dialog always has."""
	item_codes = list({row.item_code for row in po.items if row.item_code})
	if not item_codes:
		return {}
	item_rm = dict(
		frappe.get_all(
			"Item",
			filters={"name": ["in", item_codes]},
			fields=["name", "custom_rate_master"],
			as_list=True,
		)
	)
	precision = _rate_precision()
	out = {}
	for row in po.items:
		rm = item_rm.get(row.item_code)
		rate = flt(row.rate, precision)
		if not rm or rate <= 0:
			continue
		entry = out.setdefault(rm, {"items": [], "rates": []})
		if row.item_code not in entry["items"]:
			entry["items"].append(row.item_code)
		entry["rates"].append(rate)
	return out


def _get_submitted_po(purchase_order: str):
	"""The PO, refused unless it exists, the caller can read it and it is submitted."""
	if not purchase_order or not frappe.db.exists("Purchase Order", purchase_order):
		frappe.throw(
			_("Purchase Order {0} does not exist.").format(purchase_order or ""),
			frappe.DoesNotExistError,
		)
	po = frappe.get_doc("Purchase Order", purchase_order)
	frappe.has_permission("Purchase Order", "read", doc=po, throw=True)
	if po.docstatus != 1:
		frappe.throw(
			_(
				"Rate Masters can only be updated from a submitted Purchase Order; {0} is not submitted."
			).format(po.name)
		)
	return po


@frappe.whitelist()
def get_po_rate_updates(purchase_order: str) -> dict:
	"""The "Update rate master?" step after a PO is submitted: one row per Rate Master linked
	(through an item) to the PO's lines whose PO rate differs from the master's current rate, in
	either direction. Where several lines share one master, the line furthest from the current
	rate is offered. `selected` ticks a row by default when the change is above the Core Settings
	threshold (or the master has no rate yet). Rows are empty for users who may not update Rate
	Masters, so the client shows the step only when the server offers it."""
	po = _get_submitted_po(purchase_order)
	threshold = get_rate_update_threshold()
	if not can_update_rate_masters():
		return {"can_update": False, "threshold": threshold, "rows": []}

	lines = _po_rate_master_lines(po)
	if not lines:
		return {"can_update": True, "threshold": threshold, "rows": []}

	masters = frappe.get_list(
		"Construction Rate Master",
		filters={"name": ["in", list(lines)]},
		fields=["name", "rate_code", "rate_name", "uom", "current_rate"],
	)
	precision = _rate_precision()
	rows = []
	for rm in masters:
		current = flt(rm.current_rate, precision)
		rates = [r for r in lines[rm.name]["rates"] if r != current]
		if not rates:
			continue
		new_rate = max(rates, key=lambda r: abs(r - current))
		change_pct = flt((new_rate - current) / current * 100, 1) if current > 0 else None
		rows.append(
			{
				"rate_master": rm.name,
				"rate_code": rm.rate_code,
				"rate_name": rm.rate_name,
				"uom": rm.uom,
				"items": lines[rm.name]["items"],
				"current_rate": current,
				"new_rate": new_rate,
				"change_pct": change_pct,
				"selected": change_pct is None or abs(change_pct) > threshold,
			}
		)
	rows.sort(key=lambda r: r["rate_name"] or r["rate_master"])
	return {"can_update": True, "threshold": threshold, "rows": rows}


@frappe.whitelist(methods=["POST"])
def update_rates_from_po(purchase_order: str, updates: str | list) -> list:
	"""Set each ticked Rate Master's current rate to its PO line's rate, recording the PO (and
	its supplier) in the rate history. Refused unless the caller holds a rate-update role, the
	PO exists, is submitted and readable by the caller,
	every Rate Master belongs to an item on one of the PO's lines, and every new rate equals one
	of those lines' rates. All updates are checked before any is written."""
	if isinstance(updates, str):
		updates = json.loads(updates)

	if not can_update_rate_masters():
		frappe.throw(
			_("You are not permitted to update Rate Master rates."),
			frappe.PermissionError,
		)

	po = _get_submitted_po(purchase_order)
	if not isinstance(updates, list):
		frappe.throw(_("Rate updates must be a list."))

	lines = _po_rate_master_lines(po)
	precision = _rate_precision()
	docs = []
	for row in updates:
		if not isinstance(row, dict):
			frappe.throw(_("Each rate update must name a Rate Master and a new rate."))
		rate_master = row.get("rate_master")
		new_rate = flt(row.get("new_rate"), precision)
		if not rate_master or rate_master not in lines:
			frappe.throw(
				_("Rate Master {0} is not linked to any item on Purchase Order {1}.").format(
					rate_master or "", po.name
				)
			)
		if new_rate not in lines[rate_master]["rates"]:
			frappe.throw(
				_(
					"The new rate {0} for Rate Master {1} does not match a line rate on Purchase Order {2}."
				).format(new_rate, rate_master, po.name)
			)
		docs.append((frappe.get_doc("Construction Rate Master", rate_master), new_rate))

	changed = []
	for doc, new_rate in docs:
		if flt(doc.current_rate, precision) == new_rate:
			continue
		doc.flags.rate_source = {"purchase_order": po.name, "supplier": po.supplier}
		doc.current_rate = new_rate
		# Controlled permission exception (approved, see frontend/PERMISSIONS.md): a rate-update
		# role that is read-only on the Rate Master form (today the Procurement Officer) updates
		# rates from a PO. Only this one doc's permission check is skipped, still as the session user
		# (the history row records them), and only after every check above has passed: a rate-
		# update role, a real submitted PO the caller can read, a Rate Master on one of that PO's
		# items (Item.custom_rate_master), and a new rate equal to that item's line rate.
		doc.flags.ignore_permissions = True
		doc.save()
		changed.append(doc.name)

	return changed
