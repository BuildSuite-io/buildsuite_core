# Site labour in the project's accounts

Attendance and timesheets cost a worker's day and feed the **BOQ actual**. The **project P&L** reads the
ledger, where nothing was posted. With **Book Labour Cost from Attendance** on, a project posts it.
Rules: `buildsuite_core/utils/labour_booking.py`. Tests: `tests/test_labour_booking.py`.

## Turn it on

- **New projects:** BuildSuite Core Settings > Book Labour Cost from Attendance. Off by default.
- **A running project:** the same field on the Project, with **Book Labour From**. Blank becomes today.
  Work before that date stays as it is. Neither can change once a booking is submitted.
- **Labour Expense Accounts** (BuildSuite Core Settings): list every account used for wages. Only these,
  and Site Labour Cost, are refused on ordinary expenses.

## Use it

| Step | Document | Debit | Credit |
|---|---|---|---|
| Work done, daily wage | Labour Cost Booking | Site Labour Cost (project) | Labour Payable (project, worker) |
| Work done, Salaried | Labour Cost Booking | Site Labour Cost (project) | Salary Allocated to Projects (no project) |
| Wages paid | Expense Entry, type Wages | Labour Payable (project, worker) | Petty Cash / Bank |

- A booking takes everything submitted up to its date that is not booked yet, late attendance included.
- Wages can be paid before the booking; the payment waits as an advance and the booking clears it.
- Payroll must book Salaried workers' salary **without a project**, or that labour counts twice.
- Subcontractor labour is not here: the subcontractor's bill books it.

## What keeps it to once

- A register row is in one submitted booking only.
- Booked attendance and timesheets can't be cancelled until the booking is.
- A labour account is refused on an Expense Entry, Journal Entry or Purchase Invoice for such a project.
  Finance can give a reason (a casual worker who is not in attendance).
- Nothing posted here carries a cost code, so the BOQ actual does not change.

## Not covered

- Wages entered under an account that is not in Labour Expense Accounts.
- Expense Claims (HR).
- Office staff split across projects.
- Screens in the app: the booking, the Wages type and the settings are on the Desk forms for now.
