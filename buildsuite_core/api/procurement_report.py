# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Real-data backends for the six bespoke Procurement report views. These answer the
procurement questions a construction contractor actually asks — what site has requested that
is not yet ordered, which deliveries are late, what is on the ground, whether purchase prices
track the QS estimate, the full purchase register, and where material was issued — computed
from the live records (Material Request / Purchase Order / Purchase Receipt / Material Issue /
Construction Rate Master), so every figure comes from a document.

One whitelisted endpoint per report. Each takes an optional `project` that narrows the report
to exactly that project (sub-projects are not rolled in); without it the report runs portfolio-wide. The
Vue view applies the lighter, in-reading filters (search, supplier, status, dates, the
one-click narrowings) over the rows returned here."""

import frappe
from frappe.utils import flt

from buildsuite_core.api.material_consumption import get_warehouse_from_project
from buildsuite_core.report_access import is_route_permitted


def _scoped_projects(project):
	"""Exactly the selected project, or None for portfolio-wide. The filter is an exact match —
	a parent does NOT pull in its sub-projects' documents; pick a sub-project to see its own."""
	if not project or not isinstance(project, str):
		return None
	return {project}


def _po_projects(project):
	"""_scoped_projects for the Purchase Order reports, narrowed to the projects whose orders the
	user may see (permissions/purchase_order: the PM, QS and site team see their team projects'
	orders only; these reports read with SQL / get_all, which the Purchase Order hooks don't reach).
	None = no limit; an empty set = nothing."""
	from buildsuite_core.permissions.purchase_order import scoped_projects

	scope = _scoped_projects(project)
	mine = scoped_projects()
	if mine is None:
		return scope
	return set(mine) if scope is None else scope & set(mine)


def _project_names(ids):
	"""{project: project_name} for the given ids, in one query."""
	ids = [i for i in set(ids) if i]
	if not ids:
		return {}
	return {
		p.name: p.project_name
		for p in frappe.get_all("Project", filters={"name": ["in", ids]}, fields=["name", "project_name"])
	}


def _item_meta(item_codes):
	"""{item_code: {item_name, uom, standard_rate}} for the given items, in one query."""
	item_codes = [i for i in set(item_codes) if i]
	if not item_codes:
		return {}
	return {
		it.name: {"item_name": it.item_name, "uom": it.stock_uom, "standard_rate": flt(it.standard_rate)}
		for it in frappe.get_all(
			"Item",
			filters={"name": ["in", item_codes]},
			fields=["name", "item_name", "stock_uom", "standard_rate"],
		)
	}


@frappe.whitelist()
def requests_to_order(project: str | None = None):
	"""Requests waiting to be ordered — submitted Purchase Material Requests not fully ordered
	(the gap between the request book and the order book). Value is the still-to-order portion,
	item count and dates let the view flag age and lateness."""
	scope = _scoped_projects(project)
	filters = {"docstatus": 1, "material_request_type": "Purchase", "per_ordered": ["<", 100]}
	if scope is not None:
		filters["project"] = ["in", list(scope)]
	mrs = frappe.get_all(
		"Material Request",
		filters=filters,
		fields=[
			"name",
			"project",
			"transaction_date",
			"schedule_date",
			"status",
			"workflow_state",
			"per_ordered",
		],
		order_by="schedule_date asc",
	)
	rollup = _item_rollup("Material Request Item", [m.name for m in mrs])
	names = _project_names([m.project for m in mrs])
	rows = []
	for m in mrs:
		agg = rollup.get(m.name, {"count": 0, "value": 0.0})
		rows.append(
			{
				"name": m.name,
				"project": m.project,
				"project_name": names.get(m.project) or m.project,
				"request_date": str(m.transaction_date) if m.transaction_date else None,
				"required_by": str(m.schedule_date) if m.schedule_date else None,
				"item_count": agg["count"],
				"value": agg["value"],
				"status": _mr_order_status(m.status, m.workflow_state, m.per_ordered),
			}
		)
	return rows


def _mr_order_status(native_status, workflow_state, per_ordered):
	"""One coherent status for the request, as the detail header and the prototype show it.

	A Material Request carries two axes: ERPNext's native `status` tracks ORDERING
	(`Pending` there just means "submitted, not yet on a PO"), while the approval workflow's
	`workflow_state` tracks APPROVAL (`Approved`). Showing the raw native `status` made the
	report read `Pending` while the request's header read `Approved` — the same request looking
	unapproved in one place and approved in another. Collapse them onto the prototype's single
	lifecycle (Pending Approval → Approved → Partially Ordered → Ordered): ordering progress wins
	once it has begun, otherwise the approval state is what the user is tracking."""
	pct = flt(per_ordered)
	if pct >= 100:
		return "Ordered"
	if pct > 0:
		return "Partially Ordered"
	# No ordering yet → show where it sits in approval (Approved / Pending Approval / Rejected…).
	# Fall back to the native status only when no workflow governs the request.
	return workflow_state or native_status


def _item_rollup(child_doctype, parents):
	"""{parent: {count, value}} — line count and still-to-order value (qty - ordered_qty) * rate
	across each request's items."""
	if not parents:
		return {}
	rows = frappe.db.sql(
		# child_doctype is a server-controlled identifier; parents is parameterized.
		"""SELECT parent, COUNT(*) AS cnt, IFNULL(SUM((qty - IFNULL(ordered_qty, 0)) * rate), 0) AS val
		FROM `tab"""
		+ child_doctype
		+ """` WHERE parent IN %s GROUP BY parent""",
		(tuple(parents),),
		as_dict=True,
	)
	return {r.parent: {"count": r.cnt, "value": flt(r.val)} for r in rows}


@frappe.whitelist()
def delivery_followup(project: str | None = None):
	"""Delivery follow-up — submitted Purchase Orders not fully received, with how much has
	landed (per_received) and the value still due. The view sorts the chase list and flags the
	overdue ones off `required_by`."""
	scope = _po_projects(project)
	if scope is not None and not scope:
		return []
	filters = {"docstatus": 1, "per_received": ["<", 100]}
	if scope is not None:
		filters["project"] = ["in", list(scope)]
	pos = frappe.get_all(
		"Purchase Order",
		filters=filters,
		fields=[
			"name",
			"supplier",
			"supplier_name",
			"project",
			"schedule_date",
			"per_received",
			"grand_total",
		],
		order_by="schedule_date asc",
	)
	names = _project_names([p.project for p in pos])
	rows = []
	for p in pos:
		pct = flt(p.per_received)
		rows.append(
			{
				"name": p.name,
				"supplier": p.supplier_name or p.supplier,
				"project": p.project,
				"project_name": names.get(p.project) or p.project,
				"required_by": str(p.schedule_date) if p.schedule_date else None,
				"pct": round(pct),
				"pending_value": round(flt(p.grand_total) * (100 - pct) / 100),
			}
		)
	return rows


@frappe.whitelist()
def site_stock(project: str | None = None):
	"""Material at site — received minus consumed, per item, at each project store. Received
	counts posted Purchase Receipts; consumed counts posted Material Issues. A cancelled
	receipt never entered stock."""
	scope = _scoped_projects(project)

	def _scoped(sql, alias):
		if scope is None:
			return sql, ()
		return sql + f" AND {alias}.project IN %s", (tuple(scope),)

	recv_sql, recv_params = _scoped(
		"""SELECT pr.project AS project, pri.item_code AS item_code, IFNULL(SUM(pri.received_qty), 0) AS qty
		FROM `tabPurchase Receipt Item` pri JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
		WHERE pr.docstatus = 1""",
		"pr",
	)
	received = frappe.db.sql(recv_sql + " GROUP BY pr.project, pri.item_code", recv_params, as_dict=True)
	# A bill that also received its material (a project booking material on the bill).
	bill_sql, bill_params = _scoped(
		"""SELECT pii.project AS project, pii.item_code AS item_code, IFNULL(SUM(pii.qty), 0) AS qty
		FROM `tabPurchase Invoice Item` pii JOIN `tabPurchase Invoice` pi ON pi.name = pii.parent
		JOIN `tabItem` it ON it.name = pii.item_code
		WHERE pi.docstatus = 1 AND pi.update_stock = 1 AND it.is_stock_item = 1""",
		"pii",
	)
	received += frappe.db.sql(bill_sql + " GROUP BY pii.project, pii.item_code", bill_params, as_dict=True)

	cons_sql, cons_params = _scoped(
		# The receipt a debit note makes takes consumption back; what a transfer makes is left out on
		# both sides, as this report does not count transfers.
		"""SELECT se.project AS project, sed.item_code AS item_code,
			IFNULL(SUM(IF(se.purpose = 'Material Receipt', -sed.qty, sed.qty)), 0) AS qty
		FROM `tabStock Entry Detail` sed JOIN `tabStock Entry` se ON se.name = sed.parent
		WHERE se.docstatus = 1 AND IFNULL(se.custom_source_entry, '') = ''
			AND (se.stock_entry_type = 'Material Issue'
				OR (se.purpose = 'Material Receipt' AND IFNULL(se.custom_source_bill, '') != ''))""",
		"se",
	)
	consumed = frappe.db.sql(cons_sql + " GROUP BY se.project, sed.item_code", cons_params, as_dict=True)

	merged = {}
	for r in received:
		merged.setdefault((r.project, r.item_code), {"received": 0.0, "consumed": 0.0})["received"] += flt(
			r.qty
		)
	for r in consumed:
		merged.setdefault((r.project, r.item_code), {"received": 0.0, "consumed": 0.0})["consumed"] += flt(
			r.qty
		)

	names = _project_names([k[0] for k in merged])
	meta = _item_meta([k[1] for k in merged])
	rows = []
	for (proj, item_code), v in merged.items():
		info = meta.get(item_code, {})
		rows.append(
			{
				"project": proj,
				"project_name": names.get(proj) or proj or "No project store",
				"item": info.get("item_name") or item_code,
				"received": flt(v["received"]),
				"consumed": flt(v["consumed"]),
				"available": flt(v["received"] - v["consumed"]),
				"uom": info.get("uom") or "",
			}
		)
	return rows


SITE_STOCK_ROUTE = "/procurement/report/site-stock"


@frappe.whitelist()
def site_stock_by_warehouse(warehouse: str | None = None):
	"""Material at site, by warehouse: received, consumed and at site per item in every stock
	warehouse, the project stores and the company's own (a central store has no project, so it
	shows only here). Read from the stock ledger, so Received is everything that came in (purchase
	receipts, transfers in, material receipts) and Consumed everything that went out (material
	issued, transfers out); a cancelled entry is left out. `warehouse` narrows it to that one.

	{"rows": [...], "warehouses": [{value, label, project_name}]}: the warehouses feed the picker."""
	if not is_route_permitted(SITE_STOCK_ROUTE):
		frappe.throw(frappe._("You don't have access to this report."), frappe.PermissionError)

	company_warehouse = frappe._("Company warehouse")
	stores = frappe.get_all(
		"Warehouse",
		filters={"is_group": 0, "disabled": 0},
		fields=["name", "warehouse_name", "project"],
		order_by="warehouse_name asc",
	)
	names = _project_names([w.project for w in stores])
	by_name = {w.name: w for w in stores}
	options = [
		{
			"value": w.name,
			"label": w.warehouse_name or w.name,
			"project_name": names.get(w.project) or w.project or company_warehouse,
		}
		for w in stores
	]

	one = warehouse if isinstance(warehouse, str) and warehouse else None
	where, params = "sle.is_cancelled = 0", []
	if one:
		where += " AND sle.warehouse = %s"
		params.append(one)
	moved = frappe.db.sql(
		"""SELECT sle.warehouse AS warehouse, sle.item_code AS item_code,
			SUM(CASE WHEN sle.actual_qty > 0 THEN sle.actual_qty ELSE 0 END) AS received,
			SUM(CASE WHEN sle.actual_qty < 0 THEN -sle.actual_qty ELSE 0 END) AS consumed
		FROM `tabStock Ledger Entry` sle
		WHERE """
		+ where  # server-built from hardcoded fragments; values are in `params`
		+ " GROUP BY sle.warehouse, sle.item_code",
		tuple(params),
		as_dict=True,
	)

	meta = _item_meta([m.item_code for m in moved])
	rows = []
	for m in moved:
		store = by_name.get(m.warehouse)
		if not store:
			continue  # a group or disabled warehouse
		info = meta.get(m.item_code, {})
		received, consumed = flt(m.received), flt(m.consumed)
		rows.append(
			{
				"warehouse": m.warehouse,
				"warehouse_name": store.warehouse_name or m.warehouse,
				"project": store.project,
				"project_name": names.get(store.project) or store.project or company_warehouse,
				"item": info.get("item_name") or m.item_code,
				"received": received,
				"consumed": consumed,
				"available": flt(received - consumed),
				"uom": info.get("uom") or "",
			}
		)
	return {"rows": rows, "warehouses": options}


# A paid rate counts as above the estimate once it is more than this % over the Rate Master rate (a
# little slack for rounding). The report colours the Variance cell red above it, and the dashboard's
# "Above estimated rate" KPI counts the same rows, so the two always agree.
ABOVE_ESTIMATE_PCT = 0.5


def rate_check_rows(projects=None, company: str | None = None):
	"""(rows, unlinked) for Purchase rate vs estimate: the latest submitted order line per item that
	carries a Rate Master code, against the Rate Master's current QS rate. `projects` limits it to
	those projects and `company` to that company's orders (None = no limit). Lines without a code
	are counted as `unlinked` rather than silently dropped."""
	where = "po.docstatus = 1"
	params = []
	if projects is not None and not projects:
		return [], 0
	if projects is not None:
		where += " AND po.project IN %s"
		params.append(tuple(projects))
	if company:
		where += " AND po.company = %s"
		params.append(company)
	lines = frappe.db.sql(
		"""SELECT poi.item_code, poi.item_name, poi.uom, poi.rate, poi.custom_rate_master AS code,
			po.supplier_name AS supplier, po.supplier AS supplier_id, po.name AS po, po.transaction_date AS order_date
		FROM `tabPurchase Order Item` poi JOIN `tabPurchase Order` po ON po.name = poi.parent
		WHERE """
		+ where,  # server-built from hardcoded fragments; values are in `params`
		tuple(params),
		as_dict=True,
	)
	latest = {}
	unlinked = 0
	for ln in lines:
		if not ln.code:
			unlinked += 1
			continue
		prev = latest.get(ln.item_code)
		# Latest by order date; two orders on one day: the later PO number wins.
		if not prev or (str(ln.order_date), ln.po) > (str(prev["order_date"]), prev["po"]):
			latest[ln.item_code] = ln

	# Current QS rate + unit from the Rate Master, resolved once for the codes in play.
	codes = list({ln.code for ln in latest.values()})
	rm = {}
	if codes:
		rm = {
			r.name: r
			for r in frappe.get_all(
				"Construction Rate Master",
				filters={"name": ["in", codes]},
				fields=["name", "rate_code", "current_rate", "uom"],
			)
		}
	rows = []
	for ln in latest.values():
		master = rm.get(ln.code)
		est = flt(master.current_rate) if master else 0.0
		rows.append(
			{
				"item": ln.item_name or ln.item_code,
				"code": master.rate_code if master else ln.code,
				"rate": flt(ln.rate),
				"estimate": est,
				"unit": (master.uom if master else None) or ln.uom,
				"supplier": ln.supplier or ln.supplier_id,
				"po": ln.po,
				"order_date": str(ln.order_date) if ln.order_date else None,
				"variance": ((flt(ln.rate) - est) / est * 100) if est else None,
			}
		)
	rows.sort(key=lambda r: (r["variance"] if r["variance"] is not None else -999), reverse=True)
	return rows, unlinked


def count_above_estimate(rows) -> int:
	"""How many rate-check rows are priced above their Rate Master rate."""
	return sum(1 for r in rows if r["variance"] is not None and r["variance"] > ABOVE_ESTIMATE_PCT)


@frappe.whitelist()
def rate_check(project: str | None = None):
	"""Purchase rate vs estimate — see rate_check_rows. Open to the roles the report's tile names."""
	from buildsuite_core.report_access import is_route_permitted

	if not is_route_permitted("/procurement/report/rate-check"):
		frappe.throw(frappe._("You don't have access to this report."), frappe.PermissionError)
	rows, unlinked = rate_check_rows(_po_projects(project))
	return {"rows": rows, "unlinked": unlinked}


@frappe.whitelist()
def purchase_register(project: str | None = None):
	"""Purchase register — every purchase order line (order not cancelled): date, order,
	supplier, item, quantity, rate and amount, so last-paid is one search away."""
	scope = _po_projects(project)
	if scope is not None and not scope:
		return []
	where = "po.docstatus < 2"
	params = []
	if scope is not None:
		where += " AND po.project IN %s"
		params.append(tuple(scope))
	lines = frappe.db.sql(
		"""SELECT po.name AS po, po.transaction_date AS date, po.supplier_name AS supplier,
			po.supplier AS supplier_id, po.project AS project, poi.item_code, poi.item_name,
			poi.qty, poi.uom, poi.rate, poi.amount
		FROM `tabPurchase Order Item` poi JOIN `tabPurchase Order` po ON po.name = poi.parent
		WHERE """
		+ where  # server-built from hardcoded fragments; values are in `params`
		+ """
		ORDER BY po.transaction_date DESC, po.name DESC""",
		tuple(params),
		as_dict=True,
	)
	names = _project_names([ln.project for ln in lines])
	return [
		{
			"po": ln.po,
			"date": str(ln.date) if ln.date else None,
			"supplier": ln.supplier or ln.supplier_id,
			"project": ln.project,
			"project_name": names.get(ln.project) or ln.project,
			"item": ln.item_name or ln.item_code,
			"qty": flt(ln.qty),
			"uom": ln.uom,
			"rate": flt(ln.rate),
			"amount": flt(ln.amount) or flt(ln.qty) * flt(ln.rate),
		}
		for ln in lines
	]


@frappe.whitelist()
def consumption_by_cost_code(project: str | None = None):
	"""Consumption by cost code — material issued to site (posted Material Issues), one row per
	issue line with the cost code it was booked against, its date, and a value at the item
	master's standard rate (a list price, not the actual issue cost — issue valuation needs
	stock rates, which aren't modelled). The view date-filters then groups by cost code + item."""
	scope = _scoped_projects(project)
	# A receipt that takes booked cost back (utils.expense_booking) counts negative.
	where = """se.docstatus = 1 AND (se.stock_entry_type = 'Material Issue'
		OR (se.purpose = 'Material Receipt'
			AND (IFNULL(se.custom_source_bill, '') != '' OR IFNULL(se.custom_source_entry, '') != '')))"""
	params = []
	if scope is not None:
		where += " AND se.project IN %s"
		params.append(tuple(scope))
	lines = frappe.db.sql(
		"""SELECT se.project AS project, se.posting_date AS date, se.custom_cost_code_label AS code,
			sed.item_code, sed.item_name, sed.uom,
			IF(se.purpose = 'Material Receipt', -sed.qty, sed.qty) AS qty
		FROM `tabStock Entry Detail` sed JOIN `tabStock Entry` se ON se.name = sed.parent
		WHERE """
		+ where,  # server-built from hardcoded fragments; values are in `params`
		tuple(params),
		as_dict=True,
	)
	meta = _item_meta([ln.item_code for ln in lines])
	names = _project_names([ln.project for ln in lines])
	rows = []
	for ln in lines:
		info = meta.get(ln.item_code, {})
		qty = flt(ln.qty)
		rows.append(
			{
				"project": ln.project,
				"project_name": names.get(ln.project) or ln.project,
				"date": str(ln.date) if ln.date else None,
				"code": ln.code or "Not coded",
				"item": ln.item_name or info.get("item_name") or ln.item_code,
				"uom": ln.uom or info.get("uom") or "",
				"qty": qty,
				"value": qty * info.get("standard_rate", 0.0),
			}
		)
	return rows
