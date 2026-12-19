# Review

[Back to the index](README.md)

The decisions waiting on the signed-in person, in one inbox. Seven kinds come with BuildSuite
Core:

| `kind` | Record | Who decides (as in the full app) | Decisions |
|--------|--------|----------------------------------|-----------|
| `mr` | Material Request | The workflow's transitions open to the person from "Pending Approval" (role, project team, self-approval rules) | Approve / Send back (the workflow's Reject) |
| `stage` | Stage Planning | Same, for the stage plan workflow | Approve / Send back |
| `sco` | Scope Change Order | Director, PM, Administrator | Approve / Reject |
| `boq` | BOQ (estimate) | Director, PM, Administrator | Approve / Send back |
| `mb` | Measurement Book | Write permission on it | Certify / Send back |
| `expense` | Expense Entry | Accountant, Director, Administrator | Verify / Send back |
| `petty` | Petty Cash Request | Accountant, Director, Administrator | Pay (see [disburse](10-money.md#disburse)) |

An installed app may add its own kinds (for example a Pro feature's approvals). Each has its own
`kind` key and record type, follows that record type's approval workflow, and is decided the
same way: Approve and Send back are the workflow's actions open to the person. Its items have
the usual keys; `title` is the record's title, `sub` its workflow state, and `route` its
desktop route. Do not hard-code the list of kinds: read them from the replies (`kinds` in
`get_review_queue`, `review.kinds` in [get_home](02-home.md#get_home)) and treat an unknown
`kind` like a workflow kind.

"Send back" always needs a reason: it is kept as a comment on the record ("Sent back: ...") and
becomes a to-do for whoever raised it. Material requests then go to Rejected, estimates back to
Draft; measurement books and expenses stay out of Review until edited again.

---

## get_review_queue

`GET /api/method/buildsuite_core.api.review.get_review_queue`

The inbox. Field always asks for `scope=mine` with paging.

**Who:** any signed-in user; each item is gated per kind as above.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `scope` | string | no | `mine` | `mine` (waiting on me), `others` (I raised, waiting on someone), `done` (I decided today). |
| `kind` | string | no | all | One of the kinds above, or an app's kind. An unknown kind: 417 `Unknown kind xyz`. |
| `search` | string | no | | Matches the title, ID or project name. |
| `order` | string | no | `urgent` | `urgent` (urgent first, then newest) or `oldest` (waited longest first). |
| `start` | int | no | 0 | Used only with `page_length`. |
| `page_length` | int | no | none | Send it (Field sends 20): without it the reply holds the first 50 only. |

**Reply:**

```json
{
  "scope": "mine",
  "items": [
    {
      "key": "mr:MAT-MR-2026-00031",
      "kind": "mr",
      "kind_label": "Material request",
      "doctype": "Material Request",
      "name": "MAT-MR-2026-00031",
      "title": "OPC Cement 42.5R (50 kg) and Rebar 12 mm",
      "sub": "$ 3,150.00 · 2 lines · Pending Approval",
      "project": "PROJ-0042",
      "project_name": "Riverside Towers - Block B",
      "from_user": "ada.obi@example.com",
      "from_name": "Ada Obi",
      "at": "2026-12-14 08:31:52.118023",
      "urgent": true,
      "state": "Pending Approval",
      "checks": [
        {"ok": false, "text": "20 Bag of OPC Cement 42.5R (50 kg) is already at site"},
        {"ok": true, "text": "Every line carries a cost code"}
      ],
      "to_decide": 1,
      "clean": false,
      "actions": {
        "approve": "Approve",
        "send_back": "Send back",
        "approve_action": "Approve",
        "send_back_action": "Reject",
        "reason_required": true,
        "finish_in_core": false,
        "pay": null
      },
      "route": "/procurement/material-requests/MAT-MR-2026-00031",
      "lines": [
        {
          "item_code": "CEM-OPC-50",
          "item_name": "OPC Cement 42.5R (50 kg)",
          "qty": 30.0,
          "uom": "Bag",
          "rate": 45.0,
          "amount": 1350.0,
          "amount_text": "$ 1,350.00",
          "at_site": 20.0,
          "cost_code": "B.01 · Concrete"
        }
      ]
    }
  ],
  "total": 3,
  "has_more": false,
  "kinds": [
    {"kind": "mr", "label": "Material requests", "count": 2},
    {"kind": "expense", "label": "Expenses", "count": 1}
  ],
  "counts": {"mine": 3}
}
```

| Key | Meaning |
|-----|---------|
| `items[].title`, `sub` | Ready-made, translated card text. |
| `urgent` | A material request needed within 2 days. |
| `checks` | The automatic review checks (only for `scope=mine`): `ok: false` is something to look at. `to_decide` counts them; `clean` is true when there are none. |
| `actions` | What the person may do: `approve` / `send_back` are button labels (or `null`); `pay` is "Pay" on a petty cash item for whoever may pay it (else `null`); `finish_in_core` means "finish in the full app". |
| `route` | The record's route in the **desktop** app (`https://<site>/core` + route); a mobile app can offer it as "Open in the full app". An app's kind without a route of its own uses the generic record view, `/records/<doctype>/<name>`. |
| `lines` | Material requests only: lines with what is already at site. |
| `kinds` | Counts per kind in this scope (before `kind` filtering), for filter chips. |

**Field screen:** Review (`/review`).

---

## get_review_item

`GET /api/method/buildsuite_core.api.review.get_review_item`

One item with its checks, as a queue item plus `waiting`.

**Who:** whoever may read the record.

**Parameters:** `kind` (required), `name` (required).

**Reply:** an item as above, plus `"waiting": true`. When the record no longer waits (decided by
someone else), `waiting` is `false` and every action is `null`: say so instead of showing the
buttons.

**Errors:** `Unknown kind xyz` (417); 404; 403.

**Field screen:** Review item (`/review/:kind/:id`).

---

## decide

`POST /api/method/buildsuite_core.api.review.decide` (POST only)

Approve (certify, verify) or send back one item, through the kind's own endpoint, which enforces
who may.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `kind` | string | yes | |
| `name` | string | yes | |
| `decision` | string | yes | `approve` or `send_back`. |
| `reason` | string | for `send_back` | Required (non-empty) to send back. |

**Reply:**

```json
{"ok": true, "message": "Sent MAT-MR-2026-00031 back with your note."}
```

`message` is translated: "Approved X.", "Certified X.", "Verified X." or "Sent X back with your
note."

**Side effects:** the record's workflow action or approval runs (a material request is
submitted on Approve); a send-back adds the comment and the requester's to-do.

**Errors:**

| Status | Message |
|--------|---------|
| 403 | `You cannot approve this material request.` / `You cannot send this expense back.` |
| 417 | `Say why you are sending it back.`; `Unknown decision ...`; the kind's own checks. |

A petty cash item is not decided here: offer **Pay** when `actions.pay` is set, and pay it with
[disburse](10-money.md#paying-a-request-finance).
