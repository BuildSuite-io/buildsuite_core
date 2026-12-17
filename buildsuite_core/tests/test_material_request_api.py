# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Direct characterisation tests for api.material_request.send_back_material_request (until now
only reached through review.decide). Needs an active Material Request workflow with a PM step,
like test_review; skipped otherwise."""

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api.material_request import send_back_material_request
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.send_back import PREFIX
from buildsuite_core.utils.workflow_review import my_review_states


class TestSendBackMaterialRequest(_PersonaBase):
	def setUp(self):
		super().setUp()
		if not frappe.db.get_value("Workflow", {"document_type": "Material Request", "is_active": 1}):
			self.skipTest("no active Material Request workflow on this site")
		pm_states = my_review_states("Material Request", {"BuildSuite PM"})
		if not pm_states:
			self.skipTest("the PM has no approval step on this site's Material Request workflow")
		self.pm_state = pm_states[0]
		self.addCleanup(frappe.set_user, "Administrator")
		self.project = self._make_project()
		self.project.set("custom_team_members", [])  # no team: any PM may decide
		self.project.save(ignore_permissions=True)
		self.pm = self._make_user("Project Manager")
		self.site = self._make_user("Site Engineer")

	def _mr(self):
		due = add_days(nowdate(), 5)
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"MRSB-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Send back cement",
				"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
				"stock_uom": "Nos",
			}
		).insert(ignore_permissions=True)
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"company": self.company,
				"project": self.project.name,
				"schedule_date": due,
				"items": [
					{
						"item_code": item.name,
						"qty": 2,
						"rate": 50,
						"schedule_date": due,
						"warehouse": frappe.db.get_value(
							"Warehouse", {"is_group": 0, "company": self.company}, "name"
						),
						"project": self.project.name,
					}
				],
			}
		).insert(ignore_permissions=True)
		mr.db_set({"workflow_state": self.pm_state, "owner": self.site})
		return mr

	def _state(self, mr):
		return frappe.db.get_value("Material Request", mr.name, "workflow_state")

	def test_the_pm_sends_a_request_back_with_a_reason(self):
		mr = self._mr()
		frappe.set_user(self.pm)
		send_back_material_request(mr.name, "Already at site")
		frappe.set_user("Administrator")
		self.assertIn("Reject", self._state(mr))
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{
					"reference_name": mr.name,
					"comment_type": "Comment",
					"content": f"{PREFIX} Already at site",
				},
			)
		)
		self.assertTrue(
			frappe.db.exists(
				"ToDo",
				{"reference_type": "Material Request", "reference_name": mr.name, "allocated_to": self.site},
			)
		)

	def test_a_blank_reason_is_refused_and_nothing_moves(self):
		mr = self._mr()
		frappe.set_user(self.pm)
		with self.assertRaises(frappe.ValidationError):
			send_back_material_request(mr.name, "   ")
		frappe.set_user("Administrator")
		self.assertEqual(self._state(mr), self.pm_state)

	def test_a_user_with_no_send_back_open_to_them_is_refused(self):
		mr = self._mr()
		frappe.set_user(self.site)  # the requester: can read it, has no reject transition
		with self.assertRaises(frappe.PermissionError):
			send_back_material_request(mr.name, "Changed my mind")
		frappe.set_user("Administrator")
		self.assertEqual(self._state(mr), self.pm_state)
