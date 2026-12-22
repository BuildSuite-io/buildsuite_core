# Home and app shell

[Back to the index](README.md)

What the app reads when it starts and on its home screens. The order the Field web app uses:

1. `get_access_context` (who, roles, UI permission flags).
2. `get_home` (the home screen and the "me" in the top bar).
3. `get_todo_summary` for the home's To-do card ([To-do](11-todo.md)), loaded on its own so it
   never holds up the rest.
4. `get_projects` when the person has more than one project, else straight to `get_project`.

The mobile app also asks `get_field_app_settings` first, to know which UI to draw.

---

## get_field_app_settings

`GET /api/method/buildsuite_core.api.field_app_settings.get_field_app_settings` (GET only)

Which UI the mobile app should render: the new Field screens or the current app screens. Set by
an administrator in **BuildSuite Field App Settings** (a single settings record, "Enable new
Field app", on by default).

**Who:** any signed-in user. A Guest gets HTTP 403.

**Parameters:** none.

**Reply:** at the top level (not inside `message`):

```json
{
  "success_key": 1,
  "message": "Fetched field app settings successfully!",
  "details": {
    "enable_new_field_app": true,
    "ui_mode": "new_field"
  }
}
```

| Key | Values |
|-----|--------|
| `details.enable_new_field_app` | `true` / `false` |
| `details.ui_mode` | `"new_field"` (draw the Field screens in this document) or `"current"` (the current app screens) |

**Side effects:** none.

**Field screen:** not used by the web app; for the mobile app only.

---

## get_access_context

`GET /api/method/buildsuite_core.api.permission.get_access_context` (GET only)

The signed-in person's roles, persona and the flags the UI uses to show or hide create, edit,
delete and submit buttons. The Field web app reads it once on start (and caches it for a short
while).

**Who:** anyone. A Guest gets `{"allowed": false, "user": "Guest", "reason": "guest", ...}`.

**Parameters:** none.

**Reply:**

```json
{
  "allowed": true,
  "user": "ada.obi@example.com",
  "roles": ["BuildSuite Site Engineer", "Employee", "All", "Guest"],
  "persona": "Site Engineer",
  "persona_slug": "site-engineer",
  "resource_permissions": {
    "materialRequest": {
      "c": true, "r": true, "e": true, "d": false, "x": false,
      "readScope": "all", "writeScope": "all", "deleteScope": "none",
      "readLevels": [0]
    },
    "expense": {
      "c": true, "r": true, "e": true, "d": true, "x": false,
      "readScope": "own", "writeScope": "own", "deleteScope": "own",
      "readLevels": [0]
    }
  },
  "report_routes": ["/procurement/report/requests-to-order"],
  "stock_entry_purposes": {
    "create": ["Material Issue"],
    "read": ["Material Issue"]
  },
  "finance_overview": false,
  "reason": "ok",
  "developer_mode": false
}
```

| Key | Meaning |
|-----|---------|
| `allowed` | May open BuildSuite at all (has a BuildSuite role or an enabled persona). `reason` is `ok`, `missing_role` or `guest`. |
| `persona`, `persona_slug` | The user's persona (display name and stable id). |
| `resource_permissions` | One entry per resource key (about 40 keys; the example shows two). `c` create, `r` read, `e` edit, `d` delete, `x` submit. `readScope` / `writeScope` / `deleteScope`: `"all"` (any record), `"own"` (only records the person owns) or `"none"`. With `"own"`, offer Edit / Delete only on records whose `owner` is the person. `readLevels`: the permission levels whose fields the person reads (`0` is the ordinary fields); a field at a higher level is left out of replies for someone without it. Empty when `allowed` is false. |
| `stock_entry_purposes` | Which Stock Entry purposes the person may create and read. Material consumption needs `"Material Issue"` in `create`. |
| `report_routes` | Desktop report routes; not used by Field. |
| `finance_overview` | Whether the desktop's Finance Overview shows company-wide money; not used by Field. |
| `developer_mode` | The site runs in developer mode; not used by Field. |

A Guest's reply has only `allowed`, `user`, `roles` (empty), `reason` and `developer_mode`.

The keys Field uses are listed in
[Permissions for the UI](01-auth-and-conventions.md#permissions-for-the-ui). These flags only
hide buttons: the server checks again on every call.

**Side effects:** none.

---

## get_home

`GET /api/method/buildsuite_core.api.field.get_home`

The home screen for the signed-in person, in one call.

**Who:** any signed-in user. Each part is read with the person's own permissions; a part they
may not read is left out or empty instead of failing. A Guest gets HTTP 403.

**Parameters:** none.

**Reply:**

```json
{
  "me": {
    "user": "ada.obi@example.com",
    "full_name": "Ada Obi",
    "first_name": "Ada",
    "image": "/files/ada-obi.jpg",
    "persona": "Site Engineer"
  },
  "review": {
    "count": 3,
    "kinds": [
      {"kind": "mr", "count": 2, "label": "2 material requests"},
      {"kind": "expense", "count": 1, "label": "1 expense"}
    ]
  },
  "projects": {
    "count": 4,
    "only": null,
    "signal": "2 tasks due · 1 delivery open"
  },
  "money": {
    "petty_cash": true,
    "expenses": true,
    "balance": "$ 1,250.00",
    "draft_expenses": 2
  }
}
```

| Key | Meaning |
|-----|---------|
| `me` | The person: `image` is a site-relative URL or `null` (see [Download](01-auth-and-conventions.md#download)). This is what the top bar and the greeting show. |
| `review.count`, `review.kinds` | Decisions waiting on the person, by kind (`mr`, `stage`, `sco`, `boq`, `mb`, `expense`, `petty`, plus any kind an installed app adds), with a ready-made, translated label. Only kinds with at least one item are listed. See [Review](12-review.md). |
| `projects.count` | Active projects (status Ongoing or Delayed) the person can see. |
| `projects.only` | The project ID when there is exactly one, else `null`. The web app opens that project straight away. |
| `projects.signal` | A short live line for the first project (by name): up to two of "N tasks due", "N deliveries open", "attendance pending". |
| `money` | `null` when the person reads neither petty cash nor expenses. `balance`: their petty cash in hand, formatted, or `null` without petty cash read. `draft_expenses`: their expenses still awaiting verification. |

The theme (light or dark) is not on the server: the web app keeps it on the device.

**Side effects:** none.

**Field screen:** Home (`/`) and the app bar.

---

## get_projects

`GET /api/method/buildsuite_core.api.field.get_projects`

My projects: the active projects (Ongoing or Delayed) the person can see, as on the web, a page
at a time, A to Z by name, each with its live signal.

**Who:** any signed-in user; which projects they see is their Project read permission (their
persona's project visibility, user permissions). Without Project read the list is empty.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | max 100 |
| `search` | string | no | | Matches project name, ID or customer. |

**Reply:**

```json
{
  "rows": [
    {
      "name": "PROJ-0042",
      "project_name": "Riverside Towers - Block B",
      "customer": "Harbour Homes Ltd",
      "signal": "2 tasks due · attendance pending"
    }
  ],
  "has_more": true,
  "total": 4
}
```

`signal` is empty when there is nothing to say. Its parts: my tasks due by today, open
purchase orders awaiting delivery, and "attendance pending" (no attendance sheet today; shown
only to people who read attendance).

**Side effects:** none.

**Field screen:** My projects (`/projects`).

---

## get_project

`GET /api/method/buildsuite_core.api.field.get_project`

One project's home: its name and each tile's live count.

**Who:** whoever may read the project. Each tile is computed with the person's permissions.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `project` | string | yes | Project ID. |

**Reply:**

```json
{
  "name": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "customer": "Harbour Homes Ltd",
  "tiles": {
    "tasks": 5,
    "attendance_done": false,
    "material_requests": 2,
    "deliveries": 3,
    "consumption": 1,
    "documents": 9,
    "subcontractors": {"total": 2, "left": 1, "can_record": true}
  }
}
```

| Tile | Present when | Value |
|------|--------------|-------|
| `tasks` | the person reads tasks | The project's open tasks, assigned to the person or not. |
| `attendance_done` | the person reads attendance | `true` when a sheet (draft or submitted) exists for today. |
| `material_requests` | the person reads material requests | Requests on the project not approved yet (draft, waiting for approval or sent back) that the person may read: the list's "open" chip. |
| `deliveries` | the person reads purchase orders | Open orders awaiting delivery (same rule as [get_deliveries](07-deliveries.md#get_deliveries)). |
| `consumption` | the person reads Stock Entry | Material consumption entries on the project still in draft: the Consumption list's Draft chip. |
| `documents` | always | Files on the project and its tasks the person can see. |
| `subcontractors` | always; `null` when the person may not **read** headcount entries, or the project has no submitted work order | `total` subcontractors with a submitted work order; `left` without a submitted headcount today; `can_record` whether the person may record headcounts. With `can_record: false` (office roles: Director, Accountant, Procurement) open the day read-only. |

A tile key that is missing means "no tile": hide it.

**Errors:**

| Status | When |
|--------|------|
| 404 `DoesNotExistError` | "Project PROJ-9999 not found" |
| 403 `PermissionError` | The person may not read this project. |

**Side effects:** none.

**Field screen:** Project home (`/p/:projectId`).

---

## frappe.client.get_value (a project's name)

`GET /api/method/frappe.client.get_value`

Frappe's generic read of one field. Field uses it only to show a project's name in a screen
title when it only has the ID.

**Who:** whoever may read the project. Errors are ignored by the web app (it shows the ID).

**Parameters:**

| Name | Type | Value |
|------|------|-------|
| `doctype` | string | `Project` |
| `filters` | string | the project ID |
| `fieldname` | string | `project_name` |

**Reply:**

```json
{"project_name": "Riverside Towers - Block B"}
```
