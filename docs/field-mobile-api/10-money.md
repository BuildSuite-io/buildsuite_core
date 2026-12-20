# Petty cash and expenses

[Back to the index](README.md)

Money follows the person, not the site: these screens are not per project.

- **Petty cash:** a person asks for a float (**Petty Cash Request**, status `Requested`);
  finance pays it (**Disbursed**: a Journal Entry from a bank or cash account to the Petty Cash
  account, stamped with the holder, for the amount actually paid, which may differ from the
  amount requested). The request is not a submittable document; its `status`
  says where it is: `Requested`, `Disbursed` or `Cancelled`.
- **Expenses:** the holder spends from the float and logs an **Expense Entry** as a draft
  ("awaiting verification"); finance verifies it (submits it, which posts the Journal Entry).

Only an **Employee** holds petty cash: the signed-in user must be linked to an active Employee
(`get_petty_cash.employee`, `get_expenses.employee`). The holder is the record's `owner` (the
beneficiary); someone who raises a record for another person is kept as `raised_by`.

Who typically: everyone with a persona raises their own requests and expenses (QS: expenses
only); Accountant, Director and Administrator see everyone's, pay petty cash and verify
expenses. Amounts in `field_money.*` replies are **formatted strings** in the company currency.

Edit, Cancel (withdraw), Delete and Verify go through the
[record action bar](13-record-actions.md) (`doctype` = `Petty Cash Request` or
`Expense Entry`). Paying goes through [disburse](#disburse).

---

## get_petty_cash

`GET /api/method/buildsuite_core.api.field_money.get_petty_cash`

My petty cash: the balance in hand (the home's Money figure), what I received and spent.

**Who:** whoever reads Petty Cash Requests; 403 `Not permitted to read Petty Cash Request.`
otherwise.

**Parameters:** none.

**Reply:**

```json
{
  "employee": "HR-EMP-00031",
  "holder": "Ada Obi",
  "can_request": true,
  "currency": "USD",
  "balance": "$ 1,250.00",
  "received": "$ 5,000.00",
  "spent": "$ 3,750.00",
  "has_ledger": true
}
```

| Key | Meaning |
|-----|---------|
| `employee` | The person's Employee, or `null` (then they cannot hold petty cash). |
| `can_request` | Has an Employee and may create requests. |
| `has_ledger` | Anything was received or spent. |

**Field screen:** Petty cash (`/money/petty-cash`).

---

## list_petty_cash_requests

`GET /api/method/buildsuite_core.api.field_money.list_petty_cash_requests`

My petty cash requests (I am the requester), newest first.

**Who:** whoever reads Petty Cash Requests.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the reason or the ID. |
| `status` | string | no | all | `Requested`, `Disbursed` or `Cancelled`. |

**Reply:**

```json
{
  "rows": [
    {
      "name": "PCR-2026-00027",
      "amount": "$ 500.00",
      "paid_amount": "$ 300.00",
      "purpose": "Diesel for the site generator",
      "status": "Disbursed",
      "request_date": "2026-12-10",
      "paid_on": "2026-12-11"
    }
  ],
  "has_more": false,
  "total": 6
}
```

`amount`: the amount requested.
`paid_amount`: the amount actually paid, which can differ from the amount requested; `null` until
the request is Disbursed. Show this one for a paid request.
`paid_on`: the day the cash was paid, only when Disbursed.

---

## get_petty_cash_request

`GET /api/method/buildsuite_core.api.field_money.get_petty_cash_request`

One request in full, for its record screen.

**Who:** whoever may read the request (their own, or finance).

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "PCR-2026-00028",
  "project": null,
  "project_name": null,
  "requested_by": "ada.obi@example.com",
  "request_date": "2026-12-14",
  "amount": "$ 300.00",
  "amount_value": 300.0,
  "paid_amount": 0.0,
  "amount_change_reason": null,
  "purpose": "Tie wire and nails",
  "status": "Requested",
  "is_direct": false,
  "company": "Harbour Build Ltd",
  "paid_from": null,
  "disbursed_by": null,
  "disbursed_by_name": null,
  "disbursed_on": null,
  "disbursement_date": null,
  "paid_on": null,
  "journal_entry": null,
  "can_disburse": false,
  "is_mine": true,
  "owner": "ada.obi@example.com",
  "raised_by_name": "Ada Obi",
  "raised_for_me": false,
  "holder": "Ada Obi",
  "activity": [
    {"by": "grace.eze@example.com", "at": "2026-12-14 11:02:10.441201", "text": "Sent back: add the receipt for last week first."}
  ],
  "sent_back": {"reason": "add the receipt for last week first.", "by_name": "Grace Eze", "on": "2026-12-14"},
  "attachments": [
    {"file_name": "quote.jpg", "file_url": "/private/files/quote.jpg"}
  ]
}
```

| Key | Meaning |
|-----|---------|
| `amount`, `amount_value` | The amount requested: formatted, and as a number. |
| `paid_amount` | The amount actually paid, as a **number** (not formatted). `0` until the request is disbursed. A request disbursed before this field existed also has `0`: it was paid the amount requested. |
| `amount_change_reason` | Why the amount paid differs from the amount requested, or `null` when it does not. |
| `can_disburse` | The person may pay petty cash (Accountant, Director, Administrator). With `status` `Requested`, offer **Pay**. |
| `raised_for_me` | Someone else entered it for me. |
| `sent_back` | The latest "sent back" reason, or `null`. |
| `activity` | Comments on the request, oldest first. |
| `is_direct` | A float issued by finance without a request. |

**Field screen:** Petty cash record (`/money/petty-cash/:recordId`).

---

## save_request

`POST /api/method/buildsuite_core.api.petty_cash.save_request` (POST only)

Create a petty cash request, or edit one still `Requested`. The desktop's endpoint.

**Who:** a new request needs Petty Cash Request create; an edit needs write on it (own requests
for the site roles). The requester must be linked to an active Employee.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `payload` | JSON string | yes | Below. |

The `payload` object:

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `name` | string | no | With an existing name, that request is edited. |
| `amount` | number | yes | |
| `purpose` | string | yes | The reason. |
| `project` | string | no | Field does not ask for one; on an edit it sends the saved value back. |
| `request_date` | string | no | `YYYY-MM-DD`; default today. On an edit Field sends the saved value back. |
| `requested_by` | string | no | Only finance may raise for someone else; ignored for others. |

Every field sent is set, so on an edit send back the fields the form does not show.

Example body: `{"payload": "{\"amount\": 300, \"purpose\": \"Tie wire and nails\"}"}`

**Reply:** the request in the desktop's shape: the [get_petty_cash_request](#get_petty_cash_request)
keys without `amount_value`, `paid_on`, `holder`, `disbursed_by_name`, `sent_back` and
`attachments`, and with `amount` as a number.

**Errors (417 unless noted):** `Only a Requested petty cash request can be edited.`,
`Only employees can request petty cash — no active Employee is linked to ada.obi@example.com.`;
403 without permission.

**Field screen:** Petty cash, "Request" form.

---

## Paying a request (finance)

The Pay sheet (on a request's record screen, and on a petty cash item in [Review](12-review.md))
calls three endpoints.

### get_request

`GET /api/method/buildsuite_core.api.petty_cash.get_request`

The request in the desktop's shape (as `save_request` replies), with `company` and `amount` as
a number. Parameters: `name`. Who: whoever may read the request.

### list_cash_bank_accounts

`GET /api/method/buildsuite_core.api.petty_cash.list_cash_bank_accounts`

The accounts the cash may be paid from: the company's Bank and Cash ledger accounts, except the
Petty Cash account itself.

**Parameters:** `company` (string, optional; default the default company). Field sends the
request's `company`.

**Reply:**

```json
[
  {"name": "Main Bank - HB", "account_type": "Bank"},
  {"name": "Cash - HB", "account_type": "Cash"}
]
```

When there is only one, Field picks it.

### disburse

`POST /api/method/buildsuite_core.api.petty_cash.disburse` (POST only)

Pay out a request: posts a Journal Entry (debit Petty Cash, credit the chosen account) for the
amount paid, on the day the cash was paid, and the request becomes `Disbursed`.

**Who:** whoever may read the request **and** holds a disburse role (Accountant, Director,
Administrator, System Manager); else 403 `You are not authorised to disburse petty cash.`

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `name` | string | yes | The request. |
| `paid_from` | string | yes | An account from `list_cash_bank_accounts`. |
| `disbursement_date` | string | no | `YYYY-MM-DD`, the day the cash was paid; default today. Not in the future, not before the request date. |
| `reference` | string | no | A cheque or transfer number (up to 140 characters); kept as the Journal Entry's reference. |
| `paid_amount` | number | no | The amount actually paid, above 0. Default: the amount requested. It may be less or more than the amount requested. |
| `amount_change_reason` | string | when `paid_amount` differs | Why a different amount was paid (up to 1000 characters kept). Required when `paid_amount` is not the amount requested; ignored otherwise. |

**Reply:** the request in the desktop's shape, now `"status": "Disbursed"`, with `paid_from`,
`paid_amount`, `disbursed_by`, `disbursed_on`, `disbursement_date` and `journal_entry` set, and
`amount_change_reason` when the amount differs.

**Errors (417 unless noted):**

| Message |
|---------|
| `Only a Requested petty cash request can be disbursed (this is Disbursed).` |
| `Select the cash/bank account to pay from.` / `Pick a valid ledger account.` / `Pay from a Bank or Cash account.` |
| `Amount paid must be greater than zero.` |
| `Give a reason for paying a different amount than the $ 300.00 requested.` |
| `Account Cash - XY does not belong to company Harbour Build Ltd.` |
| `Pay from a bank/cash source, not the Petty Cash account itself.` |
| `The date the cash was paid cannot be in the future.` / `The cash cannot be paid before it was requested, on 12-12-2026.` |
| `Disbursement amount must be greater than zero.` |

**Field screen:** "Pay" on a Requested petty cash record, or on a petty cash review item.

---

## get_expenses

`GET /api/method/buildsuite_core.api.field_money.get_expenses`

What the Expenses screen needs first: who logs (the holder), whether they may, and a default
project.

**Who:** whoever reads Expense Entries; 403 otherwise.

**Parameters:** none.

**Reply:**

```json
{
  "employee": "HR-EMP-00031",
  "holder": "Ada Obi",
  "can_log": true,
  "currency": "USD",
  "default_project": {"name": "PROJ-0042", "project_name": "Riverside Towers - Block B", "company": "Harbour Build Ltd"}
}
```

- `can_log`: has an Employee and may create expenses.
- `default_project`: the person's project when they see exactly one active project, else `null`
  (they pick one with [search_projects](#search_projects)).

**Field screen:** Expenses (`/money/expenses`).

---

## list_my_expenses

`GET /api/method/buildsuite_core.api.field_money.list_my_expenses`

My expenses (I am the owner, the beneficiary), newest first.

**Parameters:**

| Name | Type | Required | Default | Notes |
|------|------|----------|---------|-------|
| `start` | int | no | 0 | |
| `page_length` | int | no | 20 | |
| `search` | string | no | | Matches the ID, the project (ID or name) or a line's description. |
| `status` | string | no | all | `Draft` (awaiting verification), `Submitted` (verified) or `Cancelled`. |

**Reply:**

```json
{
  "rows": [
    {
      "name": "EE-26-00041",
      "amount": "$ 85.00",
      "description": "Lunch for the pour crew",
      "date": "2026-12-14",
      "project": "PROJ-0042",
      "project_name": "Riverside Towers - Block B",
      "status": "Draft",
      "sent_back": false
    }
  ],
  "has_more": false,
  "total": 9
}
```

`description` is the first line's description. `sent_back`: a draft sent back by finance and
not edited since.

---

## get_my_expense

`GET /api/method/buildsuite_core.api.field_money.get_my_expense`

One expense in full: lines, receipts, state and the sent-back reason.

**Who:** whoever may read the expense.

**Parameters:** `name` (string, required).

**Reply:**

```json
{
  "name": "EE-26-00041",
  "date": "2026-12-14",
  "company": "Harbour Build Ltd",
  "project": "PROJ-0042",
  "project_name": "Riverside Towers - Block B",
  "employee": "HR-EMP-00031",
  "employee_name": "Ada Obi",
  "payment_account": "Petty Cash - HB",
  "paid_from": "Petty Cash",
  "total_amount": 85.0,
  "total": "$ 85.00",
  "docstatus": 0,
  "status": "Draft",
  "journal_entry": null,
  "description": "Amount of 85.0 for Staff Welfare - HB ...",
  "owner": "ada.obi@example.com",
  "raised_by_name": "Ada Obi",
  "raised_for_me": false,
  "sent_back": null,
  "attachments": [
    {"name": "b7c8d9e0f1", "file_name": "receipt.jpg", "file_url": "/private/files/receipt.jpg", "is_private": 1, "can_remove": true}
  ],
  "rows": [
    {
      "expense_account": "Staff Welfare - HB",
      "cost_code": null,
      "description": "Lunch for the pour crew",
      "amount": "$ 85.00",
      "amount_value": 85.0,
      "attachment": null,
      "project": "PROJ-0042"
    }
  ]
}
```

- `paid_from`: `Petty Cash` or `Company`.
- `description` (header) is built by the server; show the lines' descriptions.
- `attachments`: the receipts. A receipt stored the old way (a URL on a line, no File record)
  has `name: null` and cannot be removed. `can_remove`: see
  [remove_file](09-documents.md#remove_file) (the person added it or may change the expense,
  while it is a draft).
- `sent_back`: `{reason, by_name, on}` for a draft sent back, else `null`.

**Field screen:** Expense record (`/money/expenses/:recordId`).

---

## search_projects

`GET /api/method/buildsuite_core.api.field_money.search_projects`

The active projects an expense can be filed against (those the person sees), A to Z, each with
its company (whose expense accounts the form offers).

**Parameters:** `search` (name, ID or customer), `start`, `page_length`.

**Reply:**

```json
{
  "rows": [
    {"name": "PROJ-0042", "project_name": "Riverside Towers - Block B", "customer": "Harbour Homes Ltd", "company": "Harbour Build Ltd"}
  ],
  "has_more": false,
  "total": 4
}
```

Empty without Project read.

---

## list_expense_accounts

`GET /api/method/buildsuite_core.api.expense_entry.list_expense_accounts`

The company's expense (P&L) ledger accounts, for a line's account.

**Who:** any signed-in user.

**Parameters:** `company` (string, required): the project's company.

**Reply:** `[{"name": "Staff Welfare - HB"}, {"name": "Site Consumables - HB"}]`

---

## save_expense

`POST /api/method/buildsuite_core.api.expense_entry.save_expense` (POST only)

Create or edit a **draft** Expense Entry. The desktop's endpoint.

**Who:** anyone with a linked active Employee logs against their own float. An edit needs write
on the expense (the owner, while a draft, or finance). Paying from a company account and logging
for another holder are finance only.

**Parameters:** `payload` (JSON string, required):

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `name` | string | no | With an existing name, that draft is edited (its lines are replaced). |
| `project` | string | yes | Its company is the expense's company. |
| `date` | string | no | `YYYY-MM-DD`; default today. |
| `paid_from` | string | no | `"petty"` (default: the holder's float) or `"company"` (finance only, with `company_account`). |
| `company_account` | string | with `company` | A Bank or Cash account of the company. |
| `employee` | string | no | The holder; finance only. Others are always their own Employee. |
| `rows` | array | yes | At least one line. |

Each line: `expense_account` (required), `amount` (number, above 0), `description`,
`cost_code` (object or `null`, as in [material requests](06-material-requests.md#get_project_cost_codes)),
`project` (default the expense's project), `attachment` (a file URL; legacy, Field does not use
it for new receipts).

Field's form edits one line; on an edit it sends the other lines back unchanged, and `name`,
`date`, `employee`, `paid_from` and `company_account` as saved (every field sent is set).

Example body:

```json
{
  "payload": "{\"project\": \"PROJ-0042\", \"paid_from\": \"petty\", \"rows\": [{\"expense_account\": \"Staff Welfare - HB\", \"amount\": 85, \"description\": \"Lunch for the pour crew\"}]}"
}
```

**Reply:** `{"name": "EE-26-00041"}`

Then upload each receipt photo with [`upload_file`](01-auth-and-conventions.md#upload):
`doctype` = `Expense Entry`, `docname` = the name.

**Errors (417 unless noted):**

| Message |
|---------|
| `A project is required.` / `Add at least one expense line.` |
| `No active Employee is linked to your user account.` |
| `Choose the company Bank/Cash account to pay from.` / `The selected account does not belong to Harbour Build Ltd.` (paid from the company) |
| `Petty Cash account not found for Harbour Build Ltd.` |
| `Only a draft expense entry can be edited.` |
| `Row #1: Amount must be greater than zero.` / `Row #1: Both Expense Account and Payment Account are required.` |
| `Site roles may only record Petty Cash expenses.` / `Site roles may only record expenses against themselves as the holder.` |
| 403 `Only finance can pay an expense from a company account — use petty cash.` |

**Field screen:** Expenses, "Log expense" form.

## Verifying an expense

Finance verifies a draft with the [record action bar](13-record-actions.md): `action` =
`submit` on `Expense Entry` (the bar labels it "Verify"). It posts the Journal Entry. Cancelling
a verified expense is `action` = `cancel`. Both are finance only. Finance can also verify or
send back from [Review](12-review.md) (kind `expense`).
