# Shared helpers

Small modules that hold logic several features used to copy. Call these instead of writing a
new copy. Each keeps the behaviour its callers had: where two callers always differed, the
difference is an explicit option, not a silent change.

| You need | Call |
|---|---|
| Store a picked cost code on a document or line | `utils/cost_code.to_fields(code, prefix)` |
| Return a stored cost code to the SPA as a picker object | `utils/cost_code.from_fields(row, prefix, coded_by=...)` |
| Copy a code from one document to another, or blank NULLs in a flat read | `utils/cost_code.copy(row, prefix, to_prefix)` |
| Blank a code | `utils/cost_code.clear(obj, prefix)` |
| A project's valid cost codes (server side, no permission check) | `utils/cost_code.project_codes(project)` |
| A project's valid cost codes for a user (Project read) | `api/subcontract.get_project_cost_codes` (whitelisted) |
| Check a stored code is on the approved estimate | `utils/cost_code.validate(project, obj, where, ...)` |
| Every Approved BOQ of a project | `utils/boq_lookup.approved_boqs(project)` |
| The Approved BOQ with the highest revision, or its planned amount | `utils/boq_lookup.approved_boq(project)`, `approved_boq_amount(project)` |
| Planned per BOQ group code | `utils/cost_position.budget_by_code(project)` |
| Committed per group code / per item code | `utils/cost_position.committed_by_code(project)`, `committed_by_item(project)` |
| Actual per group and item code | `utils/cost_position.actual_by_code(project)` |
| Budget, committed, actual and available for one code | `utils/cost_position.code_balance(project, code)` |
| How much of a resource the estimate allows / has been consumed on a BOQ line | `utils/cost_position.allowed_qty(...)`, `consumed_qty(...)` |
| The rate the estimate froze for a resource on a BOQ line | `utils/cost_position.frozen_rate(...)` |
| Who approves going over the estimate | `utils/cost_position.approval_route(...)` (nobody yet) |
| How much of the project tree a user sees (their persona's Project visibility) | `permissions/project.project_visibility(user)` |
| Whether a user sees every project's documents (their persona's Document visibility) | `permissions/project.sees_every_projects_documents(user)`, `document_visibility(user)` |
| A role name in Python | `permissions/roles.py` constant (`PM`, `SYSTEM_MANAGER`, ...) |
| A set of roles a check or a grant uses | `permissions/roles.py` group (`ADMIN_ROLES`, `LEADERSHIP_ROLES`, ...) |

## `utils/cost_code.py`: cost-code values

A cost code is stored as four fields: `cost_code_type` (`Group` or `Item`), `cost_code_group`,
`cost_code_item`, `cost_code_label` (`FIELDS`). BuildSuite doctypes store them as they are;
ERPNext doctypes carry them as custom fields, so pass `prefix="custom_"` for Purchase Order Item,
Material Request Item, RFQ and Supplier Quotation Item, Stock Entry, Journal Entry Account and
Timesheet Detail. The SPA and the API use the picker object
`{type: "group" | "item", group_code, item_code, label}` (`CostCodePicker.vue`); its shape does not
change.

- `to_fields(code, prefix="")`: picker to fields. `None`, `{}` or a non-dict give four blanks. Only a
  lowercase `"item"` type stores `Item`; anything else stores `Group` (so lowercase an estimate
  entry's `"Item"` before passing it). Nothing is checked here.
- `from_fields(row, prefix="", coded_by="label", fallback_prefix=None)`: fields to picker, or
  `None`. `coded_by="label"` (procurement lines, expense lines, timesheet rows) treats a row with a
  label as coded; `coded_by="codes"` (labour registers) one with a group or an item. Those readers
  have always differed, so pick the one your doctype uses. `fallback_prefix` reads a second code
  stored on the same row when the row's own is blank (labour rows read their sheet's header code as
  `fa_cost_code_*`).
- `copy(row, prefix="", to_prefix="")`: the four values, each blank as `""` (no row: four blanks).
- `clear(obj, prefix="")`: blank the four fields.
- `project_codes(project)`: every group then every item of every Approved BOQ of the project, as
  `{type: "Group" | "Item", group_code, item_code, label}` (Title-case type, `item_code: ""` for a
  group, labels `"<code> · <name>"`). No permission check: use it to validate a save. A user-facing
  read goes through `api/subcontract.get_project_cost_codes`, which checks Project read
  (`api/subcontract.project_cost_codes` is kept as a wrapper).
- `find(codes, group_code, item_code)`: the estimate entry a stored code matches (item by item code
  alone, else group by group code).
- `validate(project, obj, where=None, *, prefix="", codes=None, error=None, none_as_blank=False)`:
  throws unless the stored code is on the project's approved estimate, then rewrites the four fields
  from the estimate (a wrong group with a valid item is corrected). The caller keeps its own rules
  around it: what to do with an uncoded or project-less object, what a project change clears, and
  whether submit checks again. `error` gives a doctype its own message; the default is
  `"<where>: cost code <code> is not in the approved estimate of this project."`.

What is left as it was, and why: the flat reads that return raw stored values (Material
Consumption, work order, measurement book, manpower and bill serialisers), the label string
`list_expenses` returns under `cost_code`, the actuals log's entry shape (`api/boq_actuals`), the
timesheet import matcher (`api/timesheet.find_cost_code`, free text to code), patches, and the
JavaScript copies.

## `utils/boq_lookup.py`: the approved BOQ

A BOQ is not submittable: approval is `status` (`Draft`, `Submitted`, `Approved`, `Superseded`)
and its version is `revision`. Approving a BOQ supersedes the project's other Approved BOQs, but
nothing enforces a single one, so each helper says what it does with several.

- `approved_boqs(project)`: names of every Approved BOQ, newest created first. The cost-code list
  and the cost report read all of them.
- `approved_boq(project)`: the Approved BOQ with the highest revision.
- `approved_boq_amount(project)`: that BOQ's `planned_amount` (before margin and tax), or `None`.

Other BOQ lookups follow other rules on purpose and are not replaced by these: the dashboards'
"current BOQ" (`api/home`, `api/project_dashboard`: Approved, else Submitted, else the newest), the
SCO source BOQ (`api/sco`: Approved, else not Superseded, else any), `api/boq.clone_boq` (latest
revision, any status), `utils/labour_cost.labour_by_task` (every revision) and the approval guards
in `api/boq` (the prior baseline, the attach blocker).

All reads in these modules are unchecked. The whitelisted endpoints that use them check
permission first.

## `utils/cost_position.py`: cost position by code

Every figure is for one project (no sub-projects, no date filter) and keyed by the stored code
string. These are unchecked reads; the whitelisted wrappers keep their own checks:
`api/subcontract.committed_by_cost_code` and `committed_by_cost_item` (Project read),
`api/procurement_docs.po_committed_by_cost_code`, `api/boq_actuals.get_actuals_summary` and
`api/cost_report.cost_vs_budget_by_cost_code` now call these and return the same results.

- `budget_by_code(project, boqs=None)`: `{code: {name, planned, heads}}`, planned = sum of BOQ Item
  `planned_amount` (before margin and tax) over every Approved BOQ. Groups with a blank code are
  left out.
- `committed_by_code(project)`: submitted Subcontractor Work Order line `amount` plus
  `po_committed_by_code(project)` (submitted Purchase Order line `amount`, transaction currency,
  before tax, any PO status), per group code. Lines with no group are left out.
- `committed_by_item(project)`: the same two sources per item code; group-only lines stay out.
- `actual_by_code(project)`: the actuals log (`api/boq_actuals` rails: material issues, subcontractor
  bills, expenses, journal entries, machinery, labour) as `{by_group, by_item, total}`. An item-coded
  line counts on its item and its group.
- `code_balance(project, code)`: `{budget, committed, actual, available}` for a group code, with
  `available = budget - actual` (the cost report's variance rule). Committed is reported, not
  deducted: a commitment becomes actual when it is billed or consumed.

For one resource (a Construction Rate Master) on one BOQ line (its code), as the approved estimate
states it today. Nothing calls these yet; they are the shared base for later quantity and rate
checks.

- `allowed_qty(project, boq_item, rate_master)`: the sum of the line's sub-items' Total Qty
  (`BOQ Sub Item.qty`) for that rate master on the Approved BOQ with the highest revision. The
  Total Qty is written when an assembly is exploded (coefficient x driving quantity); a resource
  added on its own stores none, so it counts 0.
- `consumed_qty(project, boq_item, rate_master, exclude=None)`: the stock quantity (`transfer_qty`)
  of items linked to that rate master on the project's submitted Material Issues coded to the line,
  the documents the BOQ Actual's material rail counts. `exclude` leaves one Stock Entry out.
- `frozen_rate(project, boq_item, rate_master)`: the sub-item's `rate`, snapshotted from the Rate
  Master when the sub-item was saved, on the same Approved BOQ; `None` if there is none.
- `approval_route(doc, kind, excess_value)`: `None`. Going over the estimate needs no extra
  approval today; a later rule plugs in here.

Not here, on purpose: the project dashboard's "committed" (work order totals of the project and its
sub-projects, open POs' grand totals), `api/procurement_report.consumption_by_cost_code` (list price,
keyed by label, every Material Issue type), the labour cost summary's code buckets, the committed
drill-down `api/subcontract.committed_for_code` (lines, not totals) and
`api/subcontract.subcontract_actual_by_cost_code` (no caller in the app; kept as it is).

## `permissions/roles.py`: role names

Every role name the Python code uses, and every named group of roles. Import the name you need
(`from buildsuite_core.permissions.roles import PM, ADMIN_ROLES`); don't import the module as
`roles`, a common local variable name. Fixtures, JSON, patches' own literals and the frontend keep
their strings.

**Roles.** `ACCOUNTANT`, `BUILDSUITE_ADMINISTRATOR`, `DIRECTOR`, `ESTIMATOR`, `FOREMAN`,
`HR_MANAGER`, `PM`, `PROCUREMENT_OFFICER`, `QS`, `SITE_ENGINEER`, `STORE_KEEPER`, `PROJECT_USER`
(the no-DocPerm marker, `setup.WORKFLOW_EDITOR_ROLE`), `SYSTEM_MANAGER`; Frappe's `ADMINISTRATOR`,
`ALL`, `GUEST` (for role checks only: where `"Administrator"` or `"Guest"` is the *user*, the code
keeps the user name); ERPNext's `STOCK_MANAGER`, `STOCK_USER`, `MANUFACTURING_MANAGER`,
`MANUFACTURING_USER`. `"Project Manager"`, `"Site Engineer"` and `"HR Manager"` in the persona
seeds are persona names, not roles.

**Groups.** Each keeps the type and order its callers had. A group read with `&` against
`frappe.get_roles()` is a set; one placed into DocPerm rows, workflow rows or messages is a tuple
or list in a fixed order. Two groups with the same members but a different type or order are
separate names, so neither caller changes.

| You need | Use | Type |
|---|---|---|
| The admin gate (settings, users, personas, templates, workspaces, Project Settings, full-day hours) | `ADMIN_ROLES` | set |
| The admins every report anchor also gets | `REPORT_ADMIN_ROLES` (`report_access._ADMIN_ROLES`) | tuple: BSA, SM |
| Who sees every project and every to-do | `OVERSIGHT_ROLES` (`project.EXEMPT_ROLES`, `todo._CAN_SEE_ALL`) | set |
| Who takes the plain Hold / Close / Stop steps | `PLAIN_STATUS_ROLES` (same members as `OVERSIGHT_ROLES`) | tuple |
| Who always sees every project / roles a persona change never strips | `ALWAYS_ALL_ROLES` / `PROTECTED_ROLES` | set |
| Full write on Task, Task Progress Entry, Stage Planning | `LEADERSHIP_ROLES` | set |
| Who approves a BOQ or an SCO | `BOQ_APPROVE_ROLES` (same members as `LEADERSHIP_ROLES`) | tuple |
| The Stage Planning workflow transitions | `STAGE_FULL_ROLES` (same members) | list |
| Site Engineer + Foreman: own-scope, team-only projects, site-confined expenses | `SITE_TEAM_ROLES` | set |
| Own-scope on an SCO (Site Engineer only) / who sees every SCO | `SCO_OWN_SCOPE_ROLES` / `SCO_BROADER_ROLES` | set |
| Project visibility that follows the persona (no persona) | `FLIP_ROLES` | set |
| Purchase Order read narrowed to the user's projects | `PO_SCOPED_ROLES` | frozenset |
| Who disburses petty cash and approves expenses | `PETTY_CASH_DISBURSE_ROLES` | tuple |
| Who manages finance accounts / reads the finance overview | `FINANCE_MANAGE_ROLES` / `FINANCE_OVERVIEW_ROLES` (same members) | set / frozenset |
| Expenses never site-confined | `UNRESTRICTED_EXPENSE_ROLES` | set |
| Project Finance reports, Accounting Dimension read, the PM + QS finance removal | `PF_REPORT_ROLES`, `ACCOUNTING_DIMENSION_READ_ROLES`, `PM_QS_FINANCE_ROLES` | tuple |
| Estimation writers, UOM read, Rate Master update from a PO, Sales workspace, Terms library | `ESTIMATION_ROLES`, `UOM_READ_ROLES`, `RATE_UPDATE_GOVERNANCE_ROLES`, `SALES_WORKSPACE_ROLES`, `TERMS_FULL_ROLES` | tuple |
| Item Group and Warehouse owners / Stock Entry owners | `STOCK_OWNER_ROLES` / `STOCK_ENTRY_OWNER_ROLES` (same members, another order) | tuple |
| Every Stock Entry purpose (ERPNext stock roles) | `STOCK_UNRESTRICTED_ROLES` | set |
| The stock reports | `STOCK_REPORT_ROLES` (one object: `setup` finds those anchors with `is`) | tuple |
| Procurement and finance documents seen company-wide, for a user with no persona or holding one on top of their persona (`permissions/project.document_visibility`) | `COMPANY_WIDE_DOCUMENT_ROLES` | tuple |
| The old opt-in Purchase Order Approval's roles (a patch reads them) | `LEGACY_PURCHASE_ORDER_ROLES` | list |
| Subcontract, Measurement Book, Subcontractor Bill / Work Order | `SUBCONTRACT_FULL_ROLES`, `SUBCONTRACT_READ_ROLES`, `MB_FULL_ROLES`, `BILL_FULL_ROLES` | tuple |
| Mobile app: Field Attendance creators / every persona but the BSA | `MOBILE_FIELD_ATT_ROLES` / `MOBILE_ALL_ROLES` | tuple |

The old module names still work and are the same objects: `api.*.ADMIN_ROLES`,
`report_access._ADMIN_ROLES`, `setup.BOQ_APPROVE_ROLES`, `setup._STAGE_FULL_ROLES`,
`stage_planning.FULL_WRITE_ROLES`, `sco.OWN_SCOPE_ROLES` and so on. Patches import
`default_workflows.LEGACY_PURCHASE_ORDER_ROLES`, `report_access._ADMIN_ROLES` and
`setup.BUILDSUITE_ROLES`; keep those importable.

**Same name, different members (kept apart).** `OWN_SCOPE_ROLES`: in `permissions/sco` it is the
Site Engineer only (`SCO_OWN_SCOPE_ROLES`); in `permissions/stage_planning` and
`permissions/task_progress_entry` it is the Site Engineer and the Foreman (`SITE_TEAM_ROLES`).
`_ADMIN_ROLES`: in `report_access` a tuple (`REPORT_ADMIN_ROLES`), in `api/project_settings` a set
(`ADMIN_ROLES`), and in `api/home` the persona slugs `("admin", "bsa")`, not roles.

**Not here, on purpose.**

- `api/home._ADMIN_ROLES` and `api/my_work`'s `OWNER` / `OFFICE` / `SITE` hold persona slugs
  (`Persona.slug`, from the user's persona), not roles. A user's slug and roles can differ (a PM
  persona with System Manager, a BSA with no persona), so they stay as they are.
- The permission maps (`*_ROLE_PERMS`, `_REPORT_ANCHORS`, `_FILE_REPORT_ROLES`,
  `default_workflows._WORKFLOW_ROLES`, `project_scope.MAINTAINER_ROLES` / `PICKER_ROLES`,
  `stock_entry.STOCK_ENTRY_PURPOSE_ROLES`, `seed_workspaces.PERSONA_ROLE`) stay beside the code
  that applies them; they spell their roles with these constants.
- Groups derived from a map stay beside it: `setup.BUILDSUITE_ROLES` (the keys of
  `PROJECT_ROLE_PERMS`), `setup.LEAD_CONVERTER_ROLES`, `setup.BILLING_PARTY_ROLES`,
  `utils/employee_permissions.ROSTER_ROLES`, and `api/permission.ALLOWED_ROLES`
  (`SYSTEM_MANAGER` plus `BUILDSUITE_ROLES`).
- `"Administrator"` and `"Guest"` where they are user names (`user == "Administrator"`,
  `api/users.SYSTEM_ACCOUNTS`).
