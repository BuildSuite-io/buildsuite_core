# Deliveries

[Back to the index](README.md)

Material arrives on site against a **Purchase Order**. The site team counts what arrived and
confirms it: a **Purchase Receipt** is created as a draft, photos of the delivery note are
attached, and then it is posted (submitted), which moves the stock into the project's store.
Something that arrived with no order is captured as an "unmatched" draft receipt for the
office.

Who typically: whoever reads purchase orders sees the list (Site Engineer, Foreman, PM,
Director, Procurement, Store Keeper, Accountant). Confirming needs Purchase Receipt **create**
(Site Engineer, Foreman, Store Keeper, Procurement, Administrator; the PM only reads receipts);
posting needs **submit** on it.

---

## get_deliveries

`GET /api/method/buildsuite_core.api.field_deliveries.get_deliveries`

A page of the project's open purchase orders: submitted, less than 100% received, and not On
Hold, Closed, Completed or Cancelled. The same rule as the project home's Deliveries tile.

Order: orders with an expected date first (latest first, or soonest first), then orders with no
expected date (newest order first).

**Who:** whoever may read the project. Without Purchase Order read the list is empty.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `project` | string | yes | | |
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the order ID, supplier ID or supplier name. |
| `status_filter` | string | no | `""` (all) | `overdue` (expected before today), `week` (expected today to 6 days ahead), `partly` (partly received). Orders without an expected date are never overdue or due this week. |
| `sort` | string | no | `latest` | `latest` or `soonest` (expected date). |

**Reply:**

```json
{
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "rows": [
    {
      "name": "PUR-ORD-2026-00045",
      "supplier": "SUP-0019",
      "supplier_name": "Northgate Building Supplies",
      "schedule_date": "2026-12-15",
      "per_received": 40.0,
      "status": "To Receive and Bill",
      "item_count": 3,
      "first_item": "OPC Cement 42.5R (50 kg)"
    }
  ],
  "has_more": false,
  "total": 3
}
```

**Errors:** 404 / 403 on the project.

**Field screen:** Deliveries (`/p/:projectId/deliveries`).

---

## get_delivery

`GET /api/method/buildsuite_core.api.field_deliveries.get_delivery`

One order to confirm: who delivers, when it is expected, its status and each line's ordered,
received, still-to-come and still-receivable quantity. Delivery facts only, no prices.

**Who:** whoever may read the order and its project.

**Parameters:** `purchase_order` (string, required).

**Reply:**

```json
{
  "name": "PUR-ORD-2026-00045",
  "supplier": "SUP-0019",
  "supplier_name": "Northgate Building Supplies",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "schedule_date": "2026-12-15",
  "status": "To Receive and Bill",
  "per_received": 40.0,
  "blocked": false,
  "items": [
    {
      "name": "4lc6tboonl",
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "uom": "Bag",
      "qty": 100.0,
      "received_qty": 40.0,
      "whole_number": true,
      "remaining": 60.0,
      "receivable": 65.0
    }
  ]
}
```

| Key | Meaning |
|-----|---------|
| `blocked` | The order is On Hold or Closed: nothing can be received. |
| `items[].name` | The order line's ID: send it back as `purchase_order_item`. |
| `remaining` | Ordered minus received (never below 0). |
| `receivable` | The most that may still be received now: what is still to come plus the over-receipt allowance. `null` = no limit; `0` = the line is fully received. |

`items[].whole_number`: the line's unit takes whole numbers only (received quantities must be integers).

### The over-receipt rule

A line may receive at most `qty × (100 + allowance) / 100 − received_qty`, where the allowance
(percent) is the Item's own "Over Receipt/Delivery Allowance", else Stock Settings'. This is
ERPNext's own rule, so it limits only a stock item ordered with a quantity: a non-stock item, or
a line with no ordered quantity, has no limit (`receivable: null`). A person who holds the role
Stock Settings names in "Role Allowed to Over Deliver/Receive" has no limit either. A line
already fully received cannot be received again (`receivable: 0`; ERPNext leaves it out of a new
receipt).

**Errors (417 unless noted):** `PUR-ORD-2026-00045 is not an order awaiting delivery.` (not
submitted); 403 `Not permitted to receive against PUR-ORD-2026-00045` (no read on its project);
404; 403.

**Field screen:** Confirm delivery (`/p/:projectId/deliveries/:poId`).

---

## confirm_delivery

`POST /api/method/buildsuite_core.api.field_deliveries.confirm_delivery` (POST only)

Create a **draft** Purchase Receipt against the order with the quantities received, built the
same way as the desktop's receipt (ERPNext's order-to-receipt mapping, then the received
quantities, the project's store as warehouse). Posting it is a separate call, so photos can be
attached first and a failed posting keeps the draft.

**Who:** whoever may create Purchase Receipts and read the order and its project.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `purchase_order` | string | yes | |
| `items` | JSON string (or JSON array) | yes | The lines received. |
| `posting_date` | string | no | `YYYY-MM-DD`; default today. Field does not send it. |

Each line in `items`:

| Field | Type | Notes |
|-------|------|-------|
| `purchase_order_item` | string | The order line's `name` from `get_delivery`. Matches the line. |
| `item_code` | string | Fallback match when `purchase_order_item` is missing. |
| `received_qty` | number | How many arrived. Lines left out or at 0 are not received. |

Example body:

```json
{
  "purchase_order": "PUR-ORD-2026-00045",
  "items": "[{\"item_code\": \"CEM-OPC-50\", \"received_qty\": 60, \"purchase_order_item\": \"4lc6tboonl\"}]"
}
```

**Reply:**

```json
{"name": "MAT-PRE-2026-00012", "purchase_order": "PUR-ORD-2026-00045", "project": "PROJ-0042"}
```

**Side effects:** creates a draft Purchase Receipt. No stock moves yet.

**Errors (417 unless noted):**

| Message |
|---------|
| `Enter at least one received quantity.` |
| `OPC Cement 42.5R (50 kg): 70 Bag is over the limit by 5. At most 65 more can be received against PUR-ORD-2026-00045. To allow over receipt, update "Over Receipt/Delivery Allowance" in Stock Settings or the Item.` (title "Limit Crossed"; the item name is in `<strong>`) |
| `PUR-ORD-2026-00045 is not an order awaiting delivery.` |
| 403 `PermissionError`: no Purchase Receipt create, or no read on the order or its project. |

Then:

1. Upload each photo with [`upload_file`](01-auth-and-conventions.md#upload): `doctype` =
   `Purchase Receipt`, `docname` = the receipt's `name`.
2. If the person may submit receipts (resource key `purchaseReceipt`, `x`), post it with
   `submit_purchase_receipt`. Otherwise it stays a draft for the store or office to post.

**Field screen:** Confirm delivery, "Confirm".

---

## submit_purchase_receipt

`POST /api/method/buildsuite_core.api.procurement_docs.submit_purchase_receipt` (POST only)

Post (submit) a draft Purchase Receipt: the stock moves into the store and the order's received
quantities update.

**Who:** whoever may submit the receipt. Refused when a site has an approval workflow for
Purchase Receipt (`Purchase Receipt is governed by a workflow — use a workflow action.`): then
use the [record action bar](13-record-actions.md).

**Parameters:** `name` (string, required).

**Reply:** the receipt, as the desktop reads it:

```json
{
  "name": "MAT-PRE-2026-00012",
  "supplier": "SUP-0019",
  "supplier_name": "Northgate Building Supplies",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "posting_date": "2026-12-14",
  "currency": "USD",
  "grand_total": 2700.0,
  "per_billed": 0.0,
  "docstatus": 1,
  "state": "Submitted",
  "status": "To Bill",
  "amended_from": null,
  "purchase_order": "PUR-ORD-2026-00045",
  "warehouse": "Riverside Towers - Block B Store - HB",
  "company": "Harbour Build Ltd",
  "items": [
    {
      "name": "r7t6y5u4i3",
      "item_code": "CEM-OPC-50",
      "item_name": "OPC Cement 42.5R (50 kg)",
      "uom": "Bag",
      "rate": 45.0,
      "received_qty": 60.0,
      "ordered_qty": 100.0,
      "amount": 2700.0,
      "warehouse": "Riverside Towers - Block B Store - HB",
      "purchase_order": "PUR-ORD-2026-00045",
      "purchase_order_item": "4lc6tboonl"
    }
  ],
  "actions": ["cancel"]
}
```

Field ignores the reply (it shows "Delivery confirmed"). Note the reply carries rates and
amounts, which the delivery screens otherwise do not show.

**Errors:** ERPNext's own posting checks (417), e.g. a closed accounting period; when posting
fails Field tells the person the receipt is saved as a draft.

---

## search_delivery_masters

`GET /api/method/buildsuite_core.api.field_deliveries.search_delivery_masters`

A typeahead for the unmatched-delivery form: suppliers or items matching what the person typed.
Not paged: at most 10 rows.

**Who:** whoever may select or read the doctype (as for a link field).

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `doctype` | string | yes | `Supplier` or `Item`. Anything else: 403 "Not allowed." Without select or read on it: 403 `Not permitted to read Supplier`. |
| `txt` | string | no | Matches the ID or name (supplier name / item name). Empty: the first 10 A to Z. |

Only enabled records; for items, not templates (items with variants).

**Reply:**

```json
{
  "rows": [
    {"value": "SUP-0019", "label": "Northgate Building Supplies"}
  ],
  "has_more": true
}
```

`has_more`: more matches exist; ask the person to keep typing.

For `doctype=Item`, each row also has `uom` (the item's stock unit) and `whole_number`:
`{"value": "CEM-OPC-50", "label": "OPC Cement 42.5R (50 kg)", "uom": "Bag", "whole_number": true}`.

**Field screen:** Unmatched delivery (`/p/:projectId/deliveries/new`), supplier and item pickers.

---

## capture_unmatched_delivery

`POST /api/method/buildsuite_core.api.field_deliveries.capture_unmatched_delivery` (POST only)

Something arrived on site with no purchase order: create a **draft** Purchase Receipt on the
project (company from the project, the project's store as warehouse), with a remark for the
office, who link or raise the paperwork and post it. Nothing is posted to stock from the phone.

**Who:** whoever may create Purchase Receipts and read the project.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `project` | string | yes | |
| `supplier` | string | yes | Supplier ID (from `search_delivery_masters`). |
| `items` | JSON string (or JSON array) | yes | `[{"item_code": "...", "qty": 12}]`; lines without an item or with qty <= 0 are dropped. At most 100 lines. |

**Reply:**

```json
{"name": "MAT-PRE-2026-00013", "items": 2}
```

**Side effects:** creates a draft Purchase Receipt with the remark "Delivered to <project>
without a purchase order; captured on site for the office to resolve." Then Field uploads the
photos to it (`doctype` = `Purchase Receipt`).

**Errors (417 unless noted):** `Pick who delivered it.`, `Add at least one item that arrived.`,
`A delivery can have at most 100 items.`; 403 without permission.

**Field screen:** Unmatched delivery, "Send to the office".
