# Authentication and conventions

[Back to the index](README.md)

## Authentication

Two ways to sign in. Both give the same user, with the same permissions.

### Token (recommended for a native app)

Send this header on every request:

```
Authorization: token <api_key>:<api_secret>
```

- The key pair belongs to one user. A System Manager issues it in the Desk (User, API Access,
  Generate Keys) or with `POST /api/method/frappe.core.doctype.user.user.generate_keys`
  (`user=<user id>`; System Manager only). Generating keys again replaces the secret.
- No cookie and no CSRF token are needed with token auth.
- A wrong or revoked key returns HTTP 401 (`AuthenticationError`).
- Keep the secret in secure storage (Keychain / Keystore), never in plain preferences.

Because only a System Manager can issue keys, a self-service sign-in screen usually uses the
session login below.

### Session login (user and password)

```
POST /api/method/login
Content-Type: application/json

{"usr": "ada.obi@example.com", "pwd": "<password>"}
```

Reply (HTTP 200):

```json
{"message": "Logged In", "home_page": "desk", "full_name": "Ada Obi"}
```

The reply sets cookies; keep them in a cookie jar and send them on every request:

| Cookie | Meaning |
|--------|---------|
| `sid` | The session id. This is the one that authenticates. |
| `user_id`, `full_name`, `user_image`, `system_user`, `user_lang` | Informational. |

A wrong password returns HTTP 401:

```json
{"message": "Invalid login credentials", "exc_type": "AuthenticationError", "exception": "frappe.exceptions.AuthenticationError"}
```

A session expires after the site's idle timeout; then requests run as Guest and BuildSuite
endpoints return HTTP 403 (or 401 `SessionExpired`). Sign in again.

#### CSRF with cookie sessions

With a cookie session, Frappe checks a CSRF token on every **POST, PUT, PATCH and DELETE**:
send it in the header

```
X-Frappe-CSRF-Token: <token>
```

A missing or stale token is refused with HTTP 400, `exc_type: "CSRFTokenError"`, message
`"Invalid Request"`. GET requests need no token.

Where to get the token:

`GET /api/method/buildsuite_core.api.session.get_csrf_token` (GET only, any signed-in user)
returns the current session's token and user:

```json
{"message": {"user": "ada.obi@example.com", "csrf_token": "3f9c0e7a...b21"}}
```

Call it after login, keep the token, and send it on every write. When a write fails with
`CSRFTokenError` (the session was renewed or changed), call it again and retry the request
once. If `user` is not the person the app thinks is signed in (or is `Guest`), sign in again.
This is what the Field web app does (`frontend/src/utils/frappeRequest.js`).

### Signing out

```
POST /api/method/logout
```

POST only. Clears the session; ignore the reply body. With token auth there is nothing to sign
out of: forget the keys.

### Who is signed in

```
GET /api/method/frappe.auth.get_logged_user
```

```json
{"message": "ada.obi@example.com"}
```

For a Guest (not signed in) this returns HTTP 403.

What the Field app shows for "me" (name, first name, photo, persona) comes from
[`get_home`](02-home.md#get_home): its `me` object. The roles, persona and UI permission flags come
from [`get_access_context`](02-home.md#get_access_context).

## Conventions

### GET vs POST

- **Reads: use GET.** **Writes: use POST.**
- Some endpoints accept only one method (`@frappe.whitelist(methods=["POST"])` or `["GET"]`).
  Calling them with another method returns HTTP 403 `PermissionError` (message `"Not
  permitted"`). Each endpoint's section says "POST only" or "GET only" when that applies.
- Endpoints without a restriction accept GET and POST. **But Frappe commits database changes
  only for POST, PUT, PATCH and DELETE: after a GET it rolls them back.** So a write endpoint
  called with GET can reply with success while nothing is saved. Always use POST for anything
  that creates, changes or deletes.

The Field web app itself sends most calls through `frappeRequest`, which defaults to POST; its
read-only clients (`fieldApi`, `fieldTasksApi`, `fieldTodoApi`, `fieldMoneyApi`,
`fieldDocumentsApi`, `fieldDeliveriesApi` reads, `reviewApi` reads) use GET.

### Parameters

- GET: parameters go in the query string (`?project=PROJ-0042&start=0`). URL-encode values.
- POST: send a JSON body (`Content-Type: application/json`) or a form body
  (`application/x-www-form-urlencoded` / `multipart/form-data`). The Field app sends JSON.
- **Types are checked on the server.** Each parameter has a type hint; a value of the wrong type
  is refused with HTTP 417 `FrappeTypeError`, for example:
  `Argument 'start' in 'buildsuite_core.api.field.get_projects' should be of type 'int' but got 'str' instead.`
  - `int` parameters: send a JSON number in a JSON body. In a query string, digits are accepted.
  - `bool` parameters: send `true`/`false` in JSON, or `1`/`0`.
- **JSON-valued arguments (lists, objects) are sent as JSON strings**, whatever the body type,
  when the parameter is typed `str`: e.g. `"items": "[{\"item_code\": \"CEM-OPC\", \"qty\": 20}]"`.
  Sending a real JSON array for a `str` parameter is refused (`FrappeTypeError`, 417). Each
  endpoint says which parameters are JSON strings. A few accept either (`str | list`), noted there.
- Optional parameters may be left out. `null` in a JSON body counts as "not sent" for most
  BuildSuite endpoints.

### Paging

Field lists are read a page at a time and searched on the server (`utils/field_paging.py`):

| Argument | Type | Default | Notes |
|----------|------|---------|-------|
| `start` | int | 0 | 0-based offset. Negative is treated as 0. |
| `page_length` | int | 20 | At most 100; 0 or empty means 20. |
| `search` | string | none | Matched on the server (each list says on which fields). |

Reply:

```json
{"rows": [], "has_more": false, "total": 0}
```

- `total` is how many rows match (the search and filters included), so the screen can say
  "Showing 20 of 134".
- `has_more` says whether another page exists. Load the next page with `start = rows loaded`.
- A new search or filter starts again at `start = 0`.

Lists that page differently:

| Endpoint | Difference |
|----------|------------|
| `material_consumption.list_material_consumption` | Default `page_length` 10, no upper limit; reply `{rows, total_count}`, no `has_more` (compute `start + rows.length < total_count`). |
| `review.get_review_queue` | Reply `{items, total, has_more, kinds, counts, scope}`; without `page_length` it returns the first 50 only. |
| `field_material.list_items` | `{rows, has_more}`, no `total`. |
| `field_deliveries.search_delivery_masters` | Not paged: at most 10 rows and `has_more` ("keep typing"). |
| `field_deliveries.get_deliveries` | The usual keys plus `project`, `project_name`. |
| `field_attendance_app.get_subcontractor_day` | The usual keys plus `today`, `project_name`, `count`, `recorded`, `trades`, `can_record`. |
| `field_attendance_app.list_manpower_entries` | The usual keys; the first page (`start = 0`) also has `subcontractors`. |

### The reply envelope

Frappe wraps every return value in `message`:

```json
{"message": {"rows": [], "has_more": false, "total": 0}}
```

The examples in these pages show only what is inside `message`, unless they say otherwise.

The reply can also carry `_server_messages` (see below) with information alerts even on
success, e.g. `"Attendance registers are being created in the background."` after submitting a
large attendance sheet. Show them as a toast if you like; they are not errors on a 200 reply.

**One exception:** `field_app_settings.get_field_app_settings` replies at the **top level**,
in the shape the current mobile app reads elsewhere:

```json
{
  "success_key": 1,
  "message": "Fetched field app settings successfully!",
  "details": {"enable_new_field_app": true, "ui_mode": "new_field"}
}
```

### Errors

On an error the HTTP status is not 2xx and the body is JSON:

```json
{
  "exception": "frappe.exceptions.ValidationError: Project is required.",
  "exc_type": "ValidationError",
  "_exc_source": "buildsuite_core (app)",
  "_server_messages": "[\"{\\\"message\\\":\\\"Project is required.\\\",\\\"title\\\":\\\"Message\\\",\\\"indicator\\\":\\\"red\\\",\\\"raise_exception\\\":1}\"]"
}
```

| Key | What it is |
|-----|------------|
| `exc_type` | The exception class name: use it to decide what to do. |
| `_server_messages` | A **JSON string** holding an **array of JSON strings**; each decodes to an object with `message` (may contain simple HTML such as `<br>` and `<strong>`), `title`, `indicator`. |
| `exception` | `"<class>: <message>"`, one line. Not always present. |
| `exc` | A traceback (JSON string). Present only on sites in developer mode. Never show it. |

To show the user a message:

1. If `_server_messages` is present: `json.decode` it, then `json.decode` each element, and take
   each `message`. Strip or render the HTML. Several messages may be joined with `<br>` inside
   one message (attendance and headcount checks list one problem per line).
2. Else, if `exception` is present: show the part after the first `": "`.
3. Else show a generic message for the HTTP status.

`FrappeTypeError` (wrong parameter type) has no `_server_messages`: use `exception`.

Typical statuses:

| HTTP | `exc_type` | Typical cause |
|------|------------|---------------|
| 400 | `CSRFTokenError` | Cookie session, missing or stale `X-Frappe-CSRF-Token` ("Invalid Request"). |
| 401 | `AuthenticationError`, `SessionExpired` | Bad credentials or keys; session expired. |
| 403 | `PermissionError` | Not allowed, wrong HTTP method ("Not permitted"), not signed in, or a method that is not whitelisted. |
| 404 | `DoesNotExistError` | The record does not exist (e.g. "Project PROJ-9999 not found"). |
| 409 | `DuplicateEntryError` | A record with that name already exists (e.g. creating an Item with a code in use). |
| 417 | `ValidationError` and its kinds (`MandatoryError`, `LinkValidationError`, `FrappeTypeError`, ...) | A business rule refused the request; the message says why. |
| 417 | `TimestampMismatchError` | The record changed since it was read; reload and retry. |
| 500 | anything else | A server bug. Show a generic message. |

`DoesNotExistError` is a kind of `ValidationError`: check the status code first.

### Dates, times and numbers

- Dates are strings `YYYY-MM-DD`. Date-times are `YYYY-MM-DD HH:MM:SS` or
  `YYYY-MM-DD HH:MM:SS.ffffff` (e.g. `creation`), in the **site's** time zone, with no offset.
- "Today" is the site's today. Several endpoints return it (`today` in
  `get_attendance_context`, `get_subcontractor_day`, `get_site_stock`); prefer it to the phone's
  clock when you default a date.
- Quantities and amounts are JSON numbers, except in the money screens' endpoints
  (`field_money.*`, `get_home`'s `money`), which return **amounts already formatted** in the
  company currency as strings (e.g. `"$ 5,000.00"`); some also return a numeric `amount_value`.
- A unit (UOM) can be "whole number only"; where an endpoint returns `whole_number: true`, the
  quantity must be an integer (ERPNext refuses a fraction on save).

### Language

Messages, labels and status words come back in the signed-in user's language (their Frappe
language setting), as the web app shows them. Field values (names, item codes, statuses stored
in the database such as `"Pending Approval"`) are not translated.

### Files and uploads

#### Upload

Field uploads files with Frappe's own endpoint. It attaches a **private** file to one record.

```
POST /api/method/upload_file
Content-Type: multipart/form-data
```

| Field | Required | Value |
|-------|----------|-------|
| `file` | yes | The file bytes, with a file name. |
| `doctype` | yes (for Field) | The record type it belongs to, e.g. `Task Progress Entry`. |
| `docname` | yes (for Field) | The record's name, e.g. `TPE-00811`. |
| `is_private` | yes (for Field) | `1`. Field always uploads private files. |
| `folder` | no | Default `Home`. The documents screen sends `Home`; photo uploads leave it out. |
| `optimize`, `max_width`, `max_height` | no | Ask the server to shrink an image. Field shrinks on the phone instead. |

POST only. With a cookie session it needs the CSRF header like any write.

Who may: the person must be allowed to **write** the record (`doctype` + `docname`); Frappe
checks this. A user without Desk access may only upload JPG, PNG, GIF, PDF, TXT, CSV or Office
files.

Reply: the new File record.

```json
{
  "message": {
    "name": "a1b2c3d4e5",
    "file_name": "slab-pour.jpg",
    "file_url": "/private/files/slab-pour.jpg",
    "is_private": 1,
    "file_size": 284113,
    "attached_to_doctype": "Task Progress Entry",
    "attached_to_name": "TPE-00811",
    "folder": "Home/Attachments",
    "owner": "ada.obi@example.com",
    "creation": "2026-12-14 09:41:07.512330"
  }
}
```

(The real reply has more File fields; these are the ones Field uses.)

What Field does with photos (`frontend/src/field/photos.js`): it resizes each site photo on the
phone to a JPEG of at most 1400 px on the longest side, quality 0.8, refuses files over 20 MB or
that are not images, keeps them until the record is saved, then uploads each one to that record
(one request per photo). A record is always saved first; a photo upload failure does not undo
the record (the app tells the person the photos did not upload).

Where Field attaches photos:

| Screen | `doctype` | `docname` |
|--------|-----------|-----------|
| Update progress | `Task Progress Entry` | the entry just created |
| Confirm delivery | `Purchase Receipt` | the draft receipt just created (before it is submitted) |
| Unmatched delivery | `Purchase Receipt` | the draft receipt just created |
| Expense | `Expense Entry` | the expense just saved |
| Documents | `Project` or `Task` | the project, or one of its tasks |

#### Download

`file_url` is site-relative: `/files/...` (public) or `/private/files/...` (private). Build the
full URL as `https://<site>` + `file_url`, URL-encoding the path (file names may contain
spaces). Private files need the same authentication as the API (the token header or the session
cookie); without it the server answers 403.

## Permissions for the UI

The server decides. For hiding buttons the person cannot use, Field reads three things:

1. **`get_access_context`** (on start): `resource_permissions` per resource key, and
   `stock_entry_purposes`. See [Home and app shell](02-home.md#get_access_context).
2. **Flags in replies**: `can_upload`, `can_file`, `can_request`, `can_log`, `can_record`,
   `can_remove`, a review item's `actions`, and so on.
3. **[`get_record_actions`](13-record-actions.md)** for every record screen's action bar.

The resource keys Field uses:

| Key | Doctype | Field uses it for |
|-----|---------|-------------------|
| `materialRequest` | Material Request | "New request" (`c`) |
| `item` | Item | "Add a missing item" (`c`) |
| `fieldAttendance` | Field Attendance | "Mark attendance" (`c`) |
| `subcontractorManpower` | Subcontractor Manpower Entry | "Record headcount" (`c`) |
| `purchaseReceipt` | Purchase Receipt | "Confirm delivery" (`c`), post it after confirming (`x`) |
| `materialConsumption` | Stock Entry | "Record consumption" (`c`), with `stock_entry_purposes.create` containing `Material Issue` |

### Typical access by persona

Personas are configured per site, so treat this as typical, not fixed. It is the effective
access of the standard personas. C = create, R = read, W = write, S = submit. "(own)" means
their own records; they may edit or delete their own petty cash requests while Requested and
their own expenses while drafts.

| Area (doctype) | Site Eng. | Foreman | PM | Director | Accountant | Store Keeper | Procurement | QS | HR |
|----------------|-----------|---------|----|----------|------------|--------------|-------------|----|----|
| Projects | R | R | CRW | CRW | R | R | R | R | R |
| Tasks / progress | CRW | CRW | CRW | CRW | R | - | - | R | R |
| Attendance | CRWS | CRWS | R | R | R | - | - | - | CRWS |
| Subcontractor headcount | CRWS | CRWS | CRWS | R | R | - | R | CRWS | - |
| Material requests | CRW + send for approval | CRW + send for approval | CRWS | approve / reject | R | R | CRWS | - | - |
| Purchase orders (deliveries) | R | R | R | R | R | R | CRWS | - | - |
| Purchase receipts | CRWS | CRWS | R | R | R | CRWS | CRWS | - | - |
| Material consumption | CRWS | CRWS | CRWS | CRWS | R | CRWS | CRWS | R | - |
| Petty cash (own) | CR | CR | CR | all + pay | all + pay | CR | CR | R | CR |
| Expenses (own) | CR | CR | CR | all + verify | all + verify | CR | CR | CR | CR |

The Site Engineer and Foreman send material requests for approval only on projects where they
are on the project team, and delete only their own drafts.
