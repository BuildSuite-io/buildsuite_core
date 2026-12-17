# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""The approved BOQ of a project: the estimate costing is measured against.

A BOQ is not submittable; approval is its `status` ("Draft", "Submitted", "Approved",
"Superseded") and its version is `revision`. api.boq.approve_boq supersedes the project's other
Approved BOQs, but nothing enforces one Approved BOQ per project, so each reader states what it does
with several:

  approved_boqs(project)        every Approved BOQ (the cost-code list and the cost report read all
                                of them, newest created first);
  approved_boq(project)         the one Approved BOQ with the highest revision;
  approved_boq_amount(project)  that BOQ's planned_amount (the review queue's scope-change check).

Other BOQ lookups follow other rules on purpose and stay where they are: the dashboards' "current
BOQ" (Approved, else Submitted, else the newest), the SCO source BOQ (Approved, else not
Superseded, else any), clone_boq (latest revision, any status), labour_by_task (every revision).
All reads here are unchecked: callers check permission."""

import frappe


def approved_boqs(project) -> list:
	"""Names of every Approved BOQ of the project, in the BOQ's default order (newest created
	first); [] for no project or none Approved. A draft, submitted or superseded BOQ is never
	costed against."""
	if not project:
		return []
	return frappe.get_all("BOQ", filters={"project": project, "status": "Approved"}, pluck="name")


def approved_boq(project) -> str | None:
	"""The project's Approved BOQ with the highest revision, or None."""
	if not project:
		return None
	return frappe.db.get_value(
		"BOQ", {"project": project, "status": "Approved"}, "name", order_by="revision desc"
	)


def approved_boq_amount(project):
	"""planned_amount (before margin and tax) of the project's Approved BOQ with the highest
	revision, or None when there is no project or no Approved BOQ."""
	if not project:
		return None
	return frappe.db.get_value(
		"BOQ", {"project": project, "status": "Approved"}, "planned_amount", order_by="revision desc"
	)
