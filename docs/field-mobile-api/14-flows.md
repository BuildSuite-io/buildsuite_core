# Typical flows

[Back to the index](README.md)

Short call sequences, as the Field web app makes them. `<base>` is
`https://<site>/api/method/`. Every POST carries the auth header (or the session cookie and
`X-Frappe-CSRF-Token`).

## Sign in and open the app

1. `POST login` with `usr`, `pwd` (or skip and use `Authorization: token key:secret`).
2. With a cookie session: `GET buildsuite_core.api.session.get_csrf_token` and keep the token.
3. `GET buildsuite_core.api.field_app_settings.get_field_app_settings`: draw the Field UI when
   `details.ui_mode` is `new_field`.
4. `GET buildsuite_core.api.permission.get_access_context`: keep `resource_permissions` and
   `stock_entry_purposes` for hiding buttons.
5. `GET buildsuite_core.api.field.get_home`, and `GET buildsuite_core.api.field_todo.get_todo_summary`.
6. If `projects.only` is set, open it: `GET buildsuite_core.api.field.get_project?project=...`;
   else `GET buildsuite_core.api.field.get_projects`.

## Raise a material request and send it for approval

1. `GET buildsuite_core.api.field_material.list_items?search=cement` for the line picker (and
   `GET frappe.client.get_list` for units if the person adds a missing item with
   `POST frappe.client.insert`).
2. Optional: `GET buildsuite_core.api.subcontract.get_project_cost_codes?project=PROJ-0042`.
3. `POST buildsuite_core.api.procurement_docs.save_material_request` with `project`,
   `schedule_date`, `items` (JSON string). Reply: the draft, e.g. `MAT-MR-2026-00031`.
4. `GET buildsuite_core.api.field_records.get_record_actions?doctype=Material Request&name=MAT-MR-2026-00031`:
   `transitions` holds `Submit for Approval` when the person may send it.
5. `POST buildsuite_core.api.field_records.run_record_action` with `doctype`, `name`,
   `action=Submit for Approval`. The reply is the new actions; the state is now
   `Pending Approval`.
6. The approver sees it in `get_review_queue` (kind `mr`) and approves with
   `POST buildsuite_core.api.review.decide` (`decision=approve`), or sends it back with a reason.
   A sent-back request shows `workflow_state: "Rejected"` and `rejection_reason`; the requester
   runs `Revise`, edits, and sends it again.

## Confirm a delivery

1. `GET buildsuite_core.api.field_deliveries.get_deliveries?project=PROJ-0042`.
2. `GET buildsuite_core.api.field_deliveries.get_delivery?purchase_order=PUR-ORD-2026-00045`.
   Stop if `blocked`. Default each line's count to `remaining`, cap it at `receivable` (unless
   `null`), and keep it whole when `whole_number`.
3. `POST buildsuite_core.api.field_deliveries.confirm_delivery` with `purchase_order` and
   `items` (`[{"item_code", "received_qty", "purchase_order_item"}]` as a JSON string). Reply:
   the draft receipt's `name`.
4. For each photo of the delivery note: `POST upload_file` (`doctype=Purchase Receipt`,
   `docname=<receipt>`, `is_private=1`).
5. If `resource_permissions.purchaseReceipt.x`:
   `POST buildsuite_core.api.procurement_docs.submit_purchase_receipt` with `name`. If it fails,
   the receipt stays a draft for the store or office to post; tell the person.

Nothing arrived against an order? `GET ...search_delivery_masters` (Supplier, then Item),
`POST ...capture_unmatched_delivery`, then upload the photos to the returned receipt.

## Mark attendance

1. `GET buildsuite_core.api.field_attendance_app.get_attendance_context?project=PROJ-0042`
   (roster, crews, last sheet).
2. Add workers: from the roster, a crew's members, `last_sheet.employees` ("Same as last day"),
   or `GET ...search_workers?project=...&exclude=[...]`.
3. `POST buildsuite_core.api.field_attendance.save_field_attendance` with the header fields and
   `employee_list` (JSON string). Show any register clash lines under the workers they name.
4. `GET ...field_records.get_record_actions?doctype=Field Attendance&name=HR-FA-2026-00058`, then
   `POST ...field_records.run_record_action` with `action=submit`.

## Record headcount

1. `GET buildsuite_core.api.field_attendance_app.get_subcontractor_day?project=PROJ-0042`.
   Offer "Record" for a subcontractor only for its `free_shifts`, and only with `can_record`.
2. Optional: `GET buildsuite_core.api.subcontractor_manpower.last_entry` ("Same as last day").
3. `POST buildsuite_core.api.subcontractor_manpower.save_entry` with `payload` (JSON string:
   project, subcontractor, work_order, date, shift, rows).
4. `POST ...field_records.run_record_action` with `doctype=Subcontractor Manpower Entry`,
   `action=submit`.

## File progress with photos

1. `GET buildsuite_core.api.field_tasks.get_project_tasks?project=PROJ-0042`.
2. `GET buildsuite_core.api.field_tasks.get_task?task=TASK-2026-00117`. Allow a new value only
   above `progress` and only when `can_file`. When `progress_uom` is set, the task is measured in
   that unit: ask for the total done so far, above `progress_qty` and at most
   `progress_total_qty`, and show the unit and total as text.
3. `POST frappe.client.insert` with `doc` =
   `{"doctype": "Task Progress Entry", "task": ..., "entry_date": ..., "cumulative_progress": 55, "narrative": ...}`
   (JSON string), or with `"progress_qty": 330` in place of `cumulative_progress` on a task
   measured in a quantity. Reply: the entry's `name`.
4. For each photo: `POST upload_file` (`doctype=Task Progress Entry`, `docname=<entry>`,
   `is_private=1`). The photos then show in the task's Documents folder.

## Record material consumption

1. `GET buildsuite_core.api.material_consumption.get_site_stock?project=PROJ-0042`.
2. `POST buildsuite_core.api.material_consumption.save_material_consumption` with `project`,
   `items` (JSON string), optional `cost_code` (JSON string) and `posting_date`.
3. `POST ...field_records.run_record_action` with `doctype=Stock Entry`, `action=submit`.

## Request petty cash, then pay it

1. Holder: `GET buildsuite_core.api.field_money.get_petty_cash` (`can_request`).
2. Holder: `POST buildsuite_core.api.petty_cash.save_request` with
   `payload={"amount": 300, "purpose": "Tie wire and nails"}` (JSON string). Status `Requested`.
3. Finance (from the record, or a `petty` item in Review where `actions.pay` is set):
   `GET buildsuite_core.api.petty_cash.get_request?name=PCR-2026-00028`, then
   `GET buildsuite_core.api.petty_cash.list_cash_bank_accounts?company=<request.company>`.
4. Finance: `POST buildsuite_core.api.petty_cash.disburse` with `name`, `paid_from`,
   `disbursement_date` (today or earlier, not before the request date) and optional
   `reference`. To pay a different amount than requested, add `paid_amount` and an
   `amount_change_reason`. The request is now `Disbursed`; the holder's balance goes up by the
   amount paid.

## Log an expense, then verify it

1. Holder: `GET buildsuite_core.api.field_money.get_expenses` (`can_log`, `default_project`);
   otherwise pick a project with `GET ...field_money.search_projects`.
2. `GET buildsuite_core.api.expense_entry.list_expense_accounts?company=<project company>`.
3. `POST buildsuite_core.api.expense_entry.save_expense` with `payload` (JSON string). Reply:
   `{"name": "EE-26-00041"}`.
4. For each receipt photo: `POST upload_file` (`doctype=Expense Entry`).
5. Finance: `POST ...field_records.run_record_action` with `doctype=Expense Entry`,
   `action=submit` (Verify), or from Review `POST ...review.decide` (kind `expense`).

## Add or remove a project document

1. `GET buildsuite_core.api.field_documents.get_documents?project=PROJ-0042` (`can_upload`).
2. `POST upload_file` with `doctype=Project`, `docname=PROJ-0042`, `is_private=1`,
   `folder=Home` (or `doctype=Task` for a task's folder, after `get_task_documents`).
3. To remove a file whose row says `can_remove`:
   `POST buildsuite_core.api.field_documents.remove_file` with `file=<File name>`.

## Close a to-do

1. `GET buildsuite_core.api.field_todo.list_my_todos`; open `field_route` when set.
2. `POST buildsuite_core.api.todo.set_todo_status` with `name` and `status=Closed`.
