# Documents

[Back to the index](README.md)

A project's files: its own files (drawings, permits...), a folder per task with the task's files,
and the photos the task's progress updates carried. Files are read with Frappe's File
permissions, as on the web: a person sees a private file only if they may read the record it is
attached to (or they added it).

Every list is paged (`{rows, has_more, total}`); the counts on the folders count everything.

A **file** row, used by every list below:

```json
{
  "name": "a1b2c3d4e5",
  "file_name": "Block-B-L3-slab-rebar.pdf",
  "file_url": "/private/files/Block-B-L3-slab-rebar.pdf",
  "file_size": 845210,
  "is_private": 1,
  "is_image": false,
  "creation": "2026-12-10 14:22:31.903114",
  "owner": "tunde.bello@example.com",
  "owner_name": "Tunde Bello",
  "can_remove": false
}
```

`is_image`: the extension is jpg, jpeg, png, gif, webp, svg, bmp, avif or heic. Download with
`https://<site>` + `file_url` and the auth header or cookie
([Download](01-auth-and-conventions.md#download)).

Every file row also has `can_remove` (bool): the person may remove it with
[remove_file](#remove_file).

---

## get_documents

`GET /api/method/buildsuite_core.api.field_documents.get_documents`

The Documents screen's top level: how many files the project and its tasks hold, and whether the
person may add one.

**Who:** whoever may read the project.

**Parameters:** `project` (string, required).

**Reply:**

```json
{
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "project_files": 4,
  "task_files": 7,
  "task_photos": 23,
  "task_folders": 5,
  "can_upload": true
}
```

| Key | Meaning |
|-----|---------|
| `project_files` | Files attached to the project itself. |
| `task_files` | Files attached to the project's tasks. |
| `task_photos` | Images attached to the tasks' progress entries. |
| `task_folders` | Tasks with at least one file or progress photo. |
| `can_upload` | The person may write the project **and** create a File (what the upload checks). |

**Field screen:** Documents (`/p/:projectId/documents`).

---

## list_project_files

`GET /api/method/buildsuite_core.api.field_documents.list_project_files`

The project's own files, newest first.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the file name. |

**Reply:** `{"rows": [file, ...], "has_more": false, "total": 4}`

---

## list_task_folders

`GET /api/method/buildsuite_core.api.field_documents.list_task_folders`

A folder per task that has files or progress photos, a work package's tasks together.

**Parameters:** `project` (required), `start`, `page_length`. No search.

**Reply:**

```json
{
  "rows": [
    {
      "task": "TASK-2026-00117",
      "subject": "Block B slab casting, level 3",
      "work_package_name": "Superstructure",
      "files": 2,
      "photos": 6
    }
  ],
  "has_more": false,
  "total": 5
}
```

---

## get_task_documents

`GET /api/method/buildsuite_core.api.field_documents.get_task_documents`

One task's folder: its name, how many files and progress photos it holds, and whether the person
may add a file to the task.

**Who:** whoever may read the project and the task. The task must be on that project.

**Parameters:** `project` (required), `task` (required).

**Reply:**

```json
{
  "task": "TASK-2026-00117",
  "subject": "Block B slab casting, level 3",
  "work_package_name": "Superstructure",
  "files": 2,
  "photos": 6,
  "can_upload": true
}
```

`can_upload`: the person may write the task **and** create a File.

**Errors:** `That task is not on this project.` (404).

**Field screen:** A task's folder (`/p/:projectId/documents?task=...`).

---

## list_task_files

`GET /api/method/buildsuite_core.api.field_documents.list_task_files`

One task's own files, newest first.

**Parameters:** `project` (required), `task` (required), `start`, `page_length`. No search.

**Reply:** `{"rows": [file, ...], "has_more": false, "total": 2}`

---

## list_task_photos

`GET /api/method/buildsuite_core.api.field_documents.list_task_photos`

The photos the task's progress updates carried, newest first. Each is a file row plus the
progress entry's date, progress and note.

**Parameters:** `project` (required), `task` (required), `start`, `page_length`.

**Reply:**

```json
{
  "rows": [
    {
      "name": "f6g7h8i9j0",
      "file_name": "slab-pour.jpg",
      "file_url": "/private/files/slab-pour.jpg",
      "file_size": 284113,
      "is_private": 1,
      "is_image": true,
      "creation": "2026-12-14 09:41:07.512330",
      "owner": "ada.obi@example.com",
      "owner_name": "Ada Obi",
      "can_remove": false,
      "entry_date": "2026-12-14",
      "progress": 55.0,
      "caption": "Level 3 slab poured on grid C-F."
    }
  ],
  "has_more": false,
  "total": 6
}
```

`caption` is the progress entry's note, or the task's subject when the note is empty.

---

## get_document

`GET /api/method/buildsuite_core.api.field_documents.get_document`

One of the project's documents, for the viewer: a file on the project, on one of its tasks, or
on one of their progress entries.

**Who:** whoever may read the project and the file.

**Parameters:** `project` (required), `file` (the File's `name`, required).

**Reply:** a file row plus:

```json
{
  "name": "a1b2c3d4e5",
  "file_name": "Block-B-L3-slab-rebar.pdf",
  "file_url": "/private/files/Block-B-L3-slab-rebar.pdf",
  "file_size": 845210,
  "is_private": 1,
  "is_image": false,
  "creation": "2026-12-10 14:22:31.903114",
  "owner": "tunde.bello@example.com",
  "owner_name": "Tunde Bello",
  "can_remove": false,
  "attached_to_doctype": "Task",
  "task": "TASK-2026-00117",
  "task_subject": "Block B slab casting, level 3"
}
```

`attached_to_doctype` is `Project`, `Task` or `Task Progress Entry`; `task` / `task_subject` are
`null` for a project file.

**Errors:** `Document not found.` (404) when the file does not exist, is a folder or does not
belong to this project.

**Field screen:** Document viewer (`/p/:projectId/documents/:docId`): images inline, PDFs in a
viewer, other files as a download.

---

## Adding a file

Use Frappe's [`upload_file`](01-auth-and-conventions.md#upload) with `doctype` = `Project` and
`docname` = the project ID (the project's own files), or `doctype` = `Task` and `docname` = the
task ID (a task's folder). Field sends `is_private=1` and `folder=Home`. Offer it only when
`can_upload` is true; the upload checks write permission on that record.

Progress photos are not added here: they come with a progress update
([Update progress](03-tasks.md)).

---

## remove_file

`POST /api/method/buildsuite_core.api.field_documents.remove_file` (POST only)

Remove one file: a project's document (on the project, one of its tasks, or one of their
progress entries), or a receipt on an expense.

**Who:** whoever added the file, or may change the record it is attached to, while that
record is not submitted (a project or a task never is). The file is deleted as the person, so
Frappe's own File rules apply too. Each listed file says whether the person may
(`can_remove`), as does each receipt of [get_my_expense](10-money.md#get_my_expense).

**Parameters:** `file` (string, required): the File's `name`.

**Reply:**

```json
{"removed": "a1b2c3d4e5"}
```

**Side effects:** the File record and its stored file are deleted.

**Errors:**

| Status | Message |
|--------|---------|
| 404 | `Document not found.` (no such file, or a project file whose project cannot be found) |
| 403 | `This file cannot be removed here.` (a folder, or attached to another kind of record) |
| 417 | `The record this file is on is submitted, so its files stay.` |
| 403 | `Only the person who added it, or who may change its record, may remove it.` |

**Field screen:** Document viewer, "Remove"; expense receipts, "✕".

