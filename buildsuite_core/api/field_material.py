# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite Field (/field): the material request screen's "My material requests" list and one
request's detail.

The phone files a request through the same endpoint as the desktop form
(api.procurement_docs.save_material_request) and sends it on through the workflow bridge
(api.workflow.apply_action), so nothing here creates or changes a request. What the desktop
list cannot give the phone in one call is each request's lines (the card names its first item
and how many more) and, for a request sent back, the reason it was sent back. This module reads
those for one page of the person's own requests on one project (utils.field_paging), searched
(request id, item code or name), filtered by status and sorted on the server; and one request with
its lines, its approval state and the sent-back reason (get_my_material_request).
"""

import frappe
from frappe import _

from buildsuite_core.utils.field_paging import PAGE_LENGTH, get_page, search_term
from buildsuite_core.utils.send_back import PREFIX as SENT_BACK

MATERIAL_REQUEST = "Material Request"


# The list's status chips. "approved": approved and nothing ordered yet; "ordered": ordered or
# received, in part or in full.
_ORDERED = ["Partially Ordered", "Ordered", "Partially Received", "Received"]
_SORTS = {
	"newest": "transaction_date desc, creation desc",
	"oldest": "transaction_date asc, creation asc",
}


def _status_filters(status_filter, has_state):
	"""Extra filters for a status chip, or None when it can match nothing on this site (pending and
	rejected need the approval workflow's state)."""
	if status_filter == "draft":
		if has_state:
			return [["docstatus", "=", 0], ["workflow_state", "not in", ["Pending Approval", "Rejected"]]]
		return [["docstatus", "=", 0]]
	if status_filter == "pending":
		return [["docstatus", "=", 0], ["workflow_state", "=", "Pending Approval"]] if has_state else None
	if status_filter == "rejected":
		return [["docstatus", "=", 0], ["workflow_state", "=", "Rejected"]] if has_state else None
	if status_filter == "approved":
		return [["docstatus", "=", 1], ["status", "=", "Pending"]]
	if status_filter == "ordered":
		return [["docstatus", "=", 1], ["status", "in", _ORDERED]]
	return []


def _matching_requests(project, term):
	"""The requests on `project` with a line whose item code or name contains `term`. Bounded to
	the project's lines; the caller's get_list keeps only those the person may read."""
	pattern = f"%{term}%"
	return list(
		set(
			frappe.get_all(
				"Material Request Item",
				filters={"parenttype": MATERIAL_REQUEST, "project": project},
				or_filters=[["item_code", "like", pattern], ["item_name", "like", pattern]],
				pluck="parent",
			)
		)
	)


@frappe.whitelist()
def list_my_material_requests(
	project: str,
	start: int = 0,
	page_length: int = PAGE_LENGTH,
	search: str | None = None,
	status_filter: str | None = None,
	sort: str | None = None,
) -> dict:
	"""One page of the signed-in person's Material Requests on `project`, each with its first item,
	its line count and (when sent back) the reason. `search` matches the request id or a line's item
	code or name; `status_filter` is a chip (draft / pending / approved / rejected / ordered); `sort`
	"newest" (default) or "oldest". All on the server: {rows, has_more, total}."""
	if not frappe.has_permission(MATERIAL_REQUEST, "read"):
		frappe.throw(_("You may not read material requests."), frappe.PermissionError)
	# A non-string arrives from JSON as a Frappe operator filter and would select other projects.
	if not project or not isinstance(project, str):
		frappe.throw(_("Project is required."))

	fields = ["name", "transaction_date", "schedule_date", "status", "docstatus"]
	has_state = frappe.get_meta(MATERIAL_REQUEST).has_field("workflow_state")
	if has_state:
		fields.append("workflow_state")

	extra = _status_filters(status_filter, has_state)
	if extra is None:
		return {"rows": [], "has_more": False, "total": 0}
	filters = [["project", "=", project], ["owner", "=", frappe.session.user], *extra]
	term = search_term(search)
	if term:
		# The request id, or a line's item code or name. The matches are worked out first (bounded to
		# this person's requests on the project) and then read with their permission below.
		pattern = f"%{term}%"
		ids = set(_matching_requests(project, term))
		ids.update(
			frappe.get_list(
				MATERIAL_REQUEST,
				filters=[
					["project", "=", project],
					["owner", "=", frappe.session.user],
					["name", "like", pattern],
				],
				pluck="name",
			)
		)
		if not ids:
			return {"rows": [], "has_more": False, "total": 0}
		filters.append(["name", "in", sorted(ids)])

	page = get_page(
		MATERIAL_REQUEST,
		fields=fields,
		filters=filters,
		order_by=_SORTS.get(sort) or _SORTS["newest"],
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


@frappe.whitelist()
def get_my_material_request(name: str) -> dict:
	"""One request for the phone's record view, read with the person's own permission: the desktop's
	get_material_request (lines with item, qty, UOM, note and cost code; needed by, raised on,
	status) plus its approval state and, when sent back, the reason."""
	from buildsuite_core.api.procurement_docs import get_material_request

	if not name or not isinstance(name, str):
		frappe.throw(_("Which request?"))
	out = get_material_request(name)  # checks read
	state = None
	if frappe.get_meta(MATERIAL_REQUEST).has_field("workflow_state"):
		state = frappe.db.get_value(MATERIAL_REQUEST, name, "workflow_state")
	out["workflow_state"] = state
	out["rejection_reason"] = _sent_back_reasons([name]).get(name) if state == "Rejected" else None
	return out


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
