# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""ERPNext's Hold / Close (Purchase Order) and Stop (Material Request) as workflow steps.

Purchase Order, by what the site has:
- no workflow for Purchase Order: the shipped one (data/workflows.json) is created, active;
- the opt-in "Purchase Order Approval" BuildSuite seeded before, still inactive and exactly as
  default_workflows built it: nobody ever chose it, so it is replaced by the shipped one, active (a
  site doesn't start needing approval for its orders);
- any other (a site's own, or the opt-in one edited or switched on): the missing states and steps
  are added; nothing is removed or renamed and whether it is active is left as it is.

Material Request: the active workflow (else Material Request Approval) gets its Stopped state and
Stop / Resume steps where missing.

Existing documents then take the workflow state of their ERPNext status, where they have none, or
still show the ordinary submitted state while ERPNext has them on hold, closed or stopped. Where the
shipped Purchase Order workflow was just created, orders left in a state it doesn't have (the
opt-in's Approved, say, from a time it was on) take it the same way. Running it again changes
nothing."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from buildsuite_core.custom_property_list.custom_field import CUSTOM_FIELD
from buildsuite_core.default_workflows import _STATES, _TRANSITIONS, LEGACY_PURCHASE_ORDER_ROLES
from buildsuite_core.seed_workflows import create_workflow, definition, ensure_masters
from buildsuite_core.utils.procurement_workflow import (
	MATERIAL_REQUEST,
	PURCHASE_ORDER,
	STATUS_STATES,
	STATUS_STEPS,
	submitted_state,
)
from buildsuite_core.utils.team_workflow_approvals import FLAG

PO_WORKFLOW = "Purchase Order Approval"
MR_WORKFLOW = "Material Request Approval"


def execute():
	# post_model_sync runs before after_migrate creates the app's custom fields.
	create_custom_fields({"Workflow Transition": CUSTOM_FIELD["Workflow Transition"]}, ignore_validate=True)
	if frappe.db.exists("DocType", PURCHASE_ORDER):
		_purchase_order()
	if frappe.db.exists("DocType", MATERIAL_REQUEST):
		_material_request()


def _purchase_order():
	workflows = frappe.get_all(
		"Workflow",
		filters={"document_type": PURCHASE_ORDER},
		fields=["name", "is_active"],
		order_by="is_active desc, modified desc",
	)
	active = [w.name for w in workflows if w.is_active]
	names = [w.name for w in workflows]
	if not active and PO_WORKFLOW in names and _is_untouched_opt_in(frappe.get_doc("Workflow", PO_WORKFLOW)):
		frappe.delete_doc("Workflow", PO_WORKFLOW, ignore_permissions=True, force=True)
		names.remove(PO_WORKFLOW)
	if not names:
		create_workflow(definition(PO_WORKFLOW))
		_backfill(PURCHASE_ORDER, remap_unknown=True)
		return
	wf = frappe.get_doc(
		"Workflow", active[0] if active else (PO_WORKFLOW if PO_WORKFLOW in names else names[0])
	)
	if add_status_steps(wf, PURCHASE_ORDER):
		_save(wf)
	_backfill(PURCHASE_ORDER)


def _material_request():
	name = frappe.db.get_value("Workflow", {"document_type": MATERIAL_REQUEST, "is_active": 1}, "name")
	name = name or (MR_WORKFLOW if frappe.db.exists("Workflow", MR_WORKFLOW) else None)
	if not name:
		return
	wf = frappe.get_doc("Workflow", name)
	if add_status_steps(wf, MATERIAL_REQUEST):
		_save(wf)
	_backfill(MATERIAL_REQUEST)


def _save(wf):
	# The roles named are the matrix's, which read the document type; the workflow's own read check
	# (utils.team_workflow_notifications) must not stop a migrate on a site that changed them.
	wf.flags.skip_role_read_check = True
	wf.save(ignore_permissions=True)


def _is_untouched_opt_in(wf):
	"""The inactive opt-in Purchase Order Approval exactly as default_workflows seeded it."""
	if wf.name != PO_WORKFLOW or wf.is_active:
		return False
	if {(r.state, str(r.doc_status)) for r in wf.states} != set(_STATES):
		return False
	# It was seeded with the roles the site had then, which are the ones it has now.
	roles = [role for role in LEGACY_PURCHASE_ORDER_ROLES if frappe.db.exists("Role", role)]
	shipped = {(s, a, n, role) for s, a, n in _TRANSITIONS for role in roles}
	rows = {(t.state, t.action, t.next_state, t.allowed) for t in wf.transitions}
	return rows == shipped and not any((t.condition or "").strip() for t in wf.transitions)


def add_status_steps(wf, doctype):
	"""Add the status states and steps (utils.procurement_workflow.STATUS_STEPS) that `wf` lacks.
	A row is matched on (from, action, role); a state an admin already has is left as it is, and a
	step whose states the workflow can't hold is skipped. Returns True when anything was added."""
	steps = STATUS_STEPS[doctype]
	submitted = submitted_state(wf, doctype)
	if not submitted:
		frappe.log_error(
			f"{wf.name} has no submitted state: its status steps were not added.",
			"add_procurement_status_workflows",
		)
		return False
	changed = False
	have = {row.state: str(row.doc_status) for row in wf.states}
	for state, send_email in steps["states"]:
		if state not in have:
			wf.append(
				"states",
				{
					"state": state,
					"doc_status": "1",
					"allow_edit": "System Manager",
					"send_email": send_email,
					# A step one may take, never one waited for: no Workflow Action is raised for it.
					"is_optional_state": 1,
				},
			)
			have[state] = "1"
			changed = True
	ensure_masters([s for s, _ in steps["states"]], [a for _, a, _ in steps["transitions"]])

	existing = {(t.state, t.action, t.allowed) for t in wf.transitions}
	roles = [(r, 0) for r in steps["plain"]] + [(r, 1) for r in steps["team"]]
	for from_state, action, to_state in steps["transitions"]:
		from_state, to_state = from_state or submitted, to_state or submitted
		if have.get(from_state) != "1" or have.get(to_state) != "1":
			continue  # an admin's state of that name isn't a submitted one
		for role, team_only in roles:
			if (from_state, action, role) in existing or not frappe.db.exists("Role", role):
				continue
			wf.append(
				"transitions",
				{
					"state": from_state,
					"action": action,
					"next_state": to_state,
					"allowed": role,
					"allow_self_approval": 1,
					"condition": "",
					FLAG: team_only,
				},
			)
			existing.add((from_state, action, role))
			changed = True
	return changed


def _backfill(doctype, remap_unknown=False):
	"""Documents of the active workflow take the state of their ERPNext status: empty ones by
	docstatus, and those ERPNext has on hold / closed / stopped while they show the submitted
	state (or none). With `remap_unknown`, a state the workflow doesn't have counts as none; no
	other workflow state is touched."""
	name = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, "name")
	if not name:
		return
	wf = frappe.get_doc("Workflow", name)
	field_name = wf.workflow_state_field
	if not frappe.db.has_column(doctype, field_name):
		return
	table = frappe.qb.DocType(doctype)
	field = table[field_name]
	states = {row.state for row in wf.states}
	empty = field.isnull() | (field == "")
	if remap_unknown:
		empty = empty | field.notin(sorted(states))
	submitted = submitted_state(wf, doctype)

	def unset_for(docstatus):
		"""Empty, or a state that belongs to another docstatus (a submitted order still showing
		"Draft" from a workflow that was once on): either way the state is not this document's."""
		other = sorted(row.state for row in wf.states if str(row.doc_status) != str(docstatus))
		return empty | field.isin(other) if other else empty

	for status in STATUS_STATES[doctype]:
		if status not in states:
			continue
		stale = unset_for(1) | (field == submitted) if submitted else unset_for(1)
		(
			frappe.qb.update(table)
			.set(field, status)
			.where(table.docstatus == 1)
			.where(table.status == status)
			.where(stale)
		).run()
	for docstatus, state in ((0, _first(wf, "0")), (1, submitted), (2, _first(wf, "2"))):
		if state:
			(
				frappe.qb.update(table)
				.set(field, state)
				.where(table.docstatus == docstatus)
				.where(unset_for(docstatus))
			).run()


def _first(wf, doc_status):
	return next((row.state for row in wf.states if str(row.doc_status) == doc_status), None)
