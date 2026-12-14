# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""No new material is requested for a project that is finished.

A Material Request saved (or submitted) against a Completed or Cancelled project is refused on the
server, so the desk, the SPA and BuildSuite Field all answer the same way. Only a request being
written as a draft or submitted is checked: a request already submitted before its project was
completed can still be stopped, cancelled or have its status updated (none of those run validate)."""

import frappe
from frappe import _

# BuildSuite's project_status has Completed; ERPNext's native status also has Cancelled.
_CLOSED_PROJECT_STATUSES = ("Completed", "Cancelled")


def refuse_closed_project(doc, method=None):
	"""Material Request validate: throw when its project, or any line's project, is closed."""
	if doc.docstatus == 2:
		return
	projects = {doc.get("project")} | {row.get("project") for row in doc.get("items") or []}
	projects.discard(None)
	projects.discard("")
	if not projects:
		return
	for row in frappe.get_all(
		"Project",
		filters={"name": ["in", list(projects)]},
		fields=["name", "project_name", "status", "project_status"],
	):
		status = row.project_status if row.project_status in _CLOSED_PROJECT_STATUSES else row.status
		if status not in _CLOSED_PROJECT_STATUSES:
			continue
		label = frappe.bold(row.project_name or row.name)
		if status == "Completed":
			message = _("Project {0} is completed: no new material can be requested for it.")
		else:
			message = _("Project {0} is cancelled: no new material can be requested for it.")
		frappe.throw(message.format(label), title=_("Project closed"))
