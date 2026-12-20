# Material requests

[Back to the index](README.md)

The site asks for material: a **Material Request** (type Purchase) for one project, with lines
(item, quantity, unit, note, cost code) and a "needed by" date. The phone saves it as a
**draft**; sending it for approval, approving and rejecting are the approval workflow's actions
on the [record action bar](13-record-actions.md).

The standard workflow (Material Request Approval):

| From | Action | To | Who |
|------|--------|----|-----|
| Draft | Submit for Approval | Pending Approval | PM, Procurement Officer, Administrator; Site Engineer, Foreman (project team only) |
| Pending Approval | Approve | Approved (submitted) | PM, Procurement Officer, Administrator, Director |
| Pending Approval | Reject | Rejected | PM, Procurement Officer, Administrator, Director |
| Rejected | Revise | Draft | PM, Procurement Officer, Administrator; Site Engineer, Foreman |
| Approved | Cancel | Cancelled | Procurement Officer |

The Site Engineer and Foreman may delete their own drafts.

A site can change the workflow; always read the actions from
[get_record_actions](13-record-actions.md#get_record_actions).

Who typically raises requests: Site Engineer, Foreman, PM, Procurement Officer. Store Keeper and
Accountant read them.

---

## list_my_material_requests

`GET /api/method/buildsuite_core.api.field_material.list_my_material_requests`

One page of material requests on a project, each with its first item, its line count and (when
sent back) the reason. Searched, filtered and sorted on the server.

**Who:** whoever reads material requests; 403 "You may not read material requests." otherwise.

Lists every request on the project the person may read (their persona's project and team
visibility); `mine` keeps only their own. Each row has `owner` and `owner_name` (Field shows
"By <name>" on other people's requests).

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the request ID, or a line's item code or name. |
| `status_filter` | string | no | `""` (all) | `draft` (draft, not waiting and not sent back), `pending` (Pending Approval), `rejected` (sent back), `approved` (approved, nothing ordered yet), `ordered` (ordered or received, in part or in full), `open` (not approved yet: any draft; what the project home's tile counts). |
| `sort` | string | no | `newest` | `newest` or `oldest` (by request date). |
| `mine` | bool | no | `false` | `true`: only requests I raised (the "Mine" chip). |

`pending` and `rejected` need the approval workflow; on a site without one they return no rows.

**Reply:**

```json
{
  "rows": [
    {
      "name": "MAT-MR-2026-00031",
      "transaction_date": "2026-12-12",
      "schedule_date": "2026-12-16",
      "status": "Draft",
      "docstatus": 0,
      "owner": "ada.obi@example.com",
      "owner_name": "Ada Obi",
      "workflow_state": "Rejected",
      "first_item": "OPC Cement 42.5R (50 kg)",
      "item_count": 3,
      "rejection_reason": "Split the steel into a separate request."
    }
  ],
  "has_more": false,
  "total": 7
}
```

| Key | Meaning |
|-----|---------|
| `status` | ERPNext's status: `Draft`, `Pending`, `Partially Ordered`, `Ordered`, `Partially Received`, `Received`, `Stopped`, `Cancelled`... |
| `workflow_state` | The approval state (`Draft`, `Pending Approval`, `Approved`, `Rejected`, `Cancelled`), or `null` without a workflow. Show it until the request is approved, then `status`. |
| `rejection_reason` | The latest "sent back" reason, only when `workflow_state` is `Rejected`. |

**Errors:** 403 (no read); 417 "Project is required."

**Field screen:** Material requests list (`/p/:projectId/request-material`).

---

## get_my_material_request

`GET /api/method/buildsuite_core.api.field_material.get_my_material_request`

One request for the record view: lines, dates, status, approval state and sent-back reason.

**Who:** whoever may read the request.

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "MAT-MR-2026-00031",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "material_request_type": "Purchase",
  "transaction_date": "2026-12-12",
  "schedule_date": "2026-12-16",
  "requested_by": "ada.obi@example.com",
  "docstatus": 0,
  "state": "Draft",
  "status": "Draft",
  "amended_from": null,
  "per_ordered": 0.0,
  "company": "Harbour Build Ltd",
  "total": 1350.0,
  "items": [
    {
      "name": "8voq34kkna",
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "description": "For level 3 columns",
      "qty": 30.0,
      "uom": "Bag",
      "rate": 45.0,
      "amount": 1350.0,
      "project": "PROJ-0042",
      "ordered_qty": 0.0,
      "cost_code": {"type": "item", "group_code": "B", "item_code": "B.01", "label": "B.01 · Concrete"},
      "whole_number": true
    }
  ],
  "actions": ["edit", "submit", "delete"],
  "rfqs": [],
  "workflow_status": true,
  "can_stop": false,
  "can_resume": false,
  "stopped_by": null,
  "stopped_at": null,
  "workflow_state": "Rejected",
  "rejection_reason": "Split the steel into a separate request."
}
```

- `requested_by` is the user who raised it.
- `cost_code` is `null` when the line has none.
- `actions`, `can_stop`, `can_resume`, `rfqs` serve the desktop; Field's action bar uses
  [get_record_actions](13-record-actions.md#get_record_actions).

- `items[].whole_number`: the line's unit takes whole numbers only.

**Errors:** 417 "Which request?" (no name); 404; 403.

**Field screen:** Material request record view (`/p/:projectId/request-material/:recordId`).

---

## save_material_request

`POST /api/method/buildsuite_core.api.procurement_docs.save_material_request` (POST only)

Create or update a **draft** Material Request (type Purchase). The same endpoint as the desktop
form, so the same validations, company and store defaults apply.

**Who:** whoever may create material requests (new) or write the request (edit). Offer Edit only
when [get_record_actions](13-record-actions.md#get_record_actions) says `can_edit` (under the
workflow, only the role the current state allows may edit).

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | no | With an existing name, that request is updated. |
| `project` | string | yes | |
| `schedule_date` | string | no | "Needed by", `YYYY-MM-DD`. |
| `items` | JSON string | yes | The lines; they replace the request's lines. |

Each line in `items`:

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `item_code` | string | yes | Lines without an item or with qty <= 0 are dropped. |
| `qty` | number | yes | Above 0. An integer when the unit is whole-number-only. |
| `uom` | string | no | Defaults to the item's unit. Field sends the item's stock unit. |
| `rate` | number | no | Field pre-fills it from the item picker's rate (or 0). |
| `description` | string | no | The line note. |
| `schedule_date` | string | no | Defaults to the request's `schedule_date`, else today. |
| `cost_code` | object or null | no | `{"type": "group" or "item", "group_code", "item_code", "label"}` from [get_project_cost_codes](#get_project_cost_codes). |

Example body:

```json
{
  "project": "PROJ-0042",
  "schedule_date": "2026-12-16",
  "items": "[{\"item_code\": \"CEM-OPC-50\", \"description\": \"For level 3 columns\", \"qty\": 30, \"uom\": \"Bag\", \"rate\": 45, \"cost_code\": {\"type\": \"item\", \"group_code\": \"B\", \"item_code\": \"B.01\", \"label\": \"B.01 · Concrete\"}}]"
}
```

**Reply:** the request (the shape of [get_my_material_request](#get_my_material_request) without
`whole_number`, `actions`, `rfqs`, the stop fields, `workflow_state` and `rejection_reason`).

**Side effects:** creates or updates a draft. The company comes from the project; every line's
warehouse is the project's site store.

**Errors (417):** `Pick a project for the request.`, `Add at least one item with a quantity.`,
ERPNext's own checks (e.g. a fractional quantity in a whole-number unit); 403 without
permission.

**Field screen:** Material request form (`?new=1`, or `:recordId?edit=1`), "Save draft". Then
the record view's "Submit for Approval".

---

## Item picker

### list_items

`GET /api/method/buildsuite_core.api.field_material.list_items`

One page of the Item master for a line, A to Z by name, as the desktop picker reads it
(enabled items, not fixed assets), searched on the server, read with the person's permission.
Each item carries its stock unit and rates, to pre-fill a line.

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `search` | string | no | | Matches item name or code. |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | max 100 |

```json
{
  "rows": [
    {
      "name": "CEM-OPC-50",
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "stock_uom": "Bag",
      "standard_rate": 45.0,
      "last_purchase_rate": 44.5,
      "whole_number": true
    }
  ],
  "has_more": true
}
```

No `total`. `whole_number`: the unit takes whole numbers only. `last_purchase_rate` is the rate
the item was last bought at, which the desktop picker uses to pre-fill a line's rate;
`standard_rate` is the item's standard selling rate. Either may be `0`.

### Units: frappe.client.get_list (UOM)

`GET /api/method/frappe.client.get_list` with `doctype=UOM`, `fields=["name"]`,
`filters={"enabled": 1}`, `order_by=name asc`, `limit_page_length=500`. Reply:
`[{"name": "Bag"}, {"name": "Cubic Meter"}, ...]`. Used for a new item's unit.

### Create an item: frappe.client.insert (Item)

`POST /api/method/frappe.client.insert` (POST only)

"Add a missing item": shown only when the person may create items (resource key `item`, `c`;
typically PM, Director, Procurement Officer, Store Keeper, Administrator).

| Name | Type | Notes |
|------|------|-------|
| `doc` | JSON string | `{"doctype": "Item", "item_code": "...", "item_name": "...", "stock_uom": "Bag", "item_group": "Materials", "is_stock_item": 1}` |

Field always uses the item group `Materials`. Reply: the new Item (all fields; Field uses
`name`, `item_code`, `item_name`, `stock_uom`). A code already in use is refused with HTTP 409
`DuplicateEntryError`.

---

## get_project_cost_codes

`GET /api/method/buildsuite_core.api.subcontract.get_project_cost_codes`

The cost codes of a project: the groups and items of its **approved** estimate (BOQ). Used by
the cost code picker on material request lines, attendance and material consumption.

**Who:** whoever may read the project; 403 otherwise.

**Parameters:** `project` (string, required).

**Reply:** a list; empty when `project` is empty or the project has no approved estimate. Groups
come first (by code), then items (by code).

```json
[
  {"type": "Group", "group_code": "B", "item_code": "", "label": "B · Superstructure"},
  {"type": "Item", "group_code": "B", "item_code": "B.01", "label": "B.01 · Concrete"}
]
```

Note the case: this endpoint returns `type` as `"Group"` / `"Item"`. When you **send** a picked
code back as an object (`cost_code` on material request lines, material consumption), send
`type` in lower case, `"group"` or `"item"`: the server reads `"item"` as an item code and
anything else as a group. When an endpoint takes the four flattened fields instead (attendance,
headcount), send `cost_code_type` as `"Group"` or `"Item"`.
