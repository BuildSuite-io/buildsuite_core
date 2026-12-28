"""The project scope registry: which records a team-scoped user may see, by how they reach a project.

A user whose persona sees "Team projects only" (or "All projects until added to a team", once on a
team) works on some projects. Everything that hangs off those projects (their purchase orders, the
suppliers on those orders, those suppliers' addresses and contacts, ...) is theirs to see; the same
kind of record on someone else's project is not. Instead of elevating in code (as_administrator) or
granting a doctype site-wide, a role is given the DocPerm it needs and this registry narrows it to
the records that reach one of the user's projects.

REGISTRY maps a doctype to its paths. A record is visible when ANY path reaches something visible:

	"project"                          a Link field on the record (to Project, a registered doctype,
	                                   Lead or Company)
	"items.project"                    a Link field on a child table row
	"<Purchase Order.supplier"         another registered doctype (or Project) points at the record
	"links.link_name -> Customer|Lead" a Dynamic Link row, followed for the listed doctypes
	"owner"                            the user created the record
	"flag:is_your_company_address"     a Check field that is set (company addresses)

What a path reaches is visible when:

	Project      the user is on its team (permissions.project, the same test as the Project list)
	Company      always (a company's own address or contact)
	Lead         the user may read Lead (only their own when their Lead right is "Only If Creator")
	registered   its own paths say so (or the user maintains that master, MAINTAINER_ROLES, or
	             it is a project document, COMPANY_WIDE_DOCTYPES, and their persona's Document
	             visibility is "All projects' documents", permissions.project.document_visibility)

`unlinked` says what happens to a record whose project fields are all empty: HIDDEN, or VISIBLE
(bills and invoices: overheads carry no project).

One compiler serves both of Frappe's hooks, so a list and a record cannot disagree:
	- permission_query_conditions: `IN (SELECT ...)` subqueries built with frappe.qb, uncorrelated so
	  the database works each set out once from the user's projects (indexed: Project Team.user and
	  each scoped doctype's `project`), compiled once per doctype and shape and cached; the user is
	  filled in with frappe.db.escape;
	- has_permission: the same condition run against the one stored record (a record not saved yet
	  is left to the DocPerms). has_permission can only DENY (Frappe acts on False only): what a
	  user may do at all is still their DocPerms.

Users who see every project (Administrator, System Manager, a persona set to "All projects", or an
"until added to a team" persona not yet on any team) are never narrowed, nor are portal (website)
users, whom ERPNext's portal rules already confine to their own party. hooks.py wires every
registered doctype to scope_query_conditions / scope_has_permission.

Site rules (Project Scope Settings, Desk): an admin scopes any other doctype whose own `project`
field links to Project. Each enabled rule is one more entry with paths ("owner", "project") and its
own `unlinked`, read from the cache (SITE_RULES_CACHE_KEY, cleared when the settings are saved). A
wildcard hook ("*" in hooks.py, site_rule_query_conditions / site_rule_has_permission) applies them,
returning straight away for any doctype that has no rule. A doctype the code registry routes through
(a reverse path's source) stays here in code: a rule can be switched off, and the scoping that
passes through it would then open up.

New dependency access = a registry path here + a row in docs/permission-exceptions.md.
"""

import frappe

from buildsuite_core.permissions.roles import (
	ACCOUNTANT,
	BUILDSUITE_ADMINISTRATOR,
	DIRECTOR,
	FOREMAN,
	PM,
	PROCUREMENT_OFFICER,
	QS,
	SITE_ENGINEER,
	STORE_KEEPER,
)

PROJECT = "Project"
HIDDEN = "hidden"
VISIBLE = "visible"

QUERY_HOOK = "buildsuite_core.permissions.project_scope.scope_query_conditions"
HAS_PERMISSION_HOOK = "buildsuite_core.permissions.project_scope.scope_has_permission"
SITE_RULE_QUERY_HOOK = "buildsuite_core.permissions.project_scope.site_rule_query_conditions"
SITE_RULE_HAS_PERMISSION_HOOK = "buildsuite_core.permissions.project_scope.site_rule_has_permission"

# The roles that maintain a party master see all of it, and what hangs off it (its addresses and
# contacts): they create the supplier a new order goes to, or the customer a new project is for,
# before it reaches any project. Static on purpose, so a right added later for a dependency (the
# Estimator's Customer create, to convert a lead) stays scoped.
MAINTAINER_ROLES = {
	"Supplier": (
		BUILDSUITE_ADMINISTRATOR,
		DIRECTOR,
		PROCUREMENT_OFFICER,
		ACCOUNTANT,
	),
	"Customer": (
		BUILDSUITE_ADMINISTRATOR,
		DIRECTOR,
		ACCOUNTANT,
	),
}

# Procurement and finance documents: a user whose persona's Document visibility is "All projects'
# documents" sees every one, whatever their project visibility (seeded for the Procurement Officer,
# who runs every order, receipt and request, the Accountant, every bill and invoice, and the
# Director and the admins; a user with no persona, by the company-wide roles,
# permissions.project.document_visibility). Others follow their projects.
COMPANY_WIDE_DOCTYPES = (
	"Purchase Order",
	"Purchase Receipt",
	"Material Request",
	"Subcontractor Work Order",
	"Purchase Invoice",
	"Sales Invoice",
	"Client Bill",
)

# The roles that pick a party from the whole list see every record of it, but reach no further:
# the party's addresses and contacts still follow their projects. The site team record a delivery
# with no purchase order (BuildSuite Field's unmatched delivery) and so pick its supplier from the
# whole list; the PM and the QS raise orders and work orders to any supplier or subcontractor (and
# edit them), and the PM opens a project for any customer.
PICKER_ROLES = {
	"Supplier": (
		SITE_ENGINEER,
		FOREMAN,
		STORE_KEEPER,
		PM,
		QS,
	),
	"Customer": (PM,),
}

# A record the user raised stays theirs to see (a request raised before they left the team).
_PROCUREMENT_PATHS = ("owner", "project", "items.project")
_PARTY_LINKS = "links.link_name -> Customer|Supplier|Lead"

REGISTRY = {
	# Procurement: project is mandatory on the header, so an unlinked record is a legacy one.
	"Purchase Order": {"paths": _PROCUREMENT_PATHS, "unlinked": HIDDEN},
	"Purchase Receipt": {"paths": _PROCUREMENT_PATHS, "unlinked": HIDDEN},
	"Material Request": {"paths": _PROCUREMENT_PATHS, "unlinked": HIDDEN},
	"Subcontractor Work Order": {"paths": ("owner", "project"), "unlinked": HIDDEN},
	# Money: a bill or invoice with no project (rent, utilities, overheads) stays visible.
	"Purchase Invoice": {"paths": _PROCUREMENT_PATHS, "unlinked": VISIBLE},
	"Sales Invoice": {"paths": _PROCUREMENT_PATHS, "unlinked": VISIBLE},
	"Client Bill": {"paths": ("owner", "project"), "unlinked": HIDDEN},
	# Parties: visible through a document on one of the user's projects, a lead they may read, or
	# because they created it. A party that reaches none of those is hidden.
	"Supplier": {
		"paths": (
			"owner",
			"<Purchase Order.supplier",
			"<Purchase Receipt.supplier",
			"<Purchase Invoice.supplier",
			"<Subcontractor Work Order.subcontractor",
		),
		"unlinked": HIDDEN,
	},
	"Customer": {
		"paths": ("owner", "lead_name", "<Project.customer", "<Sales Invoice.customer"),
		"unlinked": HIDDEN,
	},
	# Addresses and contacts follow the party (or lead) they belong to. A company's own addresses
	# stay visible to everyone who may read addresses.
	"Address": {
		"paths": (
			"owner",
			"flag:is_your_company_address",
			"links.link_name -> Customer|Supplier|Lead|Company",
		),
		"unlinked": HIDDEN,
	},
	"Contact": {"paths": ("owner", _PARTY_LINKS), "unlinked": HIDDEN},
}

SCOPED_DOCTYPES = tuple(REGISTRY)

# What a path may reach besides a registered doctype.
_GATE_TARGETS = (PROJECT, "Company", "Lead")


# --------------------------------------------------------------------------------------------- #
# Path grammar
# --------------------------------------------------------------------------------------------- #
class Path:
	__slots__ = ("field", "kind", "raw", "source", "table", "targets")

	def __init__(self, raw, kind, field=None, table=None, source=None, targets=()):
		self.raw, self.kind, self.field, self.table = raw, kind, field, table
		self.source, self.targets = source, tuple(targets)

	def __repr__(self):
		return f"Path({self.raw!r})"


def parse_path(raw):
	"""One path string into a Path. Raises ValueError on anything the grammar does not know."""
	text = raw.strip()
	if text == "owner":
		return Path(raw, "owner")
	if text.startswith("flag:"):
		field = text[5:].strip()
		if not field.isidentifier():
			raise ValueError(f"bad flag path {raw!r}")
		return Path(raw, "flag", field=field)
	if text.startswith("<"):
		source, _, field = text[1:].rpartition(".")
		if not source or not field.isidentifier():
			raise ValueError(f"bad reverse path {raw!r}")
		return Path(raw, "reverse", field=field, source=source.strip())
	if "->" in text:
		left, _, right = text.partition("->")
		table, _, field = left.strip().partition(".")
		targets = [t.strip() for t in right.split("|") if t.strip()]
		if not (table.isidentifier() and field.isidentifier() and targets):
			raise ValueError(f"bad dynamic link path {raw!r}")
		return Path(raw, "dynamic", field=field, table=table, targets=targets)
	if "." in text:
		table, _, field = text.partition(".")
		if not (table.isidentifier() and field.isidentifier()):
			raise ValueError(f"bad child path {raw!r}")
		return Path(raw, "child", field=field, table=table)
	if not text.isidentifier():
		raise ValueError(f"bad field path {raw!r}")
	return Path(raw, "field", field=text)


def _validate_registry(registry):
	"""Grammar and target check, at import (fields are checked against the meta in compile_all)."""
	parsed = {}
	for doctype, spec in registry.items():
		if spec.get("unlinked") not in (HIDDEN, VISIBLE):
			raise ValueError(f"{doctype}: unlinked must be {HIDDEN!r} or {VISIBLE!r}")
		paths = tuple(parse_path(p) for p in spec["paths"])
		for path in paths:
			if path.kind == "reverse" and path.source not in registry and path.source != PROJECT:
				raise ValueError(f"{doctype}: {path.raw!r} points from an unregistered doctype")
			for target in path.targets:
				if target not in registry and target not in _GATE_TARGETS:
					raise ValueError(f"{doctype}: {path.raw!r} reaches an unknown target {target!r}")
		parsed[doctype] = paths
	return parsed


_PATHS = _validate_registry(REGISTRY)


# --------------------------------------------------------------------------------------------- #
# Site rules (Project Scope Settings)
# --------------------------------------------------------------------------------------------- #
SETTINGS_DOCTYPE = "Project Scope Settings"
RULE_DOCTYPE = "Project Scope Rule"
SITE_RULES_CACHE_KEY = "bs_project_scope_site_rules"
_SITE_RULE_PATHS = tuple(parse_path(p) for p in ("owner", "project"))
# The rule's "Records without a project" option, as the registry's `unlinked`.
UNLINKED_OPTIONS = {"Hidden": HIDDEN, "Visible": VISIBLE}


def has_project_link(doctype):
	"""Whether `doctype`'s own `project` field (standard or custom) is a Link to Project."""
	df = frappe.get_meta(doctype).get_field("project")
	return bool(df and df.fieldtype == "Link" and df.options == PROJECT)


def site_rules():
	"""{doctype: HIDDEN | VISIBLE} for every enabled site rule, cached until the settings change."""
	rules = frappe.cache.get_value(SITE_RULES_CACHE_KEY)
	if rules is None:
		rules = _load_site_rules()
		frappe.cache.set_value(SITE_RULES_CACHE_KEY, rules)
	return rules


def clear_site_rules_cache():
	frappe.cache.delete_value(SITE_RULES_CACHE_KEY)


def _load_site_rules():
	if not frappe.db.table_exists(RULE_DOCTYPE):  # before the migrate that adds it
		return {}
	rule = frappe.qb.DocType(RULE_DOCTYPE)
	rows = (
		frappe.qb.from_(rule)
		.select(rule.document_type, rule.records_without_project)
		.where(
			(rule.parent == SETTINGS_DOCTYPE)
			& (rule.parenttype == SETTINGS_DOCTYPE)
			& (rule.parentfield == "rules")
			& (rule.enabled == 1)
		)
		.run(as_dict=True)
	)
	rules = {}
	for row in rows:
		doctype = row.document_type
		# A rule the code registry took over, or whose doctype or project field has gone (an app
		# removed), is skipped: one stale row must not break every list on the site.
		if not doctype or doctype in REGISTRY or not frappe.db.exists("DocType", doctype):
			continue
		if not has_project_link(doctype):
			continue
		rules[doctype] = UNLINKED_OPTIONS.get(row.records_without_project, HIDDEN)
	return rules


def scoped_doctypes():
	"""Every doctype the registry narrows: the code entries and the enabled site rules."""
	return (*REGISTRY, *site_rules())


def _is_registered(doctype):
	return doctype in REGISTRY or doctype in site_rules()


def _paths(doctype):
	return _PATHS[doctype] if doctype in REGISTRY else _SITE_RULE_PATHS


def _unlinked(doctype):
	return REGISTRY[doctype]["unlinked"] if doctype in REGISTRY else site_rules().get(doctype, HIDDEN)


# --------------------------------------------------------------------------------------------- #
# Who is narrowed, and how
# --------------------------------------------------------------------------------------------- #
class _Ctx:
	"""What shapes the compiled condition for one user: which party masters they maintain and
	how they may read leads. The user themselves is a placeholder filled in at the end."""

	__slots__ = ("_n", "exempt", "lead", "listed")

	def __init__(self, exempt, lead, listed=()):
		self.exempt, self.lead, self._n = frozenset(exempt), lead, 0
		# Doctypes whose own list and records are not narrowed (pickers); not followed further.
		self.listed = frozenset(listed) | self.exempt

	@property
	def key(self):
		return (tuple(sorted(self.exempt)), self.lead)

	def alias(self):
		self._n += 1
		return f"bs_scope_{self._n}"


def _lead_mode(user):
	"""all | own | none: the user's read on Lead, as Frappe resolves it from their roles."""
	if not frappe.db.exists("DocType", "Lead"):
		return "none"
	perms = frappe.permissions.get_role_permissions(frappe.get_meta("Lead"), user=user)
	if not perms.get("read"):
		return "none"
	return "own" if "read" in (perms.get("if_owner") or {}) else "all"


def _context(user):
	"""None when the user is not narrowed at all, else their _Ctx."""
	from buildsuite_core.permissions.project import _is_scoped

	if not user or user in ("Administrator", "Guest"):
		return None
	# Portal users (ERPNext's customer / supplier portal) are left to Frappe's own rules.
	if frappe.get_cached_value("User", user, "user_type") != "System User":
		return None
	if not _is_scoped(user):
		return None
	from buildsuite_core.permissions.project import sees_every_projects_documents

	roles = set(frappe.get_roles(user))
	exempt = {doctype for doctype, by in MAINTAINER_ROLES.items() if roles & set(by)}
	if sees_every_projects_documents(user):
		exempt.update(COMPANY_WIDE_DOCTYPES)
		exempt.update(site_rules())
	listed = {doctype for doctype, by in PICKER_ROLES.items() if roles & set(by)}
	# (A picker's own list is unscoped; what it reaches still goes through the compiler below.)
	return _Ctx(exempt, _lead_mode(user), listed)


def is_narrowed(doctype, user=None):
	"""Whether `user`'s view of `doctype` is narrowed by the registry."""
	ctx = _context(user or frappe.session.user)
	return bool(ctx) and _is_registered(doctype) and doctype not in ctx.listed


# --------------------------------------------------------------------------------------------- #
# Compiler: criteria built with frappe.qb
# --------------------------------------------------------------------------------------------- #
_TRUE, _FALSE = "TRUE", "FALSE"  # constant results, folded away before rendering
_USER_TOKEN = "__bs_scope_user__"


def _user_term():
	from pypika.terms import Term

	class _User(Term):
		"""The user, filled in later: a placeholder when compiling for the cache, frappe.db.escape'd
		when run directly."""

		def __init__(self, value=None):
			super().__init__()
			self.value = value

		def get_sql(self, **kwargs):
			return frappe.db.escape(self.value) if self.value else _USER_TOKEN

	return _User


# Criteria overload ==, so constants are only ever compared by identity (`is`).
def _or(*criteria):
	out = None
	for c in criteria:
		if c is _TRUE:
			return _TRUE
		if c is _FALSE or c is None:
			continue
		out = c if out is None else (out | c)
	return _FALSE if out is None else out


def _and(*criteria):
	out = None
	for c in criteria:
		if c is _FALSE:
			return _FALSE
		if c is _TRUE or c is None:
			continue
		out = c if out is None else (out & c)
	return _TRUE if out is None else out


def _f(table, fieldname):
	"""A column of `table` (frappe.qb replaces pypika's Table.field())."""
	from pypika.terms import Field

	return Field(fieldname, table=table)


def _is_set(term):
	return term.isnotnull() & (term != "")


class _Compiler:
	"""Builds the condition as uncorrelated sets: each path is `column IN (SELECT ...)`, where the
	innermost set is the user's projects (Project Team by user). The database works each set out
	once, from the indexes on `project` and `user`, instead of probing every row of the list."""

	def __init__(self, ctx, user_term):
		self.ctx, self.user = ctx, user_term

	def record(self, doctype, table, top=False, stack=()):
		"""The condition on `table` (a row of `doctype`) that makes it visible."""
		if doctype == PROJECT:
			return _f(table, "name").isin(self.projects())
		if doctype in self.ctx.exempt:
			return _TRUE
		if doctype in stack:  # a cycle reaches nothing new
			return _FALSE
		stack = (*stack, doctype)
		paths = _paths(doctype)
		reach = _or(*(self.path(doctype, table, p, stack) for p in paths))
		if top and _unlinked(doctype) == VISIBLE:
			reach = _or(reach, self.unlinked(doctype, table, paths))
		return reach

	def projects(self):
		"""The names of the projects the user is on."""
		team = frappe.qb.DocType("Project Team").as_(self.ctx.alias())
		return (
			frappe.qb.from_(team)
			.select(_f(team, "parent"))
			.where((_f(team, "user") == self.user) & (_f(team, "parenttype") == PROJECT))
		)

	def names(self, target, stack):
		"""The names of the visible `target` records: a query, or _TRUE (any) / _FALSE (none)."""
		if target == "Company":
			return _TRUE
		if target == "Lead":
			if self.ctx.lead == "all":
				return _TRUE
			if self.ctx.lead == "own":
				lead = frappe.qb.DocType("Lead").as_(self.ctx.alias())
				return frappe.qb.from_(lead).select(_f(lead, "name")).where(_f(lead, "owner") == self.user)
			return _FALSE
		if target == PROJECT:
			return self.projects()
		if target in self.ctx.exempt:
			return _TRUE
		row = frappe.qb.DocType(target).as_(self.ctx.alias())
		reach = self.record(target, row, stack=stack)
		if reach is _TRUE or reach is _FALSE:
			return reach
		return frappe.qb.from_(row).select(_f(row, "name")).where(reach)

	def _in(self, term, target, stack):
		"""`term` names a visible `target` record."""
		names = self.names(target, stack)
		if names is _FALSE:
			return _FALSE
		if names is _TRUE:
			return _is_set(term)
		return term.isin(names)

	def path(self, doctype, table, path, stack):
		if path.kind == "owner":
			return _f(table, "owner") == self.user
		if path.kind == "flag":
			return _f(table, path.field) == 1
		if path.kind == "field":
			return self._in(_f(table, path.field), _link_target(doctype, path.field), stack)
		if path.kind == "child":
			child_doctype = _child_doctype(doctype, path.table)
			row = frappe.qb.DocType(child_doctype).as_(self.ctx.alias())
			reach = self._in(_f(row, path.field), _link_target(child_doctype, path.field), stack)
			if reach is _FALSE:
				return _FALSE
			return _f(table, "name").isin(
				frappe.qb.from_(row)
				.select(_f(row, "parent"))
				.where(
					_and(
						_f(row, "parenttype") == doctype,
						_f(row, "parentfield") == path.table,
						reach,
					)
				)
			)
		if path.kind == "dynamic":
			child_doctype = _child_doctype(doctype, path.table)
			type_field = _dynamic_type_field(child_doctype, path.field)
			row = frappe.qb.DocType(child_doctype).as_(self.ctx.alias())
			per_target = _or(
				*(
					_and(_f(row, type_field) == target, self._in(_f(row, path.field), target, stack))
					for target in path.targets
				)
			)
			if per_target is _FALSE:
				return _FALSE
			return _f(table, "name").isin(
				frappe.qb.from_(row)
				.select(_f(row, "parent"))
				.where(
					_and(
						_f(row, "parenttype") == doctype,
						_f(row, "parentfield") == path.table,
						per_target,
					)
				)
			)
		if path.kind == "reverse":
			source = frappe.qb.DocType(path.source).as_(self.ctx.alias())
			reach = self.record(path.source, source, stack=stack)
			if reach is _FALSE:
				return _FALSE
			return _f(table, "name").isin(
				frappe.qb.from_(source)
				.select(_f(source, path.field))
				.where(_and(_is_set(_f(source, path.field)), reach))
			)
		raise ValueError(f"unknown path kind {path.kind}")

	def unlinked(self, doctype, table, paths):
		"""None of the record's project links (field and child paths) is set."""
		empty = []
		for path in paths:
			if path.kind == "field":
				empty.append(_f(table, path.field).isnull() | (_f(table, path.field) == ""))
			elif path.kind == "child":
				child_doctype = _child_doctype(doctype, path.table)
				row = frappe.qb.DocType(child_doctype).as_(self.ctx.alias())
				empty.append(
					_f(table, "name").notin(
						frappe.qb.from_(row)
						.select(_f(row, "parent"))
						.where(
							(_f(row, "parenttype") == doctype)
							& (_f(row, "parentfield") == path.table)
							& _is_set(_f(row, path.field))
						)
					)
				)
		return _and(*empty) if empty else _FALSE


def _link_target(doctype, fieldname):
	df = frappe.get_meta(doctype).get_field(fieldname)
	if not df or df.fieldtype != "Link":
		raise ValueError(f"{doctype}.{fieldname} is not a Link field")
	if df.options not in REGISTRY and df.options not in _GATE_TARGETS:
		raise ValueError(f"{doctype}.{fieldname} links to {df.options}, which the registry cannot follow")
	return df.options


def _child_doctype(doctype, table_field):
	df = frappe.get_meta(doctype).get_field(table_field)
	if not df or df.fieldtype not in ("Table", "Table MultiSelect"):
		raise ValueError(f"{doctype}.{table_field} is not a table field")
	return df.options


def _dynamic_type_field(child_doctype, fieldname):
	df = frappe.get_meta(child_doctype).get_field(fieldname)
	if not df or df.fieldtype != "Dynamic Link":
		raise ValueError(f"{child_doctype}.{fieldname} is not a Dynamic Link field")
	return df.options


def _render(criterion):
	quote = '"' if frappe.db.db_type == "postgres" else "`"
	return "(" + criterion.get_sql(quote_char=quote, with_namespace=True, subquery=True) + ")"


# Compiled conditions, per site, doctype, shape (_Ctx.key) and `unlinked`. The registry is code, so
# an entry only goes stale when the code changes (a restart); a site rule's condition depends only
# on its own `unlinked`, which is in the key.
_COMPILED = {}


def _compiled(doctype, ctx):
	key = (frappe.local.site, doctype, ctx.key, _unlinked(doctype))
	if key not in _COMPILED:
		reach = _Compiler(ctx, _user_term()()).record(doctype, frappe.qb.DocType(doctype), top=True)
		_COMPILED[key] = reach if isinstance(reach, str) else _render(reach)
	return _COMPILED[key]


def compile_all():
	"""Compile every registered doctype for a few shapes (tests and a health check): raises on a
	path whose field or doctype is not there."""
	out = {}
	for doctype in REGISTRY:
		for exempt in ((), tuple(MAINTAINER_ROLES), (*MAINTAINER_ROLES, *COMPANY_WIDE_DOCTYPES)):
			for lead in ("all", "own", "none"):
				out[(doctype, exempt, lead)] = _compiled(doctype, _Ctx(exempt, lead))
	return out


# --------------------------------------------------------------------------------------------- #
# The hooks
# --------------------------------------------------------------------------------------------- #
def scope_query_conditions(user=None, doctype=None):
	"""permission_query_conditions for every registered doctype (Frappe passes doctype=)."""
	user = user or frappe.session.user
	if not _is_registered(doctype):
		return ""
	ctx = _context(user)
	if ctx is None or doctype in ctx.listed:
		return ""
	sql = _compiled(doctype, ctx)
	if sql == _TRUE:
		return ""
	if sql == _FALSE:
		return "1=0"
	return sql.replace(_USER_TOKEN, frappe.db.escape(user))


def scope_has_permission(doc, ptype=None, user=None):
	"""has_permission for every registered doctype: False when the record reaches nothing the user
	may see. Never grants (Frappe only acts on False)."""
	user = user or frappe.session.user
	doctype = doc.get("doctype") if doc else None
	if not _is_registered(doctype):
		return True
	ctx = _context(user)
	if ctx is None or doctype in ctx.listed:
		return True
	name = doc.get("name")
	if name and not doc.get("__islocal") and frappe.db.exists(doctype, name):
		return record_visible(doctype, name, user, ctx)
	# A record not saved yet is left to the DocPerms and the doctype's own validation: the registry
	# narrows what a user sees and changes, not what they may raise.
	return True


def site_rule_query_conditions(user=None, doctype=None):
	"""The wildcard ("*") permission_query_conditions: a site rule's doctype only. Runs for every
	doctype on every list, so anything without a rule returns at once; the code registry's doctypes
	have their own hook."""
	if not doctype or doctype in REGISTRY or doctype not in site_rules():
		return ""
	return scope_query_conditions(user, doctype)


def site_rule_has_permission(doc, ptype=None, user=None):
	"""The wildcard ("*") has_permission: a site rule's doctype only (deny only, never grants)."""
	doctype = doc.get("doctype") if doc else None
	if not doctype or doctype in REGISTRY or doctype not in site_rules():
		return True
	return scope_has_permission(doc, ptype, user)


def record_visible(doctype, name, user=None, ctx=None):
	"""Whether the stored record passes the same condition the list applies."""
	user = user or frappe.session.user
	ctx = ctx or _context(user)
	if ctx is None or doctype in ctx.listed:
		return True
	if doctype == PROJECT:
		from buildsuite_core.permissions.project import _is_project_member

		return _is_project_member(user, name)
	table = frappe.qb.DocType(doctype)
	reach = _Compiler(_Ctx(ctx.exempt, ctx.lead), _user_term()(user)).record(doctype, table, top=True)
	if reach is _TRUE:
		return True
	if reach is _FALSE:
		return False
	query = (
		frappe.qb.from_(table).select(_f(table, "name")).where((_f(table, "name") == name) & reach).limit(1)
	)
	return bool(query.run())
