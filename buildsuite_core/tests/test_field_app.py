# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""The home and project screens' API (api.field), as the personas who use it: my projects, my
tasks today, the signal for the first project, and money only for someone who may read it.

The BuildSuite Field app itself (/field, its page, service worker and manifest) is part of
BuildSuite Pro; these endpoints stay in Core for it and for the mobile app."""

import json

import frappe
from frappe.utils import add_days, getdate, nowdate

from buildsuite_core.api.field import get_home, get_project, get_projects
from buildsuite_core.tests.test_permission_matrix import _PersonaBase


class _FieldData(_PersonaBase):
	"""Projects, teams and assigned tasks for the Field app's tests."""

	def setUp(self):
		super().setUp()
		self.today = getdate(nowdate())

	def _make_project(self, status="Ongoing", parent=None, company=None):
		# The base builder names every project of a test alike; these tests need several.
		self._n = frappe.generate_hash(length=6)
		return super()._make_project(status=status, parent=parent, company=company)

	def _team(self, project, *users):
		doc = frappe.get_doc("Project", project.name)
		for user in users:
			doc.append("custom_team_members", {"user": user})
		doc.save(ignore_permissions=True)

	def _task(self, project, user, start=None, end=None, status="Yet To Start"):
		task = self._make_task(project.name, task_status=status)
		frappe.db.set_value(
			"Task",
			task.name,
			{"_assign": json.dumps([user]), "exp_start_date": start, "exp_end_date": end},
		)
		return task


class TestFieldHome(_FieldData):
	def test_a_site_engineers_projects_and_tasks_today(self):
		engineer = self._make_user("Site Engineer")
		mine = self._make_project()
		closed = self._make_project(status="Completed")
		self._make_project()  # not on its team, no task: not theirs
		self._team(mine, engineer)
		self._team(closed, engineer)

		yesterday, tomorrow = add_days(self.today, -1), add_days(self.today, 1)
		self._task(mine, engineer, start=add_days(self.today, -5), end=yesterday)  # overdue
		self._task(mine, engineer, start=add_days(self.today, -2), end=self.today)  # due today
		self._task(mine, engineer, end=add_days(self.today, 5))  # no start date: on
		self._task(mine, engineer, start=tomorrow, end=add_days(self.today, 9))  # not started
		self._task(mine, engineer, start=yesterday, end=yesterday, status="Completed")

		frappe.set_user(engineer)
		home = get_home()
		self.assertEqual(home["me"]["user"], engineer)
		self.assertEqual(home["projects"]["count"], 1)
		self.assertEqual(home["projects"]["only"], mine.name)
		self.assertNotIn("tasks", home)  # the home's card is the to-do list now (api.field_todo)
		self.assertTrue(home["projects"]["signal"].startswith("2 tasks due"), home["projects"]["signal"])

	def test_my_projects_are_the_projects_the_web_shows(self):
		"""No Field-only rule: the active projects someone can see on the web, by their persona's
		Project visibility. A Director (all projects) and a PM before any team see every active
		project, completed ones left out."""
		active = self._make_project()
		closed = self._make_project(status="Completed")
		for persona in ("Director / Owner", "Project Manager"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				frappe.set_user(user)
				web = frappe.get_list(
					"Project",
					filters={"project_status": ["in", ["Ongoing", "Delayed"]]},
					pluck="name",
					limit=0,
				)
				page = get_projects()
				self.assertEqual(page["total"], len(web))
				self.assertEqual(get_home()["projects"]["count"], len(web))
				self.assertTrue({p["name"] for p in page["rows"]} <= set(web))
				found = get_projects(search=active.project_name)["rows"]
				self.assertIn(active.name, [p["name"] for p in found])
				self.assertNotIn(
					closed.name, [p["name"] for p in get_projects(search=closed.project_name)["rows"]]
				)

	def test_review_kinds_add_up_to_the_count(self):
		frappe.set_user(self._make_user("Project Manager"))
		review = get_home()["review"]
		self.assertEqual(review["count"], sum(k["count"] for k in review["kinds"]))
		self.assertTrue(all(k["count"] > 0 for k in review["kinds"]))

	def test_money_only_for_someone_who_may_read_it(self):
		for persona in ("Site Engineer", "Foreman / Supervisor", "Estimator", "HR Manager"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				frappe.set_user(user)
				petty = frappe.has_permission("Petty Cash Request", "read")
				expense = frappe.has_permission("Expense Entry", "read")
				money = get_home()["money"]
				if not (petty or expense):
					self.assertIsNone(money)
					continue
				self.assertEqual((money["petty_cash"], money["expenses"]), (petty, expense))
				self.assertEqual(money["balance"] is not None, petty)

	def test_the_site_team_sees_money(self):
		"""The prototype's Money section is for the site team: petty cash and expenses follow
		the person."""
		for persona in ("Site Engineer", "Foreman / Supervisor"):
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				frappe.set_user(self._make_user(persona))
				money = get_home()["money"]
				self.assertTrue(money and money["petty_cash"] and money["expenses"])

	def test_someone_not_signed_in_is_refused(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			get_home()


class TestFieldProjects(_FieldData):
	def test_my_projects_lists_only_mine_with_a_signal(self):
		engineer = self._make_user("Site Engineer")
		mine = self._make_project()
		self._make_project()
		self._team(mine, engineer)
		self._task(mine, engineer, start=add_days(self.today, -3), end=add_days(self.today, -1))
		frappe.set_user(engineer)
		rows = get_projects()["rows"]
		self.assertEqual([r["name"] for r in rows], [mine.name])
		self.assertTrue(rows[0]["signal"].startswith("1 task due"), rows[0]["signal"])

	def test_a_project_home_counts_its_tiles(self):
		engineer = self._make_user("Site Engineer")
		project = self._make_project()
		self._team(project, engineer)
		self._task(project, engineer, end=add_days(self.today, 2))
		self._task(project, engineer, end=add_days(self.today, 2), status="Completed")
		# A teammate's open task counts too: the tile is the project's open tasks.
		self._task(project, self._make_user("Foreman / Supervisor"), end=add_days(self.today, 3))
		frappe.set_user(engineer)
		home = get_project(project.name)
		self.assertEqual(home["project_name"], project.project_name)
		self.assertEqual(home["tiles"]["tasks"], 2)
		self.assertFalse(home["tiles"]["attendance_done"])
		self.assertEqual(home["tiles"]["documents"], 0)

	def test_a_tile_shows_only_what_the_person_may_read(self):
		"""get_project sends a tile's key only when the person may read what it opens (the app hides
		the rest): HR keeps no material, delivery, consumption or subcontractor tile; procurement no
		attendance; the site engineer has them all; the consumption tile counts its drafts."""
		project = self._make_project()
		expect = {
			"HR Manager": {
				"attendance_done": True,
				"material_requests": False,
				"deliveries": False,
				"consumption": False,
			},
			"Procurement Officer": {"attendance_done": False, "material_requests": True},
			"Site Engineer": {
				"attendance_done": True,
				"material_requests": True,
				"deliveries": True,
				"consumption": True,
			},
		}
		for persona, keys in expect.items():
			with self.subTest(persona=persona):
				frappe.set_user("Administrator")
				user = self._make_user(persona)
				self._team(project, user)
				frappe.set_user(user)
				tiles = get_project(project.name)["tiles"]
				for key, shown in keys.items():
					self.assertEqual(key in tiles, shown, key)
				if persona == "HR Manager":
					self.assertIsNone(tiles.get("subcontractors"))
				if "consumption" in tiles:
					drafts = frappe.get_list(
						"Stock Entry",
						filters={"project": project.name, "purpose": "Material Issue", "docstatus": 0},
						pluck="name",
					)
					self.assertEqual(tiles["consumption"], len(drafts))

	def test_a_project_off_their_team_is_refused(self):
		engineer = self._make_user("Site Engineer")
		elsewhere = self._make_project()
		self._team(self._make_project(), engineer)  # on a team, so scoped to it
		frappe.set_user(engineer)
		with self.assertRaises(frappe.PermissionError):
			get_project(elsewhere.name)


class TestFieldPaging(_FieldData):
	def test_pages_follow_each_other_and_search_reaches_past_the_first_page(self):
		"""A page at a time, in order, with no row twice; a search finds a project that is not on
		the first page (searched on the server, not among the loaded rows)."""
		director = self._make_user("Director / Owner")
		made = [self._make_project() for _ in range(3)]
		frappe.set_user(director)
		first = get_projects(page_length=2)
		self.assertEqual(len(first["rows"]), 2)
		self.assertTrue(first["has_more"])
		second = get_projects(start=2, page_length=2)
		self.assertFalse({p["name"] for p in first["rows"]} & {p["name"] for p in second["rows"]})
		last = made[-1]
		found = get_projects(page_length=1, search=last.project_name)
		self.assertEqual([p["name"] for p in found["rows"]], [last.name])
		self.assertEqual(found["total"], 1)
		self.assertFalse(found["has_more"])

	def test_page_length_is_capped(self):
		from buildsuite_core.utils.field_paging import MAX_PAGE_LENGTH, page_args

		self.assertEqual(page_args(-5, 10_000), (0, MAX_PAGE_LENGTH))
		self.assertEqual(page_args(None, None), (0, 20))
