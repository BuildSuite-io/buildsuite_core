# BuildSuite Core — Developer Inventory

A catalog of the app's features, systems, utilities, and conventions, meant as a **review checklist**: skim it and mark what deserves real documentation. Each entry is a one-liner with key files where useful.

Legend: **[undoc]** = no dedicated doc yet · **[has doc]** = some doc exists (see §K) · **[footgun]** = non-obvious, high-value to write down.

---

## A. Cross-cutting architecture & "seams"

- **Single-company seam** — app runs single-company; the working company resolves via `utils/project.default_company()` / `useActiveCompany()`, never hardcoded. Multi-company is a master switch on **BuildSuite Core Settings** (`multi_company_enabled`) that scopes lists/pickers/new-record defaults. `docs/multi-company.md`. **[has doc]**
- **Single-currency by construction** — no multicurrency in use; everything posts in the default company currency. ERPNext-native MC fields exist but are unused. **[undoc]**
- **Company follows the project** — a project takes the parent's company, else the default (`utils/project.set_company_on_insert`, `enforce_company_rules`); accounting documents derive theirs from the project (`anchor_company_to_project`, the APIs' `_company_for(project)`). Item, Supplier and Customer are global masters with no BuildSuite company field (`patches.drop_party_company_field`, `patches.drop_item_company_field`). **[undoc]**
- **Custom fields & property setters are code, not fixtures** — `custom_property_list/custom_field.py` (`CUSTOM_FIELD` map) synced via `after_migrate`/`before_migrate` (`install.py`), NOT JSON fixtures. Explains why `bench migrate` applies field changes. **[undoc · footgun]**
- **Permission setup is install-only** — `permissions/setup.py:setup_record_permissions()` runs on `after_install`, not `after_migrate`; role/perm changes reach existing sites only via a **patch**. **[undoc · footgun]**
- **`_apply_role_perms` drops unlisted BuildSuite roles** — a doctype's full perm set must be applied in **one** call (full + select together), or the second call wipes the first's roles. **[undoc · footgun]**
- **Duplicate Custom DocPerm rows break scope resolution** — a role with a stale extra read row (`if_owner=0`) reports read-all; a clean setup yields one row per role/permlevel. Worth a note + optional dedup patch. **[undoc · footgun]**
- **Dependency access** — no in-request elevation (`utils/session.as_administrator()` was removed): grant the DocPerm and narrow it with the project scope registry (`permissions/project_scope.py`); every exception is listed in `docs/permission-exceptions.md`. Admins scope other doctypes from the Desk with **Project Scope Settings** site rules. `docs/project-scope.md`. **[has doc]**
- **Print architecture** — SPA prints via server-rendered default Frappe Print Formats; customize by seeding a Print Format + `default_print_format` (no frontend change); dark mode via `.print-document`. `api/printing.py`, `components/ServerPrintDocument.vue`. **[undoc]**
- **i18n** — SPA reuses Frappe's `__()` (`utils/translate.js`); app CSV `translations/fr.csv`; `bench clear-cache` required after CSV changes. **[undoc]**

## B. Permissions & access control

- **Two-layer model** — authoritative DocPerms (`permissions/setup.py`, tested by `TestPersonaCrudMatrix`) + cosmetic Vue gates (`data/roles.js`, `usePermissions`). `frontend/PERMISSIONS.md`. **[has doc]**
- **Persona → role sync** — `Persona` / `Persona Role` doctypes; `utils/user.sync_persona_roles` (User.validate hook) keeps a user's BuildSuite roles in sync with their persona; every persona also carries the workflow-editor marker role (`BuildSuite Project User`, `setup.WORKFLOW_EDITOR_ROLE`). A persona also sets **Project visibility** (team only / until added to a team / all) and **Document visibility** (follow project visibility / all projects' documents), read by `permissions/project.project_visibility` / `document_visibility`. **[undoc]**
- **SPA permission payload** — `api/permission.py:get_resource_permissions` + `permissions/resource_map.py`. Maps DocPerms to the frontend, including **scope** (`readScope`/`writeScope`/`deleteScope` = `all`|`own`|`none`) resolved from the `if_owner` map (because doc-less `has_permission` can't tell "own" from "all"). Consumed by `usePermissions` (`canReadAll`, `canEdit`, `canEditRecord`, `ownsRecord`). **[undoc · subtle]**
- **Row-level scoping hooks** — `permission_query_conditions` + `has_permission` for Project, Task, Work Package, Task Progress Entry, Stage Planning, Scope Change Order, Stock Entry (by purpose), Purchase Order (`permissions/*.py`); the project scope registry adds its doctypes (`project_scope.SCOPED_DOCTYPES`: orders, receipts, requests, work orders, invoices, parties, addresses, contacts) and a wildcard hook for the site rules (`hooks.py`). **[undoc]**
- **Beneficiary-owner model (Petty Cash + Expense)** — `owner` = the beneficiary, `raised_by` = the creator, native `if_owner` (no permission hook); `utils/beneficiary_owner.py` `doc_events`. See-all = Admin/Director/Accountant/SysMgr; everyone else own-scoped. The finance panels gate org-wide tabs on `readScope`. **[undoc]**
- **Report access matrix** — `report_access.py` (which roles see which reports; constrained by workspace visibility). `docs/site-execution-reports.md` covers it for Site Execution. **[has doc]**
- **Mobile permission layer** — `setup_mobile_permissions()` layers extra DocPerms for the companion mobile app (upgrade-only). **[undoc]**
- **Caveat: ERPNext User Permissions** — self-service User Permissions can silently narrow access and break the matrix. **[undoc]**

## C. Backend feature modules (`buildsuite_core/api/*.py`)

**Estimation & BOQ:** `boq` (assembly explosion, revisions, clone, template import, actuals recompute), `boq_actuals` (cost-code actuals log), `cost_report` (Cost vs Budget by cost code), `estimation_seed`, `rate_master` (+ construction rate history), `insights` (ask-a-question reporting), `tender`. `docs/boq-implementation.md`, `docs/jv-cost-code-actuals.md`.

**BOQ cost accounting (worth its own page):** **Actuals** (Material Consumption / Subcontractor Bill / Expense Entry, by cost code) vs **Committed** (submitted Subcontractor Work Order **+ Purchase Order** lines, by cost-code group) + the Committed/Actual **drill-down modals**. The **cost-code pattern**: four fields (`cost_code_type/group/item/label`, `custom_*` on ERPNext doctypes) + the shared `CostCodePicker.vue`.

**Procurement & stock:** `procurement`, `procurement_docs` (Material Request / Purchase Order / Purchase Receipt, with per-line cost codes), `material_request`, `rfq` (request for quotation, supplier quotations and their comparison), `procurement_report`, `stock_dashboard`, `stock_entry`, `stock_ledger`, `stock_masters`.

**Subcontract:** `subcontract` (subcontractors, Work Orders, committed-by-cost-code, SOV read/save), `subcontractor_bill`, `subcontractor_manpower` (daily headcount, Labour Count), `supplier_bill` (supplier bills and payables), `suppliers` (suppliers and their trades). `docs/subcontractor-bills.md`.

**Project Finance:** `finance_account`, `finance_payment` (advances / receipts / payments), `finance_report` (P&L, aged, financial position), `invoice` (Sales Invoice wrapper), `petty_cash` (requests, disbursing the amount paid, holder statements), `expense_entry`.

**Site execution / schedule:** `material_consumption`, `progress_report`, `project_dashboard`, `project_team`, `schedule`, `schedule_engine`, `schedule_snapshot` (baselines), `delay_analysis`, `task_assignment`. `docs/schedule-implementation.md`, `docs/site-execution-reports.md`.

**Workforce / Equipment:** `field_employee`, `field_attendance`, `crew`, `timesheet`, `labour_cost_summary`, `workforce`, `equipment` (machinery + usage).

**Sales:** `leads`, `quotation`, `customers`.

**Field mobile API** (used by the BuildSuite Field apps; keys don't change): `field`, `field_app_settings`, `field_attendance_app`, `field_deliveries`, `field_documents`, `field_material`, `field_money`, `field_records`, `field_tasks`, `field_todo`. `docs/field-mobile-api/`.

**Scope changes:** `sco` (Scope Change Order + BOQ-revision tie-in).

**Platform:** `workflow` (dynamic workflow bridge), `review` (the Review inbox), `terms` (T&C library), `notification`, `todo`, `my_work`, `search` (command palette + global search), `report` (in-app report runner), `workspace_setting` (workspace tiles), `settings_pages`, `users`, `persona`, `role_permissions`, `permission`, `session`, `core_settings`, `project_settings`, `project_template`, `company`, `home`, `printing`, `resend` (email webhook), `diagnostics`, `cypress_setup` (test users and fixtures).

## D. Platform mechanisms worth their own page

- **Dynamic Workflow bridge** — `api/workflow.py` (`get_workflow_info`, `apply_action`) + `composables/useWorkflow.js`: reuse a Frappe Workflow on any doctype through Frappe's own `apply_workflow` (the old monkeypatch, `workflow.apply_patches`, is no longer installed); SPA detail views route to the workflow transitions when one is active. Shipped workflows: see §I. Team-scoped notifications: `docs/workflow-notifications.md`. **[has doc]**
- **Generic DocType browser/form** — `records/` routes → `DocTypeRecordsListView`, `DocTypeRecordFormView` → `DocTypeForm` + `DocTypeFieldControl` (meta-driven controls, incl. `RichTextEditor` for Text Editor fields) + `DocTypeChildTable`. Lets admins CRUD any curated doctype in-app. **[undoc]**
- **Workspace registry** — `BuildSuite Workspace` / `Workspace Role` / `Workspace Shortcut` + `Workspace Setting` doctypes: sidebar visibility, order, per-role shortcut tiles; read by `DeskShell`; seeded via `seed_workspaces` + `seed_workspace_reports` and a patch. `seed_workspaces` records on each workspace (`seeded_items`) the standard roles and shortcuts it has given it and adds only the ones never given, so a standard role or shortcut a site removes stays removed, while one a later release adds still reaches existing workspaces the next time the seed runs. **[undoc]**
- **Schedule engine** — `api/schedule_engine.py` + `composables/useScheduleEngine.js` + snapshots (the Gantt: `views/ScheduleView.vue`, `components/schedule/`, `composables/useScheduleTimeline.js` / `useScheduleSnapshots.js`). `docs/schedule-implementation.md`. **[has doc]**
- **Search / command palette** — `api/search.py`, `data/search.js` (places + records; permission-safe global search). **[undoc]**
- **Insights** — leadership ask-a-question reporting. `docs/insights.md`. **[has doc]**
- **Rich text** — `components/RichTextEditor.vue` (frappe-ui TextEditor / TipTap, table support), used by the generic form + Terms settings; isolated async chunk. **[undoc]**

## E. Backend utilities (`buildsuite_core/utils/*.py`)

`amend` · `beneficiary_owner` · `boq_import` · `boq_lookup` · `branding` (letter-head rebuild) · `closed_project` · `company_guard` · `consumption_account` · `cost_code` · `cost_position` · `daily_hours` / `full_day` · `date_bounds` · `email_sender` · `employee_permissions` · `field_paging` · `labour_cost` · `lead` · `list_filters` · `material_request` · `party` (contact upsert/join) · `payment` / `payment_terms` · `payment_review` (the payment approval flow) · `persona` · `petty_cash` · `procurement_workflow` · `project` (**default_company, company_scope, set_company_on_insert**) · `property_setter` · `purchase_order` · `purchase_receipt` · `quotation` · `send_back` · `stock_entry` · `subcon_manpower` · `subcontract_billing` · `task` / `task_type` · `team_workflow_approvals` / `team_workflow_notifications` · `timesheet` · `uom` · `user` (**sync_persona_roles**) · `workflow_review`. The shared ones (`cost_code`, `boq_lookup`, `cost_position`) are described in `docs/shared-helpers.md`.

## F. Frontend architecture

- **Composables (35)** — `useActiveCompany`, `usePermissions`, `useReportAccess`, `useWorkflow`, `useStageWorkflow`, `useDocTypeList`, `useDoctypeMeta`, `useDynamicFilters`, `useListCounts`, `useAutosave`, `useConfirm`, `usePagination`, `usePageTitle`, `useFormErrors`, `useScheduleEngine` / `useScheduleTimeline` / `useScheduleSnapshots`, `useBoqTree` / `useBoqCosts`, `useInsightsData`, `useAttendanceSheet`, `useHiddenUsers`, `useSupplierTrades`, and the `use*Options` / `use*Names` option loaders.
- **Stores** — `stores/index.js` (data store: coreSettings, companies, workspaces, `isAdmin` / `isBSA` / `hasRole`, todo counts…) + `stores/session.js` (access / roles payload).
- **Layout shells** — `layouts/DeskShell` (sidebar app), `layouts/TodoShell` (thin full-width). Desk component library (`components/desk/*`: DeskPage, DeskForm, DeskField, DeskSelect, DeskLinkPicker, DeskTextarea, DeskActionBar…).
- **Theme system** — design tokens + `desk-save-btn` primary (near-black light / green dark), `ink` / `danger` / `brand` scales, dark mode via `html.dark`. `frontend/DEVELOPER_GUIDE.md`. **[has doc]**
- **Data layer** — `data/*Api.js` thin `frappeRequest` wrappers per domain; `utils/frappeError.js` parsing.
- **Views (~96 top-level + feature dirs `finance/`, `procurement/`, `project-detail/`, `records/`, `sales/`, `settings/`, `stock/`, `workforce/`, `workspaces/`).**

## G. Custom doctypes (~80, BuildSuite-owned — by domain)

- **Estimation:** BOQ (+ Group / Item / Sub Item / WP Summary), Assembly (+ Component / Category), Estimate Template (+ Group / Row), Construction Rate Master (+ Rate History, Rate Master Category), Construction Trade, BuildSuite Tenders (+ Section / Items), BuildSuite Issuing Body.
- **Site / PM:** Work Package, Stage Planning (+ Task / Dependency), Task Progress Entry (+ Details), Schedule Snapshot, Scope Change Order (+ Activity), Project Category, Project Settings, Project Tab Visibility, Project Team, Project Assigned, Stage Delay Reason.
- **Subcontract:** Subcontractor, Subcontractor Work Order (+ Line), Subcontractor Bill (+ Line / Tax), Subcontractor Manpower Entry (+ Row), Measurement Book (+ Entry), Subcontract Delivery Type.
- **Workforce / Equipment:** Field Employee, Field Attendance (+ Employee), Crew (+ Member), Labour Trade, Labour / Overtime Attendance Register, Machinery (+ Usage / Type).
- **Finance:** Petty Cash Request (`paid_amount` and `amount_change_reason` when the amount paid differs from the request), Expense Entry (+ Table), BuildSuite Payment Term Template (+ Payment Milestone).
- **Procurement:** Supplier Trade (the child table behind a supplier's `custom_trades`, the trades it sells; hidden on subcontractors, which keep their single `custom_trade`).
- **Platform:** Persona (+ Role), BuildSuite Workspace (+ Role / Shortcut), Workspace Setting (+ Doctype / Report), BuildSuite Core Settings, Project Scope Settings (+ Project Scope Rule), BuildSuite Customisation, BuildSuite Field App Settings, BuildSuite Template Stage / Work Package, Email Account by Doctype, Resend Event Log.

## H. Reports (Query / Script)

Script Reports in `buildsuite_core/buildsuite_core/report/`: `cost_code_variance` · `client_bill_register` · `billing_and_collection` · `subcontractor_position` · `subcontractor_ledger` · `subcontractor_work_order_register` · `subcontractor_bill_register` · `measurement_book_register` · `material_status`.

The bespoke reports (Receivables and Payables, Financial Position, Delay Analysis, the Procurement, Stock and Workforce reports, ...) are Vue views fed by their own API, each gated by an anchor Report in `report_access.py` (`_REPORT_ANCHORS`).

## I. Workflows & lifecycle

- **Shipped workflows:** Stage Planning Approval, Scope Change Order Approval, Material Request Approval, Purchase Order Approval (`data/workflows.json`, seeded create-if-missing by `seed_workflows.py`, so Desk edits survive migrate; states Draft → Pending Approval → Approved/Rejected + Cancel). Payment Approval ships there too but **inactive**: switching it on is the payment approval flow for every payment, advances included (`utils/payment_review.py`; states In Review → Submitted / Rejected + Cancel; the roles on its Submit / Reject steps are the approvers, see docs/permission-exceptions.md C). With it off, payments post at once and Project Finance › Payments hides its In review tab. Opt-in (seeded inactive by `default_workflows.py`): Purchase Invoice, Sales Invoice, Subcontractor Bill, Purchase Receipt. **Gotcha:** a workflow state's `allow_edit` is a CLIENT-only Desk lock (not server-enforced), and a doc stuck in a state the active workflow doesn't define is locked for everyone. **[undoc · footgun]**
- **Submittable doctypes** carry submit/cancel/amend ptypes (`_SUBMIT_PTYPES`); the generic form renders the Draft → Save/Submit → Cancel/Amend lifecycle.

## J. Dev / ops / testing

- **Install & migrate** — `install.py` (`after_install` / `after_migrate` / `before_migrate`: custom fields, property setters, seeds, letter heads).
- **Patches** — `patches.txt` + `patches/*.py` — the mechanism to reach existing sites (many worked examples).
- **Seeders** — `seed_personas`, `seed_workspaces`, `seed_workspace_reports`, `install.seed_master_data`.
- **Testing** — `tests/base.py` (`BuildSuiteTestCase`); the permission matrix (`TestPersonaCrudMatrix`, `TestResourcePermissionDerivation`); `docs/buildsuite_core_unit_tests.csv`. **Caveats:** `bench run-tests` exit 0 ≠ pass; permission tests can deadlock if run concurrently (they commit `Custom DocPerm`); some failures depend on the site's other apps (e.g. India Compliance's HSN and address validations).
- **Semgrep** — CI clones `frappe/semgrep-rules` (`.github/workflows/linter.yml`); a local clone goes in the git-ignored `.frappe-semgrep-rules/`. Keep changes semgrep-clean.
- **e2e** — Cypress specs in `frontend/cypress/`; `api/cypress_setup.py` provisions persona test users + fixtures.
- **Conventions** — no AI attribution in commits; backticks in `git commit -m` trigger shell substitution (use heredoc); `gh pr edit --base` fails on a Projects GraphQL deprecation (use `gh api -X PATCH`).

## K. Existing docs (don't duplicate)

`README.md` · `AGENTS.md` · `DASHBOARD_GAPS.md` · `frontend/DEVELOPER_GUIDE.md` · `frontend/PERMISSIONS.md` · `docs/{installation, boq-implementation, jv-cost-code-actuals, schedule-implementation, multi-company, subcontractor-bills, site-execution-reports, insights, permission-exceptions, project-scope, shared-helpers, workflow-notifications, arabic-translation, extension-sdk-guide, extension-sdk-form-fields}.md` · `docs/field-mobile-api/`.

---

## Suggested first documentation targets (mostly [undoc] + non-obvious)

1. **Permissions end-to-end** — persona→role sync, the DocPerm matrix, the SPA payload + `if_owner`→scope (`readScope`/`writeScope`), beneficiary-owner model.
2. **The seams** — `default_company`/multi-company, single-currency policy, custom-fields-as-code, permission-setup-is-install-only + the patch pattern, the project scope registry and its site rules, duplicate-DocPerm hygiene.
3. **Dynamic Workflow bridge** (+ the `allow_edit` client-lock footgun).
4. **Generic DocType browser/form** (meta-driven controls + RichTextEditor).
5. **BOQ cost accounting** — Actuals vs Committed, the cost-code pattern.
6. **Print architecture** and **i18n**.
