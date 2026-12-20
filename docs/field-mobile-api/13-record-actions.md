# Record actions and workflow

[Back to the index](README.md)

Every Field record screen opens in view mode with one **action bar**: Edit while it is a draft
the person may change; then either the approval workflow's actions (when a Frappe Workflow
governs the record type) or Submit / Cancel; and Delete for a draft. Each button is shown only
when the person may use it. Nothing here adds a rule: every action is the document's own, run
as the person, so the same permissions and validations apply as on the desktop.

The record types served:

| `doctype` | Field screen |
|-----------|--------------|
| `Material Request` | Material requests |
| `Field Attendance` | Attendance |
| `Stock Entry` | Material consumption (Material Issue) |
| `Subcontractor Manpower Entry` | Subcontractors |
| `Petty Cash Request` | Petty cash |
| `Expense Entry` | Expenses |
| `Purchase Receipt` | Deliveries |

Any other doctype is refused: 403 `Task cannot be opened here.`

---

## get_record_actions

`GET /api/method/buildsuite_core.api.field_records.get_record_actions`

What the signed-in person may do with one record now.

**Who:** whoever may read the record.

**Parameters:** `doctype` (string, required, from the table), `name` (string, required).

**Reply:**

```json
{
  "doctype": "Material Request",
  "name": "MAT-MR-2026-00031",
  "docstatus": 0,
  "workflow": true,
  "state": "Draft",
  "transitions": [
    {"action": "Submit for Approval", "next_state": "Pending Approval"}
  ],
  "can_edit": true,
  "can_submit": false,
  "can_cancel": false,
  "can_delete": true
}
```

| Key | Meaning |
|-----|---------|
| `workflow` | A workflow governs this type. Then `transitions` are the buttons, and `can_submit` / `can_cancel` are always false (the workflow drives submit and cancel). |
| `state` | The workflow state, or `null` without a workflow. |
| `transitions` | The workflow actions open to the person from the current state (role and condition checked by Frappe), one per action. |
| `can_edit` | A draft the person may write. Under a workflow, only the role the current state allows may edit. |
| `can_submit` / `can_cancel` | Submit a draft / cancel a submitted record (no workflow). |
| `can_delete` | Delete a draft. |

Type-specific rules already folded in:

- **Petty Cash Request** (not submittable): while `Requested` it may be edited or withdrawn
  (`can_cancel`); it may be deleted while `Requested` or `Cancelled`; once Disbursed only
  finance's reversal on the desktop changes it.
  Paying is not an action here: see [disburse](10-money.md#disburse).
- **Expense Entry:** Submit means **Verify**, and Submit / Cancel are finance only.
- **Subcontractor Manpower Entry:** only whoever filed it, or a PM or QS, gets any action.

How Field draws the bar: one button per transition (labels are the action names, translated),
then Submit (Verify for expenses), Cancel, Delete. Actions matching "Reject", "Send back" or
"Return" ask for a reason; Cancel and Delete ask for confirmation. The first forward action is
the main button.

**Field screen:** every record view.

---

## run_record_action

`POST /api/method/buildsuite_core.api.field_records.run_record_action` (POST only)

Run one action as the person.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `doctype` | string | yes | |
| `name` | string | yes | |
| `action` | string | yes | `submit`, `cancel`, `delete`, or a workflow action name exactly as in `transitions` (e.g. `Submit for Approval`, `Approve`, `Reject`, `Revise`). |
| `reason` | string | no | With a workflow action (Reject, Send back): kept on the record as a "Sent back: ..." comment, as the desktop keeps it, and shown to whoever raised it. |

**Reply:** the record's new actions (as [get_record_actions](#get_record_actions)), or after a
delete:

```json
{"deleted": true}
```

**What each action does:**

| Action | Effect |
|--------|--------|
| `submit` | Submits the draft (posts registers, stock, journal entries as the document does). For an Expense Entry: finance verifies it. |
| `cancel` | Cancels a submitted record (reverses its postings). For a Petty Cash Request: withdraws it (status Cancelled). |
| `delete` | Deletes a draft. |
| a workflow action | Runs Frappe's workflow transition (which may submit or cancel the document). For a Material Request waiting for approval, the Director's Approve / Reject is allowed through even though the Director cannot otherwise edit or submit requests. |

There is no amend action. A cancelled record is amended on the desktop, or with its type's own
endpoint (for attendance, [amend_field_attendance](04-attendance.md#amend_field_attendance)).

**Errors (417 unless noted):**

| Message |
|---------|
| `Which record?` (no `name`) |
| `Only a draft can be deleted.` / `Only a draft can be submitted.` / `Only a submitted record can be cancelled.` |
| `Material Request follows an approval workflow: use its actions.` (`submit`/`cancel` sent under a workflow) |
| `Only a Requested request can be cancelled.` (petty cash) |
| Frappe's workflow errors, e.g. `Not a valid Workflow Action` or a transition not allowed for the person's role (403 / 417). |
| The document's own validation on submit (attendance register clashes, headcount duplicates, stock shortages...). |
| 403 `PermissionError`: no submit / cancel / delete permission, or `You are not authorised to approve expense entries.` |

**Field screen:** the action bar's buttons.

---

## get_workflow_info

`GET /api/method/buildsuite_core.api.workflow.get_workflow_info`

The generic workflow bridge the desktop uses. Field reads workflow actions through
`get_record_actions` instead (which calls this); it is listed for completeness.

**Parameters:** `doctype` (required), `name` (optional).

**Reply:**

```json
{
  "active": true,
  "workflow": "Material Request Approval",
  "state_field": "workflow_state",
  "state": "Pending Approval",
  "transitions": [
    {"action": "Approve", "next_state": "Approved", "allowed": "BuildSuite PM"},
    {"action": "Reject", "next_state": "Rejected", "allowed": "BuildSuite PM"}
  ]
}
```

Without `name`, `state` is `null` and `transitions` empty. Unlike `get_record_actions`, an action
may appear once per role that allows it. Without a workflow: `{"active": false, ...}`.

---

## apply_action

`POST /api/method/buildsuite_core.api.workflow.apply_action` (POST only)

Take one workflow action through Frappe's engine. `run_record_action` calls it for workflow
actions (and adds the reason comment); call it directly only for record types Field does not
serve.

**Parameters:**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `doctype` | string | yes | |
| `name` | string | yes | |
| `action` | string | yes | |
| `reason` | string | no | A Purchase Order's Hold reason. A send-back reason is **not** kept here; use `run_record_action`. |

**Reply:**

```json
{"name": "MAT-MR-2026-00031", "state": "Pending Approval", "docstatus": 0}
```
