# Subcontractors (headcount)

[Back to the index](README.md)

Each day the site team records how many people each subcontractor brought, per trade and shift:
a **Subcontractor Manpower Entry** against the subcontractor's work order. Saving makes a
**draft**; submitting files it. The rule: one **submitted** entry per subcontractor, project,
day and shift (`Day` or `Night`).

Screens: the day (each subcontractor with a submitted work order on the project, recorded or
not), recent entries, one entry (record view with the action bar), and the form.

Who typically: Site Engineer, Foreman, PM and QS record; Director, Accountant, Procurement and
Estimator read. Only the person who filed an entry, or a PM or QS, may change it.

Submitting, cancelling and deleting go through the [record action bar](13-record-actions.md)
(`doctype` = `Subcontractor Manpower Entry`).

---

## get_subcontractor_day

`GET /api/method/buildsuite_core.api.field_attendance_app.get_subcontractor_day`

Today's subcontractors on a project, a page at a time (A to Z): whether today's headcount is
submitted, today's entries the person may open (drafts too), the shifts still free, and each
subcontractor's work orders with their lines. `count` and `recorded` cover all of them, for
"X of Y recorded".

**Who:** whoever may **read** headcount entries, and read the project. Work orders are read with
the person's own permissions: the site team read the work orders on their own projects. Someone
who may not read work orders gets no rows (`count` 0). `can_record` says whether the person may
create entries; with `can_record: false` show the day read-only (no record buttons).

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `subcontractor` | string | no | | Narrow the page to this one subcontractor (Supplier ID). |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |

**Reply:**

```json
{
  "rows": [
    {
      "subcontractor": "Apex Formwork Ltd",
      "subcontractor_name": "Apex Formwork Ltd",
      "trade": "Formwork",
      "done": false,
      "headcount": 0,
      "entries": [
        {
          "name": "SME-2026-00121",
          "shift": "Day",
          "docstatus": 0,
          "total_headcount": 9,
          "owner_name": "Ada Obi",
          "creation": "2026-12-14 08:15:03.771902"
        }
      ],
      "free_shifts": ["Night"],
      "work_orders": [
        {
          "name": "SWO-2026-00018",
          "project": "PROJ-0042",
          "subcontractor": "Apex Formwork Ltd",
          "subcontractor_name": "Apex Formwork Ltd",
          "billing_basis": "Man-day",
          "subcontractor_trade": "Formwork",
          "lines": [
            {
              "name": "k2v8s0d1qe",
              "scope": "Formwork labour",
              "trade": "Carpenter",
              "uom": "Man-day",
              "qty": 600.0,
              "rate": 35.0,
              "cost_code_type": "Item",
              "cost_code_group": "B",
              "cost_code_item": "B.02",
              "cost_code_label": "B.02 · Formwork"
            }
          ]
        }
      ]
    }
  ],
  "has_more": false,
  "total": 2,
  "today": "2026-12-14",
  "project_name": "Riverside Towers - Block B",
  "count": 2,
  "recorded": 1,
  "can_record": true,
  "trades": ["Mason", "Plaster mason", "Helper", "Carpenter", "Bar bender", "Welder", "Painter", "Electrician", "Plumber"]
}
```

| Key | Meaning |
|-----|---------|
| `done`, `headcount` | A submitted entry exists for today; `headcount` sums today's submitted entries. |
| `entries` | Today's entries (draft or submitted) the person may read. `docstatus` 0 draft, 1 submitted. |
| `free_shifts` | Shifts with no entry (draft or submitted) today, by anyone. Offer "Record" only for these; for a taken shift open the existing entry instead. |
| `work_orders[].billing_basis` | `"Man-day"` (a line per trade, billed per man-day) or `"Measured Quantity"`. |
| `work_orders[].lines` | The order's lines; a man-day order's lines become the entry's rows. `rate` is `null` for someone who may not see the work order's money (the site team); the key is always there. |
| `trades` | Trade suggestions for a row (labour grades, the trade master, trades already used). |

**Errors:** 403 "Not permitted" (no read on headcount entries); 417 "Project is required."; 403/404 on the project.

**Field screen:** Subcontractors (`/p/:projectId/subcontractors`).

---

## list_manpower_entries

`GET /api/method/buildsuite_core.api.field_attendance_app.list_manpower_entries`

One page of the project's headcount entries ("Recent entries"), newest day first.

**Who:** whoever reads headcount entries and the project.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `search` | string | no | | Matches the entry ID, subcontractor name or work order. |
| `subcontractor` | string | no | | Supplier ID. |
| `date` | string | no | | `YYYY-MM-DD`. |
| `status` | string | no | all | `draft`, `submitted` or `cancelled`. |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |

**Reply:**

```json
{
  "rows": [
    {
      "name": "SME-2026-00118",
      "date": "2026-12-13",
      "shift": "Day",
      "docstatus": 1,
      "subcontractor": "Apex Formwork Ltd",
      "subcontractor_name": "Apex Formwork Ltd",
      "work_order": "SWO-2026-00018",
      "total_headcount": 11,
      "total_man_days": 11.5,
      "owner_name": "Ada Obi",
      "creation": "2026-12-13 08:02:44.120931"
    }
  ],
  "has_more": false,
  "total": 1,
  "subcontractors": [
    {"value": "Apex Formwork Ltd", "label": "Apex Formwork Ltd"}
  ]
}
```

`subcontractors` (for the filter) is only in the reply when `start` is 0.

---

## get_entry

`GET /api/method/buildsuite_core.api.subcontractor_manpower.get_entry`

One entry, for the record view and editing a draft.

**Who:** whoever may read the entry.

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "SME-2026-00121",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "subcontractor": "Apex Formwork Ltd",
  "subcontractor_name": "Apex Formwork Ltd",
  "work_order": "SWO-2026-00018",
  "billing_basis": "Man-day",
  "date": "2026-12-14",
  "shift": "Day",
  "full_day_hours": null,
  "full_day_hours_now": 8.0,
  "remarks": "",
  "docstatus": 0,
  "status": "Draft",
  "amended_from": null,
  "filed_by": "ada.obi@example.com",
  "filed_by_name": "Ada Obi",
  "created_on": "2026-12-14 08:15:03.771902",
  "submitted_on": null,
  "days_late": 0,
  "filed_late": false,
  "total_headcount": 9,
  "total_man_days": 9.25,
  "measured_status": null,
  "rows": [
    {
      "name": "p0q9w8e7r6",
      "trade": "Carpenter",
      "headcount": 9,
      "overtime_hours": 2.0,
      "billable": true,
      "work_order_line": "k2v8s0d1qe",
      "cost_code_type": "Item",
      "cost_code_group": "B",
      "cost_code_item": "B.02",
      "cost_code_label": "B.02 · Formwork",
      "man_days": 9.25,
      "measurement_book": null,
      "line_label": "Carpenter"
    }
  ],
  "actions": {"edit": true, "submit": true, "delete": true, "cancel": false, "amend": false}
}
```

- `full_day_hours` is fixed when the entry is submitted; until then `full_day_hours_now` is the
  value that would apply. Man-days = headcount + overtime hours / full day hours.
- `filed_late`: submitted more than 1 day after the entry's date.
- `measured_status`: set on submit: `"Not yet"` (has billable rows) or `"Info only"`.
- `actions` is this endpoint's own view; Field's action bar uses
  [get_record_actions](13-record-actions.md) instead.

---

## last_entry

`GET /api/method/buildsuite_core.api.subcontractor_manpower.last_entry`

The latest **submitted** entry for a subcontractor on a project before a date: "Same as last
day" copies its rows into the form.

**Who:** whoever reads headcount entries.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `project` | string | yes | |
| `subcontractor` | string | yes | Supplier ID. |
| `before_date` | string | no | `YYYY-MM-DD`; Field sends the form's date. |

**Reply:** `null` when there is none, else:

```json
{
  "name": "SME-2026-00118",
  "date": "2026-12-13",
  "work_order": "SWO-2026-00018",
  "rows": [
    {
      "trade": "Carpenter",
      "headcount": 11,
      "overtime_hours": 0.0,
      "billable": 1,
      "work_order_line": "k2v8s0d1qe",
      "cost_code_type": "Item",
      "cost_code_group": "B",
      "cost_code_item": "B.02",
      "cost_code_label": "B.02 · Formwork"
    }
  ]
}
```

---

## save_entry

`POST /api/method/buildsuite_core.api.subcontractor_manpower.save_entry` (POST only)

Create a new draft entry, or update a draft (the rows sent replace the entry's rows).

**Who:** whoever may create headcount entries (new) or write the entry (edit).

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `payload` | JSON string | yes | The entry, below. |

The `payload` object:

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `name` | string | no | With a name, that draft is updated. |
| `project` | string | yes | |
| `subcontractor` | string | yes | Supplier ID. |
| `work_order` | string | yes | A submitted work order of that subcontractor on that project. |
| `date` | string | yes | `YYYY-MM-DD`. |
| `shift` | string | yes | `Day` or `Night`. |
| `remarks` | string | no | |
| `rows` | array | yes | One per trade. |

Each row: `trade` (string), `headcount` (int), `overtime_hours` (number), `billable` (0/1),
`work_order_line` (the work order line's `name`, for a man-day order; else `""`), and the four
flattened cost code fields `cost_code_type`, `cost_code_group`, `cost_code_item`,
`cost_code_label`. Field starts the rows from the work order: one row per line for a man-day
order (billable, with the line's trade and cost code), else one row with the subcontractor's
trade and the first line's cost code.

Example body:

```json
{
  "payload": "{\"project\": \"PROJ-0042\", \"subcontractor\": \"Apex Formwork Ltd\", \"work_order\": \"SWO-2026-00018\", \"date\": \"2026-12-14\", \"shift\": \"Day\", \"rows\": [{\"trade\": \"Carpenter\", \"headcount\": 9, \"overtime_hours\": 2, \"billable\": 1, \"work_order_line\": \"k2v8s0d1qe\", \"cost_code_type\": \"Item\", \"cost_code_group\": \"B\", \"cost_code_item\": \"B.02\", \"cost_code_label\": \"B.02 · Formwork\"}]}"
}
```

**Reply:** the entry, as [get_entry](#get_entry).

**Side effects:** creates or updates a draft.

**Errors (417 unless noted):**

| Message |
|---------|
| `Only a draft entry can be edited.` |
| `Work order SWO-2026-00018 belongs to a different project.` |
| `Work order SWO-2026-00018 belongs to a different subcontractor.` |
| 403 `PermissionError`: no create / write permission, or `Only the person who filed SME-2026-00121, or a PM or QS, can change it.` |

## Submitting an entry

Use the [record action bar](13-record-actions.md) with `doctype` =
`Subcontractor Manpower Entry` and `action` = `submit`. Rows with no headcount are dropped on
submit. Submit is refused with one message (title "This entry can't be submitted yet", one
problem per line, joined with `<br>`) when, for example, another entry already records the
subcontractor that day and shift:

`SME-2026-00118 already records this subcontractor on 14-12-2026 (Day shift). Cancel it first, or correct that one.`

An entry already measured into a Measurement Book cannot be cancelled ("Already measured in
...").
