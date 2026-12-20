# My tasks and Update progress

[Back to the index](README.md)

The project's **My tasks** list (tasks assigned to me), and **Update progress** on one task: a
new cumulative percentage, a note and photos.

"Assigned to me" means the task's Frappe assignment (`_assign`) includes the signed-in user. Only
tasks on a project and not templates are listed.

---

## get_project_tasks

`GET /api/method/buildsuite_core.api.field_tasks.get_project_tasks`

My tasks on one project, a page at a time, grouped by work package (in the order the packages
were created), then by due date.

**Who:** whoever may read the project. Without Task read the list is empty. Typically the site
team (Site Engineer, Foreman), the PM and the Director have tasks assigned.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | Project ID. |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | max 100 |
| `search` | string | no | | Matches the task subject or its work package's name. |

**Reply:**

```json
{
  "rows": [
    {
      "name": "TASK-2026-00117",
      "subject": "Block B slab casting, level 3",
      "project": "PROJ-0042",
      "project_name": "Riverside Towers - Block B",
      "task_status": "In Progress",
      "progress": 40.0,
      "exp_start_date": "2026-12-01",
      "exp_end_date": "2026-12-18",
      "work_package": "WP-2026-071",
      "work_package_name": "Superstructure",
      "work_package_order": 2
    }
  ],
  "has_more": false,
  "total": 6
}
```

- Completed tasks assigned to me are listed too (`task_status: "Completed"`, `progress: 100`).
- `work_package_order` is the package's position on the project (0-based): group rows under
  `work_package_name` in that order. A task with no package has `work_package`,
  `work_package_name` and `work_package_order` all `null`.
- `exp_start_date`, `exp_end_date`: `YYYY-MM-DD` or `null`.

**Errors:** 404 when the project does not exist; 403 when the person may not read it.

**Side effects:** none.

**Field screen:** My tasks (`/p/:projectId/tasks`).

---

## get_task

`GET /api/method/buildsuite_core.api.field_tasks.get_task`

One task for the Update progress screen: where it stands and whether the person may file
progress on it.

**Who:** whoever may read the task.

**Parameters:**

| Name | Type | Required |
|------|------|----------|
| `task` | string | yes |

**Reply:**

```json
{
  "name": "TASK-2026-00117",
  "subject": "Block B slab casting, level 3",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "task_status": "In Progress",
  "progress": 40.0,
  "completed": false,
  "can_file": true
}
```

| Key | Meaning |
|-----|---------|
| `completed` | Status Completed or progress at 100: no more progress can be filed. |
| `can_file` | The person may create a Task Progress Entry and the task is not completed. The entry's own rules still decide on save (see below). |

**Errors:** 404 when the task does not exist; 403 when the person may not read it.

**Field screen:** Update progress (`/p/:projectId/tasks/:taskId`).

---

## Filing progress: frappe.client.insert (Task Progress Entry)

`POST /api/method/frappe.client.insert` (POST only)

Field files progress with Frappe's generic insert of a **Task Progress Entry**, as the full app
does. The entry's controller holds the rules.

**Who:** whoever may create Task Progress Entries (typically Site Engineer, Foreman, PM,
Director, Administrator) and read the task.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `doc` | JSON string | yes | The new entry, below. |

The `doc` object:

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `doctype` | string | yes | `"Task Progress Entry"` |
| `task` | string | yes | Task ID. |
| `entry_date` | string | yes | `YYYY-MM-DD`. Field sends the phone's today. |
| `cumulative_progress` | number | yes | The task's new **total** progress in percent, above the current progress, at most 100. Field steps it by 5. |
| `narrative` | string | no | The note ("What moved today?"). |
| `skilled`, `unskilled` | int | no | Headcounts. Not sent by Field. |
| `weather` | string | no | `Clear`, `Rainy`, `Hot`, `Cold` or `Storm`. Not sent by Field. |
| `blocker` | 0/1 | no | Not sent by Field. With `1`, `blocker_detail` is required, and the entry may repeat the current progress (even 0%) to log a day lost to a blocker; it still cannot go below it. |
| `blocker_detail` | string | no | |

Example body:

```json
{
  "doc": "{\"doctype\": \"Task Progress Entry\", \"task\": \"TASK-2026-00117\", \"entry_date\": \"2026-12-14\", \"cumulative_progress\": 55, \"narrative\": \"Level 3 slab poured on grid C-F.\"}"
}
```

**Reply:** the saved entry (all its fields). Field uses `name`.

```json
{
  "name": "TPE-00811",
  "doctype": "Task Progress Entry",
  "task": "TASK-2026-00117",
  "company": "Harbour Build Ltd",
  "entry_date": "2026-12-14",
  "cumulative_progress": 55.0,
  "narrative": "Level 3 slab poured on grid C-F.",
  "owner": "ada.obi@example.com",
  "creation": "2026-12-14 09:40:58.118204",
  "docstatus": 0
}
```

**Side effects:** the entry is saved (it is not a submittable document). The task's progress
becomes the highest cumulative value filed; at 100 its status becomes Completed, otherwise a
task not started becomes In Progress; the project's progress is rolled up.

**Errors (HTTP 417 unless noted):**

| Message |
|---------|
| `A progress entry can't be 0% — record the progress actually made.` |
| `Cumulative progress can't exceed 100%.` |
| `No changes made — 40% is already the task's current progress. A progress entry has to increase it.` |
| `Progress can't go backwards — 30% is below the task's current progress (40%). Progress entries are cumulative and can only increase.` |
| `Task TASK-2026-00117 is already Completed — no further progress entries can be added.` |
| `You can't log progress on this task yet — its Finish-to-Start predecessor '...' isn't Completed.` |
| `A blocker note is required when the blocker flag is set.` |
| 403 `PermissionError`: the person may not create progress entries. |

Then upload each photo with [`upload_file`](01-auth-and-conventions.md#upload), `doctype` =
`Task Progress Entry`, `docname` = the new entry's `name`. The photos then appear in the task's
Documents folder (`list_task_photos`).

**Field screen:** Update progress, "Submit progress".
