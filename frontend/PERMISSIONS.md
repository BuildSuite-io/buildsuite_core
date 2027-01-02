# Frontend Permissions & Gates

How access control works in the SPA, and how to add it when you build a page, list,
button, or picker. **Read this before adding any `v-if` that hides something for a role.**

---

## The one rule

**The backend is the only real gate. The frontend never decides access — it asks the
backend and hides the affordances the current user can't use.**

Every write (`create` / `update` / `remove`, submit, workflow action) goes through Frappe,
which enforces DocPerms + the `permissions/*.py` hooks server-side. If you forget a UI gate,
nothing leaks — the server refuses. UI gating exists only so a user doesn't see a button
that would then error.

So there is **no client-side permission matrix** anymore. Do **not** hardcode role name
lists in a component to decide what to show. Ask the backend-derived helpers below.

---

## Two kinds of gate

| Gate                             | Question it answers                                            | Where it comes from                                  |
| -------------------------------- | -------------------------------------------------------------- | ---------------------------------------------------- |
| **Resource caps**                | "Can this user create/read/edit/delete/submit _this doctype_?" | `usePermissions()` → backend `frappe.has_permission` |
| **Workspace / route visibility** | "Can this user open _this screen_?"                            | route `meta` + the backend workspace registry        |

Both are computed once at boot (in `get_access_context`) and cached on the session store.
Everything reads from there — you never call Frappe permission APIs directly in a component.

---

## 1. Resource caps — `usePermissions()`

The workhorse. Import it, ask about a **resource key**.

```js
import { usePermissions } from "@/composables/usePermissions";
const { canCreate, canRead, canEdit, canDelete, canSubmit } = usePermissions();
```

```vue
<button v-if="canCreate('materialRequest')" @click="onNew">+ New</button>
<button v-if="canEdit('sco')" @click="startEdit">Edit</button>
<button v-if="canDelete('task')" @click="onDelete">Delete</button>
<button v-if="canSubmit('purchaseOrder')" @click="onSubmit">Submit</button>
```

- `canRead(key)` — user can list/open it.
- `canCreate(key)` — user can make a new one (unconditional).
- `canEdit(key)` / `canDelete(key)` — **coarse**: true for full-access _and_ own-scope
  personas. Good for list-level buttons. On a **detail page where you hold the record**,
  prefer the record-aware pair so an "own-scope" user (e.g. a Site Engineer who may only edit
  their own records) sees the button only on records they created:

```js
const { canEditRecord, canDeleteRecord } = usePermissions();
```

```vue
<button v-if="canEditRecord('task', task)" @click="startEdit">Edit</button>
```

The record must carry Frappe's `owner` (the detail read transforms already keep it).

- `canSubmit(key)` — submit/cancel a submittable doctype (distinct from create).

### Resource keys

camelCase keys, defined once in **`buildsuite_core/permissions/resource_map.py`**
(`RESOURCE_DOCTYPES`). Current set:

```
project · workPackage · task · taskProgressEntry · stagePlanning · sco
materialRequest · rfq · supplierQuotation · purchaseOrder · purchaseReceipt · materialConsumption · item
stockEntry · warehouse · itemGroup · stockLedger
boq · assembly · estimateTemplate · rateMaster
subcontractor · subcontractorWorkOrder · measurementBook · subcontractorBill
fieldEmployee · crew · fieldAttendance · machinery · machineryUsage
supplier · customer · supplierBill · clientBill · salesInvoice · advance · pettyCash · expense
```

An unknown key resolves to **no access** (safe default), so a typo hides the button rather
than leaking it.

### Stock Entry purposes — `useStockEntryPurposes()`

A Stock Entry's DocPerm is the union of what each **purpose** allows, so `stockEntry` caps
alone can't tell a Material Issue from a Material Transfer. Who may record and read each purpose
is `buildsuite_core/permissions/stock_entry.py` (enforced by its `has_permission` and list query
hooks) and reaches the SPA in the access context as `stock_entry_purposes`:

| Purpose           | Records it                                                             | Reads it                    |
| ----------------- | ---------------------------------------------------------------------- | --------------------------- |
| Material Issue    | Director, Admin, Store Keeper, Procurement, PM, Site Engineer, Foreman | + Accountant, QS            |
| Material Transfer | Director, Admin, Store Keeper, Procurement, PM                         | + Site Engineer, Accountant |
| Material Receipt  | Director, Admin, Store Keeper, Procurement                             | + PM, Accountant            |

```js
const { creatable, readable, canCreatePurpose, canReadPurpose } =
  useStockEntryPurposes();
```

Gate a purpose's New button and filter chips on these, on top of `canCreate("stockEntry")`.

Cancelling follows the same "records it" list, within the DocPerm: the PM, Site Engineer and
Foreman cancel (the PM in the base matrix, the site team through the mobile layer); the QS only
reads Material Issues, to reconcile them against the BOQ cost codes.

### Client claims and a project's billing

A claim to the client (`clientBill`) is what the client owes us, so the Director, PM, QS and the
admins raise and certify it, the Accountant reads it (and invoices it, through `salesInvoice`), and
nobody else sees it. The project page's Billing tab shows for the same people
(`canRead("clientBill")`). What each of them may do there comes with the tab
(`api.project_billing.get_project_billing` → `can`): `change_method` (how the project is billed) for
whoever raises claims and may edit the project, so the Director, the PM and the admins;
`change_terms` (contract value, payment stages, client sign-off) for the Director and the admins;
`invoice` (a payment stage that is ready to bill) for whoever raises invoices. The project dashboard (`/projects/:id/dashboard`) carries purchase values and is for `store.isLeadership`.

### Director: read only on quotations and schedule snapshots

The Director reads Requests for Quotation and Supplier Quotations but no longer raises, edits,
submits, cancels, deletes or emails them (the admin and the Procurement Officer do). On Schedule
Snapshot the Director reads and deletes (the Schedule's Delete revision) but has no create or
write; saving, undoing and restoring revisions never use those rights.

### Director on Purchase Orders and Material Requests

The Director holds, resumes, closes and re-opens Purchase Orders, and stops and resumes Material
Requests, through their workflows. Frappe saves such a step on a submitted document only for a
user with write and submit, so the Director's DocPerm on both doctypes is read + **write +
submit** (no create, cancel, amend or delete). `buildsuite_core/permissions/procurement_status.py`
(a deny-only `has_permission` hook) refuses that write and submit on any document not yet
submitted, for a user whose write comes from the Director role alone. The access context drops
them too: `purchaseOrder` and `materialRequest` report `e` and `x` false for that user, so no Edit
or Submit shows. The status steps themselves are workflow buttons (`useWorkflow`).

The one exception is a step the workflow gives the Director on a request not yet submitted:
**Approve / Reject** a Material Request in Pending Approval. While the workflow bridge
(`api.workflow.apply_action`) takes that step, the hook lets the save (Reject) or submit
(Approve) of that request through, from its stored state to the state a Director transition of
that action leads to. A plain edit or submit of a draft stays refused.

### Rate Master updates from a Purchase Order (a controlled exception)

The rate-update roles (`RATE_UPDATE_GOVERNANCE_ROLES` in `permissions/setup.py`: Director, PM,
Estimator, QS, Procurement Officer, admins) update a Construction Rate Master's rate from a
**submitted** Purchase Order, even those that are read-only on the Rate Master form (Procurement
Officer, PM, QS). `api.rate_master.update_rates_from_po` checks the role, that the PO is real,
submitted and readable by the user, that each Rate Master belongs to an item on one of its
lines, and that each new rate equals that line's rate; only then is the save's permission check
skipped, for that Rate Master alone, as the user (the rate history records them and the PO). The
SPA and the Desk form show the step after Submit, and an **Update rate master** button on a
submitted PO, only when `get_po_rate_updates` offers rows; there is no client-side role list. A
user who cannot read the PO never gets the step.

The QS reads Purchase Orders (read, report, export, print; never create, edit, submit or cancel)
for this, on their own projects only: `permissions/purchase_order.py` narrows the list
(`permission_query_conditions`) and each order (`has_permission`) to the projects whose team the
QS is on, following their persona's **Project visibility** as the Project list does ("All projects
until added to a team" by default). The same scoping now covers the PM and the site team (see
"Purchase Orders follow the project team" below). In the SPA the QS gets the Purchase Orders list and the order page, read-only (`purchaseOrder`
reports `r` only, so no New, Edit, Submit or Cancel), plus the **Update rate master** button.

### Field personas (own records, read-only receipts and attendance)

- **Material Request:** the Site Engineer and the Foreman send their requests for approval (the
  workflow's Submit for Approval, project team only) and delete their **own** drafts: a second,
  "Only If Creator" DocPerm (`MATERIAL_REQUEST_OWN_RULES`). A doc-less check still says no delete;
  the record's action bar asks per record.
- **Petty Cash Request / Expense Entry:** every role on `_RAISE_OWN` (Store Keeper, Procurement,
  Estimator, HR, and the QS on expenses) edits and deletes its **own** records (if_owner), like
  the site team. Their scope reaches the SPA as `writeScope` / `deleteScope` = `"own"`.
- **Purchase Receipt / Field Attendance:** the PM **reads** them (and prints and reports); it no
  longer records receipts or attendance.

### Labour Cost Booking (site labour in the accounts)

- **Labour Cost Booking:** the Director, the Accountant and the admins make, submit and cancel them. It
  lists every worker's pay, so nobody else reads it. Desk only for now: no `RESOURCE_DOCTYPES` key yet.
- **Expense Entry, type Wages:** whoever may raise an expense may raise it. What each worker is owed
  (`api.labour_booking.get_wages_due`) is for the same finance roles only.

### PM and QS: no General Ledger or profit and loss; QS on Stock

- **General Ledger / profit and loss:** only the Director, the Accountant and the admins open
  ERPNext's General Ledger and Profit and Loss Statement and our Profit & Loss
  (`/project-finance/report/pnl`, anchor `BuildSuite Profit and Loss`). The PM and the QS hold no
  role on those reports and no read on GL Entry (`permissions.setup._PF_REPORT_ROLES`,
  `remove_pm_qs_finance_report_access`). `api.finance_report.profit_and_loss` refuses anyone the
  anchor refuses, and the project's **Project P&L** tile hides for them (`reportRoute` on the tile,
  checked with `useReportAccess().canOpenReport`). The project's actual expense, the BOQ actuals
  and the other Project Finance reports don't read GL Entry through a permission check, so they
  are unaffected. The PM and the QS keep read on Accounting Dimension.
- **Stock workspace for the QS:** the QS sees the Stock workspace (read) and opens Material at
  Site, the Stock Ledger and the Stock Dashboard (`report_access._STOCK_REPORT_ROLES`), with read
  on Stock Ledger Entry for the ledger. It still only reads Material Issues, and has no write on
  any stock doctype.

### Client access decisions (2026-12-16)

- **Purchase Orders follow the project team.** The PM, Site Engineer, Foreman, Store Keeper and QS
  read Purchase Orders on their team projects only, following their persona's **Project
  visibility** ("All projects", "All projects until added to a team", "Team projects only"), as the
  Project list does: `permissions/purchase_order.py` (`permission_query_conditions` +
  `has_permission`, deny-only). A user is scoped only when ALL of their Purchase Order read comes
  from those roles; the Procurement Officer, Accountant, Director and the admins (or anyone who also
  holds one of those roles) read every order. An order with no project is hidden from a scoped
  user. Lists, pickers, the order page, print, Field deliveries and My Work read through
  `frappe.get_list` / `check_permission`, so they follow it. Code that reads orders with SQL or
  `get_all` narrows itself with `purchase_order.scoped_projects()`: the Purchase Register, Delivery
  Follow-up and Purchase rate vs estimate reports and the procurement dashboard's "Above estimated
  rate" count; the project dashboard's "on order", the progress report and the billable-orders
  list read with `frappe.get_list`; the BOQ Committed figures, their drill-down and Material Status
  read a whole project only for someone who may read that project (a scoped user is on its team).
  No caps change in the SPA: `canRead('purchaseOrder')` still answers the doctype question.
- **Finance Overview: Director, Accountant and admins only.** The overview's company-wide money
  (cash and bank, receivables, payables, retention, net position) is
  `api.finance_report.reads_finance_overview` (roles `FINANCE_OVERVIEW_ROLES`). The boot payload
  carries `finance_overview`; the SPA (`session.access.financeOverview`) hides the Project Finance
  workspace's Overview tile and the `/project-finance/overview` panel for everyone else. Roles that
  read invoices, bills or payments (QS, Estimator, Procurement Officer, Store Keeper, PM) keep
  reading those documents; doctype read is never a way to the company's totals.
- **The PM sees the money of their own projects (2026-12-18).** One rule,
  `api.finance_report.finance_scope`, decides whose money a user sees: company-wide for the
  Overview's roles, the projects the PM may see for a PM (the Project list's own rule, their
  persona's Project visibility), nothing for anyone else.
  - The Receivables and Payables and Financial Position reports (`receivables_and_payables`,
    `financial_position`) refuse anyone who neither reads the Overview nor may open the report
    (its anchor's roles, `report_access`: the PM). For a report-only user they narrow to their
    projects (an invoice or bill with no project is left out), return `scope: "projects"`, and
    the Financial Position reads 0 for the company's own money (bank, cash, petty cash, advances,
    reimbursements) and the SPA hides those rows.
  - Home (`api.home.get_home_dashboard`): the Receivables, Payables, overdue-receivables and Cash
    & bank tiles follow the same rule, not doctype read, so a persona that borrows the Director's
    dashboard through its home kind gets 0 unless its roles allow the money. Cash & bank is
    company-wide readers only.
- **Sales workspace: + Estimator and QS.** They see the workspace (BuildSuite Workspace `sales`,
  Visible To) and its Lost Quotations report ("Why we lose"); the PM is not added
  (`permissions.setup.SALES_WORKSPACE_ROLES`, patch `sales_workspace_estimator_qs`).

### Project scope registry (records narrowed to the user's projects)

`buildsuite_core/permissions/project_scope.py` narrows these doctypes, for a team-scoped user
(persona "Team projects only", or "All projects until added to a team" once on a team), to the
records that reach one of their projects: Purchase Order, Purchase Receipt, Material Request,
Subcontractor Work Order, Purchase Invoice, Sales Invoice (one with no project stays visible),
Supplier, Customer, Address and Contact. A record the user raised stays visible to them. The same
rule filters lists (`permission_query_conditions`)
and records (`has_permission`), so a list never shows a row its detail page then refuses.

What this means for a screen:

- **Nothing changes in the caps.** `canRead('purchaseOrder')` etc. still answer the doctype-level
  question; the registry only decides which records come back. Don't hide a list because the
  user "may only see some": `DocTypeListView` and `frappe.get_list` already return the right rows.
- **A party with no project is hidden** from a team-scoped user (Supplier, Customer, and their
  Address / Contact), unless they created it or it came from a lead they may read. A company's own
  addresses stay visible. The roles that maintain a master (Supplier: Administrator, Director,
  Procurement Officer, Accountant; Customer: Administrator, Director, Accountant) see all of it,
  with its addresses and contacts. The PM, the QS, the Site Engineer, the Foreman and the Store
  Keeper see the whole **Supplier list** (and the PM the whole Customer list), so pickers for a new
  order, work order, delivery or project still list every party, but only the addresses and
  contacts of the parties on their projects. So the PM no longer reads other projects' addresses
  and contacts (client decision, 2026-12-16).
- **Company-wide roles:** the Administrator, Director, Procurement Officer and Accountant see every
  Purchase Order, Purchase Receipt, Material Request, Subcontractor Work Order, Purchase Invoice and
  Sales Invoice, whatever their persona's project visibility.
- **Pickers follow it too** (`DeskLinkPicker` searches through `frappe.get_list`): an Estimator's
  supplier picker lists the suppliers on their projects' orders, receipts, bills and work orders; a
  Site Engineer's customer picker the customers of their projects.
- **New rights it relies on:** the lead converters (Administrator, Director, Estimator) create
  Customers (converting a won lead), so `canCreate('customer')` is now true for the Estimator. The
  QS manages leads but does not convert them: no Customer create, so the lead page shows no Convert
  for them (client decision, 2026-12-16). Bill / invoice writers read Address and Contact; the
  Foreman reads Subcontractor Work Orders (`canRead('subcontractorWorkOrder')`). A party's primary
  contact is saved with the party (`utils.party.upsert_primary_contact`, gated by write on the
  party), so party editors need no Contact write. Screen gates (`roles.js` `_MODULE_ACCESS`) were
  not widened: the Customers and Subcontract screens stay where they were.
- **Adding dependency access** for a feature = a registry path in `project_scope.REGISTRY` plus a
  row in `docs/permission-exceptions.md`, never an `as_administrator` block (removed) or a
  site-wide grant.

### Work order money: not the site team's

A Subcontractor Work Order's **Total Value** and each line's **Rate** and **Amount** are permission
level 1 (client decision, 2026-12-16). The PM, QS, Procurement Officer, Director and the admins read
and write them; the Estimator and the Accountant read them; the Site Engineer and the Foreman read
the scope and quantities only.

- **Server:** Frappe leaves level-1 fields out of the desk form and refuses them in a
  `frappe.get_list` (Frappe v16; older versions drop them). The endpoints that build the payload by
  hand (`api/subcontract`, `api/subcontractor_manpower` incl. the Labour Count and the bill preview,
  `api/subcontractor_bill.get_wo_bill_context`, `api/field_attendance_app`) send those values as
  `null`, with the keys kept, through `permissions/work_order.blank_rates`. The Work Order Register
  has no Value column for them, and the seeded Work Order print leaves the money out.
- **Screens:** the permission payload carries `readLevels` per resource;
  `usePermissions().canReadLevel('subcontractorWorkOrder', 1)` says whether the user reads the
  money. A screen without it leaves the money columns and tiles out (and does not ask for
  `total_value`, which would fail the list read): the work order list (Value, % Billed), its
  detail page (Total value, Rate, Line value; % Complete is measured qty / ordered qty), the
  subcontractor page, the Subcontract dashboard, the Labour Count (Not yet billed, the per-man-day
  rate, Pending amount) and Insights.

### Subcontractor bill money: not the Site Engineer's

A Subcontractor Bill's money is permission level 1 the same way (client decision, 2026-12-18): each
line's **Rate** and **This period amount**, each tax row's **Amount**, and the totals (Gross,
Taxable value, Taxes, Grand total, TDS, Retention, Invoice value, Net payable, the discount amount
and the advance recovery). Whoever writes bills (PM, QS, Procurement Officer, Accountant, the
admins) reads and writes them; the Director reads them; the Site Engineer reads a bill's
quantities, dates and status only.

- **Server:** the bill page (`api/subcontractor_bill.get_bill`) and list (`list_bills`) send the
  amounts as `null`, keys kept, through `permissions/subcontractor_bill.blank_bill_money`; the
  payment status stays but its amounts go; `list_payments` and `available_advances` refuse; the
  Labour Count sends billed / paid / still payable as `null`; `get_wo_billed_by_line` and
  `subcontract_actual_by_cost_code` send nothing.
- **Screens:** `usePermissions().canReadLevel('subcontractorBill', 1)`. Without it: the bill list
  has no Gross / Retention / Net payable; the bill page shows no rates, amounts, taxes, billing
  panel, waterfall, payments or advances; the work order page has no Billed to date, Retention
  held, Billed column or bill amounts; the subcontractor page no % Billed; the Subcontract
  dashboard no Billed to date / Retention held tiles or bill amounts; the Labour Count no Billed,
  Paid or Still payable; Insights no bill Gross.

---

## 2. Screens — route guards

Route guards live in `src/router/index.js` (`router.beforeEach`). You gate a screen by
adding `meta` to its route — you don't write guard logic in the component.

| Put on the route                 | Effect                                                        |
| -------------------------------- | ------------------------------------------------------------- |
| `meta: { workspace: "<slug>" }`  | Only users who can see that workspace can open it.            |
| `meta: { requiresAdmin: true }`  | Admin (System Manager / BuildSuite Administrator) only.       |
| `meta: { requiresBSA: true }`    | BuildSuite Administrator only.                                |
| `meta: { cap: "<resourceKey>" }` | Gate on a resource cap (read, unless the action is inferred). |

**You usually don't even need `meta.cap`.** Resource routes are auto-gated by the
`ROUTE_CAPS` map in `router/index.js`, keyed by route **name**, with the action inferred:

- a `*-new` route needs **create**, a `*-edit` route needs **edit**, everything else **read**.

So when you add a new resource route, add one line to `ROUTE_CAPS`:

```js
// in ROUTE_CAPS
"material-requests": "materialRequest",
"material-request-new": "materialRequest",   // → needs canCreate
"material-request-edit": "materialRequest",   // → needs canEdit
```

The generic `/records/:doctype/*` browser is gated separately and **live** (the doctype is
dynamic) via `GENERIC_RECORD_CAPS` + `get_doctype_permissions`. You don't touch that for a
normal page.

A denied deep-link redirects home (or `/forbidden` for workspace/role denials). Guards
**fail open** while the session is still booting, so a legitimate user is never bounced
before their permissions are known.

---

## 3. Lists — `DocTypeListView`

The standard list stack already respects permissions end-to-end:

- The row data comes from `frappe.client.get_list`, which the backend filters by DocPerm +
  the `permission_query_conditions` hooks (team scoping, own-scope, etc.). A user simply
  won't see rows they can't read — you don't filter for security in the component.
- Gate the **"+ New"** button with `canCreate(key)`.

```vue
<DocTypeListView :doctype="'Task'" :field-order="[...]" @row-click="open">
  <template #actions>
    <button v-if="canCreate('task')" class="desk-save-btn" @click="onNew">+ New</button>
  </template>
</DocTypeListView>
```

For the **generic** `/records/:doctype` list (admin-curated doctypes), the view fetches
`get_doctype_permissions(doctype)` and gates its own New button — nothing to do.

---

## 4. Select / Link pickers — `DeskLinkPicker`

A picker resolves its options through `frappe.get_list`, so **read permission already gates
what a user can pick** — a persona who can't read Supplier gets an empty Supplier picker.
You don't add a permission check.

What you _do_ pass is a **scope filter** (business rule, not security), e.g. company-scoping:

```vue
<DeskLinkPicker
  :doctype="'BOQ'"
  :filters="activeCompanyFilter()"
  v-model="form.boq"
/>
```

`:filters` is `[[field, op, value], …]` (or an object). Company-partitioned pickers use
`activeCompanyFilter()` from `@/composables/useActiveCompany`.

---

## 5. Workspace tiles & shortcuts

- **Shortcut tiles** (`<WorkspaceShortcut>`): pass `cap="<resourceKey>"` and the tile hides
  itself for personas who can't read that resource:

  ```vue
  <WorkspaceShortcut to="/tasks" icon="check-square" label="Tasks" cap="task" />
  ```

  The registry-driven shortcuts (from `get_workspace_shortcuts`) are **also gated
  server-side** by the target doctype's read permission — a shortcut to something the user
  can't read never reaches the client.

- **Records section** (`<WorkspaceRecordsSection>`): fully server-gated per doctype — just
  drop it in.

- **Which workspaces show** in the sidebar/launcher comes from the backend registry via the
  store; you don't gate the nav yourself.

---

## 6. Workflow-driven buttons — `useWorkflow`

When a doctype's lifecycle is a Frappe Workflow (e.g. Scope Change Order, finance bills),
don't hardcode which state-transition buttons to show. Ask the workflow:

```js
import { useWorkflow } from "@/composables/useWorkflow";
const { transitions, refresh } = useWorkflow("Scope Change Order");
const wfActions = computed(
  () => new Set((transitions.value || []).map((t) => t.action))
);
// then in the detail view, after loading the doc: refresh(doc.name)
```

```vue
<button v-if="wfActions.has('Approve')" @click="onApprove">Approve</button>
```

`transitions` are already **role- and state-filtered by the backend** — the button appears
only when this user may take that action from the doc's current state.

---

## 7. Admin / role flags (use sparingly)

For coarse, non-resource gates (settings screens, a leadership-only tile), the store exposes
backend-derived flags — again, never a hardcoded role check:

```js
import { useDataStore } from "@/stores";
const store = useDataStore();
store.isAdmin; // System Manager or BuildSuite Administrator
store.isBSA; // BuildSuite Administrator
store.isLeadership; // Director / PM / Admin / BSA
store.hasRole("BuildSuite Accountant"); // explicit role check when unavoidable
```

Prefer a **resource cap** over a role flag whenever the thing you're gating is really
"can this user touch this doctype." Role flags are for screen-level / feature toggles.

---

## Adding a **new gated resource** (the whole loop)

You added a new doctype (say `Widget`) and want the SPA to gate it:

1. **Backend — make it a resource.** Add a key to `RESOURCE_DOCTYPES` in
   `buildsuite_core/permissions/resource_map.py`:
   ```python
   "widget": "Widget",
   ```
2. **Backend — give it DocPerms.** Add a `WIDGET_ROLE_PERMS` matrix + a `setup_widget_permissions()`
   in `permissions/setup.py`, and call it from `restore_role_permissions()`. (This is the
   authoritative grant. See `buildsuite_core/permissions/`.)
3. **Frontend — gate affordances** with `canCreate('widget')` etc. No client matrix to edit.
4. **Frontend — gate the route** by adding its route names to `ROUTE_CAPS` in `router/index.js`.

That's it — the cap flows automatically: `get_resource_permissions` picks up the new key from
the map and ships it in the boot payload.

> **Permissions changed on the site but the UI didn't update?** The access context is cached
> per session; a hard refresh re-fetches it. Backend DocPerm edits (in Desk, or via **Core
> Settings → Role permissions → Restore defaults**) take effect on the next boot.

---

## Golden rules

1. **Never hardcode a role-name list** in a component to decide visibility. Use a resource cap,
   or a store flag, or route `meta`.
2. **A missing UI gate is a UX bug, not a security hole** — the backend still refuses. But do
   add the gate so users aren't shown dead buttons.
3. **Don't filter lists/pickers "for security"** — the backend already scopes them. Filters you
   pass are business rules (e.g. company), not access control.
4. The dev **RoleSwitcher is cosmetic** — it changes the previewed persona label, _not_ your
   actual permissions (those come from your logged-in user). To test a persona's real gates,
   log in as that persona's user.
5. When unsure, **omit the `v-if` and let the backend enforce** — better a button that errors
   than one that silently leaks.

---

## Where things live

| Piece                          | File                                                             |
| ------------------------------ | ---------------------------------------------------------------- |
| CRUD caps composable           | `src/composables/usePermissions.js`                              |
| Resource key → doctype map     | `buildsuite_core/permissions/resource_map.py`                    |
| Backend cap payload            | `buildsuite_core/api/permission.py` (`get_resource_permissions`) |
| Route guards + `ROUTE_CAPS`    | `src/router/index.js`                                            |
| Workflow buttons               | `src/composables/useWorkflow.js`                                 |
| Store flags/getters            | `src/stores/index.js`, `src/stores/session.js` (`access.*`)      |
| Authoritative DocPerm matrices | `buildsuite_core/permissions/setup.py`                           |
| Row-level scoping (teams/own)  | `buildsuite_core/permissions/{project,task,…}.py`                |
