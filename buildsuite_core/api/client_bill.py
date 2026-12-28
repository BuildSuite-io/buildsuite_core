# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Claims to the client (Client Bill): raise from the approved estimate, submit, record what the
client certified, invoice. Rules and figures: utils/client_claim. Lists are read with
frappe.client.get_list; ``claim_states`` adds what is read from the invoice."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate

from buildsuite_core.utils import client_claim as rules
from buildsuite_core.utils.client_claim import BILL, key_of
from buildsuite_core.utils.project_billing import claims_refused
from buildsuite_core.utils.subcon_manpower import project_scope

HEADER_FIELDS = ("period_from", "period_to", "retention_percent", "margin_percent", "remarks")


def _bill(name, ptype="read", status=None):
	doc = frappe.get_doc(BILL, name)
	doc.check_permission(ptype)
	if status and doc.status != status:
		frappe.throw(_("This claim is {0}, so that can't be done now.").format(_(doc.status)))
	return doc


def _step(doc, status, comment):
	"""Move a claim to ``status``: the one way past the controller's lock."""
	doc.status = status
	doc.flags.claim_step = True
	doc.save()
	doc.add_comment("Info", comment)
	return get_client_bill(doc.name)


def _require_read():
	if not frappe.has_permission(BILL, "read"):
		frappe.throw(_("You are not permitted to read claims to the client."), frappe.PermissionError)


def claim_blocker(project) -> str | None:
	"""Why a claim cannot be raised on ``project`` now, or None."""
	if not frappe.has_permission(BILL, "create"):
		return _("You are not permitted to raise a claim.")
	refused = claims_refused(project)
	if refused:
		return refused
	open_claim = frappe.db.get_value(
		BILL, {"project": project, "status": ("in", rules.OPEN)}, ["name", "status"], as_dict=True
	)
	if open_claim:
		if open_claim.status == "Draft":
			return _("{0} is still a draft. Finish it before raising the next claim.").format(open_claim.name)
		return _("{0} is still with the client. Finish it before raising the next claim.").format(
			open_claim.name
		)
	if not rules.approved_boq(project):
		return _("This project has no approved estimate to claim against.")
	return None


# --- reads --------------------------------------------------------------------------------------


@frappe.whitelist()
def get_claim_label():
	"""The site's name for the document: Progress Claim, RA Bill or Payment Application."""
	_require_read()
	return rules.claim_label()


@frappe.whitelist()
def new_claim_defaults(project: str):
	"""For the New window: why a claim can't be raised, or the retention it starts with."""
	_require_read()
	frappe.get_doc("Project", project).check_permission("read")
	last = frappe.get_all(
		BILL, filters={"project": project}, pluck="retention_percent", order_by="claim_no desc", limit=1
	)
	return {"blocker": claim_blocker(project), "retention_percent": flt(last[0]) if last else 5}


@frappe.whitelist()
def get_client_bill(name: str):
	"""A claim with what its page shows: its state, its invoice, the lines that can still be added,
	and what the person may do."""
	doc = _bill(name)
	invoice = rules.invoices_of([name]).get(name)
	may_write = doc.has_permission("write")
	out = doc.as_dict(no_default_fields=False)
	latest = not frappe.db.exists(BILL, {"project": doc.project, "claim_no": (">", doc.claim_no)})
	on = {key_of(line.code) for line in doc.lines}
	return {
		"doc": out,
		"label": rules.claim_label(),
		"state": rules.claim_status(doc, invoice),
		"invoice": invoice.name if invoice else None,
		"project_name": frappe.db.get_value("Project", doc.project, "project_name"),
		"addable": [
			{"code": i.code, "description": i.description, "qty": i.planned_qty, "uom": i.unit}
			for key, i in rules.boq_items(doc.boq).items()
			if key not in on
		]
		if may_write and doc.status == "Draft"
		else [],
		"can": {
			"edit": may_write and doc.status == "Draft",
			"delete": doc.has_permission("delete") and doc.status == "Draft",
			"certify": may_write and doc.status == "Submitted",
			"reopen": may_write and doc.status == "Certified" and not invoice and latest,
			"invoice": doc.status == "Certified"
			and not invoice
			and bool(frappe.has_permission("Sales Invoice", "create")),
		},
	}


@frappe.whitelist()
def claim_states(names: str | list):
	"""{claim: state} for the claims on a page of the list, those the user may read."""
	names = frappe.parse_json(names) if isinstance(names, str) else names
	rows = frappe.get_list(
		BILL,
		filters={"name": ("in", (names or [])[:200] or [""])},
		fields=["name", "status", "gross", "certified_gross"],
		limit_page_length=200,
	)
	invoices = rules.invoices_of([r.name for r in rows])
	return {r.name: rules.claim_status(r, invoices.get(r.name)) for r in rows}


@frappe.whitelist()
def get_project_claims(project: str):
	"""The claims of a project and its sub-projects, and how much of the work done has been claimed,
	certified, invoiced and received. Work done is at what the client pays, before retention;
	invoiced and received are the invoices, tax included."""
	_require_read()
	frappe.get_doc("Project", project).check_permission("read")
	scope = project_scope(project)
	bills = frappe.get_list(
		BILL,
		filters={"project": ("in", scope)},
		fields=[
			"name",
			"claim_no",
			"project",
			"status",
			"period_to",
			"gross",
			"certified_gross",
			"certified_retention",
		],
		order_by="period_to desc, claim_no desc",
		limit_page_length=500,
	)
	invoices = rules.invoices_of([b.name for b in bills])
	sums = dict.fromkeys(("contract", "done", "waiting", "certified", "retention", "invoiced", "received"), 0)
	for pid in scope:
		_add_work_done(pid, sums)
	names = dict(
		frappe.get_all("Project", filters={"name": ("in", scope)}, fields=["name", "project_name"], as_list=1)
	)
	for b in bills:
		invoice = invoices.get(b.name)
		b.state = rules.claim_status(b, invoice)
		b.project_name = names.get(b.project)
		if b.status == "Submitted":
			sums["waiting"] += flt(b.gross)
		elif b.status == "Certified":
			sums["certified"] += flt(b.certified_gross)
			sums["retention"] += flt(b.certified_retention)
		if invoice and invoice.docstatus == 1:
			sums["invoiced"] += rules.invoice_total(invoice)
			sums["received"] += rules.invoice_total(invoice) - flt(invoice.outstanding_amount)
	sums["unclaimed"] = max(0, sums["done"] - sums["certified"] - sums["waiting"])
	return {
		"claims": bills,
		"sums": {k: flt(v, 2) for k, v in sums.items()},
		"label": rules.claim_label(),
		"blocker": claim_blocker(project),
		"can_create": bool(frappe.has_permission(BILL, "create")),
	}


def _add_work_done(project, sums):
	boq = rules.approved_boq(project)
	if not boq:
		return
	items = rules.boq_items(boq)
	done = rules.quantities_done(project, items)
	before = rules.certified_before(project)
	offers = rules.offer_prices(project, boq, items)
	margin = rules.starting_margin(project, boq)
	open_claim = frappe.db.get_value(BILL, {"project": project, "status": ("in", rules.OPEN)}, "name")
	open_rates = (
		{
			key_of(line.code): flt(line.rate)
			for line in frappe.get_all(
				"Client Bill Line", filters={"parent": open_claim}, fields=["code", "rate"]
			)
		}
		if open_claim
		else {}
	)
	for key, item in items.items():
		line = frappe._dict(cost_rate=item.rate)
		rules.set_price(line, margin, before.get(key), offers.get(key))
		rate = open_rates.get(key, line.rate)
		sums["contract"] += flt(item.planned_qty) * rate
		sums["done"] += done.get(key, (0, None))[0] * rate


# --- writes -------------------------------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def create_client_bill(project: str, period_to: str | None = None, retention_percent: float | None = None):
	"""Raise the next claim on a project: every line of the approved estimate with work done, at the
	quantity done to date."""
	if not frappe.has_permission(BILL, "create"):
		frappe.throw(_("You are not permitted to raise a claim."), frappe.PermissionError)
	project_doc = frappe.get_doc("Project", project)
	project_doc.check_permission("read")
	# One open claim per project, also when two people press the button together.
	frappe.db.get_value("Project", project, "name", for_update=True)
	blocker = claim_blocker(project)
	if blocker:
		frappe.throw(blocker)
	last = frappe.get_all(
		BILL,
		filters={"project": project},
		fields=["claim_no", "period_to", "retention_percent"],
		order_by="claim_no desc",
		limit=1,
	)
	last = last[0] if last else frappe._dict()
	period_to = getdate(period_to or nowdate())
	start = getdate(add_days(last.period_to, 1) if last else project_doc.expected_start_date or period_to)
	boq = rules.approved_boq(project)
	items = rules.boq_items(boq)
	done = rules.quantities_done(project, items)
	before = rules.certified_before(project)
	if retention_percent is None:
		retention_percent = last.retention_percent if last else 5
	doc = frappe.get_doc(
		{
			"doctype": BILL,
			"project": project,
			"boq": boq,
			"claim_no": cint(last.claim_no) + 1,
			"period_from": min(start, period_to),
			"period_to": period_to,
			"retention_percent": flt(retention_percent),
			"margin_percent": rules.starting_margin(project, boq),
			"lines": [
				line
				for line in (rules.new_line(key, item, done, before) for key, item in items.items())
				if line["claimed_qty_to_date"] > 0
			],
		}
	).insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def update_client_bill(
	name: str,
	header: str | dict | None = None,
	line: str | dict | None = None,
	add: str | list | None = None,
	remove: str | None = None,
	sheet: str | list | None = None,
):
	"""Change a draft. ``header``: dates, retention, overall margin, remarks. ``line``: one line by
	its ``code``: ``claimed_qty_to_date``, ``valuation``, ``margin_percent`` (blank follows the
	overall margin), ``rate`` or, with ``sheet``, its measurement rows. ``add`` / ``remove``: BOQ
	line codes."""
	doc = _bill(name, "write", status="Draft")
	for field, value in (frappe.parse_json(header) or {}).items():
		if field in HEADER_FIELDS:
			doc.set(field, value if value != "" else None)
	if line:
		_change_line(doc, frappe.parse_json(line), sheet)
	if add:
		_add_lines(doc, frappe.parse_json(add) if isinstance(add, str) else add)
	if remove:
		doc.lines = [row for row in doc.lines if key_of(row.code) != key_of(remove)]
		doc.measurements = [row for row in doc.measurements if key_of(row.code) != key_of(remove)]
	doc.save()
	return get_client_bill(name)


def _change_line(doc, values, sheet):
	key = key_of(values.get("code"))
	row = next((x for x in doc.lines if key_of(x.code) == key), None)
	if not row:
		frappe.throw(_("Line not found."))
	if values.get("valuation") in ("Quantity", "Percent"):
		row.valuation = values["valuation"]
	if ("rate" in values or "margin_percent" in values) and row.price_source != "Margin":
		frappe.throw(
			_("This line has been certified before, so its rate is fixed.")
			if row.price_source == "Certified Before"
			else _("This rate is the price in {0}.").format(row.offer)
		)
	if "margin_percent" in values:
		blank = values["margin_percent"] in (None, "")
		row.own_margin = 0 if blank else 1
		row.margin_percent = 0 if blank else rules.clean_margin(values["margin_percent"])
	elif "rate" in values:
		row.rate = max(flt(values["rate"], 2), 0)
		if flt(row.cost_rate) > 0:  # the margin is what the typed rate works out to
			row.own_margin = 1
			row.margin_percent = (row.rate / flt(row.cost_rate) - 1) * 100
	if sheet is not None:
		_set_sheet(doc, row, frappe.parse_json(sheet) if isinstance(sheet, str) else sheet)
	elif "claimed_qty_to_date" in values:
		row.claimed_qty_to_date = flt(values["claimed_qty_to_date"])
		_set_sheet(doc, row, [])  # a typed figure replaces the sheet, so the two never disagree


def _set_sheet(doc, line, rows):
	doc.measurements = [m for m in doc.measurements if key_of(m.code) != key_of(line.code)]
	for r in rows or []:
		values = {f: r.get(f) for f in ("description", "nos", "length", "breadth", "depth", "is_deduction")}
		if any(values[f] not in (None, "") for f in ("nos", "length", "breadth", "depth")):
			doc.append("measurements", {**values, "code": line.code})


def _add_lines(doc, codes):
	items = rules.boq_items(doc.boq)
	done = rules.quantities_done(doc.project, items)
	before = rules.certified_before(doc.project, doc.claim_no)
	on = {key_of(line.code) for line in doc.lines}
	for code in codes:
		key = key_of(code)
		if key in items and key not in on:
			doc.append("lines", rules.new_line(key, items[key], done, before))


@frappe.whitelist(methods=["POST"])
def submit_client_bill(name: str):
	"""Send it to the client: the quantities are locked."""
	doc = _bill(name, "write", status="Draft")
	doc.save()  # what the client gets is today's prices and what is certified before
	if not any(flt(line.this_period_qty) for line in doc.lines):
		frappe.throw(_("Nothing is claimed in this period."))
	if doc.gross <= 0:
		frappe.throw(_("This claim comes to nothing or less. Check the quantities to date."))
	return _step(doc, "Submitted", _("Submitted to the client"))


@frappe.whitelist(methods=["POST"])
def withdraw_client_bill(name: str):
	"""Back to draft while the client has not answered."""
	return _step(_bill(name, "write", status="Submitted"), "Draft", _("Withdrawn to draft"))


@frappe.whitelist(methods=["POST"])
def certify_client_bill(
	name: str, lines: str | list, certified_on: str | None = None, certificate_ref: str | None = None
):
	"""Record what the client or their consultant certified: ``lines`` is
	``[{code, certified_qty_to_date, reason}]``. Less than claimed needs a reason; more is refused."""
	doc = _bill(name, "write", status="Submitted")
	certified_on = getdate(certified_on or nowdate())
	if certified_on > getdate(nowdate()):
		frappe.throw(_("The certified date cannot be in the future."))
	given = {key_of(x.get("code")): x for x in frappe.parse_json(lines) or []}
	for line in doc.lines:
		answer = given.get(key_of(line.code))
		claimed = flt(line.claimed_qty_to_date)
		if not answer:
			line.certified_qty_to_date, line.reason = claimed, None
			continue
		if answer.get("certified_qty_to_date") in (None, ""):
			frappe.throw(_("{0}: enter the quantity certified to date.").format(line.code))
		qty = flt(answer["certified_qty_to_date"], rules.QTY_PRECISION)
		reason = (answer.get("reason") or "").strip()
		if qty < 0:
			frappe.throw(_("{0}: enter the quantity certified to date.").format(line.code))
		if qty > claimed + rules.TOLERANCE:
			frappe.throw(_("{0}: the client cannot certify more than was claimed.").format(line.code))
		cut = qty < claimed - rules.TOLERANCE
		if cut and not reason:
			frappe.throw(_("{0}: say why less was certified.").format(line.code))
		line.certified_qty_to_date, line.reason = qty, reason if cut else None
	doc.certified_on = certified_on
	doc.certificate_ref = (certificate_ref or "").strip()
	return _step(doc, "Certified", _("Client's certificate recorded"))


@frappe.whitelist(methods=["POST"])
def reopen_client_bill(name: str):
	"""Undo a certificate entered wrongly: only before it is invoiced or the next claim builds on
	it."""
	doc = _bill(name, "write", status="Certified")
	if rules.invoices_of([name]):
		frappe.throw(_("An invoice has been raised from this claim."))
	if frappe.db.exists(BILL, {"project": doc.project, "claim_no": (">", doc.claim_no)}):
		frappe.throw(_("A later claim is worked out from this one."))
	doc.certified_on = doc.certificate_ref = None
	return _step(doc, "Submitted", _("Certificate withdrawn"))


def _invoice_line(line) -> dict:
	text = f"{line.code} · {line.description}" if line.description else line.code
	qty = flt(line.certified_qty)
	if qty == int(qty):
		return {"description": text, "qty": qty, "rate": line.rate}
	# The invoice's item is counted in whole numbers: one line at the amount, the quantity in words.
	return {
		"description": f"{text} ({qty:g} {line.uom or ''} x {flt(line.rate):g})",
		"qty": 1,
		"rate": line.certified_amount,
	}


@frappe.whitelist(methods=["POST"])
def create_invoice_from_client_bill(name: str):
	"""A DRAFT Sales Invoice for the certified amount, less what is billed as payment stages and less
	retention. Accounts checks and submits it
	as usual."""
	from buildsuite_core.api.invoice import save_invoice

	if not frappe.has_permission("Sales Invoice", "create"):
		frappe.throw(_("You are not permitted to raise invoices."), frappe.PermissionError)
	doc = _bill(name, status="Certified")
	frappe.db.get_value(BILL, name, "name", for_update=True)
	existing = rules.invoices_of([name]).get(name)
	if existing:
		frappe.throw(_("Invoice {0} is already raised from this claim.").format(existing.name))
	if doc.certified_net <= 0:
		frappe.throw(_("Nothing was certified for payment."))
	if not doc.customer:
		frappe.throw(_("Set the client on the project first: the invoice needs a customer."))
	items = [_invoice_line(line) for line in doc.lines if flt(line.certified_amount) > 0]
	# ERPNext refuses an invoice line below zero, so the payment stages' share, the retention, and any
	# line certified for less than before, come off the net total as the invoice's discount. The terms
	# say what it is.
	corrections = -sum(flt(line.certified_amount) for line in doc.lines if flt(line.certified_amount) < 0)
	held = []
	if doc.certified_stage_deduction:
		held.append(
			_("Less billed as payment stages {0}%: {1}").format(
				f"{flt(doc.stage_share_percent, 2):g}",
				frappe.format_value(doc.certified_stage_deduction, "Currency"),
			)
		)
	if doc.certified_retention:
		held.append(
			_("Less retention {0}%: {1}").format(
				f"{flt(doc.retention_percent):g}", frappe.format_value(doc.certified_retention, "Currency")
			)
		)
	if corrections:
		held.append(
			_("Less work corrected since the last claim: {0}").format(
				frappe.format_value(corrections, "Currency")
			)
		)
	invoice = save_invoice(
		frappe.as_json(
			{
				"customer": doc.customer,
				"project": doc.project,
				"date": nowdate(),
				"due_date": add_days(nowdate(), 30),
				"items": items,
				"additional_discount_on": "Net Total",
				"discount_amount": flt(doc.certified_stage_deduction)
				+ flt(doc.certified_retention)
				+ corrections,
				"terms": "<br>".join(held),
				"taxes_and_charges": frappe.db.get_value(
					"Sales Taxes and Charges Template",
					{"company": doc.company, "is_default": 1, "disabled": 0},
				),
			}
		)
	)["name"]
	frappe.db.set_value("Sales Invoice", invoice, "custom_client_bill", name, update_modified=False)
	doc.add_comment("Info", _("Invoice {0} drafted").format(invoice))
	return {"invoice": invoice}
