# Site Execution Reports — Data Sources

The Site Execution workspace links four reports, matching the prototype's Overview set. The
project overview links the same four.

- **Delay Analysis** is a bespoke in-app view at `/reports/delay-analysis`
  (`DelayAnalysisReportView.vue`), fed by `buildsuite_core.api.delay_analysis.delay_analysis`.
- **Billing and Collection**, **Subcontractor Position** and **Material Status** are standard
  **Script Reports** in `buildsuite_core/buildsuite_core/report/<slug>/`. They render **in-app**
  through the generic report renderer at `/reports/view/<Report Name>` (`ReportView.vue` →
  `FrappeReport.vue`), the same renderer used for ERPNext's financial statements, so they get
  the filter bar, number formatting and summary cards automatically.

They used to be seeded Query Reports. A Query Report substitutes filters with `query % filters`,
so it crashes on the empty-filter run Frappe fires on page load. A Script Report binds each
condition only when the filter is set. The `convert_site_execution_reports_to_script` patch
moved existing sites over, and `point_delay_analysis_tile_to_route` repointed the Delay
Analysis tile.

The workspace tiles are seeded by
`buildsuite_core/buildsuite_core/doctype/workspace_setting/seed_workspace_reports.py` (the
`REPORTS` tuple: label, icon, description). Delay Analysis is a route tile
(`DELAY_ANALYSIS_ROUTE`); the other three reference their Script Report by name. Each report's
roles and filters live in its own `.json`, not in the seed module.

Every report needs a **Project**. With no project set, a report returns no rows.

Only **submitted** documents count as real (docstatus = 1). Drafts and cancelled are excluded,
consistent with the rest of the app (a draft WO/bill/invoice isn't a commitment/receivable yet).
Measurement Books are the exception: they count when `status = Certified`.

---

## 1. Delay Analysis
*Stages slipping, by how much, what waits downstream, and current progress.* — **Roles:**
Director, PM, QS, Site Engineer (plus the admin roles).

`delay_analysis(project)` returns three views over the project and its immediate sub-projects:

| View | Source | Notes |
|---|---|---|
| Stages | `Stage Planning` (`stage_name`, `planned_start`, `planned_end`, `mean_progress`, `task_count`, `completed_task_count`) | `overdue` = days past `planned_end` while progress < 100; `downstream` = stages that depend on it (`Stage Planning Dependency`) |
| Silent tasks | `Task` (not group, not Completed / Yet To Start) + last `Task Progress Entry.entry_date` | active tasks with no progress entry in the last 3 days (`SILENT_DAYS`), or ever |
| Weekly trend | `Task Progress Entry` per week | entries filed and completions (`cumulative_progress >= 100`) over the last 6 weeks (`TREND_WEEKS`) |

Stages are sorted by most days late first. Stage completion reuses the Stage Planning
controller's own `mean_progress` and task counts, so this report and the Stage Planning screens
never disagree.

---

## 2. Billing and Collection
*One row per client invoice: raised, due, overdue, invoiced, received, outstanding.* —
**Roles:** Director, PM, Accountant. **Filters:** Project (required), Customer, Invoice,
From/To (on `posting_date`), Overdue only.

Rows are submitted **Sales Invoices** on the project:

| Column | Source |
|---|---|
| Invoice / Customer / Raised / Due | `name`, `customer`, `posting_date`, `due_date` |
| Overdue (days) | `DATEDIFF(today, due_date)` when `outstanding_amount > 0` and `due_date < today`, else 0 |
| Invoiced | `grand_total` |
| Received | `grand_total − outstanding_amount` |
| Outstanding | `outstanding_amount` |
| Retention | always "—" |

Summary cards: Invoiced, Received, Overdue (outstanding on the overdue rows) and Retention held.
**Caveat:** retention withheld by the client isn't modelled on the Sales Invoice yet
(`retention_amount` exists only on Subcontractor Bill, which is what *we* withhold). The report
shows "—" rather than a zero that would read as "the client withholds nothing".

---

## 3. Subcontractor Position
*WO value, measured, billed, paid, retention and outstanding, per subcontractor.* —
**Roles:** Director, PM, Accountant. **Filters:** Project (required), Subcontractor. Grouped by
**Subcontractor** (Supplier).

| Column | Source | Formula |
|---|---|---|
| WO Value | `Subcontractor Work Order.total_value` (submitted) | total committed to the subcontractor |
| Measured Qty | `Measurement Book.measured_total` (status = Certified, via `work_order → WO.subcontractor`) | certified measured quantity |
| Billed | `Subcontractor Bill.gross` (submitted) | gross billed |
| Retention | `Subcontractor Bill.retention_amount` (submitted) | held back |
| Paid | linked `Purchase Invoice.grand_total − outstanding_amount` (`Subcontractor Bill.purchase_invoice`) | actually paid |
| Outstanding | `Billed − Paid` | still owed |

The three sources (WOs, Measurement Books, Bills) are unioned and rolled up per subcontractor.
Subcontractors with no WO value and nothing billed are dropped.
**Caveat:** "Measured Qty" is a quantity total (from certified MBs), not a currency value.

---

## 4. Material Status
*Ordered → received → consumed → at site, by item, with a delivery flag.* — **Roles:**
Director, PM, Site Engineer, Foreman. **Filters:** Project (required), Late deliveries only,
Not fully delivered. Grouped by **Item**.

| Column | Source | Formula |
|---|---|---|
| Ordered | `Purchase Order Item.qty` (parent PO submitted) | quantity ordered |
| Received | `Purchase Receipt Item.received_qty` (parent PR submitted) | quantity received |
| Consumed | `Stock Entry Detail.qty` where parent `Stock Entry.stock_entry_type = 'Material Issue'` (submitted) | issued to site |
| At Site | `Received − Consumed` | on-hand derived from the project's own movements |
| Flag | PO item `schedule_date` and `per_received` | "Delivery overdue Nd" if a line is past its schedule date and not fully received, else "N pending" if ordered > received, else "—" |

Project scoping uses the `project` field on Purchase Order Item, Purchase Receipt Item and
Stock Entry. The report reads the project's documents with SQL, so it first checks that the user
may read the Project (`frappe.has_permission("Project", "read", ...)`).
**Caveat:** "At Site" is computed as *received − consumed* (project-accurate) rather than from
`Bin.actual_qty`, because `Bin` is keyed by warehouse and has no project field. This is a close
proxy for current on-site stock per project.

---

## Roles & visibility
A Script Report's roles are set in its own `.json`. Delay Analysis has no Report of its own to
run, so it is gated by an anchor Report, **BuildSuite Delay Analysis**, seeded by
`buildsuite_core/report_access.py` (`_REPORT_ANCHORS`, `seed_report_anchors`).
`report_access._FILE_REPORT_ROLES` holds the persona roles for the file-based reports; both
lists feed `reset_report_roles_to_matrix()`, which a patch runs to re-baseline existing sites.

The workspace tile is **hidden** for any user who can't run the report:
`api/workspace_setting._resolve` checks `Report.is_permitted()` for a report tile, and
`report_access.is_route_permitted()` for a route tile. The SPA route guard denies a deep link the
same way. So a Site Engineer sees Delay Analysis and Material Status, while Billing and
Subcontractor Position appear only for the finance roles. No per-tile role config is needed.

`report_access.validate_report_roles` (a `Report` `validate` hook) blocks granting a report to a
role that can't see any workspace the report is tiled in.

## Adding or changing a report
- **Script Report:** change the query, columns or filters in its `<slug>.py` / `<slug>.json`.
  The file is synced on migrate. A role change also goes in `report_access._FILE_REPORT_ROLES`.
- **Tile:** edit the `REPORTS` tuple. `seed_workspace_reports()` only seeds a workspace that has
  no rows yet (it respects admin edits), so a new tile on existing sites needs a small patch.
