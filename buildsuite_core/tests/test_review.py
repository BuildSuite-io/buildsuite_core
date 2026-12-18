# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Review (api.review) and My Work (api.my_work), as the personas who use them: who sees an item,
who may decide it, and that send back keeps a reason and hands the record back to its requester."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from buildsuite_core.api import my_work, review
from buildsuite_core.tests.test_permission_matrix import _PersonaBase
from buildsuite_core.utils.send_back import PREFIX, held_since_send_back
from buildsuite_core.utils.workflow_review import my_review_states, review_states

PM = "Project Manager"
SITE = "Site Engineer"
DIRECTOR = "Director / Owner"
ESTIMATOR = "Estimator"


class TestReview(_PersonaBase):
	def setUp(self):
		super().setUp()
		if not frappe.db.get_value("Workflow", {"document_type": "Material Request", "is_active": 1}):
			self.skipTest("no active Material Request workflow on this site")
		self.project = self._make_project()
		self.project.set("custom_team_members", [])  # no team: any PM may approve
		self.project.save(ignore_permissions=True)
		self.pm = self._make_user(PM)
		self.site = self._make_user(SITE)
		# The PM's step of whatever approval chain this site runs (one-step or multi-step).
		pm_states = my_review_states("Material Request", {"BuildSuite PM"})
		if not pm_states:
			self.skipTest("the PM has no approval step on this site's Material Request workflow")
		self.pm_state = pm_states[0]

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _mr(self, owner=None, state=None):
		due = add_days(nowdate(), 5)
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": f"RV-{self._n}-{frappe.generate_hash(length=4)}",
				"item_name": "Review cement",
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
						"qty": 4,
						"rate": 100,
						"schedule_date": due,
						"warehouse": frappe.db.get_value(
							"Warehouse", {"is_group": 0, "company": self.company}, "name"
						),
						"project": self.project.name,
					}
				],
			}
		).insert(ignore_permissions=True)
		mr.db_set("workflow_state", state or self.pm_state)
		if owner:
			mr.db_set("owner", owner)
		return mr

	def _keys(self, scope="mine"):
		return {i["key"] for i in review.get_review_queue(scope)["items"]}

	# --- who sees it ------------------------------------------------------------------------------
	def test_a_pending_request_waits_on_the_pm_not_the_site_engineer(self):
		mr = self._mr(owner=self.site)
		self._as(self.pm)
		self.assertIn(f"mr:{mr.name}", self._keys())
		frappe.set_user(self.site)
		self.assertNotIn(f"mr:{mr.name}", self._keys())
		self.assertIn(f"mr:{mr.name}", self._keys("others"))  # raised by them, waiting on someone

	def test_the_badge_count_is_the_mine_queue(self):
		self._mr()
		self._mr()
		self._as(self.pm)
		review._clear_count()
		count = review.get_review_count()
		self.assertGreaterEqual(count, 2)
		# The badge is the whole queue: the queue's total, however long the page is.
		self.assertEqual(count, review.get_review_queue("mine")["total"])

	def test_a_capped_queue_is_ordered_and_searched_before_it_is_cut(self):
		# Earliest first: an urgent request that has waited longest, then newer, non-urgent ones.
		urgent = self._mr()
		urgent.db_set(
			{"schedule_date": nowdate(), "modified": add_days(nowdate(), -10)}, update_modified=False
		)
		newer = [self._mr() for _ in range(3)]
		self._as(self.pm)
		with patch.object(review, "PAGE_LIMIT", 2):
			# This project's four requests: more than the page holds.
			res = review.get_review_queue("mine", search=self.project.project_name)
			self.assertEqual(res["total"], 4)
			self.assertEqual(len(res["items"]), 2)
			self.assertEqual(res["items"][0]["key"], f"mr:{urgent.name}")  # sorted before the cut
			# Search reaches past the page: the oldest non-urgent one is still found.
			oldest = newer[0].name
			found = review.get_review_queue("mine", search=oldest)
			self.assertIn(f"mr:{oldest}", {i["key"] for i in found["items"]})
			# The kind filter narrows the total too, not only the page.
			res = review.get_review_queue("mine", kind="mr", search=self.project.project_name)
			self.assertEqual(res["total"], 4)

	def test_an_item_carries_checks_and_its_actions_from_the_workflow(self):
		mr = self._mr()
		self._as(self.pm)
		item = review.get_review_item("mr", mr.name)
		self.assertTrue(item["checks"])
		self.assertTrue(item["actions"]["approve_action"])  # the workflow's own action name
		self.assertTrue(item["actions"]["send_back_action"])
		self.assertEqual(item["actions"]["send_back"], "Send back")
		self.assertEqual(item["state"], self.pm_state)
		self.assertEqual(item["lines"][0]["qty"], 4)
		self.assertFalse(item["urgent"])  # needed in 5 days, past the urgent window

	# --- deciding ---------------------------------------------------------------------------------
	def test_send_back_needs_a_reason(self):
		mr = self._mr()
		self._as(self.pm)
		with self.assertRaises(frappe.ValidationError):
			review.decide("mr", mr.name, "send_back", "  ")
		self.assertEqual(frappe.db.get_value("Material Request", mr.name, "workflow_state"), self.pm_state)

	def test_send_back_rejects_keeps_the_reason_and_tells_the_requester(self):
		mr = self._mr(owner=self.site)
		self._as(self.pm)
		review.decide("mr", mr.name, "send_back", "Cement is already at site")
		frappe.set_user("Administrator")
		self.assertIn("Reject", frappe.db.get_value("Material Request", mr.name, "workflow_state"))
		self.assertTrue(
			frappe.db.exists(
				"Comment",
				{
					"reference_name": mr.name,
					"comment_type": "Comment",
					"content": f"{PREFIX} Cement is already at site",
				},
			)
		)
		todo = frappe.db.get_value(
			"ToDo",
			{"reference_type": "Material Request", "reference_name": mr.name, "allocated_to": self.site},
			["priority", "status"],
			as_dict=True,
		)
		self.assertEqual((todo.priority, todo.status), ("High", "Open"))

	def test_a_step_that_is_not_the_pms_does_not_wait_on_the_pm(self):
		others = [
			s
			for s in review_states("Material Request")
			if s not in my_review_states("Material Request", {"BuildSuite PM"})
		]
		if not others:
			self.skipTest("one-step chain: every review state is the PM's")
		mr = self._mr(state=others[0])
		self._as(self.pm)
		self.assertNotIn(f"mr:{mr.name}", self._keys())

	def test_approving_moves_the_request_to_the_next_step(self):
		mr = self._mr()
		self._as(self.pm)
		review.decide("mr", mr.name, "approve")
		self.assertNotEqual(frappe.db.get_value("Material Request", mr.name, "workflow_state"), self.pm_state)
		self.assertNotIn(f"mr:{mr.name}", self._keys())
		self.assertIn(f"mr:{mr.name}", self._keys("done"))

	def test_the_site_engineer_may_not_decide(self):
		mr = self._mr()
		self._as(self.site)
		with self.assertRaises(frappe.PermissionError):
			review.decide("mr", mr.name, "approve")

	def test_ask_requester_puts_a_to_do_on_their_list_and_keeps_the_item(self):
		mr = self._mr(owner=self.site)
		self._as(self.pm)
		review.ask_requester("mr", mr.name, "Is the cement for the slab?")
		self.assertIn(f"mr:{mr.name}", self._keys())
		frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": mr.name, "allocated_to": self.site}))

	# --- estimates --------------------------------------------------------------------------------
	def _boq(self, status="Submitted", prepared_by=None):
		boq = frappe.get_doc(
			{
				"doctype": "BOQ",
				"project": self.project.name,
				"title": f"RV {self._n}",
				"margin_rate": 10,
				"tax_rate": 18,
			}
		).insert(ignore_permissions=True)
		boq.db_set({"status": status, "prepared_by": prepared_by})
		return boq

	def test_a_director_sends_an_estimate_back_to_draft(self):
		estimator = self._make_user(ESTIMATOR)
		boq = self._boq(prepared_by=estimator)
		self._as(self._make_user(DIRECTOR))
		self.assertIn(f"boq:{boq.name}", self._keys())
		review.decide("boq", boq.name, "send_back", "Rates are last year's")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("BOQ", boq.name, "status"), "Draft")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": boq.name, "allocated_to": estimator}))

	def test_an_estimator_is_refused_the_send_back_endpoint(self):
		from buildsuite_core.api.boq import send_back_boq

		boq = self._boq()
		self._as(self._make_user(ESTIMATOR))
		self.assertNotIn(f"boq:{boq.name}", self._keys())
		with self.assertRaises(frappe.PermissionError):
			send_back_boq(boq.name, "no")

	def test_a_sent_back_draft_is_held_until_it_is_edited(self):
		boq = self._boq(status="Draft")
		row = frappe._dict(name=boq.name, modified=frappe.db.get_value("BOQ", boq.name, "modified"))
		self.assertEqual(held_since_send_back("BOQ", [row]), set())
		boq.add_comment("Comment", f"{PREFIX} fix the rates")
		self.assertEqual(held_since_send_back("BOQ", [row]), {boq.name})
		row.modified = add_days(row.modified, 1)  # edited after the send back
		self.assertEqual(held_since_send_back("BOQ", [row]), set())


class TestMyWork(_PersonaBase):
	def _my_task(self):
		"""A task assigned to a new site engineer on the project's team (a site engineer sees the
		tasks of their teams' projects only)."""
		project = self._make_project()
		user = self._make_user(SITE)
		project.append("custom_team_members", {"user": user})
		project.save(ignore_permissions=True)
		return self._make_task(project.name), user

	def test_every_persona_gets_every_tab_without_an_error(self):
		"""A source the persona cannot read is skipped, never a 500 on the landing page."""
		personas = frappe.get_all("Persona", filters={"enabled": 1}, pluck="name")
		for persona in personas:
			user = self._make_user(persona)
			frappe.set_user(user)
			try:
				for horizon in ("today", "week", "month"):
					with self.subTest(persona=persona, horizon=horizon):
						out = my_work.get_my_work(horizon)
						self.assertEqual(out["horizon"], horizon)
						self.assertTrue(out["headline"])
						self.assertEqual(set(out["counts"]), {"today", "week", "month"})
			finally:
				frappe.set_user("Administrator")

	def test_my_work_carries_the_persona_and_its_home_kind(self):
		# For the extension slots (SDK 1.12): each page says whose home it is.
		frappe.local.request_cache.clear()
		user = self._make_user("Project Manager")
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		out = my_work.get_my_work("week")
		self.assertEqual(out["role"], "pm")
		self.assertEqual(out["home_kind"], "Office")

	def test_an_overdue_task_needs_the_site_engineer_today(self):
		task, user = self._my_task()
		task.db_set({"exp_end_date": add_days(nowdate(), -3), "_assign": frappe.as_json([user])})
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		out = my_work.get_my_work("today")
		self.assertIn(f"task:{task.name}", {r["key"] for r in out["needs"]})
		self.assertEqual(out["counts"]["today"], len(out["needs"]))

	def test_a_task_due_this_week_is_ahead_not_today(self):
		task, user = self._my_task()
		task.db_set({"exp_end_date": add_days(nowdate(), 3), "_assign": frappe.as_json([user])})
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")
		week = my_work.get_my_work("week")
		self.assertIn(f"task:{task.name}", {r["key"] for r in week["ahead"]})
		self.assertNotIn(f"task:{task.name}", {r["key"] for r in my_work.get_my_work("today")["needs"]})
