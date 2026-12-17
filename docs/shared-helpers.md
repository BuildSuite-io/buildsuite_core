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
| Role names and role groups | `permissions/roles.py` (to be added) |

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

To be added: one constant per existing role and one named set per existing role group.
