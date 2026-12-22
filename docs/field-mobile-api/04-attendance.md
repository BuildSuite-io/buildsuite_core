# Attendance

[Back to the index](README.md)

A day's attendance sheet (**Field Attendance**) for one project: a date, a header that sets
every worker's row (status, overtime, cost code, note), then one row per worker. Saving makes a
**draft**; submitting it posts the Labour and Overtime registers that wages are priced from.

Screens: the list of sheets, the record view (read-only, with the action bar), and the form
(new, or editing a draft).

Who typically: Site Engineer, Foreman and HR Manager mark and submit attendance; the PM,
Director and Accountant read it.

Submitting, cancelling and deleting a sheet go through the
[record action bar](13-record-actions.md) (`doctype` = `Field Attendance`). The desktop's own
submit, cancel and amend endpoints are listed too, at the end of this page.

---

## get_attendance_context

`GET /api/method/buildsuite_core.api.field_attendance_app.get_attendance_context`

What the attendance form starts from: the project's roster, the crews (with their members) and
the last sheet before the given day ("Same as last day" copies it, only when tapped). A new
sheet always starts empty.

**Who:** whoever reads Field Attendance and the project. The roster, crews and last sheet are
returned only to someone who may **create** attendance; a reader gets empty lists.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `date` | string | no | today | `YYYY-MM-DD`: the sheet's day. `last_sheet` is the latest sheet before it. |

**Reply:**

```json
{
  "today": "2026-12-14",
  "date": "2026-12-14",
  "project_name": "Riverside Towers - Block B",
  "roster": [
    {"employee": "HR-EMP-00012", "employee_name": "Musa Danladi", "trade": "Mason"},
    {"employee": "HR-EMP-00015", "employee_name": "Chika Nwosu", "trade": "Carpenter"}
  ],
  "crews": [
    {
      "name": "CRW-0003",
      "crew_name": "Block B formwork crew",
      "trade": "Carpentry",
      "members": [
        {"employee": "HR-EMP-00015", "employee_name": "Chika Nwosu"},
        {"employee": "HR-EMP-00019", "employee_name": "Ibrahim Sule"}
      ]
    }
  ],
  "last_sheet": {
    "name": "HR-FA-2026-00057",
    "date": "2026-12-13",
    "crew": "CRW-0003",
    "employees": [
      {"employee": "HR-EMP-00015", "employee_name": "Chika Nwosu"}
    ]
  }
}
```

- `roster`: workers allocated to the project. `trade` is `""` when unknown.
- `crews`: crews the person may read that have members (at most 100), each with all members.
- `last_sheet`: the latest sheet before `date` that is not cancelled, or `null`.

**Errors:** 417 "Project is required."; 403 "Not permitted" (no attendance read); 403/404 on
the project.

**Field screen:** Attendance form (`/p/:projectId/attendance?new=1`).

---

## list_attendance_sheets

`GET /api/method/buildsuite_core.api.field_attendance_app.list_attendance_sheets`

One page of the project's sheets, newest first (by creation), each with its counts.

**Who:** whoever reads Field Attendance and the project.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `search` | string | no | | Matches the sheet ID, or a worker's name or employee ID on it. |
| `status` | string | no | all | `draft`, `submitted` or `cancelled`. |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |

**Reply:**

```json
{
  "rows": [
    {
      "name": "HR-FA-2026-00058",
      "date": "2026-12-14",
      "docstatus": 0,
      "crew": "CRW-0003",
      "crew_name": "Block B formwork crew",
      "owner_name": "Ada Obi",
      "creation": "2026-12-14 07:52:10.004512",
      "workers": 4,
      "present": 2,
      "half_day": 1,
      "absent": 1,
      "overtime_only": 0,
      "overtime_hours": 3.0
    }
  ],
  "has_more": false,
  "total": 12
}
```

`docstatus`: 0 draft, 1 submitted, 2 cancelled. The counts are by each row's status.

**Field screen:** Attendance list (`/p/:projectId/attendance`).

---

## search_workers

`GET /api/method/buildsuite_core.api.field_attendance_app.search_workers`

Active labour workers for "Add a worker", a page at a time: the project's roster first, then
everyone else, each A to Z by name.

**Who:** whoever may create Field Attendance. Employees are read with the person's permissions.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | Decides who is "on the roster". |
| `search` | string | no | | Matches the employee ID, name or trade. |
| `exclude` | JSON string | no | | Employee IDs already on the sheet, e.g. `"[\"HR-EMP-00012\"]"`. They are left out (and out of `total`). |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |

**Reply:**

```json
{
  "rows": [
    {"employee": "HR-EMP-00015", "employee_name": "Chika Nwosu", "trade": "Carpenter", "on_roster": true},
    {"employee": "HR-EMP-00021", "employee_name": "Emeka Okafor", "trade": "", "on_roster": false}
  ],
  "has_more": true,
  "total": 37
}
```

A "labour worker" is an active Employee with Employment Type "Labour" (on sites with HRMS), or
with BuildSuite's labour flag.

**Field screen:** Attendance form, "Add a worker" sheet.

---

## get_roster

`GET /api/method/buildsuite_core.api.field_attendance.get_roster`

The workers allocated to the project. The web app's shared attendance logic calls it to load
"the roster" into a sheet; `get_attendance_context` already returns the same list (with trades),
so a mobile app can use either.

**Who:** any signed-in user; employees are read with their permissions.

**Parameters:** `project` (string, required).

**Reply:**

```json
[
  {"employee": "HR-EMP-00012", "employee_name": "Musa Danladi"},
  {"employee": "HR-EMP-00015", "employee_name": "Chika Nwosu"}
]
```

**Errors:** 417 "Project is required."

---

## get_field_attendance

`GET /api/method/buildsuite_core.api.field_attendance.get_field_attendance`

One sheet, for its record view and for editing a draft.

**Who:** whoever may read the sheet.

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "HR-FA-2026-00058",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "date": "2026-12-14",
  "status": "Present",
  "task": null,
  "task_subject": null,
  "crew": "CRW-0003",
  "crew_name": "Block B formwork crew",
  "labour_cost": 182.5,
  "unposted_cost": 0,
  "cost_code_type": "Group",
  "cost_code_group": "B",
  "cost_code_item": "",
  "cost_code_label": "B · Superstructure",
  "overtime_hours": 1.0,
  "comments": "",
  "docstatus": 0,
  "amended_from": null,
  "owner": "ada.obi@example.com",
  "owner_name": "Ada Obi",
  "creation": "2026-12-14 07:52:10.004512",
  "modified": "2026-12-14 07:55:41.220019",
  "employee_list": [
    {
      "name": "f3k9q1m2ab",
      "employee": "HR-EMP-00015",
      "employee_name": "Chika Nwosu",
      "status": "Present",
      "overtime_hours": 1.0,
      "comments": "",
      "labour_rate": 45.0,
      "overtime_rate": 7.5,
      "cost_code_type": "Group",
      "cost_code_group": "B",
      "cost_code_item": "",
      "cost_code_label": "B · Superstructure"
    }
  ]
}
```

- `labour_cost`: the sheet's wage total; `unposted_cost`: wages on rows with no cost code (they
  do not post to the estimate's actuals).
- Rates are set by the server from each worker's wage; they are never sent by the client.
- The reply may also carry extra keys for custom fields an installed app adds.

**Field screen:** Attendance record view (`/p/:projectId/attendance/:recordId`).

---

## save_field_attendance

`POST /api/method/buildsuite_core.api.field_attendance.save_field_attendance` (POST only)

Create a new draft sheet, or update a draft (header and all rows: the rows sent replace the
sheet's rows).

**Who:** whoever may create Field Attendance (new) or write the sheet (edit).

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | no | Omit for a new sheet. With a name, that draft is updated. |
| `project` | string | yes | |
| `date` | string | yes | `YYYY-MM-DD`. |
| `status` | string | no | Header status: `Present` (default for a new sheet), `Half Day`, `Absent`, `Overtime Only`. |
| `overtime_hours` | number | no | Header overtime. |
| `comments` | string | no | |
| `crew` | string | no | Crew ID, or `""`. |
| `task` | string | no | Task ID on this project. Not sent by Field. |
| `cost_code_type`, `cost_code_group`, `cost_code_item`, `cost_code_label` | string | no | The header cost code, flattened (see [cost codes](06-material-requests.md#get_project_cost_codes)). Send all four, or none. |
| `employee_list` | JSON string | yes | The rows, at least one. |
| `custom_fields` | JSON string | no | `{fieldname: value}` for custom fields an installed app adds; Field sends `"{}"`. |

Optional header fields left out (or `null`) keep their saved value on an edit.

Each row in `employee_list`:

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `employee` | string | yes | Employee ID. Rows without one are dropped. |
| `status` | string | yes | `Present`, `Half Day`, `Absent` or `Overtime Only`. |
| `overtime_hours` | number | no | 0 for `Absent`; required (above 0) for `Overtime Only`. |
| `comments` | string | no | |
| `cost_code_type`, `cost_code_group`, `cost_code_item`, `cost_code_label` | string | no | The row's cost code, flattened. |

Any other row keys (such as rates) are ignored.

Example body:

```json
{
  "project": "PROJ-0042",
  "date": "2026-12-14",
  "status": "Present",
  "overtime_hours": 0,
  "comments": "",
  "crew": "CRW-0003",
  "cost_code_type": "Group",
  "cost_code_group": "B",
  "cost_code_item": "",
  "cost_code_label": "B · Superstructure",
  "custom_fields": "{}",
  "employee_list": "[{\"employee\": \"HR-EMP-00015\", \"status\": \"Present\", \"overtime_hours\": 1, \"comments\": \"\", \"cost_code_type\": \"Group\", \"cost_code_group\": \"B\", \"cost_code_item\": \"\", \"cost_code_label\": \"B · Superstructure\"}]"
}
```

**Reply:** the sheet, as [get_field_attendance](#get_field_attendance).

**Side effects:** creates or updates a draft. Nothing is posted until it is submitted.

**Errors (417 unless noted):**

| Message | Why |
|---------|-----|
| `Project is required.` / `Date is required.` / `Add at least one employee.` | Missing input. |
| `Attendance sheet HR-FA-2026-00058 no longer exists.` | Editing a deleted sheet. |
| `Only a draft attendance sheet can be edited.` | The sheet is submitted or cancelled. |
| `The same employee appears more than once: ...` | Duplicate rows. |
| `Row 2: Overtime hours are required when status is Overtime Only.` | |
| `Chika Nwosu: Employee is not Active.` | |
| `Chika Nwosu: Attendance date 2026-12-14 is before the joining date 2027-01-05.` | |
| `Chika Nwosu: Overtime hours cannot be negative.` | |
| `Row 1: cost code B.04 is not in the approved estimate of this project.` (or `Header: ...`) | Cost code not on the approved estimate. |
| Register clashes, see below. | |
| 403 `PermissionError` | No create / write permission. |

### Register clashes

A worker can only be marked once for a day across **submitted** sheets (drafts do not count: two
drafts for the same worker both save, and the second one is refused when it is submitted). The
server checks every row and refuses the whole save (or submit) with one message, title
`"Already marked for <date>"`, one line per worker, joined with `<br>`. Each line starts with the
worker's name and a colon, so the app can show it under that worker's row:

- `Chika Nwosu: Already marked Full Day on 2026-12-14.`
- `Chika Nwosu: Cannot mark Present because a Half Day is already marked for 2026-12-14.`
- `Chika Nwosu: Only 2 Half Day attendances are allowed on 2026-12-14.`
- `Chika Nwosu: Cannot mark Absent because attendance is already marked for 2026-12-14.`
- `Chika Nwosu: Cannot mark Half Day because Overtime is already marked for 2026-12-14.`
- `Chika Nwosu: Cannot mark Overtime because Absent is already marked for 2026-12-14.`
- `Chika Nwosu: Total overtime for 2026-12-14 would be 18 hours (6 already recorded), over the 16 hour daily limit.`

"Overtime Only" is for a worker already marked present today on another sheet: it records only
their overtime hours.

**Field screen:** Attendance form, "Save draft".

---

## Submitting a sheet

Use the [record action bar](13-record-actions.md): `get_record_actions` with `doctype` =
`Field Attendance`, then `run_record_action` with `action` = `submit` (or a workflow action
when the site has an approval workflow for attendance).

On submit the server builds the Labour and Overtime registers. For a sheet with more than 25
workers this runs in the background, and the reply carries a `_server_messages` note:
"Attendance registers are being created in the background." Cancelling a submitted sheet
reverses its registers the same way. A cancelled sheet is corrected with
[amend_field_attendance](#amend_field_attendance): the record action bar has no amend.

The register-clash checks above run again on submit.

---

## submit_field_attendance

`POST /api/method/buildsuite_core.api.field_attendance.submit_field_attendance` (POST only)

Submit a draft sheet. The desktop's endpoint; Field submits through the
[record action bar](13-record-actions.md) instead. Both run the same document submit.

**Who:** whoever may submit the sheet (Frappe checks it).

**Parameters:** `name` (string, required).

**Reply:** the sheet, as [get_field_attendance](#get_field_attendance).

**Side effects:** as [Submitting a sheet](#submitting-a-sheet).

**Errors:** `Field Attendance is governed by a workflow — use a workflow action.` (417) on a site
with an approval workflow for attendance; the register clashes above; 403 without submit
permission.

---

## cancel_field_attendance

`POST /api/method/buildsuite_core.api.field_attendance.cancel_field_attendance` (POST only)

Cancel a submitted sheet. Its register entries are cancelled with it. The desktop's endpoint;
Field cancels through the record action bar.

**Who:** whoever may cancel the sheet (Frappe checks it).

**Parameters:** `name` (string, required).

**Reply:** the sheet, as [get_field_attendance](#get_field_attendance), with `docstatus` 2.

**Errors:** the same workflow message as `submit_field_attendance` (417); 403 without cancel
permission.

---

## amend_field_attendance

`POST /api/method/buildsuite_core.api.field_attendance.amend_field_attendance` (POST only)

Make a draft copy of a cancelled sheet, linked to it by `amended_from`. The original stays
cancelled. Edit the copy with `save_field_attendance`, then submit it.

**Who:** whoever may amend the sheet.

**Parameters:** `name` (string, required): the cancelled sheet.

**Reply:** the new draft, as [get_field_attendance](#get_field_attendance).

**Errors (417 unless noted):** `Only a cancelled sheet can be amended.`, `This sheet is already
amended.`; 403 without amend permission.

---

## register_total

`GET /api/method/buildsuite_core.api.field_attendance.register_total`

The total of one column over every register row that matches the filters, read with the
person's permissions. The desktop's register lists use it for their subtitle. Not used by Field.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `doctype` | string | yes | `Labour Attendance Register` or `Overtime Attendance Register`. |
| `field` | string | yes | `daily_wage_calculated` (labour), or `overtime_hours` / `overtime_wage_calculated` (overtime). |
| `filters` | JSON string | no | A list of Frappe filters, e.g. `"[[\"project\", \"=\", \"PROJ-0042\"]]"`. |
| `or_filters` | JSON string | no | A list of Frappe filters, any of which may match. |

**Reply:** a number, e.g. `{"message": 1240.5}` (shown here with the envelope).

**Errors:** `Unsupported register total for Labour Attendance Register.overtime_hours` (417) for
any other doctype or field.

---

## save_field_employee

`POST /api/method/buildsuite_core.api.field_employee.save_field_employee` (POST only)

Create or edit a **field employee**: an Employee marked as a labour worker, the people attendance
sheets list. The desktop's Field Employee screen uses it. Not used by Field.

**Who:** whoever may create Employees (new) or write them (edit); else 403 `You do not have
permission to manage field employees.`

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | no | Omit for a new employee. With a name, that field employee is updated. |
| `employee` | string | no | The employee code, used only when creating. |
| `first_name` | string | yes | |
| `last_name` | string | no | |
| `gender` | string | no | |
| `date_of_birth` | string | no | `YYYY-MM-DD`. |
| `date_of_joining` | string | no | `YYYY-MM-DD`. |
| `status` | string | no | Default `Active` for a new employee; left out on an edit, the saved value stays. |
| `company` | string | no | Default the default company. |
| `custom_trade` | string | no | The worker's trade. |
| `custom_contractor` | string | no | The labour contractor; empty means engaged directly. |
| `cell_number` | string | no | |
| `custom_wage` | number | no | The day wage. Left out, the saved value stays. |
| `custom_wage_for_overtime` | number | no | The overtime rate. Left out, the saved value stays. |
| `allocated_projects` | JSON string | no | `[{"project": "PROJ-0042"}]`: the projects the worker is on (their roster). Replaces the list; left out, it stays. |
| `custom_fields` | JSON string | no | `{fieldname: value}` for custom fields an installed app adds. |

Fields other than `status`, the two wages and `allocated_projects` are set from what is sent, so
on an edit send back the saved values.

**Reply:** `{"name": "HR-EMP-00021"}`

**Side effects:** creates or updates the Employee as a labour worker. A new one gets the
Employment Type `Labour` (created if missing), so the attendance roster offers it.

**Errors (417 unless noted):** `First name is required.`, `Field employee HR-EMP-00021 no longer
exists.`, `HR-EMP-00012 is not a field employee.`; 403 as above.
