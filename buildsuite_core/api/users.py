# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""BuildSuite user administration — real Frappe User CRUD from the Vue app.

People are Frappe Users. A user's "persona" is the `persona` Link custom field on
User, pointing at the Persona master; the buildsuite_core.utils.user.sync_persona_roles
validate hook keeps their BuildSuite roles in sync with the persona's role mapping.
So we only ever set `persona` here — never touch roles directly.
"""

import frappe
from frappe import _
from frappe.utils import cint

from buildsuite_core.permissions.roles import ADMIN_ROLES, SYSTEM_MANAGER

SYSTEM_ACCOUNTS = ["Administrator", "Guest"]


def _require_admin():
	if not (set(frappe.get_roles()) & ADMIN_ROLES):
		frappe.throw(_("Only an administrator can manage users."), frappe.PermissionError)


def _validate_persona(persona, current=None):
	"""A persona the app may assign: enabled, and not a backend-only one (System Manager (Admin)
	grants platform-admin access, so it is assigned from the Frappe desk only). A user who already
	has a backend-only persona keeps it when the form saves it back unchanged (`current`)."""
	enabled, backend_only = frappe.db.get_value("Persona", persona, ["enabled", "backend_only"]) or (0, 0)
	if not enabled:
		frappe.throw(_("Invalid persona."))
	if backend_only and persona != current:
		frappe.throw(
			_("The {0} persona can only be given from the Frappe desk.").format(persona),
			frappe.PermissionError,
		)


@frappe.whitelist()
def list_personas():
	"""Enabled personas for the user-admin picker (name doubles as the label)."""
	_require_admin()
	return frappe.get_all(
		"Persona",
		filters={"enabled": 1},
		fields=["name", "slug", "description"],
		order_by="sort_order asc",
	)


@frappe.whitelist()
def list_buildsuite_users():
	"""Enabled + disabled Users that carry a BuildSuite persona (excludes system accounts)."""
	_require_admin()
	return frappe.get_all(
		"User",
		filters={"persona": ["is", "set"], "name": ["not in", SYSTEM_ACCOUNTS]},
		fields=["name", "full_name", "email", "mobile_no", "enabled", "persona"],
		order_by="full_name asc",
	)


@frappe.whitelist()
def get_hidden_user_names():
	"""User accounts BuildSuite Core's own UI must never surface — its user lists,
	team pickers, assignee dropdowns and mention/autocomplete. That's the built-in
	system accounts (Administrator, Guest) plus platform admins: System Manager
	holders that aren't BuildSuite users (they carry no persona). A real BuildSuite
	user who also happens to hold System Manager stays visible. Frappe Desk is
	unaffected — this only feeds the SPA's pickers."""
	hidden = set(SYSTEM_ACCOUNTS)
	sysman = frappe.get_all(
		"Has Role", filters={"role": SYSTEM_MANAGER, "parenttype": "User"}, pluck="parent"
	)
	if sysman:
		with_persona = set(
			frappe.get_all("User", filters={"name": ["in", sysman], "persona": ["is", "set"]}, pluck="name")
		)
		hidden |= set(sysman) - with_persona
	return sorted(hidden)


@frappe.whitelist(methods=["POST"])
def create_buildsuite_user(
	full_name: str,
	email: str,
	persona: str,
	enabled: int = 1,
	send_welcome: int = 1,
	mobile_no: str | None = None,
):
	_require_admin()
	full_name = (full_name or "").strip()
	email = (email or "").strip().lower()
	if not full_name:
		frappe.throw(_("Full name is required."))
	if not email:
		frappe.throw(_("Email is required."))
	_validate_persona(persona)
	if frappe.db.exists("User", email):
		frappe.throw(_("A user with that email already exists."))

	parts = full_name.split(" ", 1)
	doc = frappe.new_doc("User")
	doc.email = email
	doc.first_name = parts[0]
	if len(parts) > 1:
		doc.last_name = parts[1]
	doc.mobile_no = (mobile_no or "").strip()
	doc.enabled = 1 if cint(enabled) else 0
	doc.user_type = "System User"
	doc.persona = persona  # the validate hook assigns the matching BuildSuite role
	# Company is optional. It isn't shown in the Vue user form, but when one can be
	# inferred we stamp it (best-effort) since it feeds project company inference —
	# new projects inherit the creator's company. Left blank when none is available.
	doc.company = (
		frappe.db.get_value("User", frappe.session.user, "company")
		or frappe.defaults.get_global_default("company")
		or frappe.db.get_single_value("Global Defaults", "default_company")
	)
	doc.send_welcome_email = 1 if cint(send_welcome) else 0
	doc.flags.ignore_permissions = True
	doc.insert()
	return {
		"name": doc.name,
		"email": doc.email,
		"full_name": doc.full_name,
		"mobile_no": doc.mobile_no,
		"enabled": doc.enabled,
		"persona": doc.persona,
	}


@frappe.whitelist(methods=["POST"])
def update_buildsuite_user(
	email: str,
	full_name: str | None = None,
	persona: str | None = None,
	enabled: int | None = None,
	mobile_no: str | None = None,
):
	_require_admin()
	if not frappe.db.exists("User", email):
		frappe.throw(_("User not found."))
	doc = frappe.get_doc("User", email)
	if full_name is not None:
		parts = (full_name or "").strip().split(" ", 1)
		doc.first_name = parts[0] if parts and parts[0] else doc.first_name
		doc.last_name = parts[1] if len(parts) > 1 else ""
	if persona is not None:
		_validate_persona(persona, current=doc.persona)
		doc.persona = persona
	if enabled is not None:
		doc.enabled = 1 if cint(enabled) else 0
	if mobile_no is not None:
		doc.mobile_no = mobile_no.strip()
	doc.flags.ignore_permissions = True
	doc.save()
	return {
		"name": email,
		"full_name": doc.full_name,
		"mobile_no": doc.mobile_no,
		"enabled": doc.enabled,
		"persona": doc.persona,
	}


@frappe.whitelist(methods=["POST"])
def send_user_welcome(email: str):
	_require_admin()
	frappe.get_doc("User", email).send_welcome_mail_to_user()
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def send_user_password_reset(email: str):
	_require_admin()
	from frappe.core.doctype.user.user import reset_password

	# SMTP-safe: reset_password swallows OutgoingEmailError and skips disabled /
	# Administrator accounts.
	reset_password(email)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def delete_buildsuite_user(email: str):
	_require_admin()
	if email in SYSTEM_ACCOUNTS:
		frappe.throw(_("This account can't be deleted."))
	if email == frappe.session.user:
		frappe.throw(_("You can't delete your own account."))
	if not frappe.db.exists("User", email):
		frappe.throw(_("User not found."))
	frappe.delete_doc("User", email)
	return {"ok": True}


@frappe.whitelist()
def outgoing_email_configured():
	_require_admin()
	return bool(frappe.db.exists("Email Account", {"default_outgoing": 1, "awaiting_password": 0}))
