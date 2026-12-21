# Permission exceptions

Every place BuildSuite grants access beyond a user's own DocPerms: code that elevates, reads that
bypass permissions, writes with `ignore_permissions`, and DocPerms that exist only because another
feature needs them. Line numbers drift; search for the function named. `setup.py` below is
`buildsuite_core/permissions/setup.py`.

Note: `has_permission` hooks can only deny (Frappe acts only on False), so "widening" hooks are
scoping switched off, not grants.

## The rule for new dependency access

A feature that needs a role to reach a record it does not own (a supplier's address, a work order,
a customer) gets the DocPerm, **narrowed by the project scope registry**
(`buildsuite_core/permissions/project_scope.py`), and a row here. No `frappe.set_user`, no
elevation helper, no site-wide grant. A registry path says how a record reaches a project:

| Doctype | Paths (any one) | No project reached |
|---|---|---|
| Purchase Order, Purchase Receipt, Material Request | created by the user; `project`, `items.project` | hidden (company-wide roles see all) |
| Subcontractor Work Order | created by the user; `project` | hidden (company-wide roles see all) |
| Purchase Invoice, Sales Invoice | created by the user; `project`, `items.project` | **visible** (overheads; company-wide roles see all) |
| Supplier | created by the user; `<Purchase Order.supplier`, `<Purchase Receipt.supplier`, `<Purchase Invoice.supplier`, `<Subcontractor Work Order.subcontractor` | hidden (maintainers and pickers see the list) |
| Customer | created by the user; `lead_name` (a lead they may read); `<Project.customer`, `<Sales Invoice.customer` | hidden (maintainers and the PM see the list) |
| Address | created by the user; `is_your_company_address`; Dynamic Link to a visible Customer / Supplier / Lead, or to a Company | hidden |
| Contact | created by the user; Dynamic Link to a visible Customer / Supplier / Lead | hidden |

Users who see every project (Administrator, System Manager, an "All projects" persona, an "until
added to a team" persona not on a team) and portal (website) users are never narrowed. A record not
saved yet is left to the DocPerms.

Three carve-outs (`project_scope.MAINTAINER_ROLES`, `COMPANY_WIDE_DOCTYPES` with the persona's
Document visibility, `PICKER_ROLES`), as the client decided on 2026-12-16:

- **Maintainers** of a party master see all of it, and everything reached through it (its
  addresses and contacts): Supplier: Administrator, Director, Procurement Officer, Accountant;
  Customer: Administrator, Director, Accountant. They create the party a new order, bill or
  project goes to before it reaches any project.
- **Every project's documents**: a user whose persona's **Document visibility** is "All projects'
  documents" sees every Purchase Order, Purchase Receipt, Material Request, Subcontractor Work
  Order, Purchase Invoice and Sales Invoice, whatever their persona's project visibility
  (`permissions/project.document_visibility`). Seeded for the Director, the two admin personas, the
  Procurement Officer and the Accountant (patch `seed_persona_document_visibility` gives each
  existing persona what its users saw). A user with no persona, or holding a company-wide role
  (`COMPANY_WIDE_DOCUMENT_ROLES`) that their persona does not grant, still sees them all by role.
  The older Purchase Order hook (`permissions/purchase_order.is_po_scoped`) follows the same
  setting.
- **Pickers** see the whole list but nothing further: Supplier: Site Engineer, Foreman, Store
  Keeper (a delivery with no purchase order in BuildSuite Field), PM and QS (they raise and edit
  orders and work orders to any supplier or subcontractor); Customer: PM (a new project's client).
  Those parties' addresses and contacts still follow their projects, so the PM no longer reads
  another project's addresses and contacts (client decision), and an unmatched delivery from a
  supplier whose address or contact reaches none of the user's projects is refused when ERPNext
  fills that address on the receipt (open item).

### Site rules (Project Scope Settings, 2026-12-18)

An administrator scopes any other doctype whose own `project` field (standard or custom) links to
Project from the Desk (**Project Scope Settings**), with no code change. A rule adds the paths
"created by the user" and `project`; "Records without a project" is Hidden (default) or Visible.
Personas whose Document visibility is "All projects' documents" see every record. Rules only
narrow: they never grant a read the DocPerms don't give.

- **Subcontractor Bill** ships as a standard rule (install + patch `seed_project_scope_rules`, added
  only where no row for it exists). A standard rule can be disabled, never removed, so the seed
  never puts back one a site switched off.
- A doctype can't be a rule when the code registry holds it (Subcontractor Work Order stays in code:
  Supplier scoping passes through it) or when any app already narrows it with a permission hook of
  its own (Task, Stock Entry, ...).
- Wiring: one wildcard (`"*"`) `permission_query_conditions` and `has_permission` hook
  (`project_scope.site_rule_query_conditions` / `site_rule_has_permission`), returning at once for a
  doctype with no rule. Rules are cached (`SITE_RULES_CACHE_KEY`) and the cache is cleared when the
  settings are saved, so a change applies without a restart.
- Not filtered (as for the code registry): raw SQL, `frappe.qb` and `frappe.get_all` reads.
  `supplier_bill.list_payables` and `payables_summary` now read as the user (`_read_as_user`, a
  `frappe.get_list` after a doctype read check), so a site rule on Subcontractor Bill applies there.

### Grants narrowed by the registry (patch `grant_scoped_dependency_access`, 2026-12-15)

| Roles | Doctype | Rights | Why |
|---|---|---|---|
| Administrator, Director, Estimator (lead converters; **not the QS**, client decision 2026-12-16) | Customer | create (+ read) | converting a won lead (ERPNext's conversion) |
| lead converters | Address, Contact | select, read, write, create | the conversion links and marks the lead's address and contact |
| Administrator, Director, PM, Accountant (bill / invoice writers) | Address, Contact | select, read | ERPNext renders the party's address and contact on the bill / invoice as the person. For the PM this is the read an existing site already has from the old receipt grant (see section D, PM row): it stays, narrowed to the PM's projects |
| Foreman | Subcontractor Work Order | read (+ line read, link select) | the daily headcount picks the work orders (Site Engineer already read them) |

Each is added only where missing, never lowered. Indexes on `project` for the scoped ERPNext
doctypes (install / migrate: `install.ensure_project_scope_indexes`) and on Project Team `user` and
the work order's `project` / `subcontractor` keep the narrowed lists fast.

## A. Code elevation (set_user / as_administrator)

None left. The four rows below were removed by the project scope registry; kept here as the record.

| Where | What | Who | Why it was there | Status |
|---|---|---|---|---|
| utils/session.py `as_administrator()` | the helper (and its two `# nosemgrep: frappe-setuser` lines) | n/a | ERPNext's nested Address and party reads honour no ignore flag | **REMOVED** (file deleted) |
| api/invoice.py `save_invoice` | Sales Invoice build + save | invoice writers | "no access to this document: Address" | **REMOVED**: invoice writers read Address / Contact, project-scoped (patch grant_scoped_dependency_access); the owner restore stays |
| api/supplier_bill.py `save_bill` | Purchase Invoice build + save | bill writers | same | **REMOVED**: bill writers read Address / Contact, project-scoped (same patch); the owner restore stays |
| utils/lead.py `convert_lead_to_customer` | Customer insert, lead's Contact / Address, quotation re-pointing | Estimator, Director, Administrator | ERPNext marks the lead's contact / address primary as the person | **REMOVED**: ERPNext's default conversion as the person; the lead converters create Customers and create / write Address and Contact, project-scoped (same patch). The Customer insert keeps `ignore_permissions` (the caller checks Customer create). The QS manages leads but does not convert them |

## B. Reads that bypass permissions in API code

| Where | Doctype | Who | Note |
|---|---|---|---|
| api/subcontractor_manpower.py `form_context` | Subcontractor Work Orders | Site Engineer, Foreman | **REMOVED**: read with `frappe.get_list`, so only work orders on the user's projects (registry). The Foreman reads work orders now (patch grant_scoped_dependency_access); lines are read for the listed orders only, and their `rate` is null for the site team (permissions/work_order, below) |
| api/field_attendance_app.py `get_subcontractor_day` | Subcontractor Work Order + lines | site team | **REMOVED**: `frappe.get_list` (registry-scoped); line `rate` null for the site team, key kept (the Field mobile app) |
| api/subcontractor_manpower.py `_serialize` | work order + lines | entry readers | |
| api/insights.py `line_dataset` | Expense Entry lines, Purchase Receipt, Stock Entry, Field Attendance | parent-doctype readers | **FIXED** (2026-12-15): parents are read with `frappe.get_list`, so if_owner, the project team, User Permissions and the purpose gate apply; only those parents' lines are joined (`frappe.get_all` on the child table) |
| api/suppliers.py `list_suppliers`; api/customers.py `list_customers`; api/subcontract.py `list_subcontractors` | Supplier / Customer, primary contact, open advance | readers of Supplier / Customer | **FIXED** (2026-12-19): refuse without read and read with `frappe.get_list`, so User Permissions and the project scope apply (a Site Engineer sees their projects' customers). The advance is null without Payment Entry read (`utils/party.can_read_advances`). `api/suppliers._trades_by_supplier` still reads every supplier's Trades, but only trade names |
| api/home.py `get_home_dashboard` | SI/PI outstanding, PO totals, many counts | every persona, by tile | "elevated count/sum… Keep it that way". The SI/PI money follows `finance_report.finance_scope` (2026-12-18): company-wide for the Director, Accountant and admins, the PM's own projects for a PM, nothing for anyone else |
| api/home.py `_cash_and_bank` | Account / GL balances | Director, Accountant, admins (`finance_scope` company-wide) | |
| api/stock_masters.py:49-60 `_items_in_stock` | Bin | stock roles | count only |
| api/company.py:219 `full_day_hours` | permission-level-protected Company field | Project readers | |
| api/project_settings.py `_rows` | tab child rows | readers | low risk |

## C. Writes with ignore_permissions outside the caller's matrix

| Where | Doctype | Who | Note |
|---|---|---|---|
| api/rate_master.py:254 `update_rates_from_po` | Construction Rate Master | Procurement Officer (read-only on it) | deliberate |
| api/customers.py `create_customer`, `update_customer` | Customer (+ Contact) | Customer create / write (checked first, 2026-12-15) | saved with `ignore_permissions` after the doctype check, so the record is not checked against the project scope registry. api/suppliers.py `create_supplier` / `update_supplier` do the same for Supplier |
| api/field_employee.py:81-132 | Employee | HR, PM, Site Engineer | self-service User Permission workaround |
| utils/petty_cash.py:245, 264 | Journal Entry insert/submit/cancel | disburse roles (JE read only) | |
| doctype/petty_cash_request/petty_cash_request.py `disburse`, `cancel_disbursement`; api/petty_cash.py `issue_direct`, `undisburse`, `cancel_request` | Petty Cash Request | disburse roles (`_can_disburse`); `cancel_request`: write on the request | the save after paying sets `paid_amount`, `amount_change_reason` and the status; `issue_direct` inserts the holder's request; `undisburse` deletes a direct issue |
| api/leads.py `_release_lead_contacts` (`delete_lead`) | the lead's own Contact / Address: delete, or unlink the lead from a shared one | lead deleters (Director, Estimator, QS, admins; no Contact / Address delete) | ERPNext's `Lead.on_trash` does this as the person, so deleting a lead with a contact was refused. Only after Lead delete is checked, and only records linked to that lead (2026-12-20) |
| doctype/expense_entry/expense_entry.py:181, 194 | Journal Entry | expense submitters | |
| utils/subcontract_billing.py `generate_purchase_invoice` | Purchase Invoice, Account, UOM, Item | QS, Accountant | "internal accounting artifact" |
| api/finance_account.py:151-268 | Account, opening JE | Admin, Director, Accountant | role-gated |
| api/users.py, api/persona.py, doctype/persona | User, Persona | admins | role-gated |
| doctype/stage_planning/stage_planning.py `add_stage_delay_reason` | Stage Planning (also after submit) | **any reader** | delay log is "not a stage edit" |
| api/boq.py:238, 1184; invoice.py:41-53; supplier_bill.py:86-122; timesheet.py:34; field_employee.py:28 | UOM, Item Group, Item, Account, Activity Type, Employment Type | endpoint callers | create the master on first use |
| utils/project.py:253-277 `cascade_delete_project` | child Projects, Stage, Task, WP, File | project deleters | guarded cascade |
| doctype/task_progress_entry/task_progress_entry.py:61, 229 | Task rollup | Foreman, Site Engineer | derived progress |
| utils/payment_review.py `take_step` (api/finance_payment.py `review_payments`) | Payment Entry submit (Submit) or save (Reject) | the roles the active payment Workflow names on those steps (shipped: Director, admins) | while the payment approval flow is on, the workflow step is the permission: its role needs read on Payment Entry (the Workflow check asks that of every role it names) but not write or submit. Frappe still checks the transition for the user on save, and a plain submit is refused (`guard_submit`) |

## D. Grants in the matrix that exist only because another feature needs them

| Where | Roles | Doctype | Why |
|---|---|---|---|
| setup.py `SITE_TEAM_PO_READ`; patches/grant_site_team_delivery_permissions | Site Engineer, Foreman | Purchase Order read (+ child read, link select) | Field deliveries (#549). **Now project-scoped** by the registry (was every order on the desk) |
| setup.py `setup_receipt_party_permissions` | all Purchase Receipt creators | Address, Contact read | ERPNext renders the receipt's address with a read check (#549). **Now project-scoped** by the registry (was site-wide on the desk) |
| setup.py `_STATUS_STEPS` (Director); patches/grant_director_procurement_status_steps (B3, 2026-12-11) | BuildSuite Director | Purchase Order, Material Request: **write + submit** (no create/cancel/amend/delete) | Frappe needs write + submit for a submitted → submitted workflow step (Hold/Resume/Close/Re-open, Stop/Resume). Narrowed by permissions/procurement_status.has_status_step_permission: refused on anything not stored as submitted when the Director is the user's only write role. Replaces a planned bypass. |
| setup.py `BIN_ROLE_PERMS` | 8 roles incl. Foreman, Accountant | Bin read | Material Issue form stock list |
| setup.py `LINKED_MASTER_DOCTYPES`, `setup_linked_master_permissions` | every Project reader | Company, Customer, Project Type, Project Category, **Employee**, Task Type, Persona | "if you can read a Project, you can read what it links to" |
| setup.py `setup_child_table_read_access` read mirror (+ patches) | every reader | child tables read, link targets select | deny-list `_READ_MIRROR_DENYLIST` |
| setup.py `SUBCONTRACT_BILL_ROLE_PERMS`; patches/grant_child_table_read_access | Work Order readers | Subcontractor Bill read | "% billed" column. **Estimator REMOVED**: the matrix gives the Estimator no bill access, and the work order page reads bills only for a bill reader (2026-12-18) |
| setup.py `setup_petty_cash_permissions`; patches/grant_account_select_read | Site Engineer, Foreman, Procurement Officer; disburse roles | Account; Journal Entry read | pickers |
| setup.py `setup_subcontract_permissions` | bill roles | Account read, tax templates, Tax Category, Tax Withholding Category | billing pickers |
| setup.py `setup_project_finance_report_access` (`PF_REPORT_ROLES`, `ACCOUNTING_DIMENSION_READ_ROLES`) | Admin, Director, Accountant; Accounting Dimension also PM, QS | **GL Entry read**, GL/P&L reports, Accounting Dimension read | run_report gate. PM and QS **REMOVED** from GL Entry and the GL / P&L reports (2026-12-15, `remove_pm_qs_finance_report_access`, patch pm_qs_finance_reports_qs_stock); they keep Accounting Dimension read (the list of dimensions, not money) |
| setup.py `setup_mobile_permissions` | all personas: Account read, File CRW; Site Engineer/Foreman: JE read, Item, full MR/SE/PR; PM: PR | various | companion mobile app |
| setup.py `UOM_READ_ROLES`, `ITEM_GROUP_ROLE_PERMS`, `WAREHOUSE_ROLE_PERMS`, `ITEM_ROLE_PERMS`, `setup_terms_permissions`, `setup_subcontract_permissions` (Store Keeper Supplier read); patches/grant_item_group_select, grant_foreman_item_select_read | various | UOM, Item Group, Warehouse, Item, Terms and Conditions (select), Store Keeper Supplier read | pickers |
| setup.py `MATERIAL_REQUEST_OWN_RULES` + `_apply_own_rules`; patches/field_persona_access_permissions (fix/field-persona-access, 2026-12-14) | Site Engineer, Foreman | Material Request: second rule, **if_owner** read + **delete** | delete their own draft request in Field (tester SE1, F1). Own records only; Frappe never deletes a submitted one. |
| data/workflows.json + patches/field_persona_mr_workflow_steps (2026-12-14) | Site Engineer, Foreman | Material Request Approval: **Submit for Approval** (Draft → Pending Approval), project team only | send their own request for approval (SE1, F1, PM1). Workflow row, not a DocPerm; team condition written by utils.team_workflow_approvals. |
| data/workflows.json + patches/field_persona_mr_workflow_steps; permissions/procurement_status `workflow_step` / `_director_workflow_step` (2026-12-14) | BuildSuite Director | Material Request Approval: **Approve / Reject** (Pending Approval), all projects; and the save / submit of that draft while the bridge takes the step | approve and reject requests (D2). No new DocPerm: the B3 Director write + submit is let through on a draft ONLY inside api.workflow.apply_action, for that document, from its stored state, by an action and to a state a Director transition lists. Plain edits / submits of drafts and Frappe's apply_workflow called directly stay refused (tested). |
| setup.py `_RAISE_OWN`; patches/field_persona_access_permissions (2026-12-14) | Store Keeper, Procurement Officer, Estimator, HR Manager (+ QS on Expense Entry) | Petty Cash Request, Expense Entry: **if_owner write + delete** | edit / withdraw / delete their own request or draft expense (P3, HR2). Patch turns them on only where the role's rule is if_owner (never on an all-records rule). |
| setup.py `FIELD_ATTENDANCE_ROLE_PERMS` (PM `_READ`, `TIMESHEET_ROLE_PERMS` split out), `_MOBILE_FIELD_ATT_ROLES`, `setup_mobile_permissions` PR row, `_receipt_creator_roles`; patches/field_persona_access_permissions (2026-12-14) | BuildSuite PM | Purchase Receipt, Field Attendance: **REMOVED** write, create, submit, cancel, delete (+ amend, import, which Frappe refuses without write/create). Kept: read, report, export, print | user-approved removal (PM3, PM5): the PM reads deliveries and attendance. Timesheet unchanged (PM keeps full). New sites: the PM no longer gets Address/Contact read from `setup_receipt_party_permissions` (derived from receipt creators); live sites keep it (patch does not touch it). With the project scope registry both kinds of site give the PM the same Address / Contact read (the bill-writer grant: ERPNext renders the supplier's address on the bills the PM raises), narrowed to the PM's projects: the PM's read on other projects' addresses and contacts is gone (client decision, 2026-12-16) without deleting a rule. |
| patches/dedupe_owner_custom_docperms; setup.py `_role_rule` / `_ensure_role_rule` (2026-12-14) | BuildSuite roles | Custom DocPerm housekeeping (no grant change): duplicate rules per role / doctype / level / if_owner merged into the oldest, with the union of their flags | ~85 copies per role on Petty Cash Request / Expense Entry, from add_permission looking only for if_owner=0 rules. Union = every flag any copy had, so nothing is lost. |
| api/field_documents.remove_file (2026-12-14) | anyone who added the file, or may write its record | File delete | **no new grant**: File delete comes from Frappe's standard "All" rule + File.has_permission (owner, or write on the attached record); the endpoint adds the project-document / not-submitted checks and deletes as the user. |
| api/petty_cash.save_request (2026-12-14) | all | Petty Cash Request | **removed** `ignore_permissions`: now checks create (new) / write (edit) and saves as the user. |
| setup.py `RFQ_ROLE_PERMS`, `SCHEDULE_SNAPSHOT_ROLE_PERMS`, `remove_director_write_rights`; patches/director_read_only_quotations_and_snapshots (fix/role-matrix, ISS-473, 2026-12-14) | BuildSuite Director | Request for Quotation, Supplier Quotation: **REMOVED** write, create, delete, submit, cancel, amend, email, import. Schedule Snapshot: **REMOVED** write, create, import (delete kept). Kept: read, select, report, export, print | user-approved removal: the Director reads quotations (Procurement raises/sends them). Snapshot delete stays because the Schedule's Delete revision uses it; capture / undo / restore never used the removed rights. Not changed (would break other features): Purchase Invoice, BOQ Group/Item/Sub Item. |
| setup.py `STOCK_ENTRY_ROLE_PERMS`, permissions/stock_entry.py Material Issue read; patches/grant_material_issue_pm_cancel_qs_read (fix/role-matrix, ISS-474, 2026-12-14) | BuildSuite PM; BuildSuite QS | Stock Entry: PM **+ cancel** (no delete/amend); QS **read** (+ Stock Entry child read, link select), narrowed to Material Issue by the purpose gate | PM cancels a wrong issue; QS reconciles issues against BOQ cost codes. Raised where missing, never lowered. |

| setup.py `WORK_ORDER_RATE_ROLE_PERMS`, `grant_work_order_rate_permissions`; permissions/work_order.py; patches/work_order_rates_permlevel (2026-12-16) | PM, QS, Procurement Officer, Director, Administrator, System Manager (read + write); Estimator, Accountant (read) | Subcontractor Work Order **permission level 1** (Total Value, line Rate and Amount) | Not an extra grant: the money moved to level 1 (client decision: the site team see quantities only), so every role that keeps the money needs a level-1 rule. The Site Engineer and Foreman get none. Endpoints that build the payload by hand (api/subcontract, api/subcontractor_manpower incl. the Labour Count and bill preview, api/subcontractor_bill.get_wo_bill_context, api/field_attendance_app) send those values as null, keys kept; the Work Order Register drops its Value column; the seeded print leaves the money out. The Site Engineer's bill money: next row. |
| setup.py `SUBCONTRACT_BILL_MONEY_ROLE_PERMS`, `grant_subcontractor_bill_money_permissions`; permissions/subcontractor_bill.py; patches/subcontractor_bill_money_permlevel (2026-12-18) | PM, QS, Procurement Officer, Accountant, Administrator, System Manager (read + write); Director (read) | Subcontractor Bill **permission level 1** (line Rate and This Period Amount, tax Amount, the totals from Gross to Net Payable, discount amount, advance recovery) | Not an extra grant: the money moved to level 1 (client decision: the Site Engineer sees a bill's quantities only, as on the work order), so every bill reader that keeps the money needs a level-1 rule. The Site Engineer gets none (the Foreman and Estimator read no bills). api/subcontractor_bill (the bill page, the bill list) and the Labour Count send the amounts as null, keys kept; a bill's payments and advances are refused; get_wo_billed_by_line and subcontract_actual_by_cost_code send nothing. Still open: the BOQ Committed / Actual figures and the project dashboard still include work order and bill amounts for anyone who reads the project |

## E. Scoping switched off

The project scope registry follows `_is_scoped` below, so the "until added to a team" gap applies to
it as well. Inside it, the master maintainers (Supplier: Administrator, Director, Procurement
Officer, Accountant; Customer: Administrator, Director, Accountant) see the whole party master and
its addresses and contacts (`project_scope.MAINTAINER_ROLES`), personas whose Document visibility is
"All projects' documents" see every procurement and finance document (`COMPANY_WIDE_DOCTYPES`), and the pickers (site team, PM, QS; PM for
customers) see the whole list without reaching further (`PICKER_ROLES`).


| Where | Effect |
|---|---|
| permissions/project.py `_is_scoped` | "All projects until added to a team" (the persona's Project visibility; with no persona, `FLIP_ROLES`: PM, HR, Estimator, QS, Procurement, Store Keeper, Accountant): an unteamed user sees every project, task and stage |
| permissions/stock_entry.py `has_stock_entry_permission` | purposes outside Issue/Transfer/Receipt fall back to DocPerm |
| permissions/task_progress_entry.py:60-78 | an entry whose task has no project has no team check |
| utils/employee_permissions.py `drop_self_service_for_managers` (+ patch) | deletes ERPNext's own-record Employee User Permission for roster managers |
| permissions/sco.py `_is_own_scoped` | own-scope dropped when the user also holds a broader role (by design) |

## nosemgrep without a reason

utils/project.py; utils/task.py (three). Patches: backfill_stage_aggregates:20, convert_site_execution_reports_to_script:26, point_delay_analysis_tile_to_route:25, rebaseline_report_role_matrix:21, recompute_stage_completed_counts:20, rename_petty_cash_entry_type:16, seed_project_settings:14, sync_report_filters:17, tile_rate_check_in_estimation:29. All are bare `frappe.db.commit()  # nosemgrep`; add the reason.

## Worst five

1. ~~subcontractor_manpower.form_context: every work order on every project, with rates, to the site team.~~ Removed (registry).
2. ~~insights.line_dataset: expense lines company-wide to any expense reader.~~ Fixed (parents read with `frappe.get_list`).
3. ~~home.get_home_dashboard: company-wide money totals by tile.~~ Now the Finance Overview's roles only; the PM gets their own projects (`finance_report.finance_scope`).
4. ~~GL Entry, GL and P&L reports for PM and QS.~~ Removed (2026-12-15). (Address and Contact desk read for the site team: now project-scoped.)
5. "Until added to a team" visibility. ~~`list_suppliers` / `list_customers` for any logged-in user.~~ Fixed (read as the user). (create_customer now needs Customer create.)

| setup.py grant_accountant_expense_entry_rights; patches/grant_accountant_expense_entry_rights (2026-12-14) | BuildSuite Accountant | Expense Entry: + select, email, import, share (on top of CRWD + submit/cancel/amend; not if_owner; no mask) | Business-set rule (Role Permissions Manager screenshot): the Accountant runs expenses end to end. Add-only. |

| utils/party.py upsert_primary_contact | Supplier / Customer editors | Contact | **KEPT** `ignore_permissions`, gated by the caller's write on the party: the primary contact is part of the party's record. A PM or QS sees the whole supplier list (and may edit it) but its contacts only through their projects, so saving as the person would refuse an edit to a supplier off their projects. No Contact write grant for party editors |
