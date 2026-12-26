# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""A project from a won quotation or an awarded tender (prototype S507, S532).

One project per job: when the estimate behind the offer already made one, the offer joins that
project instead of making a second. The person is asked whether the payment terms come across and
whether the estimate comes in, with which groups and with its quantities; nothing is assumed.
``offer_project_plan`` says what an offer can do and the actions refuse the same way."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from buildsuite_core.api.boq import (
	_revision_peers,
	attach_estimate_to_project,
	recompute_boq,
	require_boq_write,
	require_work_rights,
	set_up_work,
	work_groups,
)
from buildsuite_core.permissions.roles import ACCOUNTANT, LEADERSHIP_ROLES, OVERSIGHT_ROLES, QS
from buildsuite_core.utils.won_offer import (
	OFFER_DOCTYPES,
	copy_terms,
	customer_of,
	is_won,
	kind_label,
	milestones_of,
	offer_price,
	put_offer_on_project,
	terms_left_on_offer,
)

# Who reads what the client pays (the project's Billing tab), and who changes its payment terms.
BILLING_ROLES = {*LEADERSHIP_ROLES, QS, ACCOUNTANT}


def _offer(doctype, name, ptype="read"):
	if doctype not in OFFER_DOCTYPES:
		frappe.throw(_("A project is made from a quotation or a tender."))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


def _plan(offer) -> dict:
	"""``mode``: ``linked`` (it has its project), ``link`` (its estimate already made one),
	``create``, or ``blocked`` with the ``reason``; and the estimate behind it, the approved
	revision when there is one."""
	if offer.project:
		return {"mode": "linked", "project": offer.project}
	if not is_won(offer):
		return {
			"mode": "blocked",
			"reason": _("A project is created once the {0} is won.").format(
				kind_label(offer.doctype).lower()
			),
		}
	estimate, project = None, None
	if offer.source_boq and frappe.db.exists("BOQ", offer.source_boq):
		peers = frappe.get_all(
			"BOQ",
			filters={"name": ("in", _revision_peers(frappe.get_doc("BOQ", offer.source_boq)))},
			fields=["name", "status", "project"],
			order_by="revision desc",
		)
		estimate = next(
			(p for p in peers if p.status == "Approved"),
			next((p for p in peers if p.name == offer.source_boq), None),
		)
		project = next((p.project for p in peers if p.project), None)
	if project:
		return {"mode": "link", "project": project, "estimate": estimate}
	return {"mode": "create", "estimate": estimate}


@frappe.whitelist()
def offer_project_plan(doctype: str, name: str):
	"""What a quotation or tender can do about a project, with what the window shows: its price
	before tax, its payment terms, and the estimate's groups."""
	offer = _offer(doctype, name)
	plan = _plan(offer)
	out = {
		"mode": plan["mode"],
		"reason": plan.get("reason"),
		"project": plan.get("project"),
		"price": offer_price(offer),
		"title": offer.get("title"),
		"project_category": offer.get("project_category"),
		"milestones": milestones_of(offer),
		"estimate": None,
	}
	if out["project"]:
		out["project_name"] = frappe.db.get_value("Project", out["project"], "project_name")
	estimate = plan.get("estimate")
	if estimate and plan["mode"] == "create" and frappe.has_permission("BOQ", "write", estimate.name):
		approved = estimate.status == "Approved"
		out["estimate"] = {
			"name": estimate.name,
			"approved": approved,
			"groups": work_groups(estimate.name, None) if approved else [],
		}
	return out


@frappe.whitelist(methods=["POST"])
def create_project_from_offer(
	doctype: str,
	name: str,
	project_name: str | None = None,
	code: str | None = None,
	project_category: str | None = None,
	start_date: str | None = None,
	end_date: str | None = None,
	pm: str | None = None,
	with_payment_terms: bool | int = True,
	with_estimate: bool | int = True,
	work: str = "tasks",
	group_ids: str | list | None = None,
	with_quantities: bool | int = True,
):
	"""Create the project from a won quotation or awarded tender. With ``with_estimate`` the
	estimate it was priced from becomes the project's BOQ and, when approved, ``work`` sets up its
	work packages and tasks. Returns ``{project, work}``."""
	offer = _offer(doctype, name, "write")
	if not frappe.has_permission("Project", "create"):
		frappe.throw(_("You are not permitted to create a project."), frappe.PermissionError)
	plan = _plan(offer)
	if plan["mode"] == "link":
		frappe.throw(
			_("Its estimate already made project {0}. Link it to that project.").format(plan["project"])
		)
	if plan["mode"] != "create":
		frappe.throw(plan.get("reason") or _("Already linked to project {0}.").format(plan["project"]))
	title = (project_name or offer.get("title") or "").strip()
	if not title:
		frappe.throw(_("Give the project a name."))

	estimate = plan["estimate"] if cint(with_estimate) else None
	boq = frappe.get_doc("BOQ", estimate.name) if estimate else None
	if boq:
		require_boq_write(boq)
		if boq.status != "Approved":
			work = "none"
	if not boq:
		work = "none"
	require_work_rights(work)

	project = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": title,
			"custom_project_id": (code or "").strip() or None,
			"company": offer.company,
			"customer": customer_of(offer) or (boq.customer if boq else None),
			"project_category": project_category or offer.get("project_category"),
			"expected_start_date": start_date or None,
			"expected_end_date": end_date or None,
			"estimated_costing": flt(boq.planned_amount) if boq else 0,
			"project_manager": pm or None,
			"notes": _("Won from {0} {1}.").format(kind_label(offer.doctype).lower(), offer.name),
			"custom_seed_default_stages": 0,
			"custom_seed_default_tasks": 0,
			"custom_seed_default_work_packages": 0,
		}
	)
	put_offer_on_project(project, offer, with_terms=cint(with_payment_terms))
	project.insert(ignore_permissions=True)
	offer.db_set("project", project.name, update_modified=False)

	done = {"work_packages": 0, "tasks": 0}
	if boq:
		attach_estimate_to_project(boq.name, project.name)
		if work != "none":
			done = set_up_work(frappe.get_doc("BOQ", boq.name), work, group_ids, cint(with_quantities))
			recompute_boq(boq.name)
	return {"project": project.name, "work": done}


@frappe.whitelist(methods=["POST"])
def link_offer_to_project(doctype: str, name: str, with_payment_terms: bool | int = True):
	"""The project was made from the estimate first; the quotation or tender won for the same job
	joins it. Its price becomes the contract value and, when asked, its payment terms the project's."""
	offer = _offer(doctype, name, "write")
	plan = _plan(offer)
	if plan["mode"] != "link":
		frappe.throw(plan.get("reason") or _("There is no project from its estimate to link it to."))
	project = frappe.get_doc("Project", plan["project"])
	project.check_permission("write")
	put_offer_on_project(project, offer, with_terms=cint(with_payment_terms))
	project.save()
	offer.db_set("project", project.name, update_modified=False)
	return {"project": project.name}


# --- the project's Billing tab ----------------------------------------------------------------


def require_billing_read(project):
	"""The project doc, for someone who may see what its client pays."""
	if not BILLING_ROLES & set(frappe.get_roles()):
		frappe.throw(_("You are not permitted to read this project's billing."), frappe.PermissionError)
	doc = frappe.get_doc("Project", project)
	doc.check_permission("read")
	return doc


@frappe.whitelist()
def get_project_billing(project: str):
	"""The contract value, the quotation or tender it comes from, the payment terms, and the terms
	still on that offer ("Not now" when the project was made)."""
	doc = require_billing_read(project)
	left = terms_left_on_offer(doc)
	return {
		"contract_value": flt(doc.contract_value),
		"offer_type": doc.custom_contract_document_type,
		"offer": doc.custom_contract_document,
		"milestones": milestones_of(doc),
		"terms_to_add": milestones_of(left) if left else [],
		"can_change": bool(OVERSIGHT_ROLES & set(frappe.get_roles())) and doc.has_permission("write"),
	}


@frappe.whitelist(methods=["POST"])
def add_offer_terms_to_project(project: str):
	"""Bring in the payment terms that were left on the won offer. The contract value already is the
	offer's price, so it does not change."""
	doc = require_billing_read(project)
	if not OVERSIGHT_ROLES & set(frappe.get_roles()):
		frappe.throw(_("You are not permitted to change this project's billing."), frappe.PermissionError)
	doc.check_permission("write")
	offer = terms_left_on_offer(doc)
	if not offer:
		frappe.throw(_("There are no payment terms left to add."))
	copy_terms(doc, offer)
	doc.save()
	return {"milestones": len(doc.payment_milestones)}
