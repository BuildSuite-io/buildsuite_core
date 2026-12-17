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

## `permissions/roles.py`: role names

To be added: one constant per existing role and one named set per existing role group.
