# BOQ (Bill of Quantities) — Developer Documentation

> Ground-truth for the BOQ subsystem: the data model, the amount roll-up chain, the
> approval workflow, the whitelisted API, permissions, and the frontend. Derived from
> the code under `buildsuite_core/buildsuite_core/doctype/boq*`, `buildsuite_core/api/boq.py`,
> `buildsuite_core/permissions/setup.py`, and `frontend/src/views/Boq*.vue`.
> When this doc and the code disagree, **the code wins** — update this file.

---

## 1. What it is

A **BOQ** is a costed, revisable estimate, structured as a three-level tree. It usually belongs to
a **Project**. It can also start as a **project-less estimate** for a customer (a bid you have not
won yet) and be attached to a project later (§5.1):

```
BOQ                         (the estimate — one per revision, one Approved per project)
 └─ BOQ Group               (a section: "Civil Works", "MEP", …)
     └─ BOQ Item            (a line of work: qty × rate = amount; optionally an Assembly)
         └─ BOQ Sub Item    (rate-analysis component: resource + coefficient + rate)
```

BOQ Items can be **manual** (rate typed in) or **assembly-driven** (rate derived from
sub-items exploded out of an `Assembly`). Items optionally tag a **Work Package** and a
**Task**; task progress drives actuals. A BOQ carries **margin** + **tax** rates and rolls
everything up to a `total`, with a per-Work-Package breakdown.

---

## 2. Data model

Four doctypes. **None are child tables** — the tree is an adjacency list of standalone
doctypes wired by parent-pointer `Link` fields. (The *only* child table in the model is
`wp_summaries` on the BOQ, holding the per-WP roll-up buckets.)

### 2.1 `BOQ` — `autoname: BOQ-.#####`, `title_field: title`

| Field | Type | Notes |
|---|---|---|
| `project` | Link → Project | optional: blank on a project-less estimate |
| `customer` | Link → Customer | the estimate's client; set from the project on attach |
| `company` | Link → Company | always re-derived from the project (`anchor_company_to_project`), see [multi-company.md](multi-company.md) |
| `title` | Data | |
| `revision` | Int | 1-based; `create_revision` sets `max+1` |
| `base_revision` | Link → BOQ | the revision this was cloned from |
| `status` | Select | **Draft / Submitted / Approved / Superseded** |
| `source_sco` | Data | set when a revision is raised from a Scope Change Order |
| `prepared_by` / `prepared_date` | Link User / Date | stamped `before_insert` |
| `approved_by` / `approved_date` | Link User / Date | stamped on approve |
| `margin_rate` / `tax_rate` | Percent | inputs to the roll-up |
| `planned_amount` / `actual_amount` / `margin_amount` / `tax_amount` / `total` | Currency | **server-derived** (see §3) |
| `wp_summaries` | Table → BOQ WP Summary | per-WP buckets: planned / margin / tax / total |

### 2.2 `BOQ Group` — `boq → BOQ`, `code`, `group_name`, `idx_order`

The section header. `code` (e.g. `A`, `B`) is a display/business code, **not** the relational
key. Ordered by `idx_order`.

### 2.3 `BOQ Item` — the costed line

`boq → BOQ`, `boq_group → BOQ Group`, `code`, `description`, `unit → UOM`,
`planned_qty`, `rate`, `planned_amount`, `actual_qty`, `actual_amount`,
`task → Task`, `work_package → Work Package`, `cost_head` (Select),
`quantity_source` (Manual / Assembly / Template / Takeoff), `assembly → Assembly`, `driving_qty`.

### 2.4 `BOQ Sub Item` — rate-analysis component

`boq → BOQ`, `boq_item → BOQ Item`, `rate_master → Construction Rate Master`,
`resource_name`, `description`, `qty_per_unit`, `uom → UOM`, `coefficient`, `rate`,
`rate_overridden`, `amount`, `qty`, `work_package`, `cost_head`, `source_assembly → Assembly`.

### 2.5 How the levels link

Each child stores the **docname** of its parent; every level *also* carries a **direct
`boq`** link to the root (denormalized) so "all items in this BOQ" / "all sub-items in this
BOQ" is one flat query without walking the tree:

```
BOQ ◄── BOQ Group.boq
BOQ ◄── BOQ Item.boq          BOQ Group ◄── BOQ Item.boq_group
BOQ ◄── BOQ Sub Item.boq      BOQ Item  ◄── BOQ Sub Item.boq_item
```

Nothing *outside* the BOQ tree Links to a Group/Item/Sub Item — the only inbound references
are these internal parent pointers. The denormalized `boq` link must be kept consistent by
the code that creates rows (clone / explode / import all set it). There are **no DB-level
foreign keys**; cascade delete is enforced in controllers (§4).

---

## 3. The amount roll-up chain (server-authoritative)

Amounts and the assembly-item rate are **derived on the server**. Forms must never write
`planned_amount`, `actual_amount`, `total`, or an assembly item's `rate`.

```
BOQ Sub Item.validate         amount = qty_per_unit × rate          (rate snapshotted from Rate Master)
        │  on_update (also runs on insert) / after_delete
        ▼
roll_up_item_rate(item)       item.rate = Σ sub_item.amount
        │                     item.planned_amount = planned_qty × rate
        │                     item.actual_amount  = actual_qty  × rate
        ▼
recompute_boq(boq)  ──►  BOQ.validate ──► compute_boq_totals(doc):
        planned = Σ item.planned_amount
        margin  = planned × margin_rate%
        tax     = (planned + margin) × tax_rate%
        total   = planned + margin + tax
        actual  = Σ item.actual_amount
        wp_summaries = buckets by work_package, margin+tax split proportionally to each WP's planned share
```

Key points:

- **Manual item:** `rate` is typed; `BOQ Item.validate` computes `planned_amount = planned_qty × rate`.
- **Assembly item:** `rate` is **derived** — `roll_up_item_rate` sums the sub-items' `amount`.
  Editing/adding/removing a sub-item re-rolls the item, then the BOQ.
- **Rate Master snapshot:** a sub-item linked to a `Construction Rate Master` copies its
  `current_rate` + `uom` when the link is made or changed (or `rate_overridden` changes), never on
  later saves, so editing a quantity can't silently reprice a line. With `rate_overridden` set, the
  typed rate stays and only the unit is copied. A revision or clone keeps its source's rates
  (`flags.keep_snapshot_rate`). **`refresh_rates`** is the explicit way to take the current rates.
  Each component keeps its own unit (bag / litre / day…), distinct from the parent item's UOM.
- **Extension points:** `buildsuite_boq_margin_tax` replaces the margin / tax maths in
  `compute_boq_totals`; `buildsuite_boq_item_rolled_up` runs after `roll_up_item_rate` writes an
  item. See `docs/extension-sdk-guide.md`, "Backend hooks: the BOQ".
- **`recompute_boq(name)`** simply re-saves the BOQ so its `validate` re-rolls. Batch
  operations set **`frappe.flags.boq_skip_rollup = True`** to suppress the per-row re-save and
  call `recompute_boq` **once** at the end (see explode / recalc / clone).

Relevant code: `doctype/boq/boq_rollup.py` (`compute_boq_totals`, `recompute_boq`),
`doctype/boq_item/boq_item.py` (`roll_up_item_rate`), `doctype/boq_sub_item/boq_sub_item.py`.

---

## 4. Controllers

| Doctype | Hook | Behavior |
|---|---|---|
| **BOQ** | `before_insert` | anchor company to the project; stamp `prepared_by/date`; default `status=Draft`, `revision=1` |
| | `validate` | anchor company to the project; `base_revision` must share the company (`assert_same_company`); `compute_boq_totals(self)` |
| | `on_trash` | cascade-delete the tree — **Sub Items → Items → Groups** |
| **BOQ Item** | `validate` | `planned_amount = planned_qty × rate`; `actual_amount = actual_qty × rate`; default `driving_qty = planned_qty`; normalize `quantity_source`; **project-scope check** |
| | `on_update` | push `work_package` + `cost_head` down to its sub-items (denormalized join keys); `recompute_boq` |
| | `on_trash` | delete its sub-items under the `boq_item_deleting` flag; `recompute_boq` once |
| **BOQ Sub Item** | `validate` | snapshot `rate`+`uom` from Rate Master (when the link changes, see §3); `coefficient = qty_per_unit`; `amount = qty_per_unit × rate`; inherit parent's WP/cost-head when unset |
| | `on_update` / `after_delete` | `roll_up_item_rate(boq_item)` (skipped if the parent item is mid-delete) |
| **BOQ Group** | `on_trash` | cascade-delete its items (which delete their sub-items) |

**Project-scope validation** (`BOQ Item._validate_project_scope`): an item's `task` and
`work_package` must belong to the **BOQ's own project** — you can't cost another project's
work into this BOQ; otherwise it `frappe.throw`s. Assemblies are a shared catalog, so an item may
use any Assembly.

---

## 5. Workflow

```
Draft ──submit_boq──► Submitted ──approve_boq──► Approved
  ▲                                                 │
  └──────── create_revision (new Draft) ◄───────────┘   approving a revision
                                                         SUPERSEDES the prior Approved
Approved (prior) ──────────────────────────────► Superseded
```

- **`submit_boq`** — `Draft → Submitted`. Requires write.
- **`send_back_boq(boq, reason)`** — `Submitted → Draft` with a reason, recorded for whoever
  prepared it. Same roles as approve.
- **`approve_boq`** — `Draft/Submitted → Approved`; **supersedes any other `Approved` BOQ of
  the same project** (→ `Superseded`), so a project has at most **one Approved BOQ**. Stamps
  `approved_by/date`. Gated server-side to **`BOQ_APPROVE_ROLES`**. A project-less estimate
  supersedes nothing.
- **Cost codes are checked on approval** (`_validate_codes_for_approval`): no two groups or items
  may share a code, and a code that carries actuals in the current Approved revision must still be
  in the new one. Cost codes are how actuals reach the BOQ (§6.5), so they must stay stable.
- **No un-approve.** To change an Approved BOQ you raise a **revision** (a fresh Draft via
  `create_revision`); approving it supersedes the old one.
- **Draft-only edits:** `explode_item`, `refresh_rates`, `import_template` and `import_rows`
  enforce `require_boq_draft`; the frontend also gates the edit UI on `status === "Draft"`.

**Site switches** (Project Settings → BOQ workflow, read by `get_boq_rules` so the page shows only
what the server allows):

| Field | Effect |
| --- | --- |
| `boq_require_submit_before_approve` | Only a Submitted BOQ can be approved (default: a Draft can be approved directly) |
| `boq_disable_explode` | Turns off assembly explosion; template imports then keep the template's rate |

### 5.1 From estimate to project

An Approved BOQ is the start of the sales and delivery flow:

1. **Bid** (`create_bid_from_boq`, kind `Quotation` or `Tender`): a Quotation for the estimate's
   customer, or a BuildSuite Tender, with one line per item (`line_mode="item"`) or one lump-sum
   line per group (`"group"`). Margin and tax come from `get_boq_contract_value`.
2. **Attach** a project-less estimate to an existing project (`attach_estimate_to_project`). The
   whole revision lineage moves; company is re-anchored and the customer taken from the project. A
   project that already has an Approved BOQ can't take another.
3. **Create a project** from an Approved, project-less BOQ (`create_project_from_boq`). It uses the
   won bid when there is one (`boq_won_offer`) and relinks the lineage.
4. **Set up work** (`set_up_work_from_boq`, also part of step 3): one Work Package per group and,
   unless `work="packages"`, one Task per item. Idempotent: Work Packages are matched by code, and
   items that already have a live Task are skipped. `boq_work_plan` drives the per-group checklist.

---

## 6. Whitelisted API — `buildsuite_core/api/boq.py`

Reads and plain CRUD on the tree go through the generic data adapter
(`frappe.client.*`). Only the operations below need the API. Frontend wrappers live in
`frontend/src/utils/boqApi.js`.

| Endpoint | Signature | Purpose |
|---|---|---|
| `get_boq_rules` | `()` | The site's BOQ switches (explode on/off, submit before approve) |
| `submit_boq` | `(boq)` | Draft → Submitted |
| `send_back_boq` | `(boq, reason)` | Submitted → Draft with a reason; role-gated |
| `approve_boq` | `(boq)` | Approve; check cost codes; supersede sibling Approved; role-gated |
| `explode_item` | `(boq_item)` | Rebuild an item's sub-items from its Assembly (Draft only, idempotent) |
| `refresh_rates` | `(boq)` | Re-copy every Rate-Master-linked sub-item's current rate and unit (Draft only) |
| `recalculate_actuals` | `(boq)` | For task-linked items: `actual_qty = planned_qty × task.progress%` |
| `create_revision` | `(boq, source_sco=None, title=None)` | Clone into a new Draft revision (`revision = max+1`, `base_revision = src`) |
| `clone_boq` | `(from_project, to_project, from_work_package=None, to_work_package=None, title=None)` | project→project copy, or WP→WP retag within a project |
| `import_template` | `(boq, estimate_template)` | Seed groups+items from an Estimate Template into a Draft BOQ |
| `estimate_template_preview` | `(estimate_template)` | What `import_template` would create, for the import modal |
| `import_rows` | `(boq, payload)` | Create groups+items from a parsed spreadsheet (Draft only; creates approved new units) |
| `attach_estimate_to_project` | `(boq, project)` | Move a project-less estimate's lineage onto a project |
| `create_bid_from_boq` | `(boq, kind, line_mode="item", title=None, submission_deadline=None)` | Quotation or Tender from an Approved BOQ |
| `create_project_from_boq` | `(boq, name=None, code=None, ..., work="tasks", group_ids=None)` | Project (plus Work Packages and Tasks) from an Approved, project-less BOQ |
| `set_up_work_from_boq` | `(boq, work="tasks", group_ids=None)` | Work Packages and Tasks on the BOQ's project |
| `boq_work_plan`, `boq_won_offer` | `(boq)` | Read helpers for the create-project modal |

Public helpers for other apps (stable names, also in `buildsuite_core/sdk/boq.py`):
`require_boq_write(boq)`, `require_boq_draft(doc)`, `get_boq_contract_value(boq)`.

### 6.1 Assembly explosion — `explode_item`
Draft only. Deletes the item's existing sub-items, then inserts one `BOQ Sub Item` per
assembly component (`qty = coefficient × driving_qty`), stamping the item's WP/cost-head and
`source_assembly`. Sets `item.quantity_source = "Assembly"`, `item.rate = assembly.rate_per_unit`,
and `planned_qty = driving_qty = driving`. Wrapped in `boq_skip_rollup`, with a single
`recompute_boq` at the end. Idempotent (re-exploding replaces the sub-items).

### 6.2 Stored actuals — `recalculate_actuals`
For every item with a `task`, sets `actual_qty = planned_qty × task.progress / 100` and
`actual_amount = actual_qty × rate`. Batch-flagged; one `recompute_boq` at the end. Task
progress is itself server-derived. This is the progress-based figure stored on the BOQ; the spend
the BOQ screens show is the cost-code actuals log (§6.5).

### 6.3 Revisions & clones — `_clone_tree`
`_clone_tree(src_boq, dst_boq, reset_actuals=True, src_wp=None, wp_override=None, drop_wp=False)`
copies groups → items → sub-items from one BOQ into another.
- **`create_revision`** — same project, `revision = max+1`, `base_revision = src`, copies
  `margin_rate`/`tax_rate`. Used by the **SCO → BOQ revision** tie-in (`source_sco` set;
  see `api/sco.py::create_boq_revision`).
- **`clone_boq`** — two modes:
  - *project → project*: a new Draft BOQ on the target, WP tags dropped (`drop_wp`).
  - *WP → WP (same project)*: retag the source WP's lines onto the target WP on the project's
    latest BOQ (`src_wp` + `wp_override`).

Copies carry every copyable field, custom fields included (`_copy_of`). A project-less estimate's
lineage is its `base_revision` chain (`_revision_peers`), so its revision numbers don't mix with
other estimates. `create_revision` calls the `buildsuite_boq_revision_created` hook after the copy.

### 6.4 Template import — `import_template`
Seeds groups + items from an `Estimate Template` into a Draft BOQ (reusing existing groups by
name). Assembly rows auto-explode; Resource rows get a single rate-analysis sub-item.

### 6.5 Cost-code actuals and committed
Real spend reaches the BOQ through the **cost code** (group code like `D`, item code like `D.02`),
not a BOQ record id. `api/boq_actuals.py` derives the actuals log live from submitted source
documents (material issues, subcontractor bills, expense entries, journal entries, machinery usage,
labour). See [jv-cost-code-actuals.md](jv-cost-code-actuals.md) for the rails. Committed cost (the
subcontractor work orders) is a separate column (`api/subcontract.committed_by_cost_code`).

---

## 7. Permissions

`buildsuite_core/permissions/setup.py` → `setup_boq_permissions()` applies `BOQ_ROLE_PERMS`
across `BOQ_DOCTYPES = (BOQ, BOQ Group, BOQ Item, BOQ Sub Item)`.

- **Full CRUD** — the estimation roles `_ESTIMATION_ROLES`:
  **BuildSuite Administrator, Director, PM, Estimator, QS** (`_BOQ_FULL`).
  *System Manager* is omitted here but keeps native full perms on custom doctypes.
- **Everyone else: no access** (the Estimation workspace is hidden from them). *M2 tightened
  this from the earlier "read for Site Engineer / Foreman / Accountant / HR".*
- **Approve is separately gated** (server-authoritative, in `approve_boq`) to
  **`BOQ_APPROVE_ROLES` = Director, PM, Administrator, System Manager**.
- The tree's link pickers resolve `BOQ_LINKED_MASTER_DOCTYPES` (UOM, Construction Rate Master,
  Assembly, Estimate Template), so BOQ-readable roles get read on those.

The backend is always authoritative; the SPA's `usePermissions()` only hides buttons that
would fail.

---

## 8. Frontend — `frontend/src/views/`

- **`BoqView.vue`** — the BOQ list, on the generic `DocTypeListView` (server paging, sort,
  filters). The KPI strip counts on the server; Actual and Variance on the visible page come from
  the cost-code actuals log, not the stored `actual_amount`.
- **`BoqImportView.vue`** (`/boq/:id/import`) — import lines into a Draft BOQ from Excel, CSV or
  pasted rows. Nothing is written until "Import"; new units and groups are listed for the user to
  approve first. The parsing rules are `utils/boqImport.js`; the save is `import_rows`.
- **`BoqDetailView.vue`** — the three-level tree editor + roll-up summary.
  - **Loads** the BOQ via `adapter.read("BOQ", id)`, and the tree as **three separate lists**
    via `adapter.list` filtered by `boq` (`childList("BOQ Group")`, `"BOQ Item"`,
    `"BOQ Sub Item"`), grouped client-side (`boqItemsByGroup`, `boqSubItemsByItem`).
  - **CRUD** on groups/items/sub-items via `adapter.create/update/remove`.
  - **Workflow / explode / revision / clone / import / recalc** via the whitelisted
    `boqApi.*` wrappers.
  - **Group/Item codes are optional** — blank auto-generates (`nextGroupCode` → `A, B, C…`;
    `nextItemCode` → `{group}.NN`), computed client-side so the backend always receives a code.
  - **Tree search** filters the tree to matching paths (code / description / unit / rate-master),
    auto-expands them, and highlights matches.
  - **Split into parts:** the page keeps the data load, the workflow actions and which dialog is
    open; the sections live in `frontend/src/components/boq/` (`BoqKpiStrip`, `BoqTreeToolbar`,
    `BoqTree` + `BoqTreeItemRows`, `BoqActionMenu`, one component per dialog: `BoqGroupModal`,
    `BoqItemModal`, `BoqSubItemModal`, `BoqRevisionModal`, `BoqCloneModal`,
    `BoqImportTemplateModal`, `BoqAttachModal`, `BoqBidModal`, `BoqProjectModal`; and the
    `BoqActualsDrill` / `BoqCommittedDrill` drill-downs). The tree lookups, expand state and
    search are `composables/useBoqTree.js`; the Committed / Actual figures and the drill-down
    loads are `composables/useBoqCosts.js`.

Data seam: `createDataAdapter()` → `remoteDataAdapter` (real Frappe via `frappe.client.*`).
See `frontend/DEVELOPER_GUIDE.md`.

---

## 9. Invariants & gotchas

- **Amounts + assembly-item rates are server-derived.** Never POST `planned_amount`,
  `actual_amount`, `total`, or an assembly item's `rate` from a form.
- **`code` is display, docname is the key.** Renaming a code never breaks the tree.
- **The `boq` link is denormalized** on every level for flat queries — keep it consistent when
  writing rows (clone/explode/import already do).
- **Batch ops set `frappe.flags.boq_skip_rollup`** to avoid O(n) re-saves; they call
  `recompute_boq` exactly once at the end. If you add a bulk mutation, follow the same pattern.
- **Cascade delete is in code** (`BOQ.on_trash`, `BOQ Item.on_trash`), not the DB. The
  `boq_item_deleting` flag stops a sub-item's delete-rollup from re-saving a parent that is
  itself being deleted.
- **One Approved BOQ per project** — `approve_boq` supersedes the rest.
- **Draft-only structural edits** — enforced by `require_boq_draft` in the API; mirror this in
  any new mutating endpoint.
- **Cost codes are stable once approved** — approval refuses duplicates and dropped codes that
  carry actuals; retire a line rather than renumber it.
- **Sub-item rates are snapshots** — they change only when the Rate Master link changes or on
  `refresh_rates`.
- **Backend touching whitelisted methods / workflow / permissions → `bench migrate`** and a
  real browser pass before calling it done (see AGENTS.md).
