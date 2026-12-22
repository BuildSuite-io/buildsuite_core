# Subcontractor Bills

A **Subcontractor Bill** (also called an RA bill, a running-account bill) claims payment for a
subcontractor's work. On submit it generates and submits a real ERPNext **Purchase Invoice**, which
does the accounting: the payable, taxes, TDS and retention. Payments are ordinary ERPNext Payment
Entries against that invoice.

Taxes are country-neutral. The bill picks any Purchase Taxes and Charges Template. Nothing is
GST-specific. A compliance app that hooks Purchase Invoice on the server (India Compliance, for
example) applies its rules to the generated invoice as usual.

Where it sits in the Subcontract module:

```text
Subcontractor (a Supplier) → Subcontractor Work Order (schedule of values) → Measurement Book
                                     │                                         (certified qty)
                                     └──────────────► Subcontractor Bill ──► Purchase Invoice ──► Payment Entry
```

A subcontractor is a **Supplier** whose supplier type is "Subcontractor". The bill's `subcontractor`
field links to Supplier directly, so there is no separate subcontractor record to convert.

## Two kinds of bill

| Kind | `is_direct` | Lines come from | Use it for |
| --- | --- | --- | --- |
| Work order bill | 0 | The work order's schedule of values and its certified Measurement Books | Progress claims on a submitted work order |
| Direct bill | 1 | Typed by the user: free-text scope + amount, optional cost code | One-off or lump-sum charges with no work order |

A work order bill can also be raised **from the manpower count**: on a man-day work order,
`api/subcontractor_manpower.create_bill_from_manpower` makes and certifies a Measurement Book from
the chosen days, then raises a draft bill from it (`source_measurement_book`, `manpower_from`,
`manpower_to` record where it came from).

## Using it (SPA)

Routes (`frontend/src/router/index.js`):

| Route | View |
| --- | --- |
| `/subcontractor-bills` | `SubcontractorBillsListView.vue`: workflow and payment status badges |
| `/subcontractor-bills/new` | `NewSubcontractorBillView.vue`: "From Work Order" or "Direct (no work order)" |
| `/subcontractor-bills/:id` | `SubcontractorBillDetailView.vue` |
| `/subcontractor-bills/:id/edit` | `NewSubcontractorBillView.vue` on a draft |

"Raise Bill" on a work order (`SubcontractorWorkOrderDetailView.vue`) opens
`/subcontractor-bills/new?work_order=<name>`.

**Work order mode.** Pick the work order. The screen loads `get_wo_bill_context`: the header, each
line's measured quantity to date, what earlier bills billed, what the work order's other drafts
already claim, and the next RA number. The lines are read-only.

**Direct mode.** Pick the subcontractor and project, then type lines (scope, amount, cost code).

**Detail page.** The page holds the bill, its loads and every write. The sections are components in
`frontend/src/components/subcontract/`:

- `BillSummaryStrip`, `BillLinesTable`, `BillNotices`, `BillAttachments` (with
  `composables/useBillAttachments.js`);
- `BillTaxesTable` (template picker, then editable tax rows), `BillBillingPanel` (TDS, discount,
  retention, advance recovery), `BillWaterfall` (the totals);
- `BillManpowerCheck`: man-days claimed against man-days the site recorded. It warns; the QS
  decides;
- after submit: `BillInvoiceReference` (the generated Purchase Invoice), `BillPaymentsTable`,
  `BillPaymentModal`, `BillAdvancesTable`, `BillLinkAdvanceModal`.

Actions come from the server (`_available_actions`): a draft can be edited, submitted or deleted; a
submitted bill can be paid (while something is outstanding) or cancelled; a cancelled bill can be
amended or deleted.

The Desk form (`subcontractor_bill.js`) works too, with a "Fetch lines" path through the
whitelisted `SubcontractorBill.fetch_lines` method.

## Data model

### Subcontractor Bill (submittable, module BuildSuite Core, naming `SB-.YYYY.-.#####`)

| Group | Fields |
| --- | --- |
| Header | `work_order` (optional), `is_direct`, `ra_no`, `subcontractor` (Link Supplier, required), `subcontractor_name`, `project` (required), `company`, `date`, `supplier_invoice_no`, `supplier_invoice_date`, `bill_type` (Normal / Final), `retention_percent`, `status` |
| Lines | `lines` → Subcontractor Bill Line |
| Taxes | `taxes_and_charges` (template), `tax_category`, `taxes` → Subcontractor Bill Tax |
| Adjustments | `apply_tds`, `tax_withholding_category`, `tds_rate`, `additional_discount_on` (Net Total / Grand Total), `additional_discount_percentage`, `discount_amount`, `advance_recovery`, `expense_account` |
| Totals (computed) | `gross`, `taxable_value`, `total_taxes`, `grand_total`, `tds_amount`, `retention_amount`, `invoice_value`, `net_payable` |
| Links | `purchase_invoice`, `amended_from`, `source_measurement_book`, `manpower_from`, `manpower_to` |

**Subcontractor Bill Line**: `scope`, `work_order_line`, cost code (`cost_code_type`,
`cost_code_group`, `cost_code_item`, `cost_code_label`), `uom`, `rate`, `measured_qty_to_date`,
`previous_qty`, `this_period_qty`, `this_period_amount`. Direct lines use the same table.

**Subcontractor Bill Tax**: `charge_type`, `account_head`, `description`, `rate`, `tax_amount`.

**Purchase Invoice custom field** `subcontractor_bill` (read-only, no copy), added by
`custom_property_list/custom_field.py`: the back-link from the generated invoice.

**BuildSuite Core Settings** `default_subcontractor_expense_account`: the default expense account,
used only when it belongs to the bill's company.

## How the bill is computed

`SubcontractorBill.validate` (`doctype/subcontractor_bill/subcontractor_bill.py`):

1. `_sync_from_work_order`: a work order bill takes its subcontractor, project and (when blank)
   retention % from the work order. `company` is always the **project's** company, never the work
   order's or the user's default.
2. A work order bill needs a **submitted** work order.
3. `_assign_ra_no`: work order bills number per work order; direct bills per subcontractor.
4. Default the expense account; check that the tax template, tax accounts and expense account belong
   to the bill's company.
5. `_resolve_tds_rate`: a preview rate from the Tax Withholding Category. The real TDS is computed
   by ERPNext on the invoice.
6. `_compute_totals`, the waterfall:

   ```text
   gross          = Σ line.this_period_amount        (work order line: qty × rate; direct line: qty 1 at the amount)
   taxable_value  = gross − discount on Net Total
   tax_amount     = taxable_value × rate / 100        (per tax row)
   grand_total    = taxable_value + Σ tax_amount
   invoice_value  = grand_total − discount on Grand Total
   tds_amount     = taxable_value × tds_rate / 100    (when apply_tds)
   retention      = taxable_value × retention_percent / 100
   net_payable    = invoice_value − tds − retention − advance_recovery   (never below 0)
   ```

7. `status` follows docstatus (Draft / Submitted / Cancelled).

### This period's quantity (work order bills)

`fetch_lines` rebuilds the lines from the work order's schedule of values:

```text
this_period_qty = max(0, measured to date − billed by submitted bills − claimed by older drafts)
```

- Measured to date: `api/subcontract.get_wo_measurements()["measured_by_line"]` (certified
  Measurement Books).
- Billed: `previously_billed_by_line(work_order)`.
- Older drafts: `claimed_in_other_drafts(work_order)`. The older draft keeps its claim, a newer one
  gets what is left.

`save_bill` always re-derives work order lines on the server; it never trusts the client's lines.

On submit, `_validate_not_billed_twice` locks the work order row and checks each line again against
the current figures, so two bills submitted at once can't both claim the same work.

## Submit: the Purchase Invoice

`before_submit` needs at least one line, a gross above zero and a subcontractor. `on_submit` calls
`utils/subcontract_billing.generate_purchase_invoice(bill)`:

- **Idempotent**: returns the linked invoice when there already is one.
- **Atomic**: any failure raises and the bill's submit rolls back. A submitted bill always has an
  invoice.
- **Supplier**: the bill's subcontractor (a Supplier).
- **Item**: every line maps to one non-stock service item, "Subcontractor Work" (item group
  "Subcontract", on a fraction-allowing unit "Subcontract Unit"), created on first use. The line's
  scope is the invoice line's description.
- **Accounts** (`resolve_accounts`, created per company when missing): "Subcontractor Charges"
  (expense, under Direct Expenses), "Retention Payable" (current liability), "Supplier Advance"
  (current asset). Retention and advance have no account type, so ERPNext does not demand a party on
  them. The expense account is the bill's own, else the settings default, else Subcontractor Charges.
- **Taxes**: the bill's tax rows are copied (Add). Retention is an Actual **Deduct** row to Retention
  Payable on a Normal bill. A **Final** bill instead **adds back** the retention held by earlier
  submitted bills (`retention_held_before`). Advance recovery is a Deduct row to Supplier Advance.
- **Discount**: the invoice's own `apply_discount_on` and amount or percentage.
- **TDS**: `apply_tds` and the category are set on the invoice; ERPNext computes the amount.
- `bill_no` / `bill_date` are the subcontractor's invoice number and date, else the bill's name and
  date.
- When the site has turned on the Purchase Invoice workflow, the invoice is stamped with its
  submitted state, since the approval happened on the bill.

## Payment, advances, cancel and amend

Payment state is read **through the invoice** (`_payment_summary`): invoiced, paid, outstanding, and
Unpaid / Partly Paid / Paid. The bill stores none of it.

| Endpoint (`api/subcontractor_bill.py`) | What it does |
| --- | --- |
| `make_payment_entry` | A draft Payment Entry against the invoice, opened in the Desk to review and submit |
| `record_payment` | Creates and submits a Payment Entry (used by tests and the API) |
| `list_payments` | Cash payments allocated to the invoice (advances listed separately) |
| `available_advances`, `link_advance`, `unlink_advance` | Adjust an on-account advance paid to the subcontractor against the bill's invoice (reuses `api/supplier_bill`) |
| `list_pay_accounts`, `list_payment_modes` | Pickers for the payment modal |

**Cancel**: blocked while submitted Payment Entries reference the invoice. Otherwise the invoice is
cancelled with the bill.

**Amend** (`amend_bill`): only a cancelled bill. It makes a fresh draft linked by `amended_from`; a
new invoice is generated when it is submitted.

## API

All in `buildsuite_core/api/subcontractor_bill.py`. Frontend wrappers: `data/subcontractApi.js`.

| Endpoint | Purpose |
| --- | --- |
| `get_bill`, `list_bills` | Read one bill (with payment, actions, linked advances) / the list. The list follows `company_scope()` |
| `get_wo_bill_context` | Everything the work order bill screen needs |
| `list_tax_templates`, `get_tax_template_rows`, `list_withholding_categories` | Tax pickers, read from the site's own templates |
| `save_bill` | Create or update a draft, both modes; also applies an installed app's allow-listed Custom Fields |
| `submit_bill`, `cancel_bill`, `delete_bill`, `amend_bill` | Lifecycle |
| Payment and advance endpoints | See above |

`submit_bill` and `cancel_bill` refuse when an active workflow governs Subcontractor Bill
(`_guard_workflow`); use the workflow action instead. BuildSuite seeds an **inactive** approval
workflow for the bill (`default_workflows.py`: QS, PM, Accountant and the admins). A site turns it
on in the Workflow list. The workflow's submit transition still runs `on_submit`.

## Permissions

Role matrix (`permissions/setup.py`, `SUBCONTRACT_BILL_ROLE_PERMS`):

| Role | Rights |
| --- | --- |
| Procurement Officer, PM | Create, read, write (they prepare bills; the QS submits) |
| QS, BuildSuite Administrator, Accountant | Full, with submit, cancel and amend |
| Director | Read only |
| Site Engineer | Read only, without the money |
| Estimator | None |

**Money at permission level 1.** The line `rate` and `this_period_amount`, each tax row's
`tax_amount`, and the bill's discount, advance recovery and totals are level-1 fields
(`permissions/subcontractor_bill.MONEY_FIELDS`, granted by `SUBCONTRACT_BILL_MONEY_ROLE_PERMS`).
Every bill reader except the Site Engineer reads them. The endpoints that build a payload by hand
blank them (`blank_bill_money`) and keep the keys, so the payload shape stays the same. Payments
and advances are refused without the level-1 read (`_require_bill_money`).

**Project scope.** Subcontractor Bill is a standard rule in Project Scope Settings: a team-scoped
user sees bills on their projects and the bills they raised; a persona with "All projects'
documents" sees every bill. See [project-scope.md](project-scope.md).

## Where else bills show up

- **BOQ actuals**: each submitted bill line with a cost code adds its this-period amount as
  "Subcontract" cost (`api/boq_actuals._subcontract_entries`). See
  [jv-cost-code-actuals.md](jv-cost-code-actuals.md).
- **Payables**: `api/supplier_bill.list_payables` lists submitted subcontractor bills beside direct
  supplier invoices, and skips the bill's own generated invoice so it isn't counted twice.
- **Work order**: the work order list's "% billed" column reads the bills, so every work order
  reader also reads bills.

## Rules worth knowing

- Company comes from the project, always. Tax templates and accounts must belong to it.
- Only a draft can be edited. Only a submitted work order can be billed.
- A line's this-period quantity can't exceed what is measured and not yet billed; this is checked
  again on submit.
- Cancelling needs the payments removed first.
- The invoice is internal: users never pick the service item, and the bill is where approval happens.

## Tests

`tests/test_subcontractor_bill.py` (waterfall, invoice generation, retention, Final bills, direct
bills, cancel, amend, payments), `test_subcontractor_bill_money.py` (level-1 money),
`test_subcontractor_bill_access.py` (role matrix) and `test_subcontractor_bills_layers.py`.
