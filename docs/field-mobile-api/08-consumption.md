# Material consumption

[Back to the index](README.md)

Material taken from the project's site store and used: a **Stock Entry** with purpose
"Material Issue". The store is always the project's own (never sent by the client). Saving makes
a **draft**; submitting it (on the [record action bar](13-record-actions.md), `doctype` =
`Stock Entry`) moves the stock out of the store.

Who typically: Site Engineer, Foreman, PM, Store Keeper, Procurement, Director and
Administrator record consumption; the Accountant and QS read it. Recording needs Stock Entry
create **and** `"Material Issue"` in `stock_entry_purposes.create` from
[get_access_context](02-home.md#get_access_context): each purpose has its own people, and the
server enforces it.

---

## get_site_stock

`GET /api/method/buildsuite_core.api.material_consumption.get_site_stock`

What is on hand at the project's store (actual quantity, not projected: material on order
cannot be issued).

**Who:** any signed-in user; stock is read with the person's permissions (Warehouse user
permissions apply).

**Parameters:** `project` (string, required).

**Reply:**

```json
{
  "warehouse": "Riverside Towers - Block B Store - HB",
  "today": "2026-12-14",
  "rows": [
    {
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "available": 58.0,
      "uom": "Bag",
      "whole_number": true
    }
  ]
}
```

- `warehouse` is `null` (and `rows` empty) when the project has no store: nothing can be issued.
- `today` is the latest posting date a consumption may take.
- `whole_number`: the unit takes whole numbers only.

**Field screen:** Material consumption form (`/p/:projectId/consumption?new=1`).

---

## list_material_consumption

`GET /api/method/buildsuite_core.api.material_consumption.list_material_consumption`

One page of Material Issue entries, newest posting date first. This is the desktop's list
endpoint, so it pages differently from the other Field lists.

**Who:** whoever reads Stock Entry (the Material Issue purpose); rows are read with the person's
permissions.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | no | | Field always sends it. Without it the list is scoped to the working company. |
| `start` | int | no | 0 | |
| `page_length` | int | no | **10** | No upper limit. Field sends 20. |
| `search` | string | no | | Matches the entry ID, its remarks, or an item code or name on it. |
| `status` | string | no | all | `Draft`, `Submitted` or `Cancelled` (capitalised). |
| `filters` | JSON string | no | | Extra Frappe filters, e.g. `"[[\"owner\", \"=\", \"ada.obi@example.com\"]]"`. |

Field lists every entry on the project the person may read, and sends `filters` = owner is me
only when the "Mine" chip is on. The project home's Consumption tile opens the list with
`status=Draft`.

**Reply:** `{rows, total_count}`; no `has_more` (there is more when
`start + rows.length < total_count`).

```json
{
  "rows": [
    {
      "name": "MAT-STE-2026-00019",
      "posting_date": "2026-12-14",
      "project": "PROJ-0042",
      "from_warehouse": "Riverside Towers - Block B Store - HB",
      "owner": "ada.obi@example.com",
      "docstatus": 0,
      "cost_code_label": "B.01 · Concrete",
      "items": [
        {"label": "OPC Cement 42.5R (50 kg)", "qty": 12.0, "uom": "Bag"}
      ]
    }
  ],
  "total_count": 4
}
```

On a site with an approval workflow for Stock Entry each row also has `workflow_state`.

**Field screen:** Material consumption list (`/p/:projectId/consumption`).

---

## get_material_consumption

`GET /api/method/buildsuite_core.api.material_consumption.get_material_consumption`

One entry with its items.

**Who:** whoever may read the entry.

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "MAT-STE-2026-00019",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "posting_date": "2026-12-14",
  "set_posting_time": 1,
  "purpose": "Material Issue",
  "stock_entry_type": "Material Issue",
  "from_warehouse": "Riverside Towers - Block B Store - HB",
  "company": "Harbour Build Ltd",
  "workflow_state": null,
  "owner": "ada.obi@example.com",
  "owner_name": "Ada Obi",
  "docstatus": 0,
  "amended_from": null,
  "cost_code_type": "Item",
  "cost_code_group": "B",
  "cost_code_item": "B.01",
  "cost_code_label": "B.01 · Concrete",
  "items": [
    {
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "qty": 12.0,
      "uom": "Bag",
      "whole_number": true
    }
  ]
}
```

The reply may also carry extra keys for custom fields (it includes the raw
`custom_cost_code_*` fields too).

**Errors:** `MAT-STE-2026-00007 is not a Material Issue.` (417); 404; 403.

**Field screen:** Material consumption record view (`/p/:projectId/consumption/:recordId`).

---

## save_material_consumption

`POST /api/method/buildsuite_core.api.material_consumption.save_material_consumption` (POST only)

Create or update a **draft** Material Issue. Saving never submits it.

**Who:** whoever may create (new) or write (edit) a Stock Entry with the Material Issue purpose.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | no | With a name, that draft is updated. |
| `project` | string | yes | The store is the project's. |
| `items` | JSON string | yes | `[{"item_code": "CEM-OPC-50", "qty": 12}]`. Only `item_code` and `qty` are read; the unit is the item's. Every qty must be above 0. |
| `cost_code` | JSON string | no | `{"type": "group" or "item", "group_code", "item_code", "label"}`, or leave out / `null` for none. |
| `posting_date` | string | no | `YYYY-MM-DD`, today or earlier. Without it the entry posts on the day it is submitted. |
| `custom_fields` | JSON string | no | Custom fields of an installed app; Field sends `"{}"`. |

Example body:

```json
{
  "project": "PROJ-0042",
  "posting_date": "2026-12-14",
  "cost_code": "{\"type\": \"item\", \"group_code\": \"B\", \"item_code\": \"B.01\", \"label\": \"B.01 · Concrete\"}",
  "items": "[{\"item_code\": \"CEM-OPC-50\", \"qty\": 12}]",
  "custom_fields": "{}"
}
```

**Reply:** the entry, as [get_material_consumption](#get_material_consumption).

**Side effects:** creates or updates a draft. The company comes from the project; the cost
goes to the site consumption account.

**Errors (417 unless noted):**

| Message |
|---------|
| `Project is required.` / `Add at least one item.` / `Every item needs a quantity above zero.` |
| `This project has no store, so nothing can be issued from it.` |
| `Consumption MAT-STE-2026-00019 no longer exists.` / `Only a draft can be edited.` |
| `Invalid posting date.` / `Posting Date cannot be future date` |
| ERPNext's whole-number check for a fractional quantity in a whole-number unit. |
| 403 `PermissionError`: no permission for this purpose. |

Submitting (record action `submit`) is refused by ERPNext when the store holds too little, or
the posting date is in a frozen period.

**Field screen:** Material consumption form, "Save draft".
