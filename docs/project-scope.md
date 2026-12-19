# Project scope: who sees which project's documents

A user who works on some projects should see those projects' orders, bills and invoices, and not
another project's. This page explains how BuildSuite narrows records to a user's projects, and how
an administrator scopes more document types from the Desk without a code change.

Related: [permission-exceptions.md](permission-exceptions.md) lists every grant and carve-out the
scoping relies on.

## The three settings that decide it

| Setting | Where | What it decides |
| --- | --- | --- |
| **Project Visibility** | Persona | Which projects the user sees: all, all until added to a team, or team projects only |
| **Document Visibility** | Persona | Whether the user sees every project's documents, or only those of the projects they see |
| **Project Scope Settings** | Desk, Single doctype | Which extra document types are narrowed by their own `project` field |

Role permissions (DocPerms) still decide what a user may open and do. Scoping only narrows: it never
grants a read the DocPerms don't give.

### Project Visibility (persona)

`Persona.project_visibility`, resolved by `permissions/project.project_visibility(user)`:

| Value | Meaning |
| --- | --- |
| All projects | Never narrowed |
| All projects until added to a team | Sees everything until they join any project team, then only their teams |
| Team projects only | Only projects whose team they are on |

Administrator and System Manager (`roles.ALWAYS_ALL_ROLES`) always see all projects. A user with no
persona falls back to a role-based rule (`visibility_from_roles`).

A user is **narrowed** (`project._is_scoped`) when their visibility is "Team projects only", or
"until added to a team" and they are on at least one team.

### Document Visibility (persona)

`Persona.document_visibility` (label "Document Visibility", required):

| Value | Meaning |
| --- | --- |
| Follow project visibility (default) | Sees the documents of the projects they see |
| All projects' documents | Sees every project's documents, even when they see only their team's projects |

This lets the Accountant pay every project's bills and the Procurement Officer run every project's
orders, while both stay on one project's team for everything else.

Seed values (`persona/seed_personas.py`, `DEFAULT_DOCUMENT_VISIBILITY`):

| Persona | Document Visibility |
| --- | --- |
| Director / Owner, System Manager (Admin), BuildSuite Administrator | All projects' documents |
| Procurement Officer, Accountant | All projects' documents |
| Everyone else | Follow project visibility |

Resolution, `permissions/project.document_visibility(user)`:

1. Administrator, or a role in `ALWAYS_ALL_ROLES`: all.
2. The user's persona has a value: "All projects' documents" wins. With "Follow project
   visibility", a company-wide role the admin gave this user on top of the persona (one the persona
   does not grant) still shows every project's documents.
3. No persona: all when the user holds a role in `roles.COMPANY_WIDE_DOCUMENT_ROLES`
   (BuildSuite Administrator, Director, Procurement Officer, Accountant), else follow.

`sees_every_projects_documents(user)` is the yes/no form used by the scoping code. The older
Purchase Order hook (`permissions/purchase_order.is_po_scoped`) reads the same setting.

**Where to set it.** In the SPA: Settings > Personas, the "Document visibility" select next to
Project visibility (`views/settings/PersonaDetailView.vue`, `NewPersonaView.vue`, saved through
`api/persona.py` `save_persona`). In the Desk: the Persona form.

Patch `seed_persona_document_visibility` filled the field once on existing sites: the seeded
personas got the values above, any other persona the value its roles gave it.

## The code registry

`permissions/project_scope.py` holds `REGISTRY`, a map from doctype to the **paths** that lead from
a record to a project. A record is visible when any path reaches something the user may see.

| Doctype | Paths | Record with no project |
| --- | --- | --- |
| Purchase Order, Purchase Receipt, Material Request | `owner`, `project`, `items.project` | hidden |
| Subcontractor Work Order | `owner`, `project` | hidden |
| Purchase Invoice, Sales Invoice | `owner`, `project`, `items.project` | visible (overheads) |
| Supplier | `owner`, reverse links from PO, PR, PI and Subcontractor Work Order | hidden |
| Customer | `owner`, `lead_name`, reverse links from Project and Sales Invoice | hidden |
| Address, Contact | `owner`, dynamic links to a visible party or lead (Address: also company addresses) | hidden |

Path grammar (see the module docstring for the full list): `project` is a Link field,
`items.project` a Link on a child row, `<Purchase Order.supplier` a reverse link from another
registered doctype, `links.link_name -> Customer|Lead` a Dynamic Link, `owner` the creator,
`flag:is_your_company_address` a set Check field.

One compiler builds both Frappe hooks from the paths, so a list and a single record never disagree:

- `scope_query_conditions`: a `permission_query_conditions` hook. It returns `IN (SELECT ...)`
  subqueries built with `frappe.qb`, compiled once per doctype and user shape and cached in the
  process (`_COMPILED`). The user is filled in with `frappe.db.escape`.
- `scope_has_permission`: a `has_permission` hook that runs the same condition against the one
  stored record. It can only deny. An unsaved record is left to the DocPerms.

`hooks.py` adds both hooks to every doctype in `SCOPED_DOCTYPES`, after any hook the doctype already
has (both must pass).

Three carve-outs in `project_scope.py`:

- `MAINTAINER_ROLES`: the roles that maintain the Supplier or Customer master see all of it, with
  its addresses and contacts.
- `COMPANY_WIDE_DOCTYPES`: the six project documents (PO, PR, MR, Subcontractor Work Order, PI,
  SI) that a user with "All projects' documents" sees in full.
- `PICKER_ROLES`: roles that pick a party from the whole list see every Supplier (or Customer) but
  reach no further: that party's addresses and contacts still follow their projects.

Never narrowed: Administrator, Guest, portal (website) users, and anyone `_is_scoped` says is not
narrowed.

## Project Scope Settings (Desk rules)

An administrator scopes any other doctype whose own `project` field links to Project, from the Desk.

### Using it

1. Open **Project Scope Settings** in the Desk (search for it in the awesome bar, or go to
   `/app/project-scope-settings`). System Manager and BuildSuite Administrator only.
2. Add a row to **Scoped document types**: pick the **Document Type**, choose **Records Without a
   Project** (Hidden or Visible), keep **Enabled** ticked.
3. Save. A message lists the personas that now see only their projects' records of that doctype.

From then on, a narrowed user sees that doctype's records on their projects plus the records they
created. A user with "All projects' documents" sees them all. Untick **Enabled** to switch a rule off
without losing it.

The **Built in (always scoped)** section lists the code registry's doctypes and why each stays in
code (read-only, filled by `built_in_scoped_doctypes`).

### Data model

**Project Scope Settings** (Single, module BuildSuite Core, Track Changes on, so every change has a
Version record)

| Field | Type | Notes |
| --- | --- | --- |
| `rules` | Table → Project Scope Rule | The rules |
| `built_in_html` | HTML | The read-only list of code-registry doctypes |

**Project Scope Rule** (child table)

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `document_type` | Link → DocType | | Required. Picker filtered by `search_doctypes` |
| `records_without_project` | Select: Hidden / Visible | Hidden | What a narrowed user sees when `project` is empty |
| `enabled` | Check | 1 | |
| `is_standard` | Check, read-only | 0 | Set only on rows BuildSuite ships |

A rule becomes one more registry entry with paths `("owner", "project")` and its own `unlinked`.
Rules have no role lists: the persona's Document Visibility is the only override.

### Which doctypes can be a rule

`rule_problem(doctype)` in `project_scope_settings.py` refuses a doctype that:

- does not exist, or is a child table, Single or virtual;
- is in the code registry (`REGISTRY`);
- already has a `permission_query_conditions` or `has_permission` hook of its own in any app
  (Project, Task, Stock Entry and so on), so two rules never fight;
- has no `project` field that is a Link to Project (a standard field or a Custom Field).

The picker (`search_doctypes`, wired by `frm.set_query` in `project_scope_settings.js`) lists
doctypes with a `project` DocField or Custom Field linking to Project, less those `rule_problem`
refuses and those already listed. `validate` runs the same check again and refuses duplicates, so a
bad row can't be saved through the API either.

Why Subcontractor Work Order is not a rule: Supplier scoping passes through it
(`<Subcontractor Work Order.subcontractor`). If it were a rule and an admin switched it off, every
subcontractor with any work order would become visible. A doctype the registry routes through stays
in code.

### Standard rules

`STANDARD_RULES` ships **Subcontractor Bill** (Hidden). It is added by `seed_standard_rules`, which
runs on install (`install.py`) and from patch `seed_project_scope_rules`, and only when the settings
have no row for that doctype, enabled or not.

A standard row can be disabled but not removed, and its document type can't be changed
(`_keep_standard_rows`). Because a disabled standard row stays in the table, the seed never re-adds
or re-enables a rule a site switched off. Only the seed (`flags.seeding`) can mark a row standard.

### How a rule is applied

`hooks.py` adds one wildcard (`"*"`) hook of each kind:

```python
permission_query_conditions["*"] -> project_scope.site_rule_query_conditions
has_permission["*"]              -> project_scope.site_rule_has_permission
```

They run for every doctype, so they return at once for a doctype with no rule or one in the code
registry. The enabled rules come from `site_rules()`, cached in Redis under `SITE_RULES_CACHE_KEY`.
`ProjectScopeSettings.on_update` clears that cache, so a change applies on the next request in every
worker, with no restart. A stale row (doctype removed, field gone, now in the registry) is skipped,
so it can't break every list on the site.

On save, for each newly enabled rule:

- a background job (`add_project_indexes`, enqueued after commit, since DDL commits) adds an index
  on the doctype's `project` column when it has none;
- `_warn_who_is_narrowed` lists the enabled personas that will now see only their projects'
  records: personas whose project visibility is not "All projects", whose document visibility is not
  "All projects' documents", and whose roles can read the doctype.

## What is not filtered

- **Raw reads.** `frappe.db.sql`, `frappe.qb` and `frappe.get_all` skip
  `permission_query_conditions`. This is true for the code registry and the rules alike. Code that
  must respect the scope reads with `frappe.get_list` (as `supplier_bill.list_payables` and
  `payables_summary` do) or applies the scope itself (`purchase_order.scoped_projects`).
- **Query and script reports** that read with raw SQL.
- **Header project only.** A rule follows the doctype's own `project` field. A doctype that carries
  its project on its rows, or that other scoping passes through, needs a code-registry entry.

## Extending it

- **A new header-`project` doctype that no other scoping passes through:** ship it as a standard
  rule (add it to `STANDARD_RULES` plus a patch that calls `seed_standard_rules`), or leave it to
  sites to add.
- **A doctype reached through child rows, reverse links or dynamic links:** add a `REGISTRY` entry.
  Paths are checked at import (`_validate_registry`) and against the meta by `compile_all`. Add a
  row to [permission-exceptions.md](permission-exceptions.md) for any new dependency access.
- **A new document type that should follow Document Visibility in code:** add it to
  `COMPANY_WIDE_DOCTYPES`.

## Tests

- `tests/test_project_scope.py`: the registry, the carve-outs and Document Visibility.
- `tests/test_project_scope_settings.py`: the picker, save checks, standard rows, the seed patch,
  Subcontractor Bill scoping (`get_list`, `has_permission`, the payables list), Hidden / Visible,
  switching a rule off, and the wildcard hooks.
