# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Team-scoped workflow notifications for an app's own document types (SDK 1.11).

Core attaches its notifications to the document types it ships workflows for
(hooks.WORKFLOW_NOTIFICATION_DOCTYPES). An app adds its own types in its own hooks.py:

    doc_events = {
        "Pioneer Budget": {"on_change": "buildsuite_core.sdk.workflow.notify_on_workflow_change"},
    }

The workflow on that type then works like Core's: "Team-scoped Notifications" on the Workflow,
"Send Email On State" per state, and the nobody-can-act warning. Registering a type Core already
lists is harmless: a state change is notified once. The import is deferred so importing the SDK
never loads the notification module."""


def notify_on_workflow_change(doc, method=None):
	"""on_change handler: notify the next step's users when ``doc`` reaches a state marked
	"Send Email On State" (see utils.team_workflow_notifications)."""
	from buildsuite_core.utils.team_workflow_notifications import notify_on_workflow_change as notify

	notify(doc, method)
