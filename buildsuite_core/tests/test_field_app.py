# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""BuildSuite Field (/field), the phone app for the site team:

- the page sends someone not signed in to the login page and back (302, never a kept 301), and
  refuses someone who may not open BuildSuite;
- the service worker and web manifest are served at the site root, with the /field scope;
- both frontend pages get the styles of the chunks they share (a page lost its base styles when
  the build gained a second page);
- the home (api.field.get_home), as the personas who use it: my projects, my tasks today, the
  signal for the first project, and money only for someone who may read it."""

import json
from pathlib import Path

import frappe
from frappe.utils import add_days, getdate, nowdate

from buildsuite_core.api.field import get_home, get_project, get_projects
from buildsuite_core.field_app import (
	ICONS,
	FieldAppFiles,
	build_version,
	service_worker,
	shell_files,
	web_manifest,
)
from buildsuite_core.tests.test_permission_matrix import PERSONA_ROLE, _PersonaBase
from buildsuite_core.www import field as field_page
from buildsuite_core.www.core import page_assets

# A Vite build manifest with two pages sharing a chunk that holds the base styles.
BUILD = {
	"index.html": {"file": "assets/index-a.js", "css": ["assets/index-a.css"], "imports": ["_session-s.js"]},
	"field.html": {
		"file": "assets/field-f.js",
		"css": ["assets/field-f.css"],
		"imports": ["_session-s.js"],
		"dynamicImports": ["src/field/views/FieldHomeView.vue"],
	},
	"_session-s.js": {"file": "assets/session-s.js", "css": ["assets/session-s.css"]},
	"src/field/views/FieldHomeView.vue": {"file": "assets/FieldHomeView-h.js", "imports": ["_session-s.js"]},
	"src/views/BoqDetailView.vue": {"file": "assets/BoqDetailView-b.js"},
}
BASE = "/assets/buildsuite_core/frontend/"


class TestFieldPage(_PersonaBase):
	def test_someone_not_signed_in_goes_to_login_and_back(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.Redirect) as raised:
			field_page.get_context()
		self.assertEqual(raised.exception.http_status_code, 302)
		self.assertTrue(frappe.local.flags.redirect_location.startswith("/login?redirect-to="))
		self.assertIn("field", frappe.local.flags.redirect_location)

	def test_someone_who_may_not_open_buildsuite_is_refused(self):
		email = f"field-web-{self._n}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Web", "user_type": "Website User"}
		).insert(ignore_permissions=True)
		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			field_page.get_context()

	def test_a_site_engineer_gets_the_installable_page(self):
		frappe.set_user(self._make_user("Site Engineer"))
		context = field_page.get_context()
		self.assertEqual(context.title, "BuildSuite Field")
		self.assertEqual(context.manifest_url, "/field.webmanifest")


class TestFieldOnAppsScreen(_PersonaBase):
	"""Field has its own tile on the apps screen (add_to_apps_screen), opening /field, shown to
	exactly whoever may open the /field page."""

	def _field_entry(self):
		entries = [e for e in frappe.get_hooks("add_to_apps_screen") if e.get("name") == "buildsuite_field"]
		self.assertEqual(len(entries), 1)
		return entries[0]

	def test_the_field_tile_opens_the_field_page(self):
		entry = self._field_entry()
		self.assertEqual(entry["route"], "/field")
		self.assertEqual(entry["title"], "BuildSuite Field")
		self.assertTrue(entry["logo"].startswith("/assets/buildsuite_core/images/field/"))

	def test_every_buildsuite_persona_sees_the_tile(self):
		has_permission = frappe.get_attr(self._field_entry()["has_permission"])
		for persona in PERSONA_ROLE:
			with self.subTest(persona=persona):
				frappe.set_user(self._make_user(persona))
				self.assertTrue(has_permission())

	def test_someone_who_may_not_open_buildsuite_does_not_see_it(self):
		has_permission = frappe.get_attr(self._field_entry()["has_permission"])
		email = f"field-tile-{self._n}@example.com"
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": "Web", "user_type": "Website User"}
		).insert(ignore_permissions=True)
		frappe.set_user(email)
		self.assertFalse(has_permission())
		frappe.set_user("Guest")
		self.assertFalse(has_permission())


class TestFieldAppFiles(_PersonaBase):
	def test_only_the_worker_and_the_manifest_are_served_here(self):
		self.assertTrue(FieldAppFiles("field-sw.js").can_render())
		self.assertTrue(FieldAppFiles("field.webmanifest").can_render())
		for path in ("field", "field/sw.js", "core", "field-sw.json"):
			self.assertFalse(FieldAppFiles(path).can_render(), path)

	def test_the_worker_is_javascript_for_the_field_scope(self):
		response = FieldAppFiles("field-sw.js").render()
		self.assertEqual(response.mimetype, "text/javascript")
		self.assertEqual(response.headers["Cache-Control"], "no-cache")
		body = service_worker()
		self.assertIn('const SCOPE = "/field";', body)
		self.assertNotIn("__SHELL__", body)
		self.assertNotIn("__VERSION__", body)

	def test_the_manifest_installs_the_app_at_field(self):
		response = FieldAppFiles("field.webmanifest").render()
		self.assertEqual(response.mimetype, "application/manifest+json")
		manifest = web_manifest()
		self.assertEqual((manifest["start_url"], manifest["scope"]), ("/field", "/field"))
		self.assertEqual(manifest["display"], "standalone")
		purposes = {icon["purpose"] for icon in manifest["icons"]}
		sizes = {icon["sizes"] for icon in manifest["icons"]}
		self.assertEqual(purposes, {"any", "maskable"})
		self.assertTrue({"192x192", "512x512"} <= sizes)

	def test_every_icon_exists(self):
		public = Path(frappe.get_app_path("buildsuite_core", "public"))
		for icon in [*ICONS, {"src": "/assets/buildsuite_core/images/field/apple-touch-icon.png"}]:
			rel = icon["src"].removeprefix("/assets/buildsuite_core/")
			self.assertTrue((public / rel).is_file(), icon["src"])

	def test_the_worker_keeps_the_field_pages_files_only(self):
		files = shell_files(BUILD)
		for name in ("field-f.js", "field-f.css", "session-s.js", "session-s.css", "FieldHomeView-h.js"):
			self.assertIn(f"{BASE}assets/{name}", files)
		self.assertFalse([f for f in files if "index-a" in f or "BoqDetailView" in f])
		self.assertEqual(len(files), len(set(files)))

	def test_a_new_build_is_a_new_worker(self):
		changed = json.loads(json.dumps(BUILD))
		changed["field.html"]["file"] = "assets/field-g.js"
		self.assertNotEqual(build_version(BUILD), build_version(changed))


class TestFrontendPages(_PersonaBase):
	def test_each_page_gets_the_styles_of_the_chunks_it_shares(self):
		core = page_assets(BUILD, "index.html")
		self.assertEqual(core.entry, f"{BASE}assets/index-a.js")
		self.assertEqual(core.styles, [f"{BASE}assets/session-s.css", f"{BASE}assets/index-a.css"])
		self.assertEqual(core.preloads, [f"{BASE}assets/session-s.js"])
		field = page_assets(BUILD, "field.html")
		self.assertIn(f"{BASE}assets/session-s.css", field.styles)
		self.assertNotIn(f"{BASE}assets/index-a.css", field.styles)

	def test_a_page_missing_from_the_build_has_no_assets(self):
		self.assertIsNone(page_assets(BUILD, "missing.html"))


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
		frappe.set_user(engineer)
		home = get_project(project.name)
		self.assertEqual(home["project_name"], project.project_name)
		self.assertEqual(home["tiles"]["tasks"], 1)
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
