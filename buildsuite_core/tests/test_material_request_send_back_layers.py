# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Material Request send-back: a request waiting for approval is sent back with a reason, and only the
roles the approval step names may do it.

The shipped chain ("Material Request Approval": Draft, Pending Approval, Approved, Rejected, Stopped,
Cancelled) is switched on for each test, inside the test's transaction. The site's own one-step
"Material Request" workflow is switched off for the same time, and the switch is undone after
the rollback. The site's own workflow has no reject step, so it can't send anything back."""

import json

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import material_request as mr_api
from buildsuite_core.api import procurement_docs as api
from buildsuite_core.api.workflow import apply_action
from buildsuite_core.tests.base import BuildSuiteTestCase

MR = "Material Request"
SHIPPED = "Material Request Approval"


def _clear_workflow_cache():
	frappe.clear_cache()
	frappe.cache.hdel("workflow", MR)
	frappe.clear_document_cache("Workflow", SHIPPED)
	frappe.local._bs_review_states = {}


def _activate_shipped_chain():
	table = frappe.qb.DocType("Workflow")
	frappe.qb.update(table).set(table.is_active, 0).where(table.document_type == MR).run()
	frappe.qb.update(table).set(table.is_active, 1).where(table.name == SHIPPED).run()
	_clear_workflow_cache()


class _SendBackBase(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.addCleanup(_clear_workflow_cache)
		if not frappe.db.exists("Workflow", SHIPPED):
			self.skipTest("The shipped Material Request approval chain is not on this site")
		_activate_shipped_chain()

		self.company = frappe.db.get_single_value("Global Defaults", "default_company") or self.company
		self.project = self._make_project(company=self.company).name
		self.item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"UAT-SB-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "UAT Send Back Item",
				"item_group": frappe.db.get_value("Item Group", {}, "name"),
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert(ignore_permissions=True)

	def _request_waiting(self):
		"""A draft request, submitted for approval as Administrator. It sits at Pending Approval."""
		name = api.save_material_request(
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": 3}]),
		)["name"]
		apply_action(MR, name, "Submit for Approval")
		self.assertEqual(frappe.db.get_value(MR, name, "workflow_state"), "Pending Approval")
		return name

	def _user(self, role):
		email = f"uat-sb-{frappe.scrub(role)}-{self._n}-{frappe.generate_hash(length=4)}@example.com"
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "UAT", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		user.add_roles(role)
		return email

	def _as(self, user, fn, *args, **kwargs):
		"""Run one API call as the given user, then switch back to Administrator."""
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")


class TestSendBack(_SendBackBase):
	def test_a_request_waiting_for_approval_goes_back_with_the_reason_on_it(self):
		name = self._request_waiting()
		mr_api.send_back_material_request(name, "Please attach the rate sheet")

		self.assertEqual(frappe.db.get_value(MR, name, "workflow_state"), "Rejected")
		reasons = frappe.get_all(
			"Comment",
			filters={"reference_doctype": MR, "reference_name": name},
			pluck="content",
		)
		self.assertTrue(any("Please attach the rate sheet" in (r or "") for r in reasons))

	def test_the_requester_gets_a_to_do_for_the_send_back(self):
		# A to-do goes to the requester, never to the person sending back and never to a system user.
		# So the request is raised by a Site Engineer and sent back by Administrator.
		engineer = self._user("BuildSuite Site Engineer")
		name = self._as(
			engineer,
			api.save_material_request,
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": 2}]),
		)["name"]
		apply_action(MR, name, "Submit for Approval")
		mr_api.send_back_material_request(name, "Quantity looks wrong")
		self.assertTrue(
			frappe.db.exists("ToDo", {"reference_type": MR, "reference_name": name, "allocated_to": engineer})
		)

	def test_a_blank_reason_is_refused_and_the_request_stays_waiting(self):
		name = self._request_waiting()
		self.assertRaises(frappe.ValidationError, mr_api.send_back_material_request, name, "   ")
		self.assertEqual(frappe.db.get_value(MR, name, "workflow_state"), "Pending Approval")

	def test_a_draft_has_no_send_back_to_give(self):
		name = api.save_material_request(
			project=self.project,
			schedule_date=add_days(nowdate(), 7),
			items=json.dumps([{"item_code": self.item.name, "qty": 1}]),
		)["name"]
		self.assertRaises(
			frappe.PermissionError, mr_api.send_back_material_request, name, "Not yet submitted"
		)


class TestSendBackAccess(_SendBackBase):
	def test_a_site_engineer_cannot_send_back_a_request_waiting_for_approval(self):
		# The Site Engineer raises requests; the approval steps name the PM, Procurement, Director and admins.
		name = self._request_waiting()
		engineer = self._user("BuildSuite Site Engineer")
		self.assertRaises(
			frappe.PermissionError,
			self._as,
			engineer,
			mr_api.send_back_material_request,
			name,
			"Engineer tries to reject",
		)
		self.assertEqual(frappe.db.get_value(MR, name, "workflow_state"), "Pending Approval")

	def test_a_project_manager_can_send_back_a_request_waiting_for_approval(self):
		name = self._request_waiting()
		pm = self._user("BuildSuite PM")
		self._as(pm, mr_api.send_back_material_request, name, "PM sends it back")
		self.assertEqual(frappe.db.get_value(MR, name, "workflow_state"), "Rejected")
