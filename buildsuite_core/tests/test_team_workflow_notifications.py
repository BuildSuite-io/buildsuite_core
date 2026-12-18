# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Team-scoped workflow notifications: a workflow ticked "Team-scoped notifications" notifies the next
step's users (bell and email) on states ticked "Send Email On State"; a user whose persona follows the
project team, and who is on a team, only for their own team's projects; everyone else as usual; nobody
left -> all holders. Email follows each person's Notification Settings. On any workflow: a step whose
role cannot read the document type is refused on save, and a document nobody can act on is reported to
the mover and the System Managers. The shipped workflows notify only where someone has to act next."""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.model.document import Document

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils.team_workflow_notifications import (
	anyone_can_act,
	recipients,
	warn_if_nobody_can_act,
	workflow_validate,
)

SCO = "Scope Change Order"
PM_ROLE = "BuildSuite PM"


class TestTeamScopedWorkflowNotifications(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.workflow = frappe.db.get_value("Workflow", {"document_type": SCO, "is_active": 1})
		if not self.workflow:
			self.skipTest("no active Scope Change Order workflow on this site")
		if not frappe.db.get_value("Persona", "Project Manager", "team_scoped_notifications"):
			frappe.db.set_value("Persona", "Project Manager", "team_scoped_notifications", 1)
		self._configure(ticked=1, send_email=1)

		self.project = self._project()
		other = self._project()
		self.on_team = self._user("on-team", persona="Project Manager", team=self.project)
		self.elsewhere = self._user("elsewhere", persona="Project Manager", team=other)
		self.no_team = self._user("no-team", persona="Project Manager")
		self.no_persona = self._user("no-persona", role=PM_ROLE)
		# a persona that oversees every project overrides the workflow's team scoping
		frappe.db.set_value("Persona", "Director / Owner", "team_scoped_notifications", 0)
		frappe.clear_document_cache("Persona", "Director / Owner")
		self.not_scoped = self._user("not-scoped", persona="Director / Owner", role=PM_ROLE)

	def _configure(self, ticked, send_email):
		frappe.db.set_value("Workflow", self.workflow, "custom_team_scoped_notifications", ticked)
		frappe.db.set_value(
			"Workflow Document State",
			{"parent": self.workflow, "state": "Pending Approval"},
			"send_email",
			send_email,
		)
		frappe.clear_document_cache("Workflow", self.workflow)
		self.addCleanup(frappe.clear_document_cache, "Workflow", self.workflow)

	def _project(self):
		return frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"TWN {frappe.generate_hash(length=6)}",
				"company": self.company,
			}
		).insert(ignore_permissions=True)

	def _user(self, tag, persona=None, role=None, team=None):
		email = f"twn-{tag}-{self._n}-{frappe.generate_hash(length=5)}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": tag,
				"send_welcome_email": 0,
				**({"persona": persona} if persona else {}),
			}
		).insert(ignore_permissions=True)
		if role:
			user.add_roles(role)
		if team:
			team.append("custom_team_members", {"user": email})
			team.save(ignore_permissions=True)
		return email

	def _raise_sco(self):
		return frappe.get_doc(
			{
				"doctype": SCO,
				"project": self.project.name,
				"title": "Extra lighting",
				"reason": "Client request",
			}
		).insert(ignore_permissions=True)

	def _notified(self, user, sco):
		return bool(
			frappe.db.exists(
				"Notification Log", {"for_user": user, "document_type": SCO, "document_name": sco.name}
			)
		)

	def test_team_scoped_personas_follow_the_project_team(self):
		sco = self._raise_sco()
		self.assertTrue(self._notified(self.on_team, sco))  # on this project's team
		self.assertFalse(self._notified(self.elsewhere, sco))  # scoped, on another project's team
		self.assertFalse(self._notified(self.no_team, sco))  # scoped, on no team: still not this one
		self.assertFalse(self._notified(self.no_persona, sco))  # no persona: scoped by default
		self.assertTrue(self._notified(self.not_scoped, sco))  # persona not team-scoped overrides

	def test_a_project_without_a_team_notifies_all_holders(self):
		role = f"TWN Role {frappe.generate_hash(length=5)}"
		frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
			ignore_permissions=True
		)
		for user in (self.on_team, self.no_team, self.no_persona):
			frappe.get_doc("User", user).add_roles(role)
		self.project.set("custom_team_members", [])
		self.project.save(ignore_permissions=True)
		sco = self._raise_sco()
		self.assertEqual(recipients(sco, {role}), {self.on_team, self.no_team, self.no_persona})

	def test_everyone_with_the_role_when_nobody_would_be_told(self):
		"""If every holder of the role is scoped away, all of them are told: never nobody."""
		role = f"TWN Role {frappe.generate_hash(length=5)}"
		frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
			ignore_permissions=True
		)
		frappe.get_doc("User", self.elsewhere).add_roles(role)  # its only holder, scoped away
		sco = self._raise_sco()
		self.assertEqual(recipients(sco, {role}), {self.elsewhere})

	def test_a_workflow_not_ticked_notifies_nobody(self):
		self._configure(ticked=0, send_email=1)
		sco = self._raise_sco()
		self.assertFalse(self._notified(self.on_team, sco))
		self.assertFalse(self._notified(self.not_scoped, sco))

	def test_a_state_without_send_email_notifies_nobody(self):
		self._configure(ticked=1, send_email=0)
		sco = self._raise_sco()
		self.assertFalse(self._notified(self.on_team, sco))

	def test_ticking_switches_off_the_workflows_own_email_and_says_so(self):
		wf = frappe.get_doc("Workflow", self.workflow)
		wf.custom_team_scoped_notifications = 1
		wf.send_email_alert = 1
		frappe.local.message_log = []
		workflow_validate(wf)
		self.assertEqual(wf.send_email_alert, 0)
		self.assertTrue(
			any("Send Email Alert was switched off" in str(m) for m in frappe.local.message_log),
			"switching Frappe's email off must not be silent",
		)

	def test_send_email_alert_is_locked_while_team_scoped(self):
		field = frappe.get_meta("Workflow").get_field("send_email_alert")
		self.assertEqual(field.read_only_depends_on, "eval:doc.custom_team_scoped_notifications")

	def test_an_apps_handler_notifies_through_the_sdk(self):
		# The dotted path an app puts in its own doc_events (SDK 1.11) runs the same notifications.
		handler = frappe.get_attr("buildsuite_core.sdk.workflow.notify_on_workflow_change")
		with patch("buildsuite_core.utils.team_workflow_notifications._enqueue_delivery") as deliver:
			sco = self._raise_sco()
			sco.flags.bs_workflow_notified = None  # as if only the app's handler had run
			handler(sco)
		self.assertEqual(deliver.call_count, 2)
		self.assertIn(self.on_team, deliver.call_args.args[0])
		self.assertNotIn(self.elsewhere, deliver.call_args.args[0])

	def test_a_type_registered_twice_is_notified_once(self):
		# An app may also list a type Core already hooks: the second handler in the same save
		# sends nothing more.
		from buildsuite_core.sdk import notify_on_workflow_change

		with patch("buildsuite_core.utils.team_workflow_notifications._enqueue_delivery") as deliver:
			sco = self._raise_sco()
			notify_on_workflow_change(sco)
		self.assertEqual(deliver.call_count, 1)

	def _emailed(self, user, sco):
		"""An email queued to the user about this document (Frappe's notification email)."""
		return bool(
			frappe.db.sql(
				"""select 1 from `tabEmail Queue` q
				join `tabEmail Queue Recipient` r on r.parent = q.name
				where r.recipient = %s and q.message like %s limit 1""",
				(user, f"%{sco.name}%"),
			)
		)

	def test_the_people_told_are_emailed_too(self):
		"""Frappe never emails an "Alert" notification, so BuildSuite sends the email itself: everyone
		who gets the bell gets the email; nobody else does."""
		sco = self._raise_sco()
		self.assertTrue(self._notified(self.on_team, sco))
		self.assertTrue(self._emailed(self.on_team, sco))
		self.assertTrue(self._emailed(self.not_scoped, sco))
		self.assertFalse(self._emailed(self.elsewhere, sco))  # not told, not emailed
		self.assertFalse(self._emailed(self.no_team, sco))

	def test_email_switched_off_keeps_the_bell(self):
		settings = frappe.get_doc("Notification Settings", self.on_team)
		settings.enable_email_notifications = 0
		settings.save(ignore_permissions=True)
		sco = self._raise_sco()
		self.assertTrue(self._notified(self.on_team, sco))
		self.assertFalse(self._emailed(self.on_team, sco))

	def test_a_state_without_send_email_emails_nobody(self):
		self._configure(ticked=1, send_email=0)
		sco = self._raise_sco()
		self.assertFalse(self._emailed(self.on_team, sco))
		self.assertFalse(self._emailed(self.not_scoped, sco))

	def _role_without_access(self):
		"""A role that holds no permission at all, so it cannot open a Scope Change Order."""
		role = f"TWN NoRead {frappe.generate_hash(length=5)}"
		frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
			ignore_permissions=True
		)
		return role

	def test_a_step_whose_role_cannot_open_the_document_is_refused(self):
		role = self._role_without_access()
		wf = frappe.get_doc("Workflow", self.workflow)
		wf.append(
			"transitions",
			{"state": "Pending Approval", "action": "Approve", "next_state": "Approved", "allowed": role},
		)
		with self.assertRaises(frappe.ValidationError) as caught:
			workflow_validate(wf)
		self.assertIn(role, str(caught.exception))

	def test_the_shipped_workflows_pass_the_read_check(self):
		for name in frappe.get_all("Workflow", filters={"is_active": 1}, pluck="name"):
			workflow_validate(frappe.get_doc("Workflow", name))  # must not raise

	def test_nobody_able_to_act_tells_the_system_managers(self):
		admin = self._user("sysmgr", role="System Manager")
		role = self._role_without_access()
		holder = self._user("no-access", role=role)  # holds it, but cannot open the document
		sco = self._raise_sco()
		self.assertFalse(anyone_can_act(sco, {role}))
		self.assertTrue(warn_if_nobody_can_act(sco, "Pending Approval", {role}))
		self.assertTrue(
			frappe.db.exists(
				"Notification Log",
				{
					"for_user": admin,
					"document_name": sco.name,
					"subject": ["like", "Nobody can act on%"],
				},
			)
		)
		self.assertFalse(  # the role holder who cannot open it is not told
			frappe.db.exists(
				"Notification Log",
				{"for_user": holder, "document_name": sco.name, "subject": ["like", "Nobody%"]},
			)
		)

	def test_someone_able_to_act_raises_no_warning(self):
		sco = self._raise_sco()
		self.assertTrue(anyone_can_act(sco, {PM_ROLE}))
		self.assertFalse(warn_if_nobody_can_act(sco, "Pending Approval", {PM_ROLE}))


class TestShippedWorkflowsNotifyOnlyWhereSomeoneMustAct(BuildSuiteTestCase):
	"""Approved and Cancelled leave nobody anything to do, so their "Send Email On State" is off: with
	an email route switched on, an approval would otherwise tell everyone who may cancel it."""

	QUIET = frozenset({"Approved", "Cancelled"})
	# The submitted states of the status workflows (utils.procurement_workflow): nothing is waited
	# for on an open or closed order or a stopped request (an order on hold waits for a decision).
	# A Purchase Order draft has no approval step: whoever wrote it submits it.
	SHIPPED_QUIET = QUIET | {"Submitted", "Closed", "Stopped"}
	QUIET_DRAFT = frozenset({"Purchase Order Approval"})

	def test_seeded_definitions(self):
		path = Path(frappe.get_app_path("buildsuite_core", "data", "workflows.json"))
		for definition in json.loads(path.read_text()):
			for state in definition["states"]:
				quiet = state["state"] in self.SHIPPED_QUIET or (
					state["state"] == "Draft" and definition["workflow_name"] in self.QUIET_DRAFT
				)
				expected = 0 if quiet else 1
				self.assertEqual(
					state.get("send_email", 1), expected, f"{definition['workflow_name']}: {state['state']}"
				)

	def test_opt_in_workflows(self):
		from buildsuite_core import default_workflows

		built = []
		with patch.object(
			Document, "insert", autospec=True, side_effect=lambda doc, *a, **k: built.append(doc)
		):
			default_workflows._build_workflow("Material Request", ["System Manager"])
		states = {s.state: s.send_email for s in built[0].states}
		for state, send_email in states.items():
			self.assertEqual(send_email, 0 if state in self.QUIET else 1, state)


class TestMarketplaceHookShape(BuildSuiteTestCase):
	"""Frappe Marketplace code-quality checks: no wildcard doc_events, no full controller overrides."""

	def test_notifications_hook_named_doctypes_not_a_wildcard(self):
		from buildsuite_core import hooks

		self.assertNotIn("*", hooks.doc_events)
		handler = "buildsuite_core.utils.team_workflow_notifications.notify_on_workflow_change"
		for doctype in hooks.WORKFLOW_NOTIFICATION_DOCTYPES:
			self.assertIn(handler, hooks.doc_events[doctype]["on_change"], doctype)

	def test_controllers_are_extended_not_overridden(self):
		from frappe.model.base_document import get_controller

		from buildsuite_core import hooks
		from buildsuite_core.overrides.employee import BuildSuiteEmployee
		from buildsuite_core.overrides.project import BuildSuiteProject
		from buildsuite_core.overrides.task import BuildSuiteTask

		self.assertFalse(getattr(hooks, "override_doctype_class", None))
		for doctype, mixin in (
			("Project", BuildSuiteProject),
			("Task", BuildSuiteTask),
			("Employee", BuildSuiteEmployee),
		):
			self.assertIn(mixin, get_controller(doctype).__mro__, doctype)
