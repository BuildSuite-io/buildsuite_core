# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BOQ operations that aren't a single-document save — workflow transitions,
Assembly explosion, revisions, clone, template import and actuals recompute.
Reads go through the standard data adapter; only these mutations need the API.
"""

import frappe
from frappe import _
from frappe.model import no_value_fields, table_fields
from frappe.model.document import Document
from frappe.utils import cint, flt, today

from buildsuite_core.buildsuite_core.doctype.boq.boq_rollup import recompute_boq
from buildsuite_core.buildsuite_core.doctype.boq_item.boq_item import roll_up_item_rate
from buildsuite_core.buildsuite_core.doctype.buildsuite_issuing_body.buildsuite_issuing_body import (
	ensure_issuing_body,
)
from buildsuite_core.permissions.setup import BOQ_APPROVE_ROLES
from buildsuite_core.sdk.hooks import call_hooks, chain_hooks
from buildsuite_core.utils.estimate_template import item_code_allocator, next_group_code, plan_import
from buildsuite_core.utils.progress_measure import measure_from_boq_line
from buildsuite_core.utils.project_billing import method_for
from buildsuite_core.utils.won_offer import (
	customer_of,
	kind_label,
	lineage_offers,
	milestones_of,
	offer_project,
	put_offer_on_project,
)


def require_boq_write(boq):
	"""Throw PermissionError unless the session user may write ``boq`` (a name or a BOQ doc).
	Public and stable: apps building BOQ endpoints call it for the same check Core uses."""
	if not frappe.has_permission("BOQ", "write", doc=boq):
		frappe.throw(_("You are not permitted to modify this BOQ."), frappe.PermissionError)


def require_boq_lines_write(boq):
	"""Throw PermissionError unless the session user may write ``boq`` AND change its lines (BOQ
	Group / Item / Sub Item). A Director may write a BOQ but only reads its lines."""
	require_boq_write(boq)
	if not frappe.has_permission("BOQ Item", "write"):
		frappe.throw(_("You are not permitted to change this BOQ's lines."), frappe.PermissionError)


def require_boq_lines_create():
	"""Throw PermissionError unless the session user may create a BOQ and its lines (a revision or
	a clone copies them)."""
	if not (frappe.has_permission("BOQ", "create") and frappe.has_permission("BOQ Item", "create")):
		frappe.throw(_("You are not permitted to create a BOQ."), frappe.PermissionError)


def require_boq_draft(doc):
	"""Throw unless the BOQ ``doc`` is a Draft (the only status whose lines may change).
	Public and stable, like require_boq_write."""
	if doc.status != "Draft":
		frappe.throw(_("Only a Draft BOQ can be edited — this one is {0}.").format(doc.status))


# The names these had before they were public; kept for existing callers.
_require_write = require_boq_write
_require_draft = require_boq_draft


def _boq_setting(fieldname: str) -> bool:
	"""A BOQ workflow switch from Project Settings (both default off = Core's behaviour)."""
	return bool(cint(frappe.db.get_single_value("Project Settings", fieldname)))


def explosion_enabled() -> bool:
	return not _boq_setting("boq_disable_explode")


@frappe.whitelist()
def get_boq_rules() -> dict:
	"""The site's BOQ workflow settings, for the BOQ page to show only what the server allows."""
	if not frappe.has_permission("BOQ", "read"):
		frappe.throw(_("You are not permitted to read BOQs."), frappe.PermissionError)
	return {
		"explode": explosion_enabled(),
		"approve_needs_submit": _boq_setting("boq_require_submit_before_approve"),
	}


# --- workflow -------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def submit_boq(boq: str):
	"""Draft -> Submitted."""
	require_boq_write(boq)
	doc = frappe.get_doc("BOQ", boq)
	if doc.status != "Draft":
		frappe.throw(_("Only a Draft BOQ can be submitted for approval."))
	doc.status = "Submitted"
	doc.save(ignore_permissions=True)
	return doc.status


def _boq_codes(boq):
	"""(group_codes, item_codes) present in a BOQ revision — the join keys."""
	groups = [c for c in frappe.get_all("BOQ Group", filters={"boq": boq}, pluck="code") if c]
	items = [c for c in frappe.get_all("BOQ Item", filters={"boq": boq}, pluck="code") if c]
	return groups, items


def _validate_codes_for_approval(doc):
	"""R9 — the requirement that makes the rest true. Cost code is the only join key, so every
	other rule assumes codes are stable. Block approval if two lines share a code, or if a code
	that carries actuals in the current Approved revision is absent from this one (quietly
	renumbered/dropped rather than retired with its code kept)."""
	groups, items = _boq_codes(doc.name)
	dupes = sorted({c for c in groups if groups.count(c) > 1} | {c for c in items if items.count(c) > 1})
	if dupes:
		frappe.throw(
			_("Duplicate cost codes in this BOQ: {0}. Every line needs a unique code.").format(
				", ".join(dupes)
			)
		)

	# A project-less estimate stands alone — there is no sibling "current Approved revision of the
	# same project" to protect cost codes against, and filtering by a blank project would wrongly
	# match every other estimate. The duplicate-code guard above still applies.
	if not doc.project:
		return

	prior = frappe.db.get_value(
		"BOQ", {"project": doc.project, "status": "Approved", "name": ("!=", doc.name)}, "name"
	)
	if not prior:
		return
	from buildsuite_core.api.boq_actuals import _actual_entries

	prior_codes = set().union(*[set(x) for x in _boq_codes(prior)])
	with_actuals = {
		c
		for e in _actual_entries(doc.project)
		for c in (e["group_code"], e["item_code"])
		if c and c in prior_codes
	}
	missing = sorted(with_actuals - (set(groups) | set(items)))
	if missing:
		frappe.throw(
			_(
				"These cost codes carry actuals in the current Approved revision but are absent "
				"from this one: {0}. Keep the code (retire the line) or restore it — codes are "
				"immutable once approved."
			).format(", ".join(missing))
		)


@frappe.whitelist(methods=["POST"])
def approve_boq(boq: str):
	"""Approve a Submitted BOQ; supersede any other Approved revision of the same
	project. Gated on BOQ_APPROVE_ROLES (server-authoritative)."""
	if not set(frappe.get_roles()) & set(BOQ_APPROVE_ROLES):
		frappe.throw(_("You are not permitted to approve a BOQ."), frappe.PermissionError)
	doc = frappe.get_doc("BOQ", boq)
	if doc.status not in ("Submitted", "Draft"):
		frappe.throw(_("Only a Draft or Submitted BOQ can be approved."))
	if doc.status == "Draft" and _boq_setting("boq_require_submit_before_approve"):
		frappe.throw(_("Submit this BOQ for approval before approving it."))
	_validate_codes_for_approval(doc)
	# Supersede the other Approved revision of the SAME project. A project-less estimate has no
	# such sibling (a blank project would match every other estimate), so it supersedes nothing.
	if doc.project:
		for other in frappe.get_all(
			"BOQ",
			filters={"project": doc.project, "status": "Approved", "name": ("!=", doc.name)},
			pluck="name",
		):
			frappe.db.set_value("BOQ", other, "status", "Superseded")
	doc.status = "Approved"
	doc.approved_by = frappe.session.user
	doc.approved_date = today()
	doc.save(ignore_permissions=True)
	return doc.status


# --- attach an estimate to a project --------------------------------------


def _attach_blocker(src, project: str) -> str | None:
	"""Why this estimate can't attach to ``project``, or None if it can. A project carries one
	baseline, so a project that already has an Approved BOQ is not a target."""
	if src.project:
		return _("This estimate is already attached to a project.")
	if not project or not frappe.db.exists("Project", project):
		return _("Pick a project to attach this estimate to.")
	existing = frappe.db.get_value("BOQ", {"project": project, "status": "Approved"}, "name")
	if existing:
		return _("{0} already has an approved BOQ ({1}) — a project carries one baseline.").format(
			project, existing
		)
	return None


@frappe.whitelist()
def attach_estimate_to_project(boq: str, project: str):
	"""Attach a project-less estimate (and its whole revision lineage) to a project once the work
	is won. Re-anchors each revision's company to the project (the controller derives it) and sets
	the customer from the project. Returns ``{moved, project}``."""
	src = frappe.get_doc("BOQ", boq)
	if not frappe.has_permission("BOQ", "write", doc=src):
		frappe.throw(_("You are not permitted to modify this BOQ."), frappe.PermissionError)
	blocker = _attach_blocker(src, project)
	if blocker:
		frappe.throw(blocker)
	customer = frappe.db.get_value("Project", project, "customer")
	# Move the lineage parent-first (revision asc) so the same-company guard never trips on a
	# child whose base_revision hasn't moved yet. The controller re-anchors company on save.
	peers = frappe.get_all(
		"BOQ", filters={"name": ("in", _revision_peers(src))}, pluck="name", order_by="revision asc"
	)
	for name in peers:
		peer = frappe.get_doc("BOQ", name)
		peer.project = project
		if customer:
			peer.customer = customer
		peer.save(ignore_permissions=True)
	return {"moved": len(peers), "project": project}


# --- bid from an approved estimate ----------------------------------------

BID_KINDS = ("Quotation", "Tender")
# Every ERPNext sales line hangs off an Item; a BOQ line is a scope of work, not stock, so
# the Quotation points every line at one generic service item and the description carries the
# real text (mirrors the SPA's New Quotation form).


def get_boq_contract_value(boq) -> frappe._dict:
	"""What a BOQ is worth to the client, as bids and projects read it. Public and stable.

	Returns planned_amount, margin_percent, margin_amount, tax_percent, tax_amount and
	contract_value (planned + margin, before tax). Bids apply margin_percent / tax_percent to their
	lines; a project raised without a won offer takes contract_value. Apps change it through the
	``buildsuite_boq_contract_value`` hook: each function gets this dict and the BOQ doc and returns
	the (changed) dict."""
	doc = boq if isinstance(boq, Document) else frappe.get_doc("BOQ", boq)
	planned, margin = flt(doc.planned_amount), flt(doc.margin_amount)
	value = frappe._dict(
		planned_amount=planned,
		margin_percent=flt(doc.margin_rate),
		margin_amount=margin,
		tax_percent=flt(doc.tax_rate),
		tax_amount=flt(doc.tax_amount),
		contract_value=planned + margin,
	)
	return frappe._dict(chain_hooks("buildsuite_boq_contract_value", value, doc))


def _lump_sum_uom() -> str:
	"""The UOM for a group-mode lump-sum line. Both the Tender and the Quotation link `unit`/`uom`
	to the UOM master, so a plain "LS" string fails validation — ensure a real "Lump Sum" UOM
	(idempotent; mirrors the import flow that creates missing units on demand)."""
	name = "Lump Sum"
	if not frappe.db.exists("UOM", name):
		frappe.get_doc({"doctype": "UOM", "uom_name": name}).insert(ignore_permissions=True)
	return name


def _bid_lines_from_boq(boq_name: str, line_mode: str) -> list[dict]:
	"""Snapshot the BOQ into bid lines. ``item`` = one line per BOQ item; ``group`` = one lump-sum
	line per group (rate = sum of the group's planned amounts). Group lines with no value drop out.
	"""
	line_mode = "group" if line_mode == "group" else "item"
	groups = frappe.get_all(
		"BOQ Group",
		filters={"boq": boq_name},
		fields=["name", "code", "group_name"],
		order_by="idx asc, creation asc",
	)
	lines = []
	if line_mode == "group":
		lump_sum = _lump_sum_uom()
		for g in groups:
			items = frappe.get_all("BOQ Item", filters={"boq_group": g.name}, pluck="planned_amount")
			amount = sum(flt(a) for a in items)
			if amount > 0:
				lines.append(
					{
						"source_ref": g.name,
						"code": g.code,
						"description": g.group_name,
						"unit": lump_sum,
						"qty": 1,
						"rate": flt(amount, 2),
					}
				)
	else:
		for g in groups:
			for i in frappe.get_all(
				"BOQ Item",
				filters={"boq_group": g.name},
				fields=["name", "code", "description", "unit", "planned_qty", "rate"],
				order_by="idx asc, creation asc",
			):
				lines.append(
					{
						"source_ref": i.name,
						"code": i.code,
						"description": i.description,
						"unit": i.unit or "Nos",
						"qty": flt(i.planned_qty),
						"rate": flt(i.rate),
					}
				)
	return lines


@frappe.whitelist(methods=["POST"])
def create_bid_from_boq(
	boq: str,
	kind: str,
	line_mode: str = "item",
	title: str | None = None,
	submission_deadline: str | None = None,
):
	"""Raise a bid (a Quotation or a Tender) from an Approved BOQ — the terminal step of the
	estimate workflow: price it, approve it, then bid it when you pursue the work. Returns
	``{doctype, name}`` so the SPA routes to the new document."""
	kind = (kind or "").strip()
	if kind not in BID_KINDS:
		frappe.throw(_("A bid is a Quotation or a Tender."))
	src = frappe.get_doc("BOQ", boq)
	if src.status != "Approved":
		frappe.throw(_("Only an Approved BOQ can become a bid."))
	target = "BuildSuite Tenders" if kind == "Tender" else "Quotation"
	if not frappe.has_permission(target, "create"):
		frappe.throw(_("You are not permitted to create a {0}.").format(kind), frappe.PermissionError)
	lines = _bid_lines_from_boq(src.name, line_mode)
	if not lines:
		frappe.throw(_("This BOQ has no priced lines to bid."))
	title = (title or src.title or "").strip()
	name = (
		_tender_from_boq(src, lines, title, submission_deadline)
		if kind == "Tender"
		else _quotation_from_boq(src, lines, title)
	)
	return {"doctype": target, "name": name}


def _tender_from_boq(src, lines: list[dict], title: str, submission_deadline: str | None) -> str:
	"""A BuildSuite Tender whose item rows carry the BOQ lines. The Tender controller derives
	sell rate / amount / totals from the cost ``rate`` + ``margin_percent`` on validate.

	A Tender hard-requires a submission deadline, an issuing body and a reference; the deadline
	comes from the bid form, and the issuing body / reference are seeded from the estimate (the
	customer and the BOQ id) for the user to refine on the Tender form."""
	if not submission_deadline:
		frappe.throw(_("A tender needs a submission deadline."))
	value = get_boq_contract_value(src)
	doc = frappe.get_doc(
		{
			"doctype": "BuildSuite Tenders",
			"title": title,
			"issuing_body": ensure_issuing_body(src.customer or _("To be confirmed")),
			"tender_reference": src.name,
			"project": src.project or None,
			"company": src.company,
			"date_issued": today(),
			"submission_deadline": submission_deadline,
			"margin_percent": value.margin_percent,
			"tax_percent": value.tax_percent,
			"source_boq": src.name,
			"source_boq_revision": src.revision,
			"buildsuite_tenders_items": [
				{
					"source": "BOQ",
					"source_ref": line["source_ref"],
					"code": line["code"],
					"description": line["description"],
					"unit": line["unit"],
					"qty": line["qty"],
					"rate": line["rate"],
				}
				for line in lines
			],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _quotation_from_boq(src, lines: list[dict], title: str) -> str:
	"""An ERPNext Quotation for the estimate's customer, every line on the generic service item
	with the BOQ text + cost as price-list rate and the BOQ margin applied (ERPNext derives the
	sell rate). A Quotation is party-bound, so the estimate needs a customer."""
	from buildsuite_core.api.invoice import ensure_invoice_item

	service_item = ensure_invoice_item()
	if not src.customer:
		frappe.throw(_("Set a customer on the estimate to raise a quotation (or raise a tender instead)."))
	margin = get_boq_contract_value(src).margin_percent
	doc = frappe.get_doc(
		{
			"doctype": "Quotation",
			"quotation_to": "Customer",
			"party_name": src.customer,
			"title": title,
			"project": src.project or None,
			"source_boq": src.name,
			"source_boq_revision": src.revision,
			"transaction_date": today(),
			"items": [
				{
					"item_code": service_item,
					"item_name": (line["description"] or line["code"] or "Item")[:140],
					"description": line["description"],
					# A synthetic lump-sum unit (group mode) isn't a UOM master; fall back to Nos.
					"uom": line["unit"] if frappe.db.exists("UOM", line["unit"]) else "Nos",
					"qty": line["qty"] or 1,
					"price_list_rate": line["rate"],
					"margin_type": "Percentage",
					"margin_rate_or_amount": margin,
					"source": "BOQ",
					"code": line["code"],
					"source_ref": line["source_ref"],
				}
				for line in lines
			],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


# --- project from an approved estimate ------------------------------------


def _task_subject(description: str | None, code: str | None) -> str:
	"""A Task subject from a BOQ item: its first line / sentence, capped to the Task subject
	length, falling back to the item code."""
	text = (description or "").strip()
	if not text:
		return (code or _("Task"))[:140]
	first = text.splitlines()[0]
	for sep in (". ", "; "):
		if sep in first:
			first = first.split(sep, 1)[0]
			break
	return (first or code or _("Task"))[:140]


def require_work_rights(work: str):
	"""Throw unless the user may create what ``work`` asks for (tasks / packages / none)."""
	if work not in ("tasks", "packages", "none"):
		frappe.throw(_("Choose what to set up: work packages and tasks, work packages only, or nothing."))
	if work != "none" and not frappe.has_permission("Work Package", "create"):
		frappe.throw(_("You are not permitted to create work packages."), frappe.PermissionError)


def _picked_groups(group_ids):
	"""None for every group, else the groups ticked: at least one."""
	group_ids = frappe.parse_json(group_ids) if isinstance(group_ids, str) else group_ids
	if group_ids is None:
		return None
	if not group_ids:
		frappe.throw(_("Tick at least one group."))
	return group_ids


def set_up_work(src, work: str, group_ids=None, with_quantities: bool = False) -> dict:
	"""Create Work Packages (one per BOQ group) and, unless ``work == 'packages'``, a Task per BOQ
	item, on the project this estimate is attached to. Maps BOQ group -> Work Package and BOQ item
	-> Task; sub-items only inherit the group's Work Package. Idempotent: a Work Package is matched
	by ``code`` (reused, never duplicated) and an item that already carries a live Task is skipped.
	Each item is stamped with its Work Package (and its sub-items) and, for tasks, its Task. With
	``with_quantities`` a task is measured in its item's unit and quantity (a lump sum stays in
	percent); a later change to the estimate does not reach the task. Returns the count of each NEWLY created. The caller is responsible for the BOQ rollup afterwards."""
	project = src.get("project")
	if not project:
		frappe.throw(_("Attach this estimate to a project first."))
	want_tasks = work != "packages"
	selected = set(_picked_groups(group_ids) or [])

	# Existing Work Packages by code, so a re-run reuses them (mirror _apply_template).
	wp_by_code = {
		wp.code: wp.name
		for wp in frappe.get_all("Work Package", filters={"project": project}, fields=["name", "code"])
		if wp.code
	}
	out = {"work_packages": 0, "tasks": 0}
	groups = frappe.get_all(
		"BOQ Group",
		filters={"boq": src.name},
		fields=["name", "code", "group_name"],
		order_by="idx_order asc, creation asc",
	)
	for g in groups:
		if selected and g.name not in selected:
			continue
		items = frappe.get_all(
			"BOQ Item",
			filters={"boq_group": g.name},
			fields=[
				"name",
				"code",
				"description",
				"unit",
				"planned_qty",
				"planned_amount",
				"work_package",
				"task",
			],
			order_by="idx asc, creation asc",
		)
		# Work Package for this group — reuse one with the same code, else create it.
		wp_name = wp_by_code.get(g.code)
		if not wp_name:
			budget = sum(flt(i.planned_amount) for i in items)
			wp = frappe.get_doc(
				{
					"doctype": "Work Package",
					"project": project,
					"code": g.code,
					"work_package_name": g.group_name or g.code,
					"budget": budget,
					"description": _("From estimate {0}, group {1}.").format(src.name, g.code),
					"status": "Planned",
				}
			).insert(ignore_permissions=True)
			wp_name = wp.name
			wp_by_code[g.code] = wp_name
			out["work_packages"] += 1

		for it in items:
			# Stamp the Work Package onto the item (and its sub-items) unless already tagged.
			if not it.work_package:
				frappe.db.set_value("BOQ Item", it.name, "work_package", wp_name, update_modified=False)
				for si in frappe.get_all("BOQ Sub Item", filters={"boq_item": it.name}, pluck="name"):
					frappe.db.set_value("BOQ Sub Item", si, "work_package", wp_name, update_modified=False)
			if not want_tasks:
				continue
			if it.task and frappe.db.exists("Task", it.task):
				continue  # already has a live Task
			task = frappe.get_doc(
				{
					"doctype": "Task",
					"project": project,
					"subject": _task_subject(it.description, it.code),
					"work_package": it.work_package or wp_name,
					"priority": "Medium",
					"task_status": "Yet To Start",
					**((with_quantities and measure_from_boq_line(it)) or {}),
				}
			).insert(ignore_permissions=True)
			frappe.db.set_value("BOQ Item", it.name, "task", task.name, update_modified=False)
			out["tasks"] += 1
	return out


def _won_offer_for_boq(src):
	"""The bid a project is made from: the accepted Quotation or awarded Tender priced from this
	estimate's lineage that has no project yet, the latest when there are several. Returns
	``{kind, doctype, name, taxable}`` (``taxable`` = the price before tax) or ``None``. A bid the
	client has not answered does not count: ``undecided`` in ``boq_project_options`` names it."""
	return next(iter(lineage_offers(_revision_peers(src), decided=True)), None)


@frappe.whitelist(methods=["POST"])
def create_project_from_boq(
	boq: str,
	name: str | None = None,
	code: str | None = None,
	project_category: str | None = None,
	project_type: str | None = None,
	start_date: str | None = None,
	end_date: str | None = None,
	pm: str | None = None,
	work: str = "tasks",
	group_ids: str | list | None = None,
	with_payment_terms: bool | int = True,
	with_quantities: bool | int = True,
	billing_method: str | None = None,
):
	"""Create a Project from an Approved, project-less BOQ, mapping its groups to Work Packages and
	(unless ``work`` is ``'packages'`` / ``'none'``) its items to Tasks. Relinks the whole revision
	lineage to the new project. A bid won for it gives the contract value and, with
	``with_payment_terms``, its payment terms. ``billing_method`` left out follows those terms.
	Returns ``{project, project_name, work}``."""
	src = frappe.get_doc("BOQ", boq)
	require_boq_write(src)
	if src.status != "Approved":
		frappe.throw(_("Only an Approved BOQ can become a project."))
	if src.get("project"):
		frappe.throw(_("This estimate is already attached to a project."))
	if not frappe.has_permission("Project", "create"):
		frappe.throw(_("You are not permitted to create a project."), frappe.PermissionError)
	require_work_rights(work)
	# One project per job: the bid won for this estimate may have made it already.
	made = offer_project(_revision_peers(src))
	if made:
		frappe.throw(
			_("{0} {1} already made project {2}. Attach this estimate to that project.").format(
				kind_label(made["doctype"]), made["name"], made["project_name"]
			)
		)

	project_name = (name or src.title or "").strip()
	if not project_name:
		frappe.throw(_("Give the project a name."))

	# The won bid carries the agreed price onto the project; otherwise the contract value is the
	# estimate's own priced total (planned cost + margin).
	won = _won_offer_for_boq(src)
	offer = frappe.get_doc(won["doctype"], won["name"]) if won else None

	proj = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": project_name,
			"custom_project_id": (code or "").strip() or None,
			"company": src.company,
			"customer": src.customer or (customer_of(offer) if offer else None),
			"project_category": project_category or None,
			"project_type": project_type or None,
			"expected_start_date": start_date or None,
			"expected_end_date": end_date or None,
			"estimated_costing": flt(src.planned_amount),
			"contract_value": 0 if offer else flt(get_boq_contract_value(src).contract_value),
			"project_manager": pm or None,
			"notes": _("Created from estimate {0}.").format(src.name),
			# Build the work breakdown from this BOQ, not the category template.
			"custom_seed_default_stages": 0,
			"custom_seed_default_tasks": 0,
			"custom_seed_default_work_packages": 0,
		}
	)
	if offer:
		if not proj.project_category:
			proj.project_category = offer.get("project_category")
		put_offer_on_project(proj, offer, with_terms=cint(with_payment_terms))
	proj.custom_billing_method = billing_method or method_for(
		offer.get("payment_milestones") if offer else None
	)
	proj.insert(ignore_permissions=True)

	# Link the won bid to the project it produced.
	if won:
		frappe.db.set_value(won["doctype"], won["name"], "project", proj.name, update_modified=False)

	# Relink the whole revision lineage to the project, parent-first (revision asc) so the
	# same-company guard never trips — mirrors attach_estimate_to_project.
	peers = frappe.get_all(
		"BOQ", filters={"name": ("in", _revision_peers(src))}, pluck="name", order_by="revision asc"
	)
	for pname in peers:
		peer = frappe.get_doc("BOQ", pname)
		peer.project = proj.name
		peer.save(ignore_permissions=True)

	result = {
		"project": proj.name,
		"project_name": proj.project_name,
		"contract_value": flt(proj.contract_value),
		"from_offer": won,
		"work": {"work_packages": 0, "tasks": 0},
	}
	if work != "none":
		src.reload()
		result["work"] = set_up_work(src, work, group_ids, cint(with_quantities))
		recompute_boq(src.name)
	return result


@frappe.whitelist(methods=["POST"])
def set_up_work_from_boq(
	boq: str,
	work: str = "tasks",
	group_ids: str | list | None = None,
	with_quantities: bool | int = True,
):
	"""Create Work Packages and Tasks from an Approved BOQ already attached to a project — the
	"set up work packages and tasks" path. Idempotent (see ``set_up_work``)."""
	src = frappe.get_doc("BOQ", boq)
	require_boq_write(src)
	if src.status != "Approved":
		frappe.throw(_("Only an Approved BOQ can set up work."))
	if not src.get("project"):
		frappe.throw(_("Attach this estimate to a project first."))
	require_work_rights(work)
	out = set_up_work(src, work, group_ids, cint(with_quantities))
	recompute_boq(src.name)
	return out


@frappe.whitelist()
def boq_work_plan(boq: str):
	"""The groups of a BOQ with what the "create project" modal needs: each group's amount, item
	count, whether a Work Package already exists for it on the project, and how many items still
	need a Task. Drives the per-group checklist."""
	src = frappe.get_doc("BOQ", boq)
	if not frappe.has_permission("BOQ", "read", doc=src):
		frappe.throw(_("You are not permitted to read this BOQ."), frappe.PermissionError)
	groups = work_groups(src.name, src.get("project"))
	return {
		"groups": groups,
		"total": sum(g["amount"] for g in groups),
		"has_project": bool(src.get("project")),
	}


def work_groups(boq: str, project: str | None) -> list:
	"""One row per group of ``boq``: its amount and items, whether ``project`` has its Work Package,
	and how many items still need a Task (of those, how many have a quantity to measure)."""
	wp_codes = (
		set(frappe.get_all("Work Package", filters={"project": project}, pluck="code")) if project else set()
	)
	items = {}
	for i in frappe.get_all(
		"BOQ Item",
		filters={"boq": boq},
		fields=["boq_group", "planned_amount", "task", "unit", "planned_qty"],
	):
		items.setdefault(i.boq_group, []).append(i)
	tasks = {i.task for rows in items.values() for i in rows if i.task}
	live = (
		set(frappe.get_all("Task", filters={"name": ("in", list(tasks))}, pluck="name")) if tasks else set()
	)
	groups = []
	for g in frappe.get_all(
		"BOQ Group",
		filters={"boq": boq},
		fields=["name", "code", "group_name"],
		order_by="idx_order asc, creation asc",
	):
		rows = items.get(g.name, [])
		fresh = [i for i in rows if i.task not in live]
		groups.append(
			{
				"name": g.name,
				"code": g.code,
				"group_name": g.group_name,
				"amount": sum(flt(i.planned_amount) for i in rows),
				"item_count": len(rows),
				"has_work_package": g.code in wp_codes,
				"new_tasks": len(fresh),
				"new_measured": sum(1 for i in fresh if measure_from_boq_line(i)),
			}
		)
	return groups


@frappe.whitelist()
def boq_project_options(boq: str):
	"""What the estimate's page and its "Create project" window need to know about bids:

	- ``won``: the bid the project would be made from, with its payment terms;
	- ``undecided``: bids the client has not answered. The project would take the estimate's own
	  price until one is won and linked;
	- ``made``: the project a won bid already made. The estimate joins that one."""
	src = frappe.get_doc("BOQ", boq)
	if not frappe.has_permission("BOQ", "read", doc=src):
		frappe.throw(_("You are not permitted to read this BOQ."), frappe.PermissionError)
	lineage = _revision_peers(src)
	won = _won_offer_for_boq(src)
	if won:
		won["milestones"] = milestones_of(frappe.get_doc(won["doctype"], won["name"]))
	return {
		"won": won,
		"undecided": lineage_offers(lineage, decided=False),
		"made": offer_project(lineage),
		"price": flt(get_boq_contract_value(src).contract_value),
	}


@frappe.whitelist()
def boq_won_offer(boq: str):
	"""The won bid (if any) a project would be created from: its kind, name and price before tax.
	``None`` when none is waiting to become a project. ``boq_project_options`` says more."""
	src = frappe.get_doc("BOQ", boq)
	if not frappe.has_permission("BOQ", "read", doc=src):
		frappe.throw(_("You are not permitted to read this BOQ."), frappe.PermissionError)
	return _won_offer_for_boq(src)


# --- assembly explosion ---------------------------------------------------


@frappe.whitelist(methods=["POST"])
def explode_item(boq_item: str):
	"""Replace a BOQ Item's sub-items with snapshot rows from its Assembly's
	components (qty = coefficient x driving_qty). Idempotent. Draft only."""
	item = frappe.get_doc("BOQ Item", boq_item)
	require_boq_lines_write(item.boq)
	require_boq_draft(frappe.get_doc("BOQ", item.boq))
	if not explosion_enabled():
		frappe.throw(_("Assembly explosion is turned off in Project Settings."))
	if not item.assembly:
		frappe.throw(_("Link an Assembly to this item before exploding it."))
	assembly = frappe.get_doc("Assembly", item.assembly)
	driving = flt(item.driving_qty) or flt(item.planned_qty)

	# Preserve any caller's batch flag (import_template explodes many items).
	prior_skip = frappe.flags.get("boq_skip_rollup")
	frappe.flags.boq_skip_rollup = True
	try:
		for sub in frappe.get_all("BOQ Sub Item", filters={"boq_item": item.name}, pluck="name"):
			frappe.delete_doc("BOQ Sub Item", sub, force=True, ignore_permissions=True)
		for c in assembly.components:
			frappe.get_doc(
				{
					"doctype": "BOQ Sub Item",
					"boq": item.boq,
					"boq_item": item.name,
					"rate_master": c.resource,
					"description": c.resource_name or c.resource,
					"qty_per_unit": c.coefficient,
					"qty": flt(c.coefficient) * driving,
					"work_package": item.work_package,
					"cost_head": item.cost_head,
					"source_assembly": assembly.name,
				}
			).insert(ignore_permissions=True)
		item.quantity_source = "Assembly"
		item.rate = assembly.rate_per_unit
		item.planned_qty = driving
		item.driving_qty = driving
		item.save(ignore_permissions=True)
	finally:
		frappe.flags.boq_skip_rollup = prior_skip
	recompute_boq(item.boq)
	return {"item": item.name, "sub_items": len(assembly.components)}


@frappe.whitelist(methods=["POST"])
def refresh_rates(boq: str) -> dict:
	"""Re-copy each Rate-Master-linked sub-item's rate and unit from its Rate Master's CURRENT rate,
	then roll the items and the BOQ up again. Sub-item rates are a snapshot taken when the link is
	made (a revision keeps its source's rates), so this is the explicit way to reprice. Draft only."""
	require_boq_lines_write(boq)
	require_boq_draft(frappe.get_doc("BOQ", boq))
	updated, items = 0, set()
	frappe.flags.boq_skip_rollup = True
	try:
		for name in frappe.get_all(
			"BOQ Sub Item", filters={"boq": boq, "rate_master": ("is", "set")}, pluck="name"
		):
			si = frappe.get_doc("BOQ Sub Item", name)
			before = (flt(si.rate), si.uom)
			si._snapshot_rate_master()
			if (flt(si.rate), si.uom) == before:
				continue
			si.save(ignore_permissions=True)
			updated += 1
			items.add(si.boq_item)
	finally:
		frappe.flags.boq_skip_rollup = False
	for item in items:
		roll_up_item_rate(item, recompute=False)
	recompute_boq(boq)
	return {"updated": updated}


# --- actuals --------------------------------------------------------------


@frappe.whitelist(methods=["POST"])
def recalculate_actuals(boq: str):
	"""For items linked to a Task, set actual_qty = planned_qty x task.progress%."""
	require_boq_write(boq)
	frappe.flags.boq_skip_rollup = True
	try:
		for it in frappe.get_all(
			"BOQ Item",
			filters={"boq": boq, "task": ("is", "set")},
			fields=["name", "task", "planned_qty", "rate"],
		):
			progress = flt(frappe.db.get_value("Task", it.task, "progress"))
			aq = flt(it.planned_qty) * progress / 100.0
			frappe.db.set_value(
				"BOQ Item",
				it.name,
				{"actual_qty": aq, "actual_amount": aq * flt(it.rate)},
				update_modified=False,
			)
	finally:
		frappe.flags.boq_skip_rollup = False
	recompute_boq(boq)
	return True


# --- clone / revisions ----------------------------------------------------


# Fields a copied row never takes from its source: the parent links (re-pointed at the copy) and the
# figures its own validate / roll-up recompute. Everything else is copied, custom fields included,
# except fields marked "No Copy" (an app marks a field No Copy to keep it out of copies).
_CLONE_SKIP = {
	"BOQ": {
		"revision",
		"base_revision",
		"source_sco",
		"status",
		"title",
		"prepared_by",
		"prepared_date",
		"approved_by",
		"approved_date",
		"planned_amount",
		"actual_amount",
		"margin_amount",
		"tax_amount",
		"total",
		"wp_summaries",
	},
	"BOQ Group": {"boq"},
	"BOQ Item": {"boq", "boq_group", "planned_amount", "actual_qty", "actual_amount"},
	"BOQ Sub Item": {"boq", "boq_item", "amount", "coefficient"},
}


def _copy_of(doctype, src, **overrides):
	"""A new, unsaved ``doctype`` doc carrying ``src``'s copyable values (``src`` is a row from
	frappe.get_all(fields=["*"]) or a doc), then ``overrides``. Copies every field except
	_CLONE_SKIP, No Copy and layout fields; a row with child tables is copied with its rows."""
	meta = frappe.get_meta(doctype)
	skip = _CLONE_SKIP.get(doctype, set())
	if meta.get_table_fields():
		doc = frappe.copy_doc(
			src if isinstance(src, Document) else frappe.get_doc(doctype, src.name), ignore_no_copy=False
		)
		for fieldname in skip:
			if meta.get_field(fieldname):
				doc.set(fieldname, [] if meta.get_field(fieldname).fieldtype in table_fields else None)
		doc.update(overrides)
		return doc
	values = {"doctype": doctype}
	for df in meta.fields:
		if df.fieldtype in no_value_fields or df.no_copy or df.fieldname in skip:
			continue
		values[df.fieldname] = src.get(df.fieldname)
	values.update(overrides)
	return frappe.get_doc(values)


def _clone_tree(src_boq, dst_boq, reset_actuals=True, src_wp=None, wp_override=None, drop_wp=False):
	"""Clone groups/items/sub-items from src_boq into dst_boq, every copyable field included
	(custom fields too, see _copy_of). `src_wp` limits the source to items tagged to that Work
	Package; `wp_override` retags the copies. `drop_wp` clears the Work Package on the copies (used
	for a cross-project clone, where the source project's Work Packages don't belong to the target
	project). `reset_actuals` clears the item's Task link (actuals come from it)."""
	group_map = {}
	for g in frappe.get_all("BOQ Group", filters={"boq": src_boq}, fields=["*"]):
		group_map[g.name] = _copy_of("BOQ Group", g, boq=dst_boq).insert(ignore_permissions=True).name

	item_filters = {"boq": src_boq}
	if src_wp:
		item_filters["work_package"] = src_wp
	count = 0
	for it in frappe.get_all("BOQ Item", filters=item_filters, fields=["*"]):
		ni = _copy_of(
			"BOQ Item",
			it,
			boq=dst_boq,
			boq_group=group_map.get(it.boq_group),
			task=None if reset_actuals else it.task,
			work_package=wp_override or (None if drop_wp else it.work_package),
		).insert(ignore_permissions=True)
		count += 1
		for si in frappe.get_all("BOQ Sub Item", filters={"boq_item": it.name}, fields=["*"]):
			nsi = _copy_of(
				"BOQ Sub Item",
				si,
				boq=dst_boq,
				boq_item=ni.name,
				work_package=wp_override or (None if drop_wp else si.work_package),
			)
			# A copy keeps the source's snapshot rate; "Refresh rates" takes today's rates.
			nsi.flags.keep_snapshot_rate = True
			nsi.insert(ignore_permissions=True)
	# Drop groups that ended up empty (when filtering by a source WP).
	if src_wp:
		for gname in group_map.values():
			if not frappe.db.count("BOQ Item", {"boq_group": gname}):
				frappe.delete_doc("BOQ Group", gname, force=True, ignore_permissions=True)
	return count


def _revision_peers(doc):
	"""The BOQ names sharing a revision lineage with ``doc``.

	For a project BOQ that's every BOQ on the project. A project-less estimate isn't grouped by a
	project, so its lineage is the ``base_revision`` chain — the root plus every descendant — which
	keeps estimate revision numbers independent of other, unrelated estimates.
	"""
	if doc.get("project"):
		return frappe.get_all("BOQ", filters={"project": doc.project}, pluck="name")
	# Walk up to the lineage root, then collect every descendant by base_revision.
	root, cur, seen = doc.name, doc.name, set()
	while cur and cur not in seen:
		seen.add(cur)
		parent = frappe.db.get_value("BOQ", cur, "base_revision")
		root = parent or cur
		cur = parent
	lineage, frontier = {root}, [root]
	while frontier:
		children = frappe.get_all("BOQ", filters={"base_revision": ("in", frontier)}, pluck="name")
		frontier = [c for c in children if c not in lineage]
		lineage.update(frontier)
	return list(lineage)


@frappe.whitelist(methods=["POST"])
def create_revision(boq: str, source_sco: str | None = None, title: str | None = None):
	"""Clone a BOQ into a new Draft revision (revision = max+1, base_revision = src)."""
	require_boq_lines_create()
	src = frappe.get_doc("BOQ", boq)
	peers = _revision_peers(src)
	revs = frappe.get_all("BOQ", filters={"name": ("in", peers)}, pluck="revision") if peers else []
	next_rev = (max(revs) if revs else 0) + 1
	# The header keeps every copyable field of the source (custom fields included); the lineage,
	# status, people and dates start afresh and the totals are recomputed from the copied tree.
	new = _copy_of(
		"BOQ",
		src,
		title=title or f"Revision {next_rev}",
		revision=next_rev,
		base_revision=src.name,
		source_sco=source_sco,
		status="Draft",
	).insert(ignore_permissions=True)
	frappe.flags.boq_skip_rollup = True
	try:
		_clone_tree(src.name, new.name)
	finally:
		frappe.flags.boq_skip_rollup = False
	recompute_boq(new.name)
	# Extension point: an app copies anything else it keeps per BOQ (its own records).
	call_hooks("buildsuite_boq_revision_created", src.name, new.name)
	return new.name


@frappe.whitelist(methods=["POST"])
def clone_boq(
	from_project: str,
	to_project: str,
	from_work_package: str | None = None,
	to_work_package: str | None = None,
	title: str | None = None,
):
	"""project->project: a new Draft BOQ on the target. wp->wp (same project):
	retag the source WP's lines onto the project's latest BOQ."""
	require_boq_lines_create()
	src = frappe.get_all(
		"BOQ", filters={"project": from_project}, order_by="revision desc", limit=1, pluck="name"
	)
	if not src:
		frappe.throw(_("No BOQ found on the source project."))
	src = src[0]

	if from_project == to_project:
		if not (from_work_package and to_work_package):
			frappe.throw(_("Both source and target Work Package are required for a within-project clone."))
		# The copies land in the source BOQ itself, so this is an edit of it: same rules as any
		# other edit (write permission, Draft only).
		require_boq_write(src)
		require_boq_draft(frappe.get_doc("BOQ", src))
		frappe.flags.boq_skip_rollup = True
		try:
			count = _clone_tree(
				src, src, reset_actuals=True, src_wp=from_work_package, wp_override=to_work_package
			)
		finally:
			frappe.flags.boq_skip_rollup = False
		recompute_boq(src)
		return {"mode": "wp-to-wp", "boq": src, "cloned": count}

	new = frappe.get_doc(
		{
			"doctype": "BOQ",
			"project": to_project,
			"title": title or f"Cloned from {src}",
			"status": "Draft",
		}
	).insert(ignore_permissions=True)
	frappe.flags.boq_skip_rollup = True
	try:
		count = _clone_tree(src, new.name, wp_override=to_work_package, drop_wp=True)
	finally:
		frappe.flags.boq_skip_rollup = False
	recompute_boq(new.name)
	return {"mode": "project-to-project", "boq": new.name, "cloned": count}


# --- template import ------------------------------------------------------


def _template_plan(estimate_template, options, boq=None):
	"""(template, plan) for an import, for someone who may read the template."""
	tpl = frappe.get_doc("Estimate Template", estimate_template)
	if not tpl.has_permission("read"):
		frappe.throw(_("You are not permitted to read estimate templates."), frappe.PermissionError)
	options = frappe.parse_json(options) if options else {}
	existing = frappe.get_all("BOQ Group", filters={"boq": boq}, pluck="group_name") if boq else []
	return tpl, plan_import(tpl, options, existing)


@frappe.whitelist(methods=["POST"])
def import_template(boq: str, estimate_template: str, options: str | dict | None = None):
	"""Seed groups + items from an Estimate Template into a Draft BOQ: exactly what
	``estimate_template_preview`` shows for the same ``options`` (utils/estimate_template). Assembly
	rows auto-explode; Resource rows get a single rate-analysis sub-item."""
	require_boq_lines_write(boq)
	require_boq_draft(frappe.get_doc("BOQ", boq))
	_tpl, plan = _template_plan(estimate_template, options, boq)
	if plan.issue:
		frappe.throw(plan.issue)
	return {"boq": boq, "seeded": _write_template_plan(boq, plan), "groups": len(plan.groups)}


@frappe.whitelist(methods=["POST"])
def create_boq_from_template(
	estimate_template: str,
	options: str | dict | None = None,
	project: str | None = None,
	customer: str | None = None,
	title: str | None = None,
):
	"""A new Draft BOQ that starts from an Estimate Template. One request, so a template that cannot
	be imported leaves no empty BOQ behind."""
	require_boq_lines_create()
	_tpl, plan = _template_plan(estimate_template, options)
	if plan.issue:
		frappe.throw(plan.issue)
	# As the user: their own create right on BOQ and access to the project decide.
	doc = frappe.get_doc(
		{
			"doctype": "BOQ",
			"project": project or None,
			"customer": None if project else (customer or None),
			"title": (title or "").strip(),
		}
	).insert()
	return {"boq": doc.name, "seeded": _write_template_plan(doc.name, plan), "groups": len(plan.groups)}


def _write_template_plan(boq, plan) -> int:
	"""Write a plan's groups and lines onto a Draft BOQ (the caller has checked both)."""
	existing = frappe.get_all("BOQ Group", filters={"boq": boq}, fields=["name", "group_name", "code"])
	groups = {(g.group_name or "").strip().lower(): g.name for g in existing}
	group_codes = [g.code for g in existing]
	item_code = item_code_allocator(frappe.get_all("BOQ Item", filters={"boq": boq}, pluck="code"))
	explode = explosion_enabled()
	seeded = 0
	prior_skip = frappe.flags.get("boq_skip_rollup")
	frappe.flags.boq_skip_rollup = True
	try:
		for group in plan.groups:
			key = group["name"].lower()
			if key not in groups:
				group_codes.append(next_group_code(group_codes))
				groups[key] = (
					frappe.get_doc(
						{
							"doctype": "BOQ Group",
							"boq": boq,
							"code": group_codes[-1],
							"group_name": group["name"],
							"idx_order": len(groups) + 1,
						}
					)
					.insert(ignore_permissions=True)
					.name
				)
			for line in group["lines"]:
				_write_template_line(boq, groups[key], line, item_code(), explode)
				seeded += 1
	finally:
		frappe.flags.boq_skip_rollup = prior_skip
	recompute_boq(boq)
	return seeded


def _write_template_line(boq, group, line, code, explode):
	item = frappe.get_doc(
		{
			"doctype": "BOQ Item",
			"boq": boq,
			"boq_group": group,
			"code": code,
			"description": line.description or "Item",
			"unit": line.unit,
			"planned_qty": line.qty,
			"driving_qty": line.qty,
			"rate": line.rate,
			"cost_head": line.cost_head or None,
			"quantity_source": "Template",
			"assembly": line.assembly,
		}
	).insert(ignore_permissions=True)
	if line.assembly and explode:
		explode_item(item.name)
	elif line.resource:
		frappe.get_doc(
			{
				"doctype": "BOQ Sub Item",
				"boq": boq,
				"boq_item": item.name,
				"rate_master": line.resource,
				"description": line.description,
				"qty_per_unit": 1,
				"cost_head": item.cost_head,
			}
		).insert(ignore_permissions=True)


@frappe.whitelist()
def estimate_template_preview(
	estimate_template: str, options: str | dict | None = None, boq: str | None = None
):
	"""What importing an Estimate Template would add, at the size and with the copies in ``options``:
	the plan ``import_template`` writes, with the template's name, description and measure. ``boq`` is
	the BOQ it goes to, to say where names clash."""
	if boq and not frappe.has_permission("BOQ", "read", boq):
		frappe.throw(_("You are not permitted to read this BOQ."), frappe.PermissionError)
	tpl, plan = _template_plan(estimate_template, options, boq)
	return {"template_name": tpl.template_name, "description": tpl.description or "", **plan}


@frappe.whitelist(methods=["POST"])
def import_rows(boq: str, payload: str | dict):
	"""Create groups + items on a Draft BOQ from a parsed spreadsheet import.

	``payload`` (the frontend ``buildPayload`` output) is
	``{units: [uom names to create], groups: [{key, existingId, code, name}],
	items: [{groupKey, code, description, unit, plannedQty, rate, costHead}]}``.
	The planner has already classified rows, resolved/blanked duplicate codes and listed only the
	units the user approved; this persists them. Draft only; missing UOMs are created."""
	require_boq_lines_write(boq)
	boq_doc = frappe.get_doc("BOQ", boq)
	require_boq_draft(boq_doc)
	data = frappe.parse_json(payload) if isinstance(payload, str) else payload

	# Units the user chose to create (the planner only lists approved ones).
	for uom in data.get("units") or []:
		uom = (uom or "").strip()
		if uom and not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom}).insert(ignore_permissions=True)

	# Resolve every group key to a BOQ Group — reuse an existing one (by id or name), else create.
	existing = {
		g.group_name: g.name
		for g in frappe.get_all("BOQ Group", filters={"boq": boq}, fields=["name", "group_name"])
	}
	group_count = len(existing)
	by_key = {}
	for g in data.get("groups") or []:
		if g.get("existingId") and frappe.db.exists("BOQ Group", g["existingId"]):
			by_key[g["key"]] = g["existingId"]
			continue
		gname = (g.get("name") or "General").strip() or "General"
		if gname in existing:
			by_key[g["key"]] = existing[gname]
			continue
		code = (g.get("code") or "").strip() or (
			chr(ord("A") + group_count) if group_count < 26 else f"G{group_count + 1}"
		)
		ng = frappe.get_doc(
			{
				"doctype": "BOQ Group",
				"boq": boq,
				"code": code,
				"group_name": gname,
				"idx_order": group_count + 1,
			}
		).insert(ignore_permissions=True)
		existing[gname] = ng.name
		by_key[g["key"]] = ng.name
		group_count += 1

	# Keep a provided (already-deduped) code, give a free one otherwise.
	item_code = item_code_allocator(frappe.get_all("BOQ Item", filters={"boq": boq}, pluck="code"))

	seeded = 0
	frappe.flags.boq_skip_rollup = True
	try:
		for it in data.get("items") or []:
			group = by_key.get(it.get("groupKey"))
			if not group:
				continue
			qty = flt(it.get("plannedQty"))
			frappe.get_doc(
				{
					"doctype": "BOQ Item",
					"boq": boq,
					"boq_group": group,
					"code": item_code(it.get("code")),
					"description": it.get("description") or "Item",
					"unit": it.get("unit") or "Nos",
					"planned_qty": qty,
					"driving_qty": qty,
					"rate": flt(it.get("rate")),
					"cost_head": it.get("costHead") or None,
					"quantity_source": "Manual",
				}
			).insert(ignore_permissions=True)
			seeded += 1
	finally:
		frappe.flags.boq_skip_rollup = False
	recompute_boq(boq)
	return {"boq": boq, "items": seeded, "groups": len(by_key)}


@frappe.whitelist(methods=["POST"])
def send_back_boq(boq: str, reason: str):
	"""Submitted -> Draft with a reason, back to whoever prepared it. Gated like approve_boq."""
	from buildsuite_core.utils.send_back import record_send_back, require_reason

	reason = require_reason(reason)
	if not set(frappe.get_roles()) & set(BOQ_APPROVE_ROLES):
		frappe.throw(_("You are not permitted to send a BOQ back."), frappe.PermissionError)
	doc = frappe.get_doc("BOQ", boq)
	if doc.status != "Submitted":
		frappe.throw(_("Only a Submitted BOQ can be sent back — this one is {0}.").format(doc.status))
	doc.status = "Draft"
	doc.save(ignore_permissions=True)
	record_send_back(doc, reason, doc.prepared_by or doc.owner, _("Estimate"))
	return doc.status
