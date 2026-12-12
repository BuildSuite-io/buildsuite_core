# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""What the BuildSuite mobile (Flutter) app asks the site before it draws its first screen: the
new Field app, or the current app screens (BuildSuite Field App Settings, a Single).

The reply has the shape the app already reads from its other endpoints (bs_customisations):
success_key, message and details at the top level."""

import frappe
from frappe import _

SETTINGS = "BuildSuite Field App Settings"
NEW_FIELD_UI = "new_field"
CURRENT_UI = "current"


def is_new_field_app_enabled() -> bool:
	# Not get_single_value: until the settings are first saved there is no stored value, and it
	# reads that as 0. get_single applies the field's default (on).
	return bool(frappe.get_single(SETTINGS).enable_new_field_app)


@frappe.whitelist(methods=["GET"])
def get_field_app_settings():
	"""Which UI the mobile app renders. For any signed-in user (a guest is refused): everyone's app
	needs the answer, while only an administrator can open or change the settings."""
	enabled = is_new_field_app_enabled()
	frappe.response["success_key"] = 1
	frappe.response["message"] = _("Fetched field app settings successfully!")
	frappe.response["details"] = {
		"enable_new_field_app": enabled,
		"ui_mode": NEW_FIELD_UI if enabled else CURRENT_UI,
	}
