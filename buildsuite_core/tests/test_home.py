# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Home dashboard — the KPIs are scoped to the logged-in user's visible projects/tasks."""

from unittest.mock import patch

import frappe
from frappe.translate import MERGED_TRANSLATION_KEY

from buildsuite_core.api.home import get_home_dashboard
from buildsuite_core.permissions.roles import (
	ACCOUNTANT,
	DIRECTOR,
	ESTIMATOR,
	PM,
	PROCUREMENT_OFFICER,
	QS,
	SITE_ENGINEER,
	STORE_KEEPER,
)
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestHomeDashboard(BuildSuiteTestCase):
	def _persona_user(self, persona, prefix):
		email = f"{prefix}-{self._n}@example.com"
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": prefix.upper(),
				"send_welcome_email": 0,
				"user_type": "System User",
				"persona": persona,
				"company": self.company,
			}
		).insert(ignore_permissions=True)
		return email

	def _home_project(self, member=None, status="Ongoing"):
		doc = {
			"doctype": "Project",
			"project_name": f"HOME {frappe.generate_hash(length=5)}",
			"project_status": status,
			"company": self.company,
		}
		if member:
			doc["custom_team_members"] = [{"user": member}]
		return frappe.get_doc(doc).insert(ignore_permissions=True)

	def test_scoped_user_sees_only_their_projects(self):
		# A team-scoped persona (Site Engineer) sees only the project they're teamed on —
		# the home count must match the Projects list, not the whole company.
		se = self._persona_user("Site Engineer", "se")
		mine = self._home_project(member=se)
		self._home_project()  # another active project the user is NOT on

		frappe.set_user(se)
		try:
			dash = get_home_dashboard()
			ids = [p["id"] for p in dash["projects"]]
			self.assertIn(mine.name, ids)
			# Exactly one visible active top-level project.
			self.assertEqual(dash["kpis"]["active_projects"], 1)
		finally:
			frappe.set_user("Administrator")

	def test_admin_unscoped_sees_more_than_scoped(self):
		# Administrator is exempt from team scoping → counts both projects (plus any others);
		# the scoped user counts only the one they're teamed on.
		se = self._persona_user("Site Engineer", "se")
		self._home_project(member=se)  # the user is on this one
		self._home_project()  # …but not this one

		frappe.set_user(se)
		try:
			scoped = get_home_dashboard()["kpis"]["active_projects"]
		finally:
			frappe.set_user("Administrator")
		unscoped = get_home_dashboard()["kpis"]["active_projects"]

		self.assertEqual(scoped, 1)
		self.assertGreaterEqual(unscoped, 2)
		self.assertGreater(unscoped, scoped)

	def test_role_aware_snapshot(self):
		# A QS gets estimation/measurement tiles; the payload carries a snapshot (4), a CTA,
		# and three alert cards.
		qs = self._persona_user("Quantity Surveyor", "qs")
		frappe.set_user(qs)
		try:
			dash = get_home_dashboard()
			self.assertEqual(dash["role"], "qs")
			labels = [t["label"] for t in dash["snapshot"]]
			self.assertEqual(len(dash["snapshot"]), 4)
			for expected in ("Draft BOQs", "Approved BOQs", "MBs to certify"):
				self.assertIn(expected, labels)
			self.assertTrue(dash["cta"]["title"])
			self.assertEqual(len(dash["alerts"]), 3)
		finally:
			frappe.set_user("Administrator")

		# Administrator resolves to the org-wide 'admin' snapshot (when no persona is chosen for it:
		# a site where Administrator picked one resolves to that persona instead).
		frappe.set_user("Administrator")
		frappe.db.set_value("User", "Administrator", "persona", None)
		admin = get_home_dashboard()
		self.assertEqual(admin["role"], "admin")
		self.assertIn("Users", [t["label"] for t in admin["snapshot"]])

	def test_open_tasks_follow_the_one_definition(self):
		"""Open task = a task the user can see, on a project, whose Task Status is not Completed,
		templates excluded; the tile opens the list with the same filters."""
		frappe.set_user("Administrator")
		frappe.db.set_value("User", "Administrator", "persona", None)

		def open_count():
			return get_home_dashboard()["kpis"]["open_tasks"]

		before = open_count()
		frappe.get_doc(
			{"doctype": "Task", "subject": f"No project {self._n}", "task_status": "In Delay"}
		).insert(ignore_permissions=True)
		self.assertEqual(open_count(), before)  # a task without a project doesn't count

		project = self._home_project().name
		self._make_task(project, task_status="In Delay")
		self.assertEqual(open_count(), before + 1)  # a project task does
		self._make_task(project, task_status="Completed")
		template = self._make_task(project, task_status="Yet To Start")
		template.db_set("is_template", 1)
		self.assertEqual(open_count(), before + 1)  # neither a completed task nor a template

		tile = next(t for t in get_home_dashboard()["snapshot"] if t["label"] == "Open tasks")
		self.assertIn("task_status", tile["to"])
		self.assertIn("is_template", tile["to"])
		self.assertIn("project", tile["to"])

	def test_my_open_tasks_match_the_assignee_exactly(self):
		"""My open tasks reads `_assign` (a JSON list of users). It matches the user as a whole
		element: al@ is not counted the tasks of sal@, whose address contains al@'s."""
		al = self._persona_user("Site Engineer", "al")
		sal = self._persona_user("Site Engineer", "sal")
		self.assertIn(al, sal)
		project = self._home_project()
		project.append("custom_team_members", {"user": al})
		project.append("custom_team_members", {"user": sal})
		project.save(ignore_permissions=True)
		task = self._make_task(project.name, task_status="In Delay")
		task.db_set("_assign", frappe.as_json([sal]))

		def my_open(user):
			frappe.set_user(user)
			try:
				dash = get_home_dashboard()
			finally:
				frappe.set_user("Administrator")
			return next(t["value"] for t in dash["snapshot"] if t["label"] == "My open tasks")

		self.assertEqual(my_open(sal), 1)
		self.assertEqual(my_open(al), 0)

	def test_the_assignee_filter_escapes_like_wildcards(self):
		"""An underscore in a user id matches only an underscore, not any character."""
		from buildsuite_core.utils.task import assigned_to_filter

		task = self._make_task(self._home_project().name)
		task.db_set("_assign", frappe.as_json([f"axb-{self._n}@example.com"]))

		def matches(user):
			return frappe.get_all("Task", filters={"name": task.name, "_assign": assigned_to_filter(user)})

		self.assertTrue(matches(f"axb-{self._n}@example.com"))
		self.assertFalse(matches(f"a_b-{self._n}@example.com"))
		self.assertFalse(matches(f"xb-{self._n}@example.com"))

	def _custom_persona_user(self, kind, role):
		frappe.local.request_cache.clear()  # home_kind is cached per request
		slug = f"bsx-{frappe.generate_hash(length=6)}"
		persona = frappe.get_doc(
			{
				"doctype": "Persona",
				"persona_name": f"BSX {slug}",
				"slug": slug,
				"home_kind": kind,
				"project_visibility": "Team projects only",
			}
		).insert(ignore_permissions=True)
		user = self._persona_user(persona.name, slug)
		frappe.get_doc("User", user).add_roles(role)
		return user, slug

	def _labels(self, user):
		frappe.set_user(user)
		try:
			dash = get_home_dashboard()
		finally:
			frappe.set_user("Administrator")
		return dash, [t["label"] for t in dash["snapshot"]]

	def test_a_custom_persona_gets_its_home_kinds_dashboard(self):
		# An Office persona of an app's own gets the PM's dashboard, not the Site Engineer's.
		_, pm_labels = self._labels(self._persona_user("Project Manager", "pm"))
		user, slug = self._custom_persona_user("Office", PM)
		dash, labels = self._labels(user)
		self.assertEqual(labels, pm_labels)
		self.assertEqual(dash["role"], slug)  # still reported as its own persona
		self.assertEqual(dash["cta"]["to"], "/project-dashboard")

	def test_a_custom_persona_of_no_kind_keeps_the_site_view(self):
		_, se_labels = self._labels(self._persona_user("Site Engineer", "se"))
		user, _ = self._custom_persona_user(None, SITE_ENGINEER)
		dash, labels = self._labels(user)
		self.assertEqual(labels, se_labels)
		self.assertEqual(dash["greeting_sub"], "Here is a snapshot of your work today.")

	def test_a_borrowed_dashboard_hides_money_the_persona_may_not_read(self):
		# An Owner persona gets the Director's dashboard, but receivables and payables show only
		# to someone who may read the invoices.
		user, _ = self._custom_persona_user("Owner", SITE_ENGINEER)
		with patch("buildsuite_core.api.home._sum", return_value=1000.0):
			dash, labels = self._labels(user)
		self.assertIn("Receivables", labels)
		values = {t["label"]: t["value"] for t in dash["snapshot"]}
		self.assertEqual(values["Receivables"], 0)
		self.assertEqual(values["Payables"], 0)

	def test_the_director_still_sees_the_money(self):
		director = self._persona_user("Director / Owner", "dir")
		frappe.get_doc("User", director).add_roles(DIRECTOR)
		with patch("buildsuite_core.api.home._sum", return_value=1000.0):
			dash, _ = self._labels(director)
		values = {t["label"]: t["value"] for t in dash["snapshot"]}
		self.assertEqual(values["Receivables"], 1000.0)

	def test_the_tiles_come_in_the_users_language(self):
		# /dashboard shows the tile text as sent, so the server sends it in the user's language,
		# while the alert keys, routes and icon slugs stay the same in every language.
		director = self._persona_user("Director / Owner", "fr")
		frappe.get_doc("User", director).add_roles(DIRECTOR)
		_, english = self._labels(director)
		frappe.cache.hdel(MERGED_TRANSLATION_KEY, "fr")  # pick up the app's current fr.csv
		lang = frappe.local.lang
		frappe.local.lang = "fr"
		try:
			dash, labels = self._labels(director)
		finally:
			frappe.local.lang = lang
		self.assertIn("Projects at risk", english)
		self.assertIn("Projets à risque", labels)
		self.assertNotIn("Projects at risk", labels)
		self.assertEqual(dash["cta"]["title"], "Tableau de bord projet")
		self.assertEqual(dash["cta"]["to"], "/project-dashboard")
		self.assertEqual({a["key"] for a in dash["alerts"]}, {"stages", "sco", "recv"})
		self.assertTrue(all(a["sub"] for a in dash["alerts"]))
		stages = next(a for a in dash["alerts"] if a["key"] == "stages")
		self.assertEqual(stages["title"], "Approbations d\u2019étapes en attente")

	def test_invoice_readers_get_no_company_money_on_a_borrowed_dashboard(self):
		# The QS, Estimator, Procurement Officer and Store Keeper read invoices, but the company's
		# totals are the Finance Overview's (finance_report.finance_scope), not doctype read.
		for role in (QS, ESTIMATOR, PROCUREMENT_OFFICER, STORE_KEEPER):
			with self.subTest(role=role):
				user, _ = self._custom_persona_user("Owner", role)
				with patch("buildsuite_core.api.home._sum", return_value=1000.0):
					dash, _labels = self._labels(user)
				values = {t["label"]: t["value"] for t in dash["snapshot"]}
				self.assertEqual(values["Receivables"], 0)
				self.assertEqual(values["Payables"], 0)

	def test_the_accountant_sees_the_money_on_a_borrowed_dashboard(self):
		user, _ = self._custom_persona_user("Owner", ACCOUNTANT)
		with patch("buildsuite_core.api.home._sum", return_value=1000.0):
			dash, _labels = self._labels(user)
		values = {t["label"]: t["value"] for t in dash["snapshot"]}
		self.assertEqual(values["Receivables"], 1000.0)
		self.assertEqual(values["Payables"], 1000.0)

	def test_a_pm_sees_only_their_projects_money(self):
		from buildsuite_core.tests.test_access_decisions import insert_open_invoice

		user, _ = self._custom_persona_user("Owner", PM)
		mine = self._home_project(member=user).name
		theirs = self._home_project().name
		customer = self._make_customer().name
		insert_open_invoice("Sales Invoice", self.company, mine, customer, 100)
		insert_open_invoice("Sales Invoice", self.company, theirs, customer, 200)
		insert_open_invoice("Sales Invoice", self.company, None, customer, 400)
		dash, _labels = self._labels(user)
		values = {t["label"]: t["value"] for t in dash["snapshot"]}
		self.assertEqual(values["Receivables"], 100)
		alerts = {a["key"]: a["value"] for a in dash["alerts"]}
		self.assertEqual(alerts["recv"], 1)
