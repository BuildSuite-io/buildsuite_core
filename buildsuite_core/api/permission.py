import frappe
from frappe import _

from buildsuite_core.permissions.procurement_status import writes_only_as_director
from buildsuite_core.permissions.resource_map import RESOURCE_DOCTYPES
from buildsuite_core.permissions.roles import SYSTEM_MANAGER
from buildsuite_core.permissions.setup import BUILDSUITE_ROLES, STATUS_STEP_DOCTYPES

# Roles permitted to open the BuildSuite Core app. System Manager is always allowed;
# the BuildSuite personas are sourced from the permission seed to avoid drift.
ALLOWED_ROLES = {SYSTEM_MANAGER, *BUILDSUITE_ROLES}


def has_app_permission() -> bool:
	return _has_app_permission(log_denial=True)


def _user_persona(user: str) -> dict | None:
	"""The user's enabled Persona as {name, slug}, or None. Being given a persona is what makes
	someone a BuildSuite user, whichever roles it carries — a persona an admin builds from custom
	or ERPNext roles opens the app too. What they then see is decided by those roles' DocPerms."""
	persona = frappe.db.get_value("User", user, "persona")
	if not persona:
		return None
	row = frappe.db.get_value("Persona", persona, ["name", "slug", "enabled"], as_dict=True)
	if not row or not row.enabled:
		return None
	return {"name": row.name, "slug": row.slug}


def _has_app_permission(log_denial: bool = True) -> bool:
	if frappe.session.user == "Guest":
		return False

	roles = set(frappe.get_roles())
	if roles.intersection(ALLOWED_ROLES):
		return True
	if _user_persona(frappe.session.user):
		return True

	if log_denial:
		frappe.log_error(
			title="BuildSuite Core access denied",
			message=_(
				"User {0} attempted to access BuildSuite Core without an allowed role.",
				[frappe.session.user],
			),
		)
	return False


# The SPA probes access on boot before login; returns only a guest-safe
# {allowed: False} for unauthenticated users.
@frappe.whitelist(methods=["GET"], allow_guest=True)  # nosemgrep
def get_access_context():
	user = frappe.session.user
	# Site-level developer flag (site_config.json) — the frontend uses it to show
	# dev-only affordances like the role switcher.
	developer_mode = bool(frappe.conf.developer_mode)
	if user == "Guest":
		return frappe._dict(
			{
				"allowed": False,
				"user": user,
				"roles": [],
				"reason": "guest",
				"developer_mode": developer_mode,
			}
		)

	roles = list(frappe.get_roles())
	allowed = _has_app_permission(log_denial=False)
	reason = "ok" if allowed else "missing_role"

	# Persona (User.persona, a Link to the Persona master) is the single source of truth for the
	# user's BuildSuite role; the frontend uses it to set the active persona on load. The slug is
	# the persona's stable id — the SPA's key for a persona an admin created, which it can't know.
	persona = frappe.db.get_value("User", user, "persona")
	persona_slug = frappe.db.get_value("Persona", persona, "slug") if persona else None

	return frappe._dict(
		{
			"allowed": allowed,
			"user": user,
			"roles": roles,
			"persona": persona,
			"persona_slug": persona_slug,
			# Backend-derived UI gating caps, folded into the boot probe so the SPA needs
			# no extra round trip. Empty for a user who can't open the app anyway.
			"resource_permissions": _resource_permissions() if allowed else {},
			# The bespoke (custom-UI) report routes this user may open — their backend Report
			# anchor grants a role they hold. The SPA route guard denies any other report route.
			"report_routes": _permitted_report_routes() if allowed else [],
			# The Stock Entry purposes the user may create and read (permissions/stock_entry.py).
			"stock_entry_purposes": _stock_entry_purposes() if allowed else {"create": [], "read": []},
			# Whether the Finance Overview's company-wide money shows (api/finance_report).
			"finance_overview": _finance_overview() if allowed else False,
			"reason": reason,
			"developer_mode": developer_mode,
		}
	)


def _permitted_report_routes():
	"""The custom report routes the current user may open (see buildsuite_core.report_access)."""
	from buildsuite_core.report_access import permitted_report_routes

	return permitted_report_routes()


def _finance_overview() -> bool:
	from buildsuite_core.api.finance_report import reads_finance_overview

	return reads_finance_overview()


def _stock_entry_purposes() -> dict:
	from buildsuite_core.permissions.stock_entry import purpose_access

	return purpose_access()


# The DocPerm ptypes the SPA gates on, mapped to the short cap keys usePermissions reads
# (c=create, r=read, e=write/edit, d=delete, x=submit). Kept here so the payload speaks the
# frontend's vocabulary and the resolver stays a straight lookup.
_CAP_PTYPES = {"c": "create", "r": "read", "e": "write", "d": "delete", "x": "submit"}


def _resource_permissions() -> dict:
	"""The current user's effective caps for every mapped resource, derived from
	``frappe.has_permission`` — the single source of truth the SPA gates on.

	Each resource → ``{c, r, e, d, x, readScope, writeScope, deleteScope}``. The scopes are
	``"all" | "own" | "none"``: a persona whose read/write/delete is granted only via an
	``if_owner`` DocPerm reports ``"own"`` so the SPA can tell "sees every record" from "sees only
	their own" — which a bare boolean (always True for an if_owner read) can't express. The finance
	panels use ``readScope`` to show the org-wide tabs (All / Balances / approval queues) only to
	roles that are NOT ownership-limited.
	"""
	out = {}
	roles = set(frappe.get_roles())
	for key, doctype in RESOURCE_DOCTYPES.items():
		if not frappe.db.exists("DocType", doctype):
			# A Doctype absent on this site (e.g. an ERPNext module not installed) is simply
			# "no access" rather than an error — keeps the payload shape stable.
			out[key] = {c: False for c in _CAP_PTYPES}
			out[key].update(
				{"readScope": "none", "writeScope": "none", "deleteScope": "none", "readLevels": []}
			)
			continue
		# UI caps only (the SPA hides what would fail); every endpoint checks for itself.
		# nosemgrep: unchecked-frappe-permission-call
		caps = {cap: bool(frappe.has_permission(doctype, ptype=ptype)) for cap, ptype in _CAP_PTYPES.items()}
		# write/delete only: a bare has_permission is False for an if_owner-only grant (Frappe
		# resolves them per-document), which would wrongly hide the SPA's edit/delete. Read the
		# resolved role perms (is_owner=True exposes the `if_owner` map) so "own" surfaces as a
		# capability + scope; the SPA pairs it with its per-record gate. create/read/submit are
		# never owner-downgraded, so their has_permission values above stand.
		perms = frappe.permissions.get_role_permissions(doctype, user=frappe.session.user, is_owner=True)
		ifo = perms.get("if_owner") or {}
		# Read is never downgraded doc-less (perms["read"] stays 1 even for an if_owner grant), so
		# the `if_owner` map — not perms["read"] — is what tells "own" from "all".
		caps["readScope"] = "own" if ifo.get("read") else ("all" if perms.get("read") else "none")
		caps["writeScope"] = _scope(perms, ifo, "write")
		caps["deleteScope"] = _scope(perms, ifo, "delete")
		caps["e"] = caps["writeScope"] != "none"
		caps["d"] = caps["deleteScope"] != "none"
		# The permission levels whose fields the user reads (0 = the doctype's ordinary fields). A
		# field at a higher level (a work order's money, level 1) is left out of a screen for a user
		# without that level, as Frappe leaves it out of the payload and refuses it in a list query.
		caps["readLevels"] = sorted(
			{p.permlevel for p in frappe.get_meta(doctype).get_permissions() if p.role in roles and p.read}
		)
		if doctype in STATUS_STEP_DOCTYPES and writes_only_as_director(doctype):
			# The Director writes and submits these only to take their workflow status steps
			# (permissions.procurement_status): no Edit or Submit for a draft.
			caps.update({"e": False, "x": False, "writeScope": "none"})
		out[key] = caps
	return out


def _scope(perms: dict, ifo: dict, ptype: str) -> str:
	"""Whether the user's grant of ``ptype`` is unrestricted ("all"), limited to their own records
	("own", an if_owner DocPerm), or absent ("none"). ``perms[ptype]`` carries the unrestricted
	grant; ``ifo[ptype]`` the owner-only one (the per-document check is the SPA's job)."""
	if perms.get(ptype):
		return "all"
	if ifo.get(ptype):
		return "own"
	return "none"


@frappe.whitelist(methods=["GET"])
def get_resource_permissions():
	"""Standalone accessor for the derived resource caps (also embedded in
	``get_access_context``). UI gating only; server-side enforcement is unchanged."""
	if not _has_app_permission(log_denial=False):
		return {}
	return _resource_permissions()
