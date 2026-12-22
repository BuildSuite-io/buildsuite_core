# BuildSuite Field: API for the mobile app

This is the API reference for rebuilding the BuildSuite mobile app (Flutter) on the **same
backend endpoints** that the BuildSuite Field web app (the phone PWA served at `/field`) uses.

The endpoints live in BuildSuite Core (`buildsuite_core.api.field*` and the desktop endpoints
named here). The `/field` web app itself is part of BuildSuite Pro: a site with only Core has
the endpoints but not the web screens. Where these pages name a "Field screen", it is the Pro web
app's route, given so a mobile developer can see which screen uses the call.

## What BuildSuite Field is

BuildSuite Field is the phone app for the site team. It is a set of screens over a BuildSuite
site (a Frappe / ERPNext site with the `buildsuite_core` app installed):

- Home: what waits on me (reviews, to-dos, money) and my projects.
- A project's home with tiles: Tasks, Attendance, Subcontractors, Material requests,
  Deliveries, Material consumption, Documents.
- My money: petty cash and expenses.
- To-do and Review (approve or send back).

Every record screen opens in view mode with one action bar (Edit, Submit, Cancel, Delete, or
the approval workflow's actions).

## One rule: same endpoints, same permissions

The mobile app must call the endpoints listed here, not its own. Every endpoint checks the
signed-in person's permissions on the server (Frappe DocPerms, user permissions, BuildSuite's
permission hooks and workflow rules). Calling the same endpoints means:

- a person can do exactly the same on the web and on the phone;
- there are no mobile-only rules to keep in step;
- a permission change made by an administrator applies to both at once.

The app may hide a button the person cannot use (see
[Permissions for the UI](01-auth-and-conventions.md#permissions-for-the-ui)), but the server is
always the real gate.

## Base URL

Every endpoint is a Frappe "whitelisted method":

```
https://<site>/api/method/<dotted.path>
```

For example `https://erp.example.com/api/method/buildsuite_core.api.field.get_home`.

## Pages

| # | Page | Covers |
|---|------|--------|
| 1 | [Authentication and conventions](01-auth-and-conventions.md) | Sign-in, tokens, CSRF, GET vs POST, parameters, paging, reply envelope, errors, dates, files and uploads, permissions for the UI |
| 2 | [Home and app shell](02-home.md) | Who am I, access context, home, my projects, project home, app settings (UI mode) |
| 3 | [Project tasks and Update progress](03-tasks.md) | Task lists, one task, filing progress with photos |
| 4 | [Attendance](04-attendance.md) | Sheets, roster, crews, workers, save, submit, cancel, amend, register clashes, field employees |
| 5 | [Subcontractors](05-subcontractors.md) | The day's subcontractors, headcount entries, save, submit |
| 6 | [Material requests](06-material-requests.md) | List, one request, save a draft, item and unit lookups, create an item, cost codes |
| 7 | [Deliveries](07-deliveries.md) | Open orders, one order, confirm a delivery, unmatched delivery, over-receipt rule |
| 8 | [Material consumption](08-consumption.md) | Site stock, save, list, one entry |
| 9 | [Documents](09-documents.md) | Folders, files, viewer, upload, remove |
| 10 | [Petty cash and expenses](10-money.md) | Balance, requests, expenses, accounts, save, verify, pay |
| 11 | [To-do](11-todo.md) | Summary, list, mark done |
| 12 | [Review](12-review.md) | Queue, one item, decide |
| 13 | [Record actions and workflow](13-record-actions.md) | The action bar: get and run actions; workflow info and actions |
| 14 | [Typical flows](14-flows.md) | Step-by-step call sequences |

## Quick index

`POST only` / `GET only` means the server refuses any other HTTP method (HTTP 403). For the
other endpoints the "Use" column says which method to use; see
[GET vs POST](01-auth-and-conventions.md#get-vs-post) for why writes must use POST.

### Session and app shell

| Use | Path | Purpose |
|-----|------|---------|
| POST | `login` | Sign in with user and password (session cookie) |
| POST only | `logout` | Sign out |
| GET | `frappe.auth.get_logged_user` | Who is signed in |
| GET only | `buildsuite_core.api.session.get_csrf_token` | Current session's CSRF token and user (cookie sessions) |
| GET only | `buildsuite_core.api.permission.get_access_context` | Roles, persona and UI permission flags |
| GET only | `buildsuite_core.api.field_app_settings.get_field_app_settings` | Which UI the mobile app shows (new Field UI or current) |
| GET | `buildsuite_core.api.field.get_home` | Home: me, reviews, projects summary, money |
| GET | `buildsuite_core.api.field.get_projects` | My active projects, paged |
| GET | `buildsuite_core.api.field.get_project` | One project's home tiles |
| GET | `frappe.client.get_value` | A project's name by ID (used for titles) |

### Tasks and progress

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_tasks.get_project_tasks` | A project's tasks (the team's), paged |
| GET | `buildsuite_core.api.field_tasks.get_task` | One task for Update progress |
| POST only | `frappe.client.insert` | Create a Task Progress Entry (also used to create an Item) |
| POST only | `upload_file` | Attach a photo or file to a record |

### Attendance

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_attendance_app.get_attendance_context` | Roster, crews and last sheet for the form |
| GET | `buildsuite_core.api.field_attendance_app.list_attendance_sheets` | A project's sheets, paged |
| GET | `buildsuite_core.api.field_attendance_app.search_workers` | Workers to add to a sheet, paged |
| GET | `buildsuite_core.api.field_attendance.get_roster` | Workers allocated to a project |
| GET | `buildsuite_core.api.field_attendance.get_field_attendance` | One sheet |
| POST only | `buildsuite_core.api.field_attendance.save_field_attendance` | Create or edit a draft sheet |
| POST only | `buildsuite_core.api.field_attendance.submit_field_attendance` | Submit a sheet (no workflow) |
| POST only | `buildsuite_core.api.field_attendance.cancel_field_attendance` | Cancel a submitted sheet (no workflow) |
| POST only | `buildsuite_core.api.field_attendance.amend_field_attendance` | A draft copy of a cancelled sheet |
| GET | `buildsuite_core.api.field_attendance.register_total` | A register column's total (desktop helper) |
| POST only | `buildsuite_core.api.field_employee.save_field_employee` | Create or edit a field employee (desktop) |

### Subcontractors

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_attendance_app.get_subcontractor_day` | Today's subcontractors on a project |
| GET | `buildsuite_core.api.field_attendance_app.list_manpower_entries` | A project's headcount entries, paged |
| GET | `buildsuite_core.api.subcontractor_manpower.get_entry` | One headcount entry |
| GET | `buildsuite_core.api.subcontractor_manpower.last_entry` | Last submitted entry ("same as last day") |
| POST only | `buildsuite_core.api.subcontractor_manpower.save_entry` | Create or edit a draft entry |

### Material requests

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_material.list_my_material_requests` | Requests on a project the person may read, paged ("mine" filter) |
| GET | `buildsuite_core.api.field_material.get_my_material_request` | One request |
| POST only | `buildsuite_core.api.procurement_docs.save_material_request` | Create or edit a draft request |
| GET | `buildsuite_core.api.field_material.list_items` | Item picker, paged |
| GET | `frappe.client.get_list` | Enabled units (UOM) |
| GET | `buildsuite_core.api.subcontract.get_project_cost_codes` | A project's cost codes (approved estimate) |

### Deliveries

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_deliveries.get_deliveries` | Open purchase orders on a project, paged |
| GET | `buildsuite_core.api.field_deliveries.get_delivery` | One order's lines to confirm |
| POST only | `buildsuite_core.api.field_deliveries.confirm_delivery` | Draft Purchase Receipt against the order |
| POST only | `buildsuite_core.api.procurement_docs.submit_purchase_receipt` | Post (submit) the receipt |
| GET | `buildsuite_core.api.field_deliveries.search_delivery_masters` | Supplier or item typeahead |
| POST only | `buildsuite_core.api.field_deliveries.capture_unmatched_delivery` | Draft receipt with no purchase order |

### Material consumption

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.material_consumption.get_site_stock` | What is in the project's store |
| GET | `buildsuite_core.api.material_consumption.list_material_consumption` | Consumption entries, paged (own shape) |
| GET | `buildsuite_core.api.material_consumption.get_material_consumption` | One entry |
| POST only | `buildsuite_core.api.material_consumption.save_material_consumption` | Create or edit a draft entry |

### Documents

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_documents.get_documents` | A project's document counts and upload right |
| GET | `buildsuite_core.api.field_documents.list_project_files` | The project's own files, paged |
| GET | `buildsuite_core.api.field_documents.list_task_folders` | One folder per task with files, paged |
| GET | `buildsuite_core.api.field_documents.get_task_documents` | One task folder's counts |
| GET | `buildsuite_core.api.field_documents.list_task_files` | A task's files, paged |
| GET | `buildsuite_core.api.field_documents.list_task_photos` | A task's progress photos, paged |
| GET | `buildsuite_core.api.field_documents.get_document` | One file for the viewer |
| POST only | `buildsuite_core.api.field_documents.remove_file` | Remove a file |

### Petty cash and expenses

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_money.get_petty_cash` | My cash in hand, received, spent |
| GET | `buildsuite_core.api.field_money.list_petty_cash_requests` | My petty cash requests, paged |
| GET | `buildsuite_core.api.field_money.get_petty_cash_request` | One request |
| POST only | `buildsuite_core.api.petty_cash.save_request` | Create or edit a request |
| GET | `buildsuite_core.api.petty_cash.get_request` | One request, raw (used by the Pay sheet) |
| GET | `buildsuite_core.api.petty_cash.list_cash_bank_accounts` | Accounts to pay from (used by the Pay sheet) |
| POST only | `buildsuite_core.api.petty_cash.disburse` | Pay a petty cash request |
| GET | `buildsuite_core.api.field_money.get_expenses` | Whether I may log expenses, my default project |
| GET | `buildsuite_core.api.field_money.list_my_expenses` | My expenses, paged |
| GET | `buildsuite_core.api.field_money.get_my_expense` | One expense |
| GET | `buildsuite_core.api.field_money.search_projects` | Projects an expense can go on, paged |
| GET | `buildsuite_core.api.expense_entry.list_expense_accounts` | Expense accounts for a company |
| POST only | `buildsuite_core.api.expense_entry.save_expense` | Create or edit a draft expense |

### To-do

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_todo.get_todo_summary` | Counts for the home card |
| GET | `buildsuite_core.api.field_todo.list_my_todos` | My open to-dos, paged |
| POST only | `buildsuite_core.api.todo.set_todo_status` | Mark a to-do done (or another status) |

### Review

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.review.get_review_queue` | Decisions waiting on me, paged (own shape) |
| GET | `buildsuite_core.api.review.get_review_item` | One item with its checks |
| POST only | `buildsuite_core.api.review.decide` | Approve or send back |

### Record actions and workflow

| Use | Path | Purpose |
|-----|------|---------|
| GET | `buildsuite_core.api.field_records.get_record_actions` | What I may do with a record |
| POST only | `buildsuite_core.api.field_records.run_record_action` | Submit, cancel, delete or a workflow action |
| GET | `buildsuite_core.api.workflow.get_workflow_info` | Workflow state and transitions open to me |
| POST only | `buildsuite_core.api.workflow.apply_action` | Take a workflow action |

In paths above, `login`, `logout` and `upload_file` are short for `/api/method/login`,
`/api/method/logout` and `/api/method/upload_file`.
