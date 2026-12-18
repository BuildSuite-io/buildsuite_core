# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Team-scoped workflow notifications: a bell notification and an email to the people who can act
next, limited to the document's project team. Onboarding guide: docs/workflow-notifications.md.

Switches, all on the Workflow form:
- Workflow.custom_team_scoped_notifications ("Team-scoped Notifications (bell + email)"): which
  workflows use this. It replaces Frappe's own workflow email for that workflow, so Frappe's "Send
  Email Alert" is switched off on save (workflow_validate, with a message) and shown read-only while
  this is ticked: otherwise every holder of the role would be emailed as well, and the team ones twice.
- Each state's "Send Email On State" (Frappe's own per-state switch): only states ticked there notify.
- Persona.team_scoped_notifications: whose notifications follow the project team.

When a document of a ticked workflow reaches a ticked state, the users who can act next (the next
transitions' roles) get a Notification Log (the BuildSuite bell and Desk) and an email:
- when the document's project has a team: a user whose persona follows the project team (or who has
  no persona, unless they are a System Manager, who sees every project), only when they are on that
  team, whether or not they are on any other team;
- everyone else holding the role, as usual (a persona that does not follow the team overrides it);
- if that leaves nobody for the role (or the document has no project, or its project has no team),
  all its holders, so an approval is never missed.
- for a role on a "Project team only" transition (utils.team_workflow_approvals), only its holders
  on the team, whatever their persona: nobody else may act;
Only users who can read the document, and never the user who just moved it.

Nobody can act: Frappe lets only someone who can open a document act on it (apply_workflow checks
read permission first), so an approver who cannot open it can neither approve it nor be told. Two
guards keep a document from stalling unseen, on every workflow, team-scoped or not:
- saving a workflow is refused when a transition's role cannot read the document type at all
  (workflow_validate; not for the shipped workflows' seeding, nor while installing, migrating or
  importing, where roles may not have their permissions yet);
- when a document reaches a state marked "Send Email On State" and nobody holding the next step's
  roles can open it (a project team, a User Permission or a role's permissions leave nobody), the
  person who moved it and the System Managers are told (warn_if_nobody_can_act).

Email: Frappe never emails a Notification Log of type "Alert" (its hook notification_skip_email_types),
so this module sends the email itself, with Frappe's own notification email (send_notification_email),
to each recipient whose Notification Settings allow notifications and email notifications. A user who
switches email off still gets the bell.

Built on public Frappe mechanisms only (doc_events, the workflow's next-transition lookup,
Notification Log and its email): nothing in Frappe/ERPNext is overridden. It reads only on a workflow
state change, through Frappe's document cache for the workflow and personas, so it needs no cache of
its own."""

import frappe
from frappe import _

from buildsuite_core.permissions.roles import ADMINISTRATOR, SYSTEM_MANAGER
from buildsuite_core.utils.team_workflow_approvals import is_team_only

WORKFLOW_FLAG = "custom_team_scoped_notifications"
PERSONA_FLAG = "team_scoped_notifications"


def workflow_validate(doc, method=None):
	"""Workflow validate: a team-scoped workflow's notifications (bell and email) are sent by
	BuildSuite, so its own Frappe email alert, which goes to every holder of the role, is switched
	off, and the person saving is told why, never silently."""
	if doc.get(WORKFLOW_FLAG) and doc.send_email_alert:
		doc.send_email_alert = 0
		frappe.msgprint(
			_(
				"Send Email Alert was switched off: with Team-scoped Notifications ticked, BuildSuite "
				"emails the people who can act next, limited to the project team. Untick Team-scoped "
				"Notifications to use Frappe's email to everyone with the role instead."
			),
			title=_("Workflow emails"),
			indicator="blue",
		)
	_check_roles_can_read(doc)


def _check_roles_can_read(doc):
	"""Refuse a workflow whose transition role cannot read its document type: Frappe lets only someone
	who can open a document act on it, so that step could never be taken and nobody would be told."""
	flags = frappe.flags
	if (
		doc.flags.skip_role_read_check
		or flags.in_install
		or flags.in_migrate
		or flags.in_patch
		or flags.in_import
	):
		return  # a shipped workflow is seeded before its roles get their permissions; a site's own save is checked
	if not doc.document_type or not frappe.db.exists("DocType", doc.document_type):
		return
	from frappe.permissions import get_doctype_roles

	readers = set(get_doctype_roles(doc.document_type, "read")) | {ADMINISTRATOR}
	missing = sorted({t.allowed for t in doc.transitions if t.allowed and t.allowed not in readers})
	if missing:
		frappe.throw(
			_(
				"These roles can take a step in this workflow but cannot open a {0}: {1}. Frappe lets "
				"only someone who can open a document act on it, so they could never approve it and "
				"would never be told. Give them Read on {0} (Role Permissions Manager) or remove "
				"their transitions."
			).format(_(doc.document_type), ", ".join(missing)),
			title=_("Approvers cannot open the document"),
		)


def _project_of(doc):
	"""The document's project: its own `project`, else the first line that names one (a Material
	Request carries the project on its lines)."""
	if doc.get("project"):
		return doc.project
	for row in doc.get("items") or []:
		if row.get("project"):
			return row.project
	return None


def _next_roles(doc, workflow, state):
	"""The roles that can act on the document in this state, and which of them are team-only.

	Frappe's own lookup evaluates each row's condition as the user who just moved the document. A
	"Project team only" row's condition is about whoever acts next, so it would drop the role
	whenever the mover is not on the team: those rows are taken as they are, and `recipients` keeps
	the team rule instead."""
	try:
		from frappe.workflow.doctype.workflow_action.workflow_action import get_next_possible_transitions
	except ImportError:  # a Frappe without this helper: no team-scoped notifications
		return set(), set()
	roles = {t.allowed for t in get_next_possible_transitions(workflow, state, doc) or [] if t.get("allowed")}
	wf = frappe.get_cached_doc("Workflow", workflow)
	team_only = {t.allowed for t in wf.transitions if t.state == state and t.allowed and is_team_only(t)}
	return roles | team_only, team_only


def _team_scoped_users(users):
	"""The users among `users` whose notifications follow the project team: their persona's switch is
	on, or they have no persona (and are not a System Manager, who sees every project)."""
	personas = frappe.get_all(
		"User", filters={"name": ["in", list(users)]}, fields=["name", "persona"], as_list=True
	)
	scoped = set()
	for user, persona in personas:
		if persona:
			if frappe.get_cached_value("Persona", persona, PERSONA_FLAG):
				scoped.add(user)
		elif SYSTEM_MANAGER not in frappe.get_roles(user):
			scoped.add(user)
	return scoped


def _team_of(doc):
	"""The users on the document's project team; empty when it has no project or the project no team."""
	project = _project_of(doc)
	if not project:
		return set()
	return set(
		frappe.get_all("Project Team", filters={"parent": project, "parenttype": "Project"}, pluck="user")
	)


def _holders(role):
	"""The enabled users holding the role, other than Administrator and Guest."""
	from frappe.utils.user import get_users_with_role

	return {u for u in get_users_with_role(role) if u not in ("Administrator", "Guest")}


def anyone_can_act(doc, roles, team_only_roles=()):
	"""Whether anybody (the person who just moved it included) may take the document's next step:
	holds one of the roles, can open the document, and, for a "Project team only" role on a project
	with a team, is on that team. Stops at the first such person."""
	team = _team_of(doc)
	for role in roles:
		holders = _holders(role)
		if team and role in team_only_roles:
			holders &= team
		if any(frappe.has_permission(doc.doctype, "read", doc=doc, user=u) for u in sorted(holders)):
			return True
	return False


def recipients(doc, roles, team_only_roles=()):
	"""Who is told about the document's next step: see the module docstring. For a team-only role
	(a "Project team only" transition) only its holders on the team, since nobody else may act."""
	team = _team_of(doc)
	actor = frappe.session.user
	out = set()
	for role in roles:
		holders = _holders(role)
		if not holders:
			continue
		if team and role in team_only_roles:
			chosen = holders & team
		else:
			scoped = _team_scoped_users(holders) if team else set()
			chosen = {u for u in holders if u not in scoped or u in team} or holders
		for user in chosen:
			if user != actor and frappe.has_permission(doc.doctype, "read", doc=doc, user=user):
				out.add(user)
	return out


def notify_on_workflow_change(doc, method=None):
	"""on_change of the types in hooks.WORKFLOW_NOTIFICATION_DOCTYPES, and of an app's own types
	through buildsuite_core.sdk.workflow: for a team-scoped workflow, notify the next step's users
	when the document reaches a state marked "Send Email"."""
	from frappe.model.workflow import get_workflow_name

	workflow = get_workflow_name(doc.doctype)  # cached by Frappe; None for most document types
	if not workflow:
		return
	# A status change ERPNext stores mid-save (utils.procurement_workflow) runs on_change too; the
	# save's own on_change, right after, notifies once.
	if doc.flags.get("in_status_sync"):
		return
	wf = frappe.get_cached_doc("Workflow", workflow)
	state_field = wf.workflow_state_field or "workflow_state"
	if not doc.has_value_changed(state_field):
		return
	state = doc.get(state_field)
	# "Send Email On State" marks the states where someone has to act next.
	if not any(s.state == state and s.send_email for s in wf.states):
		return
	# Once per state change, even when a type is registered twice (Core's list and an app's own
	# doc_events through buildsuite_core.sdk.workflow).
	if doc.flags.get("bs_workflow_notified") == state:
		return
	doc.flags.bs_workflow_notified = state

	roles, team_only_roles = _next_roles(doc, workflow, state)
	if not roles:
		return  # a final state: nobody has a next step
	if warn_if_nobody_can_act(doc, state, roles, team_only_roles):
		return
	if not wf.get(WORKFLOW_FLAG):
		return
	users = recipients(doc, roles, team_only_roles)
	if users:
		_enqueue_delivery(
			users,
			{
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": _("{0} {1} is {2} and waiting for you").format(_(doc.doctype), doc.name, _(state)),
				"from_user": frappe.session.user,
			},
		)


def warn_if_nobody_can_act(doc, state, roles, team_only_roles=()):
	"""When nobody may take the document's next step, tell the person who moved it and the System
	Managers (bell and email), so the document does not stall unseen. The step stays open: the fix is
	a project team, a User Permission or a role permission, not code. True when nobody can act."""
	if anyone_can_act(doc, roles, team_only_roles):
		return False
	users = (_holders(SYSTEM_MANAGER) | {frappe.session.user}) - {"Administrator", "Guest"}
	if users:
		_enqueue_delivery(
			users,
			{
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": _(
					"Nobody can act on {0} {1} ({2}): no user holding {3} can open it. Check the project "
					"team, User Permissions and these roles' permissions."
				).format(_(doc.doctype), doc.name, _(state), ", ".join(sorted(roles))),
			},
		)
	return True


def _enqueue_delivery(users, notification):
	frappe.enqueue(
		"buildsuite_core.utils.team_workflow_notifications.deliver",
		users=sorted(users),
		notification=notification,
		now=frappe.in_test,
		enqueue_after_commit=not frappe.in_test,
	)


def _wants(user, check):
	"""A Notification Settings switch for the user; on when Frappe has no such check (older Frappe)."""
	try:
		from frappe.desk.doctype.notification_settings import notification_settings
	except ImportError:
		return True
	fn = getattr(notification_settings, check, None)
	return bool(fn(user)) if fn else True


def deliver(users, notification):
	"""Background job: for each recipient, the bell (a Notification Log) and, if they take email
	notifications, the same notification by email. Frappe skips email for an "Alert" log, so it is sent
	here, with Frappe's own notification email."""
	try:
		from frappe.desk.doctype.notification_log.notification_log import send_notification_email
	except ImportError:  # a Frappe without it: the bell only
		send_notification_email = None

	enabled = set(frappe.get_all("User", filters={"name": ["in", list(users)], "enabled": 1}, pluck="name"))
	for user in users:
		if user not in enabled or user == notification.get("from_user"):
			continue
		if not _wants(user, "is_notifications_enabled"):
			continue
		log = frappe.new_doc("Notification Log")
		log.update(notification)
		log.for_user = user
		log.insert(ignore_permissions=True)
		if send_notification_email and _wants(user, "is_email_notifications_enabled"):
			try:
				send_notification_email(log)
			except frappe.OutgoingEmailError:
				# No outgoing email account: the bell is there; stop trying the others.
				log.log_error(_("Team-scoped workflow notification email not sent"))
				send_notification_email = None
