# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Project Scope Settings: the site rules of the project scope registry (permissions/project_scope).

Each enabled rule scopes one more doctype by its own `project` field, as the code registry scopes
Subcontractor Work Order: a team-scoped user sees the records on their projects and the ones they
created; a persona whose Document Visibility is "All projects' documents" sees them all. Rules only
narrow, never grant.

A doctype can be a rule only when nothing else decides who sees it: not in the code registry (which
also holds every doctype the registry routes through), and with no permission hook of its own (any
app's), so two rules never fight. Standard rows (STANDARD_RULES, seeded on install and by a patch)
can be disabled but not removed, so the seed never puts back what a site switched off.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from buildsuite_core.permissions import project_scope
from buildsuite_core.permissions.roles import ADMIN_ROLES

SETTINGS = project_scope.SETTINGS_DOCTYPE

# Rules BuildSuite ships: (doctype, records without a project).
STANDARD_RULES = (("Subcontractor Bill", "Hidden"),)


class ProjectScopeSettings(Document):
	def validate(self):
		self._keep_standard_rows()
		seen = set()
		for row in self.rules:
			if row.document_type in seen:
				frappe.throw(_("Row {0}: {1} is already in the list.").format(row.idx, _(row.document_type)))
			seen.add(row.document_type)
			problem = rule_problem(row.document_type)
			if problem:
				frappe.throw(_("Row {0}: {1}").format(row.idx, problem))

	def _keep_standard_rows(self):
		before = self.get_doc_before_save()
		current = {row.name: row for row in self.rules}
		for old in before.rules if before else ():
			if not old.is_standard:
				continue
			row = current.get(old.name)
			if row is None:
				frappe.throw(
					_("{0} is a standard rule: disable it instead of removing it.").format(
						_(old.document_type)
					)
				)
			if row.document_type != old.document_type:
				frappe.throw(_("A standard rule's document type cannot be changed."))
			row.is_standard = 1
		kept = {old.name for old in (before.rules if before else ()) if old.is_standard}
		for row in self.rules:
			# Only the seed marks a row standard.
			if row.is_standard and row.name not in kept and not self.flags.seeding:
				row.is_standard = 0

	def on_update(self):
		project_scope.clear_site_rules_cache()
		before = self.get_doc_before_save()
		was = {r.document_type for r in (before.rules if before else ()) if r.enabled}
		newly = [r.document_type for r in self.rules if r.enabled and r.document_type not in was]
		if not newly:
			return
		frappe.enqueue(
			"buildsuite_core.buildsuite_core.doctype.project_scope_settings.project_scope_settings.add_project_indexes",
			doctypes=newly,
			enqueue_after_commit=True,
		)
		if not self.flags.seeding:
			_warn_who_is_narrowed(newly)


def rule_problem(doctype):
	"""Why `doctype` can't be a site rule, or None when it can."""
	if not doctype or not frappe.db.exists("DocType", doctype):
		return _("{0} is not a document type.").format(doctype)
	meta = frappe.get_meta(doctype)
	if meta.istable or meta.issingle or meta.get("is_virtual"):
		return _("{0} is a child table, single or virtual document type.").format(_(doctype))
	if doctype in project_scope.REGISTRY:
		return _("{0} is already scoped by BuildSuite (built in).").format(_(doctype))
	if doctype in _hooked_doctypes():
		return _("{0} already has its own permission rules.").format(_(doctype))
	if not project_scope.has_project_link(doctype):
		return _("{0} has no Project field linking to Project.").format(_(doctype))
	return None


def _hooked_doctypes():
	"""Doctypes any app already narrows with a permission hook of its own."""
	hooked = set()
	for hook in ("permission_query_conditions", "has_permission"):
		hooked.update(frappe.get_hooks(hook, {}))
	hooked.discard("*")
	return hooked - set(project_scope.REGISTRY)


def _require_admin():
	if not (set(frappe.get_roles()) & ADMIN_ROLES):
		frappe.throw(_("Only an administrator can change project scope settings."), frappe.PermissionError)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_doctypes(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | str | None
):
	"""The Document Type picker: doctypes whose own `project` field (standard or custom) links to
	Project and that can be a rule (rule_problem), less the ones already listed."""
	_require_admin()
	docfield = frappe.qb.DocType("DocField")
	custom = frappe.qb.DocType("Custom Field")
	names = set(
		frappe.qb.from_(docfield)
		.select(docfield.parent)
		.where(
			(docfield.fieldname == "project")
			& (docfield.fieldtype == "Link")
			& (docfield.options == project_scope.PROJECT)
			& (docfield.parenttype == "DocType")
		)
		.run(pluck=True)
	)
	names.update(
		frappe.qb.from_(custom)
		.select(custom.dt)
		.where(
			(custom.fieldname == "project")
			& (custom.fieldtype == "Link")
			& (custom.options == project_scope.PROJECT)
		)
		.run(pluck=True)
	)
	listed = set(
		frappe.get_all(
			project_scope.RULE_DOCTYPE,
			filters={"parent": SETTINGS, "parenttype": SETTINGS},
			pluck="document_type",
		)
	)
	needle = (txt or "").lower()
	rows = sorted(name for name in names - listed if needle in name.lower() and rule_problem(name) is None)
	start, page_len = int(start or 0), int(page_len or 20)
	return [[name] for name in rows[start : start + page_len]]


@frappe.whitelist()
def built_in_scoped_doctypes():
	"""The code registry's doctypes and why each stays in code, for the settings page."""
	_require_admin()
	sources = {
		path.source for paths in project_scope._PATHS.values() for path in paths if path.kind == "reverse"
	}
	out = []
	for doctype, paths in project_scope._PATHS.items():
		kinds = {path.kind for path in paths}
		reasons = []
		if "child" in kinds:
			reasons.append(_("its item rows carry a project too"))
		if kinds & {"reverse", "dynamic", "flag"} or "lead_name" in {p.field for p in paths}:
			reasons.append(_("it is reached through other documents"))
		if doctype in sources:
			reasons.append(_("other scoping passes through it"))
		if not reasons:
			reasons.append(_("scoped in code"))
		out.append({"doctype": doctype, "label": _(doctype), "reason": "; ".join(reasons)})
	return out


def _read_roles(doctype):
	"""The roles with a level-0 read on `doctype` (Role Permission Manager rules when the site has
	any, else the doctype's own)."""
	source = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	return set(frappe.get_all(source, filters={"parent": doctype, "permlevel": 0, "read": 1}, pluck="role"))


def _warn_who_is_narrowed(doctypes):
	"""Tell the admin which personas will now see only their projects' records of each doctype."""
	from buildsuite_core.permissions.project import ALL_DOCUMENTS, ALL_PROJECTS

	personas = frappe.get_all(
		"Persona",
		filters={"enabled": 1},
		fields=["name", "project_visibility", "document_visibility"],
	)
	lines = []
	for doctype in doctypes:
		readers = _read_roles(doctype)
		narrowed = [
			_(p.name)
			for p in personas
			if p.project_visibility != ALL_PROJECTS
			and p.get("document_visibility") != ALL_DOCUMENTS
			and readers & set(frappe.get_all("Persona Role", filters={"parent": p.name}, pluck="role"))
		]
		if narrowed:
			lines.append(
				_("{0}: {1} now see only their projects' records.").format(_(doctype), ", ".join(narrowed))
			)
	if lines:
		frappe.msgprint("<br>".join(lines), title=_("Who is narrowed"), indicator="blue")


def add_project_indexes(doctypes):
	"""An index on `project` for each rule's doctype that has none (background job: DDL commits)."""
	for doctype in doctypes:
		if not frappe.db.has_column(doctype, "project"):
			continue
		if frappe.db.get_column_index(f"tab{doctype}", "project", unique=False):
			continue
		frappe.db.add_index(doctype, ["project"])


def seed_standard_rules():
	"""Add each STANDARD_RULES row the settings have no row for (enabled or not). Never re-enables
	or re-adds a rule a site switched off."""
	if not frappe.db.exists("DocType", SETTINGS):
		return []
	doc = frappe.get_single(SETTINGS)
	have = {row.document_type for row in doc.rules}
	added = []
	for doctype, unlinked in STANDARD_RULES:
		if doctype in have or not frappe.db.exists("DocType", doctype):
			continue
		doc.append(
			"rules",
			{"document_type": doctype, "records_without_project": unlinked, "enabled": 1, "is_standard": 1},
		)
		added.append(doctype)
	if added:
		doc.flags.seeding = True
		doc.flags.ignore_permissions = True
		doc.save()
	return added
