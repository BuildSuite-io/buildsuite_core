# Multi-company

Status: partly built. Company anchoring and the cross-company guards are always on. Company
awareness (the topbar switcher and company-scoped lists and pickers) is built but **off by
default**, so a site runs single-company until an administrator turns it on.

## What it does

- Every project-scoped document takes its **company from its project**. The user's default company
  never wins over the project.
- A document can't link to a record of another company where that would mix accounts, for example a
  Company A BOQ on a Company B project's scope change order.
- With company awareness on, the topbar switcher picks the **working company**. Lists, pickers and
  new-record defaults follow it.

## Turning it on

**BuildSuite Core Settings → Multi-company → Enable company awareness** (`multi_company_enabled`,
default off).

| | Off (default) | On |
| --- | --- | --- |
| Topbar switcher | Hidden | Shown when the site has more than one company |
| Lists and pickers | Not company-scoped | Scoped to the working company |
| New-record default company | The user's company, else their default, else the site default | The company picked in the switcher, then the same chain |
| Project anchoring and guards | On | On |

Companies are managed in the SPA under Settings → Companies (`views/settings/CompaniesView.vue`,
`CompanyDetailView.vue`, `NewCompanyView.vue`), on the real Company doctype: name, brand colour,
logo, full-day hours.

## Backend

All in `buildsuite_core/utils/project.py` unless noted.

| Function | What it does |
| --- | --- |
| `default_company()` | The company a new record defaults to. With awareness on, the switcher's choice (the user's personal Company default) wins. Then `User.company`, the user default, the Global Defaults company |
| `is_multi_company_enabled()` | Reads the settings switch |
| `company_scope()` | The company to filter lists and pickers by: `default_company()` when awareness is on, else `None` (no filter) |
| `anchor_company_to_project(doc, project_field="project")` | Always re-derives `doc.company` from the project. Falls back to `default_company()` when there is no project, or the project has no company |
| `assert_same_company(doc, link_field, link_doctype, label)` | Throws "Company mismatch" when the linked record has a different company. No-op when either side has none |
| `assert_link_same_company(link_name, link_doctype, company, label)` | The same check for a link and a company passed in directly |

`api/company.py` exposes them to the SPA:

| Endpoint | Purpose |
| --- | --- |
| `company_context` | The working company, whether awareness is on, and the company currency |
| `active_company` | `default_company()` |
| `list_companies` | Companies for the list and the switcher |
| `set_active_company` | Saves the switcher's choice as the user's Company default (needs read on the company) |
| `company_branding`, `update_company_branding`, `rename_company`, `set_full_day_hours`, `company_projects` | Settings → Companies |

### Where company is anchored and guarded

`anchor_company_to_project` runs in the `validate` (or insert) of: BOQ, Scope Change Order,
Measurement Book, Work Package, Stage Planning, Schedule Snapshot, Field Attendance, Machinery
Usage, Subcontractor Manpower Entry, BuildSuite Tenders and Quotation (`utils/quotation.py`).
Subcontractor Work Order (`_set_company`) and Subcontractor Bill (`_sync_from_work_order`) do the
same in their own code. Task Progress Entry takes the company of its task's project. Procurement
and finance endpoints resolve the company from the project with their own `_company_for(project)`
(`api/procurement_docs.py`, `api/supplier_bill.py`, `api/invoice.py`).

Cross-company guards:

| Document | Link that must share its company |
| --- | --- |
| BOQ | `base_revision` (the BOQ it was revised from) |
| Scope Change Order | `boq_revision` |
| Measurement Book | `work_order` |
| Machinery Usage | `machine` |
| BOQ Item | its Task and Work Package must be on the BOQ's own project (`_validate_project_scope`) |
| Subcontractor Bill, Expense Entry | tax template and accounts (bill), accounts and holder (expense) must belong to the document's company |

## Frontend

`frontend/src/composables/useActiveCompany.js` is the one company seam. Don't read
`window.sysdefaults.company` or hard-code a company.

| Export | Use |
| --- | --- |
| `useActiveCompany()` | A ref to the working company, fetched once from `company_context` |
| `activeCompanyFilter()` | A picker filter on the working company, empty while awareness is off |
| `workingCompanyFilter(field)` | Always filters on the working company, even with awareness off. Use it for Account pickers, so another company's ledgers never show |
| `companyFilterForDoctype(doctype)` | The filter for a doctype in `COMPANY_SCOPED_DOCTYPES`, else empty. `DeskLinkPicker` applies it to every picker automatically |
| `setActiveCompany`, `companyAwarenessEnabled`, `setCompanyAwareness` | Kept in step by the store |

`COMPANY_SCOPED_DOCTYPES` lists the doctypes that carry `company`: Project, Employee, BOQ,
Subcontractor Work Order, Subcontractor Bill, Measurement Book, Subcontractor Manpower Entry, Scope
Change Order, Work Package, Stage Planning, Field Attendance, Machinery, Machinery Usage, Crew, Petty
Cash Request, Expense Entry, Project Category, Machinery Type, Subcontract Delivery Type,
Construction Trade, Labour Trade. Keep it in step when a doctype gains `company`.

The store (`stores/index.js`) loads companies with `loadCompanies()`, remembers the choice in
local storage, and `setActiveCompany()` calls `set_active_company` so the server's
`default_company()` agrees with the switcher. `components/CompanySwitcher.vue` shows only when
`store.isMultiCompany` (awareness on and more than one company).

## Shared masters

These are **not** company-scoped, on purpose:

- **Supplier, Customer**: global ERPNext parties. The per-company payable or receivable account is
  in the party's own Party Account table.
- **Item**: a global master.
- **The estimation catalog**: Assembly, Assembly Category, Construction Rate Master, Rate Master
  Category, Estimate Template. Rates and assemblies are a shared library. A BOQ is still anchored
  to its project's company.

## Building a new company-aware doctype

1. Add a `company` Link field.
2. In `validate`, call `anchor_company_to_project(self)` when it has a project; add
   `assert_same_company` for each link that must not cross companies.
3. Read lists with `company_scope()` on the server.
4. Add the doctype to `COMPANY_SCOPED_DOCTYPES` so its pickers scope themselves.
5. Backfill `company` on existing rows with a patch (see `patches/backfill_company_scope.py`).

See also AGENTS.md, section "Company and project scoping".

## Tests

`tests/test_company_scope.py` (anchoring, the SCO and BOQ guards, the shared catalog),
`test_company_guard.py`, `test_company_rename.py`, `test_tender_company.py`.

## Not built yet

- **Cost codes are text.** The cost code on work order, bill and Measurement Book lines is `Data`,
  not a Link, so there is no database-level cross-company check on cost codes.
- **Finance is one company at a time.** Expense Entry and the other finance documents post to their
  project's company; nothing posts across companies.
- **Inter-company transactions and consolidated financials** are out of scope.
