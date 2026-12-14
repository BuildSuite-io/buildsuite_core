# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Procurement status changes, through ERPNext's own endpoints, as the personas who use them:

- a Material Request is stopped and resumed by someone who may write it (Procurement Officer); a
  persona who may only read it (Store Keeper) is offered neither and is refused; a stopped request
  can't be ordered from;
- a Purchase Order is put on hold (the reason is required and kept as ERPNext's "Reason for hold"
  timeline comment, shown back on the order), resumed, closed and re-opened by the Procurement
  Officer; a read-only persona (PM) is offered none of it and is refused;
- a Material Request can't be saved or submitted for a Completed project, while a draft on an active
  project saves, and a request submitted before its project was completed can still be cancelled;
- the Material Request list's items summary answers only the requests asked for, with each one's
  line count and first item."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core import default_workflows
from buildsuite_core.api.procurement_docs import (
	get_material_request,
	get_mr_for_po,
	get_purchase_order,
	material_request_items_summary,
	save_material_request,
	set_material_request_status,
	set_purchase_order_status,
)
from buildsuite_core.api.workflow import apply_action
from buildsuite_core.default_workflows import LEGACY_PURCHASE_ORDER_ROLES
from buildsuite_core.patches import add_procurement_status_workflows
from buildsuite_core.seed_workflows import definition
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.procurement_workflow import STATUS_STEPS, submitted_state
from buildsuite_core.utils.team_workflow_approvals import FLAG, TEAM_CONDITION

PO = "Purchase Order"
MR = "Material Request"
PO_WORKFLOW = "Purchase Order Approval"
MR_WORKFLOW = "Material Request Approval"


def _clear_workflow_cache():
	"""Frappe caches which workflow is active, the workflow documents themselves and the role
	permissions, in Redis, which the test's rollback doesn't reach."""
	frappe.clear_cache()
	for doctype in (PO, MR):
		frappe.cache.hdel("workflow", doctype)
	for name in set(frappe.get_all("Workflow", pluck="name")) | {PO_WORKFLOW, MR_WORKFLOW}:
		frappe.clear_document_cache("Workflow", name)


def _switch_off_workflows(*doctypes):
	table = frappe.qb.DocType("Workflow")
	for doctype in doctypes:
		frappe.qb.update(table).set(table.is_active, 0).where(table.document_type == doctype).run()
	_clear_workflow_cache()


class _ProcurementData(_PersonaBase):
	# BuildSuite's own status endpoints are the fallback for a site with no status workflow.
	workflows_off = (PO, MR)

	def setUp(self):
		# Registered before the base's rollback, so it runs after it (cleanups are last in, first out).
		self.addCleanup(_clear_workflow_cache)
		super().setUp()
		if self.workflows_off:
			_switch_off_workflows(*self.workflows_off)
		self.project = self._make_project(company=self.company)
		self.warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		self.cement = self._item("Cement")
		self.sand = self._item("Sand")

	def _make_project(self, status="Ongoing", parent=None, company=None):
		# Each project of a test needs its own name.
		self._n = frappe.generate_hash(length=6)
		return super()._make_project(status=status, parent=parent, company=company)

	def _item(self, label):
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-PS-{label}-{self._n}",
				"item_name": f"UAT {label} {self._n}",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)

	def _mr(self, items=None, project=None, submit=True):
		due = add_days(nowdate(), 7)
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": self.company,
				"project": project or self.project.name,
				"schedule_date": due,
				"items": [
					{"item_code": it.name, "qty": 5, "schedule_date": due, "warehouse": self.warehouse}
					for it in (items or [self.cement])
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			mr.submit()
		return mr


class TestMaterialRequestStopResume(_ProcurementData):
	def test_procurement_officer_stops_and_resumes(self):
		mr = self._mr()
		officer = self._make_user("Procurement Officer")
		frappe.set_user(officer)

		before = get_material_request(mr.name)
		self.assertTrue(before["can_stop"])
		self.assertFalse(before["can_resume"])

		stopped = set_material_request_status(mr.name, "Stop")
		self.assertEqual(stopped["status"], "Stopped")
		self.assertFalse(stopped["can_stop"])
		self.assertTrue(stopped["can_resume"])
		self.assertNotIn("create_po", stopped["actions"])
		self.assertEqual(stopped["stopped_by"], officer)
		with self.assertRaises(frappe.ValidationError):
			get_mr_for_po(mr.name)  # nothing is ordered from a stopped request
		with self.assertRaises(frappe.ValidationError):
			set_material_request_status(mr.name, "Stop")  # already stopped

		resumed = set_material_request_status(mr.name, "Resume")
		self.assertEqual(resumed["status"], "Pending")
		self.assertTrue(resumed["can_stop"])
		self.assertIn("create_po", resumed["actions"])

	def test_read_only_persona_is_offered_nothing_and_refused(self):
		mr = self._mr()
		keeper = self._make_user("Store Keeper")
		frappe.set_user(keeper)

		out = get_material_request(mr.name)
		self.assertFalse(out["can_stop"])
		self.assertFalse(out["can_resume"])
		with self.assertRaises(frappe.PermissionError):
			set_material_request_status(mr.name, "Stop")
		frappe.set_user("Administrator")
		self.assertNotEqual(frappe.db.get_value("Material Request", mr.name, "status"), "Stopped")

	def test_a_draft_is_not_stopped(self):
		mr = self._mr(submit=False)
		self.assertFalse(get_material_request(mr.name)["can_stop"])
		with self.assertRaises(frappe.ValidationError):
			set_material_request_status(mr.name, "Stop")


class _PurchaseOrderData(_ProcurementData):
	def setUp(self):
		super().setUp()
		self.supplier = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"UAT Status Supplier {self._n}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"supplier_type": "Company",
			}
		).insert(ignore_permissions=True)

	def _po(self, submit=True):
		due = add_days(nowdate(), 7)
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier.name,
				"company": self.company,
				"project": self.project.name,
				"schedule_date": due,
				"items": [
					{
						"item_code": self.cement.name,
						"qty": 10,
						"rate": 100,
						"schedule_date": due,
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			po.submit()
		return po


class TestPurchaseOrderStatus(_PurchaseOrderData):
	def test_hold_keeps_the_reason_and_resume_reopens_the_order(self):
		po = self._po()
		officer = self._make_user("Procurement Officer")
		frappe.set_user(officer)

		out = get_purchase_order(po.name)
		self.assertTrue(out["can_hold"])
		self.assertTrue(out["can_close"])
		self.assertFalse(out["can_resume"])
		with self.assertRaises(frappe.ValidationError):
			set_purchase_order_status(po.name, "Hold", reason="  ")  # a reason is required

		held = set_purchase_order_status(po.name, "Hold", reason="Supplier failed <b>QA</b>")
		self.assertEqual(held["status"], "On Hold")
		self.assertEqual(held["hold_reason"], "Supplier failed <b>QA</b>")
		self.assertEqual(held["held_by"], officer)
		self.assertTrue(held["can_resume"])
		self.assertFalse(held["can_hold"])
		self.assertNotIn("create_receipt", held["actions"])
		comment = frappe.get_all(
			"Comment",
			filters={
				"reference_doctype": "Purchase Order",
				"reference_name": po.name,
				"comment_type": "Comment",
			},
			pluck="content",
		)
		self.assertTrue(any(c.startswith("Reason for hold: ") for c in comment))

		resumed = set_purchase_order_status(po.name, "Resume")
		self.assertEqual(resumed["status"], "To Receive and Bill")
		self.assertIsNone(resumed["hold_reason"])
		self.assertIn("create_receipt", resumed["actions"])

	def test_close_and_reopen(self):
		po = self._po()
		frappe.set_user(self._make_user("Procurement Officer"))

		closed = set_purchase_order_status(po.name, "Close")
		self.assertEqual(closed["status"], "Closed")
		self.assertTrue(closed["can_reopen"])
		self.assertFalse(closed["can_hold"])
		self.assertFalse(closed["can_close"])
		self.assertNotIn("create_receipt", closed["actions"])
		with self.assertRaises(frappe.ValidationError):
			set_purchase_order_status(po.name, "Hold", reason="late")  # a closed order isn't held

		reopened = set_purchase_order_status(po.name, "Re-open")
		self.assertEqual(reopened["status"], "To Receive and Bill")
		self.assertFalse(reopened["can_reopen"])

	def test_held_order_can_be_closed(self):
		po = self._po()
		frappe.set_user(self._make_user("Procurement Officer"))
		set_purchase_order_status(po.name, "Hold", reason="Quality check")
		self.assertEqual(set_purchase_order_status(po.name, "Close")["status"], "Closed")

	def test_read_only_persona_is_offered_nothing_and_refused(self):
		po = self._po()
		frappe.set_user(self._make_user("Project Manager"))
		out = get_purchase_order(po.name)
		for flag in ("can_hold", "can_resume", "can_close", "can_reopen"):
			self.assertFalse(out[flag], flag)
		for action in ("Hold", "Close"):
			with self.assertRaises(frappe.PermissionError):
				set_purchase_order_status(po.name, action, reason="no")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Purchase Order", po.name, "status"), "To Receive and Bill")


class TestMaterialRequestOnClosedProject(_ProcurementData):
	def _save(self, project):
		return save_material_request(
			project=project,
			schedule_date=add_days(nowdate(), 7),
			items=frappe.as_json([{"item_code": self.cement.name, "qty": 5}]),
		)

	def test_completed_project_is_refused(self):
		done = self._make_project(status="Completed", company=self.company)
		with self.assertRaises(frappe.ValidationError) as ctx:
			self._save(done.name)
		self.assertIn("completed", str(ctx.exception))
		with self.assertRaises(frappe.ValidationError):
			self._mr(project=done.name, submit=False)  # the desk path too

	def test_a_line_on_a_completed_project_is_refused(self):
		done = self._make_project(status="Completed", company=self.company)
		mr = self._mr(submit=False)
		mr.append(
			"items",
			{
				"item_code": self.sand.name,
				"qty": 1,
				"schedule_date": add_days(nowdate(), 7),
				"warehouse": self.warehouse,
				"project": done.name,
			},
		)
		with self.assertRaises(frappe.ValidationError):
			mr.save(ignore_permissions=True)

	def test_draft_on_an_active_project_saves(self):
		engineer = self._make_user("Site Engineer")
		frappe.set_user(engineer)
		out = self._save(self.project.name)
		self.assertEqual(out["state"], "Draft")

	def test_submitted_request_is_cancelled_after_the_project_completes(self):
		mr = self._mr()
		project = frappe.get_doc("Project", self.project.name)
		project.project_status = "Completed"
		project.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Project", project.name, "project_status"), "Completed")

		mr.reload()
		mr.cancel()
		self.assertEqual(mr.docstatus, 2)

	def test_a_draft_is_not_submitted_once_the_project_completes(self):
		mr = self._mr(submit=False)
		frappe.db.set_value("Project", self.project.name, "project_status", "Completed")
		mr.reload()
		with self.assertRaises(frappe.ValidationError):
			mr.submit()


class TestMaterialRequestItemsSummary(_ProcurementData):
	def test_counts_and_first_item_for_the_names_asked_only(self):
		two = self._mr(items=[self.cement, self.sand], submit=False)
		one = self._mr(items=[self.sand], submit=False)
		other = self._mr(submit=False)

		out = material_request_items_summary(frappe.as_json([two.name, one.name, "MR-NOPE"]))

		self.assertEqual(set(out), {two.name, one.name})
		self.assertNotIn(other.name, out)
		self.assertEqual(out[two.name], {"count": 2, "first_item": self.cement.item_name})
		self.assertEqual(out[one.name], {"count": 1, "first_item": self.sand.item_name})
		self.assertEqual(material_request_items_summary(None), {})

	def test_a_persona_who_may_not_read_requests_is_refused(self):
		mr = self._mr(submit=False)
		frappe.set_user(self._make_user("Estimator"))
		with self.assertRaises(frappe.PermissionError):
			material_request_items_summary([mr.name])


# --- ERPNext's statuses as workflow steps ----------------------------------------------------------

_BIG_THREE = {"BuildSuite Director", "BuildSuite Administrator", "System Manager"}


def _ship_po_workflow():
	"""The state of a site with no Purchase Order workflow, then the shipped one created."""
	for name in frappe.get_all("Workflow", filters={"document_type": PO}, pluck="name"):
		frappe.delete_doc("Workflow", name, force=True, ignore_permissions=True)
	_clear_workflow_cache()
	add_procurement_status_workflows._purchase_order()
	_clear_workflow_cache()
	return frappe.get_doc("Workflow", PO_WORKFLOW)


def _mr_workflow_with_stop(test):
	if not frappe.db.get_value("Workflow", {"document_type": MR, "is_active": 1}):
		test.skipTest("no active Material Request workflow on this site")
	add_procurement_status_workflows._material_request()
	_clear_workflow_cache()


def _grant_director():
	"""What the patch grant_director_procurement_status_steps gives an existing site."""
	from buildsuite_core.permissions.setup import grant_missing_director_status_step_permissions

	grant_missing_director_status_step_permissions()
	frappe.clear_cache()


def _bin_ordered(item, warehouse):
	return frappe.db.get_value("Bin", {"item_code": item, "warehouse": warehouse}, "ordered_qty") or 0


class _TeamMixin:
	def _on_team(self, persona):
		email = self._make_user(persona)
		project = frappe.get_doc("Project", self.project.name)
		project.append("custom_team_members", {"user": email})
		project.save(ignore_permissions=True)
		return email

	def _apply(self, doctype, name, action, reason=None):
		return apply_action(doctype, name, action, reason)


class TestPurchaseOrderWorkflowSeed(_PurchaseOrderData):
	workflows_off = ()

	def test_shipped_workflow_states_roles_and_team_rows(self):
		wf = _ship_po_workflow()
		self.assertTrue(wf.is_active)
		self.assertEqual(frappe.db.get_value("Workflow", {"document_type": PO, "is_active": 1}), PO_WORKFLOW)
		self.assertEqual(
			[(s.state, str(s.doc_status), int(s.send_email), int(s.is_optional_state)) for s in wf.states],
			[
				("Draft", "0", 0, 0),
				("Submitted", "1", 0, 0),
				("On Hold", "1", 1, 1),  # someone decides to resume or close it
				("Closed", "1", 0, 1),
				("Cancelled", "2", 0, 1),
			],
		)
		steps = {(t.state, t.action, t.next_state) for t in wf.transitions}
		self.assertEqual(
			steps,
			{
				("Draft", "Submit", "Submitted"),
				("Submitted", "Hold", "On Hold"),
				("On Hold", "Resume", "Submitted"),
				("Submitted", "Close", "Closed"),
				("On Hold", "Close", "Closed"),
				("Closed", "Re-open", "Submitted"),
				("Submitted", "Cancel", "Cancelled"),
			},
		)
		for t in wf.transitions:
			if t.allowed in _BIG_THREE:
				self.assertFalse(t.get(FLAG), (t.action, t.allowed))
			else:
				self.assertTrue(t.get(FLAG), (t.action, t.allowed))
				self.assertEqual(t.condition, TEAM_CONDITION)
		status_roles = {
			t.allowed for t in wf.transitions if t.action in ("Hold", "Resume", "Close", "Re-open")
		}
		self.assertEqual(status_roles, _BIG_THREE | {"BuildSuite Procurement Officer"})
		# Whoever submits a Purchase Order today still may; the Director only reads it.
		submit_roles = {t.allowed for t in wf.transitions if t.action == "Submit"}
		self.assertEqual(
			submit_roles,
			{
				"BuildSuite Administrator",
				"System Manager",
				"BuildSuite Procurement Officer",
				"Purchase Manager",
				"Purchase User",
			},
		)

	def _opt_in(self):
		"""The inactive opt-in Purchase Order Approval exactly as default_workflows built it."""
		for name in frappe.get_all("Workflow", filters={"document_type": PO}, pluck="name"):
			frappe.delete_doc("Workflow", name, force=True, ignore_permissions=True)
		default_workflows._build_workflow(PO, LEGACY_PURCHASE_ORDER_ROLES)
		_clear_workflow_cache()
		return frappe.get_doc("Workflow", PO_WORKFLOW)

	def test_the_untouched_opt_in_workflow_is_replaced_by_the_shipped_one(self):
		_switch_off_workflows(PO)
		approved, held, stale = self._po(), self._po(), self._po()
		held.update_status("On Hold")
		table = frappe.qb.DocType(PO)
		# Orders left in the opt-in's own states from a time it was on.
		frappe.qb.update(table).set(table.workflow_state, "Approved").where(
			table.name.isin([approved.name, held.name])
		).run()
		# A submitted order still showing "Draft": a state that exists in the new workflow, but
		# belongs to another docstatus (found on a real site).
		frappe.qb.update(table).set(table.workflow_state, "Draft").where(table.name == stale.name).run()
		self._opt_in()

		add_procurement_status_workflows._purchase_order()
		_clear_workflow_cache()
		wf = frappe.get_doc("Workflow", PO_WORKFLOW)
		self.assertTrue(wf.is_active)
		self.assertEqual(
			[s.state for s in wf.states], ["Draft", "Submitted", "On Hold", "Closed", "Cancelled"]
		)
		self.assertNotIn("Approve", {t.action for t in wf.transitions})  # no approval step
		self.assertEqual(frappe.db.get_value(PO, approved.name, "workflow_state"), "Submitted")
		self.assertEqual(frappe.db.get_value(PO, held.name, "workflow_state"), "On Hold")
		self.assertEqual(frappe.db.get_value(PO, stale.name, "workflow_state"), "Submitted")

		rows = len(wf.transitions)
		add_procurement_status_workflows._purchase_order()  # again: nothing more
		self.assertEqual(len(frappe.get_doc("Workflow", PO_WORKFLOW).transitions), rows)

	def test_an_active_opt_in_workflow_gains_the_steps_and_stays_as_it_is(self):
		wf = self._opt_in()
		wf.is_active = 1  # the site chose approval
		wf.flags.skip_role_read_check = True
		wf.save(ignore_permissions=True)
		before = {(t.state, t.action, t.next_state, t.allowed) for t in wf.transitions}
		_clear_workflow_cache()

		add_procurement_status_workflows._purchase_order()
		wf = frappe.get_doc("Workflow", PO_WORKFLOW)
		self.assertTrue(wf.is_active)
		after = {(t.state, t.action, t.next_state, t.allowed) for t in wf.transitions}
		self.assertTrue(before <= after)  # nothing removed
		self.assertIn(("Pending Approval", "Approve", "Approved", "BuildSuite PM"), after)
		self.assertIn(
			("Approved", "Hold", "On Hold", "BuildSuite Director"), after
		)  # Approved: its submitted state
		self.assertIn(("Closed", "Re-open", "Approved", "BuildSuite Procurement Officer"), after)
		officer = next(
			t for t in wf.transitions if t.action == "Hold" and t.allowed == "BuildSuite Procurement Officer"
		)
		self.assertTrue(officer.get(FLAG))

		rows = len(wf.transitions)
		add_procurement_status_workflows._purchase_order()
		self.assertEqual(len(frappe.get_doc("Workflow", PO_WORKFLOW).transitions), rows)

	def test_an_edited_workflow_gains_the_steps_and_keeps_the_rest(self):
		for name in frappe.get_all("Workflow", filters={"document_type": PO}, pluck="name"):
			frappe.delete_doc("Workflow", name, force=True, ignore_permissions=True)
		default_workflows._build_workflow(PO, LEGACY_PURCHASE_ORDER_ROLES)
		wf = frappe.get_doc("Workflow", PO_WORKFLOW)
		wf.transitions = [t for t in wf.transitions if t.allowed != "BuildSuite PM"]  # the admin's edit
		wf.save(ignore_permissions=True)
		rows = {(t.state, t.action, t.allowed) for t in wf.transitions}
		_clear_workflow_cache()

		add_procurement_status_workflows._purchase_order()
		wf = frappe.get_doc("Workflow", PO_WORKFLOW)
		self.assertFalse(wf.is_active)  # an edited workflow isn't switched on
		after = {(t.state, t.action, t.allowed) for t in wf.transitions}
		self.assertTrue(rows <= after)
		self.assertFalse(any(t.allowed == "BuildSuite PM" for t in wf.transitions))
		self.assertIn(("Approved", "Hold", "BuildSuite Director"), after)

	def test_existing_orders_take_their_erpnext_status(self):
		_switch_off_workflows(PO)
		held, closed, open_po = self._po(), self._po(), self._po()
		held.update_status("On Hold")
		closed.reload()
		closed.update_status("Closed")
		draft = self._po(submit=False)
		table = frappe.qb.DocType(PO)
		names = [held.name, closed.name, open_po.name, draft.name]
		frappe.qb.update(table).set(table.workflow_state, None).where(table.name.isin(names)).run()

		_ship_po_workflow()
		state = dict(
			frappe.get_all(
				PO, filters={"name": ["in", names]}, fields=["name", "workflow_state"], as_list=True
			)
		)
		self.assertEqual(state[held.name], "On Hold")
		self.assertEqual(state[closed.name], "Closed")
		self.assertEqual(state[open_po.name], "Submitted")
		self.assertEqual(state[draft.name], "Draft")

	def test_shipped_definitions_carry_every_status_step(self):
		for workflow_name, doctype in ((PO_WORKFLOW, PO), (MR_WORKFLOW, MR)):
			item = definition(workflow_name)
			fake = frappe._dict(states=[frappe._dict(s) for s in item["states"]])
			submitted = submitted_state(fake, doctype)
			rows = {(t["state"], t["action"], t["next_state"], t["allowed"]) for t in item["transitions"]}
			steps = STATUS_STEPS[doctype]
			for src, action, dst in steps["transitions"]:
				for role in (*steps["plain"], *steps["team"]):
					self.assertIn((src or submitted, action, dst or submitted, role), rows)


class TestMaterialRequestWorkflowPatch(_ProcurementData):
	workflows_off = ()

	def test_stopped_state_and_steps_added_once_and_admin_edits_kept(self):
		name = frappe.db.get_value("Workflow", {"document_type": MR, "is_active": 1})
		if not name:
			self.skipTest("no active Material Request workflow on this site")
		wf = frappe.get_doc("Workflow", name)
		# The site's own state: no Stopped yet, and an admin's edit of the PM's Revise row.
		wf.transitions = [t for t in wf.transitions if t.state != "Stopped" and t.next_state != "Stopped"]
		wf.states = [s for s in wf.states if s.state != "Stopped"]
		revise = next(t for t in wf.transitions if t.action == "Revise" and t.allowed == "BuildSuite PM")
		revise.condition = 'doc.get("project")'
		wf.save(ignore_permissions=True)
		_clear_workflow_cache()

		add_procurement_status_workflows._material_request()
		wf = frappe.get_doc("Workflow", name)
		self.assertIn(("Stopped", "1"), {(s.state, str(s.doc_status)) for s in wf.states})
		stop = {t.allowed: t for t in wf.transitions if t.action == "Stop"}
		resume = {t.allowed: t for t in wf.transitions if t.action == "Resume"}
		self.assertEqual(set(stop), _BIG_THREE | {"BuildSuite PM"})
		self.assertEqual(set(resume), _BIG_THREE | {"BuildSuite PM"})
		self.assertTrue(stop["BuildSuite PM"].get(FLAG))
		self.assertFalse(stop["BuildSuite Director"].get(FLAG))
		self.assertEqual({(t.state, t.next_state) for t in stop.values()}, {("Approved", "Stopped")})
		revise = next(t for t in wf.transitions if t.action == "Revise" and t.allowed == "BuildSuite PM")
		self.assertEqual(revise.condition, 'doc.get("project")')

		count = (len(wf.states), len(wf.transitions))
		add_procurement_status_workflows._material_request()
		wf = frappe.get_doc("Workflow", name)
		self.assertEqual((len(wf.states), len(wf.transitions)), count)


class TestPurchaseOrderWorkflowStatus(_TeamMixin, _PurchaseOrderData):
	workflows_off = ()

	def setUp(self):
		super().setUp()
		_grant_director()
		_ship_po_workflow()

	def test_director_holds_resumes_closes_and_reopens(self):
		po = self._po()
		self.assertEqual(po.workflow_state, "Submitted")
		ordered = _bin_ordered(self.cement.name, self.warehouse)
		frappe.set_user(self._make_user("Director / Owner"))

		with self.assertRaises(frappe.ValidationError):
			self._apply(PO, po.name, "Hold")  # a reason is required
		out = self._apply(PO, po.name, "Hold", reason="Supplier failed QA")
		self.assertEqual(out["state"], "On Hold")
		doc = frappe.get_doc(PO, po.name)
		self.assertEqual(doc.status, "On Hold")
		self.assertEqual(doc.per_received, 0)
		self.assertEqual(_bin_ordered(self.cement.name, self.warehouse), ordered)  # still on order
		self.assertEqual(get_purchase_order(po.name)["hold_reason"], "Supplier failed QA")

		self.assertEqual(self._apply(PO, po.name, "Resume")["state"], "Submitted")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "To Receive and Bill")

		self.assertEqual(self._apply(PO, po.name, "Close")["state"], "Closed")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "Closed")
		# ERPNext no longer counts a closed order as on order.
		self.assertEqual(_bin_ordered(self.cement.name, self.warehouse), ordered - 10)

		self.assertEqual(self._apply(PO, po.name, "Re-open")["state"], "Submitted")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "To Receive and Bill")
		self.assertEqual(_bin_ordered(self.cement.name, self.warehouse), ordered)

	def test_procurement_officer_on_the_team_only(self):
		on_team = self._on_team("Procurement Officer")
		off_team = self._make_user("Procurement Officer")
		po = self._po()

		frappe.set_user(off_team)
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			self._apply(PO, po.name, "Close")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "To Receive and Bill")

		frappe.set_user(on_team)
		self.assertEqual(self._apply(PO, po.name, "Hold", reason="Late delivery")["state"], "On Hold")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "On Hold")

	def test_procurement_officer_on_the_team_submits(self):
		on_team = self._on_team("Procurement Officer")
		po = self._po(submit=False)
		frappe.set_user(on_team)
		out = self._apply(PO, po.name, "Submit")
		self.assertEqual((out["state"], out["docstatus"]), ("Submitted", 1))

	def test_erpnext_status_buttons_move_the_workflow_state(self):
		from erpnext.buying.doctype.purchase_order.purchase_order import (
			close_or_unclose_purchase_orders,
			update_status,
		)

		po = self._po()
		update_status("On Hold", po.name)
		self.assertEqual(frappe.db.get_value(PO, po.name, "workflow_state"), "On Hold")
		update_status("Draft", po.name)  # the desk's Resume
		self.assertEqual(frappe.db.get_value(PO, po.name, "workflow_state"), "Submitted")
		close_or_unclose_purchase_orders(frappe.as_json([po.name]), "Closed")
		self.assertEqual(frappe.db.get_value(PO, po.name, "workflow_state"), "Closed")
		close_or_unclose_purchase_orders(frappe.as_json([po.name]), "Submitted")
		self.assertEqual(frappe.db.get_value(PO, po.name, "workflow_state"), "Submitted")

	def test_a_desk_workflow_hold_without_a_reason_is_refused(self):
		from frappe.model.workflow import apply_workflow

		po = self._po()
		with self.assertRaises(frappe.ValidationError):
			apply_workflow(frappe.get_doc(PO, po.name).as_dict(), "Hold")
		self.assertEqual(frappe.db.get_value(PO, po.name, "status"), "To Receive and Bill")

	def test_buildsuite_status_endpoint_steps_aside(self):
		po = self._po()
		frappe.set_user(self._make_user("Procurement Officer"))
		out = get_purchase_order(po.name)
		self.assertTrue(out["workflow_status"])
		for flag in ("can_hold", "can_resume", "can_close", "can_reopen"):
			self.assertFalse(out[flag], flag)
		with self.assertRaises(frappe.ValidationError) as ctx:
			set_purchase_order_status(po.name, "Hold", reason="late")
		self.assertIn("workflow", str(ctx.exception))


class TestMaterialRequestWorkflowStop(_TeamMixin, _ProcurementData):
	workflows_off = ()

	def setUp(self):
		super().setUp()
		_grant_director()
		_mr_workflow_with_stop(self)

	def test_director_stops_and_resumes(self):
		mr = self._mr()
		self.assertEqual(mr.workflow_state, "Approved")
		frappe.set_user(self._make_user("Director / Owner"))
		self.assertEqual(self._apply(MR, mr.name, "Stop")["state"], "Stopped")
		self.assertEqual(frappe.db.get_value(MR, mr.name, "status"), "Stopped")
		self.assertEqual(self._apply(MR, mr.name, "Resume")["state"], "Approved")
		self.assertEqual(frappe.db.get_value(MR, mr.name, "status"), "Pending")

	def test_pm_on_the_team_only(self):
		on_team = self._on_team("Project Manager")
		off_team = self._make_user("Project Manager")
		mr = self._mr()

		frappe.set_user(off_team)
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			self._apply(MR, mr.name, "Stop")
		frappe.set_user("Administrator")
		self.assertNotEqual(frappe.db.get_value(MR, mr.name, "status"), "Stopped")

		frappe.set_user(on_team)
		self.assertEqual(self._apply(MR, mr.name, "Stop")["state"], "Stopped")
		self.assertEqual(self._apply(MR, mr.name, "Resume")["state"], "Approved")
		self.assertEqual(frappe.db.get_value(MR, mr.name, "status"), "Pending")

	def test_erpnext_stop_moves_the_workflow_state(self):
		from erpnext.stock.doctype.material_request.material_request import update_status

		mr = self._mr()
		update_status(mr.name, "Stopped")
		self.assertEqual(frappe.db.get_value(MR, mr.name, "workflow_state"), "Stopped")
		update_status(mr.name, "Submitted")
		self.assertEqual(frappe.db.get_value(MR, mr.name, "workflow_state"), "Approved")

	def test_buildsuite_status_endpoint_steps_aside(self):
		mr = self._mr()
		frappe.set_user(self._make_user("Procurement Officer"))
		out = get_material_request(mr.name)
		self.assertTrue(out["workflow_status"])
		self.assertFalse(out["can_stop"])
		with self.assertRaises(frappe.ValidationError):
			set_material_request_status(mr.name, "Stop")

	def test_a_stopped_request_on_a_completed_project_still_resumes(self):
		mr = self._mr()
		self._apply(MR, mr.name, "Stop")
		frappe.db.set_value("Project", self.project.name, "project_status", "Completed")
		self.assertEqual(self._apply(MR, mr.name, "Resume")["state"], "Approved")


class TestDirectorStatusStepsOnly(_PurchaseOrderData):
	"""The Director writes and submits Purchase Orders and Material Requests for their workflow status
	steps only: never a draft. Another role that writes them still edits drafts."""

	def setUp(self):
		super().setUp()
		_grant_director()

	def _director(self, extra_role=None):
		email = self._make_user("Director / Owner")
		if extra_role:
			frappe.get_doc("User", email).add_roles(extra_role)
		return email

	def test_the_grant_is_write_and_submit_only(self):
		rule = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": PO, "role": "BuildSuite Director", "permlevel": 0},
			["read", "write", "submit", "create", "cancel", "amend", "delete"],
			as_dict=True,
		)
		self.assertEqual(
			rule, {"read": 1, "write": 1, "submit": 1, "create": 0, "cancel": 0, "amend": 0, "delete": 0}
		)

	def test_director_does_not_edit_or_submit_a_draft(self):
		draft_po = self._po(submit=False)
		draft_mr = self._mr(submit=False)
		submitted_po = self._po()
		frappe.set_user(self._director())
		for draft in (draft_po, draft_mr):
			doc = frappe.get_doc(draft.doctype, draft.name)
			self.assertFalse(doc.has_permission("write"), draft.doctype)
			with self.assertRaises(frappe.PermissionError):
				doc.save()
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(draft.doctype, draft.name).submit()
		self.assertTrue(frappe.get_doc(PO, submitted_po.name).has_permission("write"))
		self.assertTrue(frappe.get_doc(PO, submitted_po.name).has_permission("submit"))
		self.assertFalse(frappe.get_doc(PO, submitted_po.name).has_permission("cancel"))

		from buildsuite_core.api.permission import get_resource_permissions

		caps = get_resource_permissions()
		caps = caps.get("resources", caps)
		for key in ("purchaseOrder", "materialRequest"):
			self.assertFalse(caps[key]["e"], key)
			self.assertFalse(caps[key]["x"], key)

	def test_director_with_another_write_role_edits_drafts(self):
		draft_po = self._po(submit=False)
		draft_mr = self._mr(submit=False)
		frappe.set_user(self._director(extra_role="Purchase User"))
		for draft in (draft_po, draft_mr):
			doc = frappe.get_doc(draft.doctype, draft.name)
			self.assertTrue(doc.has_permission("write"), draft.doctype)
			doc.save()
