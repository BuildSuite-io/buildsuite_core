# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): the material request screen's "My material requests" list.

The phone files a request through the same endpoint as the desktop form
(api.procurement_docs.save_material_request) and sends it on through the workflow bridge
(api.workflow.apply_action), so nothing here creates or changes a request. What the desktop
list cannot give the phone in one call is each request's lines (the card names its first item
and how many more) and, for a request sent back, the reason it was sent back. This module reads
those for one page of the person's own requests on one project (utils.field_paging).
"""

import frappe
from frappe import _

from buildsuite_core.utils.field_paging import PAGE_LENGTH, get_page
from buildsuite_core.utils.send_back import PREFIX as SENT_BACK

MATERIAL_REQUEST = "Material Request"


@frappe.whitelist()
def list_my_material_requests(project: str, start: int = 0, page_length: int = PAGE_LENGTH) -> dict:
	"""One page of the signed-in person's Material Requests on `project`, newest first, each with
	its first item, its line count and (when sent back) the reason. {rows, has_more, total}."""
	if not frappe.has_permission(MATERIAL_REQUEST, "read"):
		frappe.throw(_("You may not read material requests."), frappe.PermissionError)
	# A non-string arrives from JSON as a Frappe operator filter and would select other projects.
	if not project or not isinstance(project, str):
		frappe.throw(_("Project is required."))

	fields = ["name", "transaction_date", "schedule_date", "status", "docstatus"]
	has_state = frappe.get_meta(MATERIAL_REQUEST).has_field("workflow_state")
	if has_state:
		fields.append("workflow_state")

	page = get_page(
		MATERIAL_REQUEST,
		fields=fields,
		filters={"project": project, "owner": frappe.session.user},
		order_by="transaction_date desc, creation desc",
		start=start,
		page_length=page_length,
	)
	rows = page["rows"]
	if not rows:
		return page

	# Only this page's rows, which are already the ones this person may read.
	lines = frappe.get_all(
		"Material Request Item",
		filters={"parent": ["in", [r.name for r in rows]], "parenttype": MATERIAL_REQUEST},
		fields=["parent", "item_code", "item_name"],
		order_by="idx asc",
	)
	by_parent: dict[str, list] = {}
	for line in lines:
		by_parent.setdefault(line.parent, []).append(line.item_name or line.item_code)

	reasons = _sent_back_reasons([r.name for r in rows if r.get("workflow_state") == "Rejected"])

	out = []
	for r in rows:
		items = by_parent.get(r.name, [])
		out.append(
			{
				"name": r.name,
				"transaction_date": str(r.transaction_date) if r.transaction_date else None,
				"schedule_date": str(r.schedule_date) if r.schedule_date else None,
				"status": r.status,
				"docstatus": r.docstatus,
				"workflow_state": r.get("workflow_state") if has_state else None,
				"first_item": items[0] if items else None,
				"item_count": len(items),
				"rejection_reason": reasons.get(r.name),
			}
		)
	return {**page, "rows": out}


def _sent_back_reasons(names: list) -> dict:
	"""The latest send-back reason per request (api.material_request keeps it as a Comment)."""
	if not names:
		return {}
	reasons = {}
	for c in frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": MATERIAL_REQUEST,
			"reference_name": ["in", names],
			"comment_type": "Comment",
			"content": ["like", f"{SENT_BACK}%"],
		},
		fields=["reference_name", "content"],
		order_by="creation desc",
	):
		if c.reference_name not in reasons:
			reasons[c.reference_name] = frappe.utils.strip_html(c.content or "")[len(SENT_BACK) :].strip()
	return reasons
