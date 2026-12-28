# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The quotation or tender a job was won with, and what it gives the project: its price before tax
(the contract value) and, when asked, its payment terms (prototype S507, S532).

One place says what "won" and "undecided" mean for both kinds, so the estimate's window, the
quotation's, the tender's and the project's Billing tab agree."""

import frappe
from frappe import _
from frappe.utils import flt, today

QUOTATION = "Quotation"
TENDER = "BuildSuite Tenders"
OFFER_DOCTYPES = (QUOTATION, TENDER)

MILESTONE_FIELDS = (
	"payment_milestone",
	"payable",
	"percentage",
	"client_sign_off",
	"stage",
	"days_after_project_start",
)


def kind_label(doctype) -> str:
	return _("Tender") if doctype == TENDER else _("Quotation")


def offer_price(offer) -> float:
	"""The offer's price before tax, in company currency: what the client pays for the work."""
	return flt(offer.get("base_net_total") if offer.doctype == QUOTATION else offer.get("bid_before_tax"))


def is_won(offer) -> bool:
	if offer.doctype == QUOTATION:
		return offer.docstatus == 1 and bool(offer.get("accepted_on"))
	return offer.status == "Awarded"


def lineage_offers(lineage, decided: bool) -> list:
	"""Offers priced from any revision in ``lineage`` that have no project yet: the won ones
	(latest first), or with ``decided=False`` those the client has not answered."""
	if not lineage:
		return []
	free = {"source_boq": ("in", lineage), "project": ("in", ["", None])}
	if decided:
		quotations = {"docstatus": 1, "accepted_on": ("is", "set")}
		tenders = {"status": "Awarded"}
	else:
		quotations = {
			"docstatus": ("<", 2),
			"accepted_on": ("is", "not set"),
			"status": ("not in", ("Lost", "Expired", "Cancelled")),
		}
		tenders = {"status": ("in", ("Draft", "Submitted", "Under Evaluation"))}
	rows = [
		{
			"kind": "Quotation",
			"doctype": QUOTATION,
			"name": r.name,
			"taxable": flt(r.base_net_total),
			"decided": str(r.accepted_on or r.transaction_date or ""),
		}
		for r in frappe.get_all(
			QUOTATION,
			filters={**free, **quotations},
			fields=["name", "base_net_total", "accepted_on", "transaction_date"],
		)
	] + [
		{
			"kind": "Tender",
			"doctype": TENDER,
			"name": r.name,
			"taxable": flt(r.bid_before_tax),
			"decided": str(r.date_issued or ""),
		}
		for r in frappe.get_all(
			TENDER, filters={**free, **tenders}, fields=["name", "bid_before_tax", "date_issued"]
		)
	]
	return sorted(rows, key=lambda r: r["decided"], reverse=True)


def offer_project(lineage) -> dict | None:
	"""The project a won offer priced from this estimate already made, if any."""
	if not lineage:
		return None
	for doctype, won in ((QUOTATION, {"accepted_on": ("is", "set")}), (TENDER, {"status": "Awarded"})):
		row = frappe.db.get_value(
			doctype,
			{"source_boq": ("in", lineage), "project": ("is", "set"), **won},
			["name", "project"],
			as_dict=True,
		)
		if row:
			return {
				"doctype": doctype,
				"name": row.name,
				"project": row.project,
				"project_name": frappe.db.get_value("Project", row.project, "project_name"),
			}
	return None


def customer_of(offer) -> str | None:
	"""The customer the project is for. A quotation to a lead names the lead; the project and its
	invoices need a customer, so a lead that has not become one yet stops the project."""
	if offer.doctype != QUOTATION:
		return None
	if offer.quotation_to == "Customer":
		return offer.party_name
	if offer.quotation_to == "Lead":
		customer = frappe.db.get_value("Customer", {"lead_name": offer.party_name})
		if not customer:
			frappe.throw(
				_(
					"Quotation {0} was raised for lead {1}, who is not a customer yet. "
					"Accept the quotation, or convert the lead, before creating the project."
				).format(offer.name, offer.party_name)
			)
		return customer
	return None


def milestones_of(doc) -> list:
	"""The payment terms on an offer or a project, with each milestone's share of its price."""
	price = offer_price(doc) if doc.doctype in OFFER_DOCTYPES else flt(doc.get("contract_value"))
	return [
		{**{f: m.get(f) for f in MILESTONE_FIELDS}, "amount": price * flt(m.percentage) / 100}
		for m in doc.get("payment_milestones") or []
	]


def put_offer_on_project(project, offer, with_terms: bool):
	"""Make ``offer`` the contract of ``project`` (a doc the caller saves): its price before tax is
	the contract value, and with ``with_terms`` its payment terms come across."""
	project.contract_value = offer_price(offer)
	project.custom_contract_document_type = offer.doctype
	project.custom_contract_document = offer.name
	if with_terms:
		copy_terms(project, offer)


def copy_terms(project, offer):
	"""The offer's payment terms onto the project. Both hold the same milestone rows, so the agreed
	schedule copies across as it is."""
	project.payment_term_template = offer.get("payment_term_template")
	project.set("payment_milestones", [])
	for m in offer.get("payment_milestones") or []:
		project.append("payment_milestones", {f: m.get(f) for f in MILESTONE_FIELDS})
	if any(m.payable == "Stage completes" for m in project.payment_milestones) and project.is_new():
		# A milestone that waits for a stage needs the stages; the category's template has them.
		project.custom_seed_default_stages = 1
		project.expected_start_date = project.expected_start_date or today()


def terms_left_on_offer(project):
	"""The won offer whose payment terms were not brought in when the project was made, if any."""
	if project.get("payment_milestones") or not project.get("custom_contract_document"):
		return None
	if not frappe.db.exists(project.custom_contract_document_type, project.custom_contract_document):
		return None
	offer = frappe.get_doc(project.custom_contract_document_type, project.custom_contract_document)
	return offer if offer.get("payment_milestones") else None
