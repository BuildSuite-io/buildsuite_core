# Workflow notifications and emails

This guide is for whoever sets up BuildSuite for a customer, or looks after their site. It explains who is told when a document needs an approval, how they are told, and which switches decide it.

## What happens when a document changes state

Take a Material Request sent for approval. When a document moves to a new workflow state, up to five things can tell the next approver:

| What | Where they see it | On by default? | Controlled by |
|---|---|---|---|
| **Review inbox** | BuildSuite › Review, its badge in the side panel, and To review on the BuildSuite Field home | Always | Nothing to switch: it lists every decision waiting on the person |
| **Workflow Action** (Frappe) | Desk, the Workflow Action list | Always | Nothing to switch |
| **Frappe's workflow email** | Email, with Approve and Reject buttons | No | The workflow's **Send Email Alert** and each state's **Send Email On State** |
| **Team-scoped notification** (BuildSuite) | The bell (BuildSuite and Desk) and email | No | The workflow's **Team-scoped Notifications (bell + email)** and each state's **Send Email On State** |
| **Notification rules** | Email, the bell, Slack or SMS, as each rule says | Only the rules someone has made | Settings › Notification (Frappe's Notification doctype) |

Nobody who can act on an approval misses it: the Review inbox always lists it. The switches below only decide who is *also* told by email or by the bell.

**Only people who can open a document can act on it.** Frappe checks this before any approval, so someone who can't open the document can't approve it, isn't told about it, and doesn't see it in Review. BuildSuite makes sure an approval never stalls unseen because of this: see [When nobody can approve](#when-nobody-can-approve).

## The switches

All but the last are on the workflow itself (Desk › Workflow › the workflow).

### 1. Send Email Alert (Frappe, whole workflow)

This turns Frappe's workflow email on or off for the whole workflow. It is off when a workflow is created.

When it's on, Frappe emails **everyone holding the role** that can take the next step. It leaves out the person who raised the document, unless the transition ticks **Send Email To Creator**. Project teams play no part.

### 2. Send Email On State (Frappe, each state)

Each row in the workflow's **States** table has this box. It is ticked when a state is added.

- It decides which states send anything at all.
- It applies to Frappe's email and to the team-scoped notification alike.
- Both the workflow-level switch and this box must be ticked for that state to notify anyone.
- A state notifies whoever can take one of its *next* steps. A state with no next step (Cancelled, say) notifies nobody, ticked or not.

**Tick it on states where someone has to act next, and untick it where nobody does:**
- Pending Approval: ticked. The approver is told.
- Rejected, or Draft after a revision: usually ticked. The people who can revise it are told it came back.
- **Approved: unticked.** Its next steps (Cancel, Revise) are optional. Ticked, every approval would tell everyone who may cancel it that it is "waiting for you".
- Cancelled: unticked, for tidiness.

BuildSuite's shipped workflows come set up this way.

### 3. Team-scoped Notifications (bell + email) (BuildSuite, whole workflow)

This is BuildSuite's replacement for Frappe's email. On every state ticked **Send Email On State**, it notifies the people who can act next, both in the app (the bell) and by email, limited to the document's project team:

- People whose persona has **Workflow notifications follow the project team** ticked are told only about their own team's projects.
- Everyone else holding the role is told, as usual.
- If that leaves nobody for a role (the project has no team, or nobody on it holds the role), everyone holding it is told, so the approval never goes unseen.
- The person who just moved the document is never told about their own action.
- Each person is told only about documents they can open.

When this is ticked, **Send Email Alert** is switched off and locked. Otherwise Frappe would also email everyone with the role, and people on the team would get two emails. If Send Email Alert was ticked, saving switches it off and shows a message saying so.

The email follows each person's own **Notification Settings** (their avatar › Notification Settings in Desk):

- **Enable Email Notifications** unticked: they get the bell but no email.
- **Enable System Notification** unticked: they get neither.

### 4. Project team only (BuildSuite, each transition)

This is in the workflow's **Transitions** table. Ticked, only holders of that role **on the document's project team** may take that step. The team-scoped notification then goes only to them, whatever their persona says.

### 5. Workflow notifications follow the project team (each persona)

This is in BuildSuite › Settings › Personas. It decides whose team-scoped notifications are limited to their own team's projects. By default it is ticked for personas that see only their team's projects, and unticked for those that see all projects (Director, Administrator).

## Choosing a setup

| The customer wants | Send Email Alert | Team-scoped Notifications | Send Email On State |
|---|---|---|---|
| No emails: approvers use the Review inbox | Off | Off | Not used |
| Everyone holding the role emailed, with Approve and Reject buttons in the email | **On** | Off | On where someone has to act next, off on Approved and Cancelled |
| Only the project team told, by bell and email (usual for a firm running several projects) | Off (locked) | **On** | On where someone has to act next, off on Approved and Cancelled |
| Extra alerts, such as "tell Accounts when a bill is approved" | Unchanged | Unchanged | Unchanged. Add a **Notification** rule (below) |

Choose one of the two email routes per workflow: **Send Email Alert** or **Team-scoped Notifications**, never both.

## Notification rules (Settings › Notification)

A Notification rule is Frappe's general alert:
- it fires on a document event, such as a new document, a save, a submit, or a field changing value (for example `workflow_state` changing to "Approved");
- it sends by email, as a bell notification (channel **System Notification**), Slack or SMS;
- it goes to the recipients the rule lists (roles, users, or a field on the document).

Rules are separate from the workflow switches above:
- They run whatever the workflow's switches say.
- They are **not team-aware**: a rule sent to a role reaches everyone holding it, on every project.
- Use them for alerts that aren't "your approval is needed", such as telling the requester their request was approved, or telling Accounts once a bill is approved.

Don't add a rule that repeats "waiting for your approval" to the next approver if the workflow already emails them. They would be told twice.

## When nobody can approve

Two guards work on every workflow, whatever its email switches:

- **On save.** A workflow is refused if a role on one of its transitions can't open that kind of document at all (it has no Read permission on the document type). The message names the roles. Give them Read in the Role Permissions Manager, or remove their transitions.
- **When a document moves.** A role can read the document type and still not open a particular document:
  - the approver isn't on that project's team;
  - a User Permission restricts them (ERPNext's employee self-service can add these);
  - a "Project team only" transition, and nobody on the team holds the role.

  If, on a state ticked **Send Email On State**, nobody holding the next step's roles can open the document, BuildSuite tells the person who moved it and every System Manager, by bell and email: "Nobody can act on MR-0042 …". The document stays where it is. Fix the team or the permissions, and the approvers see it in Review straight away.

## Before switching on any email

- **Outgoing email.** The site needs a default outgoing email account (Desk › Email Account). Without one, no email is sent; the bell and the Review inbox still work.
- **Real email addresses.** Each approver's user must have one, and must be enabled.
- **Project teams.** Fill them in (the project's Team tab) before turning team scoping on. A project without a team tells everyone holding the role.

## Onboarding checklist

1. Set up outgoing email and send a test email.
2. For each workflow the customer uses, decide on a setup from the table above.
3. In each workflow's **States**, tick **Send Email On State** where someone has to act next (Pending Approval, and usually Rejected) and untick it on Approved and Cancelled. The shipped workflows come this way on new sites; check workflows created before this, or by hand.
4. If you use team scoping:
   - fill in project teams;
   - check each persona's **Workflow notifications follow the project team**;
   - tick **Project team only** on transitions that only the team may take.
5. Ask the customer which other alerts they want, and add them as Notification rules.
6. Check that every approver can open the documents they approve: they hold Read on the document type, are on the right project teams, and no User Permission hides the project.
7. Test it:
   - Raise a document as a site user and send it for approval.
   - Check that the right approver gets the bell and the email, and that someone off the team does not.
   - Check that the item shows in their Review inbox.

## Troubleshooting

| What you see | Check |
|---|---|
| Nobody gets an email | The outgoing email account, and Desk › Email Queue for errors. Is either email route switched on? Is **Send Email On State** ticked for that state? |
| **Send Email Alert** won't stay ticked | **Team-scoped Notifications** is ticked; it replaces Send Email Alert. Untick it to use Frappe's email instead. |
| One person gets the bell but no email | Their Notification Settings: **Enable Email Notifications**. |
| Someone on another project was told | Their persona's **Workflow notifications follow the project team** is unticked, or nobody on the project's team holds the role, in which case everyone holding it is told. |
| Someone on the team was not told | Are they on the project's Team tab? Do they hold the role on the next transition? Can they open the document? The person who moved it is never told. |
| An approval is stuck and nobody was told | Did the mover or a System Manager get "Nobody can act on …"? Then no approver can open it: check the project's team, the approvers' User Permissions, and their roles' Read permission. If nobody got it, is **Send Email On State** ticked on that state? |
| "Approvers cannot open the document" when saving a workflow | A transition's role has no Read on the document type. Give it Read (Role Permissions Manager) or remove its transitions. |
| Everyone who may cancel gets "Approved and waiting for you" | **Send Email On State** is ticked on Approved. Untick it. |
| People are told twice | A Notification rule repeats the workflow's own message, or both email routes are on (BuildSuite prevents that on save). |
| No Approve or Reject buttons in the email | Expected with team scoping: its email links to the document. Frappe's own email (**Send Email Alert**) has the buttons but isn't team-aware. |

## For developers

- Team-scoped notifications live in `buildsuite_core/utils/team_workflow_notifications.py` (`notify_on_workflow_change` on `on_change` of the document types in `hooks.WORKFLOW_NOTIFICATION_DOCTYPES`, and `workflow_validate` on Workflow).
- A workflow on a document type not in that list works as usual, but gets only Frappe's own notifications, not the team-scoped ones or the "nobody can act" alert. Add the type to the list to include it (the Marketplace asks apps not to hook every document with a wildcard).
- An app adds its own document types in its own `hooks.py`, without changing Core (SDK 1.11):
  `doc_events = {"Pioneer Budget": {"on_change": "buildsuite_core.sdk.workflow.notify_on_workflow_change"}}`. A type registered twice (also in Core's list) is notified once per state change.
- The approver read check (`workflow_validate`) and the "nobody can act" alert (`warn_if_nobody_can_act`, run for every workflow from `notify_on_workflow_change`) live in the same module. The seeders set `flags.skip_role_read_check`, since roles get their permissions later in the install.
- Team-only transitions live in `buildsuite_core/utils/team_workflow_approvals.py`.
- Frappe never emails a Notification Log of type "Alert" (`notification_skip_email_types` in Frappe's hooks), so BuildSuite sends the email itself with Frappe's own notification email, `send_notification_email`.
- The locked **Send Email Alert** and its help text are property setters in `custom_property_list/property_field.py`, applied on every migrate.
- The shipped workflows' **Send Email On State** settings are in `data/workflows.json` and `default_workflows.py`. Existing sites keep their own copy (the seeders never change a workflow that exists).
- Tests: `tests/test_team_workflow_notifications.py`.
