# To-do

[Back to the index](README.md)

The person's open to-dos: Frappe **ToDo** rows allocated to them with status `Open` or
`In Progress` (the same set as the desktop's My Work panel). Read with Frappe's ToDo
permissions. Any signed-in user.

---

## get_todo_summary

`GET /api/method/buildsuite_core.api.field_todo.get_todo_summary`

The home's To-do card.

**Parameters:** none.

**Reply:**

```json
{"count": 5, "overdue": 2, "due_today": 1}
```

A to-do with no date is never overdue.

**Field screen:** Home, To-do card.

---

## list_my_todos

`GET /api/method/buildsuite_core.api.field_todo.list_my_todos`

My open to-dos, a page at a time: dated ones first (oldest due date first, so overdue on top),
then undated ones (newest first).

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the description, or the type or ID of the record it is about. |

**Reply:**

```json
{
  "rows": [
    {
      "name": "8k2j4h6g1f",
      "description": "Sent back: split the steel into a separate request.",
      "status": "Open",
      "priority": "Medium",
      "date": "2026-12-13",
      "overdue": true,
      "due_today": false,
      "assigned_by": "tunde.bello@example.com",
      "assigned_by_name": "Tunde Bello",
      "reference_type": "Material Request",
      "reference_name": "MAT-MR-2026-00031",
      "reference_label": "MAT-MR-2026-00031",
      "field_route": "/p/PROJ-0042/request-material/MAT-MR-2026-00031"
    }
  ],
  "has_more": false,
  "total": 5
}
```

| Key | Meaning |
|-----|---------|
| `description` | Plain text (HTML stripped). |
| `assigned_by_name` | Who assigned it, or `null` when the person assigned it to themselves. |
| `reference_type`, `reference_name`, `reference_label` | The record it is about, if any; `reference_label` is its title for projects, tasks, work packages, stage plans, estimates, scope changes, customers and suppliers, else its ID. |
| `field_route` | The Field web app's route for that record, or `null` when Field has no screen for it. Map it to your own screen. |

The routes `field_route` can hold:

| Record | Route |
|--------|-------|
| Material Request | `/p/<project>/request-material/<name>` |
| Field Attendance | `/p/<project>/attendance/<name>` |
| Subcontractor Manpower Entry | `/p/<project>/subcontractors/<name>` |
| Stock Entry (Material Issue only) | `/p/<project>/consumption/<name>` |
| Task | `/p/<project>/tasks/<name>?from=todo` (Update progress) |
| Petty Cash Request | `/money/petty-cash/<name>` |
| Expense Entry | `/money/expenses/<name>` |

Path parts are URL-encoded.

**Field screen:** To-do (`/todo`).

---

## set_todo_status

`POST /api/method/buildsuite_core.api.todo.set_todo_status`

Change a to-do's status. Field uses it for "Mark done" (`Closed`). The desktop's endpoint. Not
restricted to POST on the server, but it writes: always use POST.

**Who:** whoever may write the to-do (Frappe checks it on save).

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | yes | The ToDo's name. |
| `status` | string | yes | `Open`, `In Progress`, `Closed` or `Cancelled`. |

**Reply:**

```json
{"name": "8k2j4h6g1f", "status": "Closed"}
```

**Errors:** `Invalid status: Done` (417); 404; 403.

A closed to-do leaves the open list: drop it from the loaded rows and lower `total` by one.
