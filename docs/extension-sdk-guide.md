# Extension SDK: author guide

Written for developers building an app that customises BuildSuite Core.

A one-page visual walkthrough is in [extension-sdk-quickstart.html](extension-sdk-quickstart.html); open it in a browser.

## Start

    bench new-buildsuite-extension acme_ext --title "Acme Extension"
    bench get-app ./acme_ext && bench --site <site> install-app acme_ext

The app declares one hook and ships one ES module. Reload the browser after editing
`public/js/extension.js`; no frontend build is needed because Vue arrives as `sdk.vue`.

## What you can do

| Goal | API (in `register(sdk)`) |
| --- | --- |
| Add a page | `sdk.routes.add(...)` |
| Add content to any page | `sdk.slots.add("page.<route name>.top" \| ".bottom", Component)` |
| Add content to a generic DocType form | `sdk.slots.add("form.<DocType>.top" \| ".bottom", Component)` |
| Add a workspace tile | `sdk.workspaces.addTile(...)` |
| Wrap or replace a Core page | `sdk.views.wrap(name, Component)` / `sdk.views.override(name, Component)` |
| React to a DocType form | `sdk.doctype(dt).on({ defaults, onLoad, beforeSave, afterSave })` |
| Carry Custom Fields through a bespoke form | `sdk.doctype(dt).on({ fields: [...] })` plus a control in the `form.<DocType>.top/bottom` slot |
| Add a column to a list (also sortable) | `sdk.doctype(dt).on({ listColumns: [{ field, label, align?, render?(value, row) }] })` |
| Offer a one-click filter above a list | `sdk.doctype(dt).on({ listFilters: [{ label, filters }] })` |
| Hide, relabel, require or lock a Core field | `sdk.doctype(dt).on({ fieldRules: { <name>: { hidden, readOnly, label, hint, required } } })` |
| Put a component beside one field | `sdk.slots.add("form.<DocType>.before.field.<name>" \| ".after.field.<name>", Component)` |
| Put a message under a field when saving | `throw new sdk.FieldErrors({ <name>: "message" })` in `beforeSave` |
| Add a settings page | hook `buildsuite_settings_pages` (a Single DocType) |
| List your app (its own page) in the app switcher | hook `buildsuite_apps`: `[{ name, title, description, route, icon?, has_permission? }]` (`buildsuite_core/sdk/apps.py`) |
| Add an item to the side panel (1.7) | `sdk.nav.add({ key, label, icon?, to, order?, group?, badge?, when? })` |
| Rename a side panel group (1.7) | `sdk.nav.setGroupTitle("main", "Park")` |
| Add an app-wide component (floating button, side panel) (1.7) | `sdk.slots.add("shell.overlay", Component)` |
| Extend the BOQ from Python (1.8) | hooks `buildsuite_boq_*` and `buildsuite_core.sdk` BOQ helpers: see "Backend hooks: the BOQ" |
| Add, or hide, a shortcut on a BuildSuite workspace (1.9) | hook `buildsuite_workspace_shortcuts`: see "Workspaces: shortcuts and overrides" |
| Hide a BuildSuite workspace, or send its landing page to your own route (1.9) | hook `buildsuite_workspace_overrides` |
| Add a widget to a workspace page (1.10) | `sdk.slots.add("workspaces.top" \| "workspace.<slug>.top" \| ".shortcuts.after" \| ".bottom", Component)`: see "Slots on the workspace pages" |
| Team-scoped workflow notifications on your own document types (1.11) | `doc_events` → `on_change` → `buildsuite_core.sdk.workflow.notify_on_workflow_change`: see "Workflow notifications on your document types" |
| Add a workspace without writing its page (1.13) | a BuildSuite Workspace record with no route: see "A workspace without a page of its own" |
| Add a widget to Home, My Work (1.12) | `sdk.slots.add("my-work.top" \| "my-work.headline.after" \| "my-work.lists.after" \| "my-work.side", Component)`: see "Slots on My Work" |
| Add a tab to the Project page (1.14) | `sdk.project.addTab({ id, label, component, order?, count?, when? })`: see "Tabs on the Project page" |
| Add your own approvals to Review and My Work (1.15) | hook `buildsuite_review_kinds` (Python, document types with an active workflow): see "Approval kinds in Review" |
| Link to a record's page (1.7) | `sdk.utils.recordRoute(doctype, name)`: Core's own page for that record type, else the generic record view |

A failing extension is isolated: its error is logged and the rest of the app keeps working.

## Versioning and stability

- `sdk.version` / `SDK_VERSION` is `major.minor`. The minor grows when the surface only grows;
  the major changes when something is removed or changes meaning.
- Declare `min_sdk` in your hook entry. An extension whose `min_sdk` is newer than the running
  Core is skipped with a console warning instead of loading half-working.
- **Route names** (`page.<name>.*`, `views.override(<name>)`) are part of the public surface:
  Core renames one only with a major SDK bump.
- Everything not reachable through `sdk` (for example `@/` imports) is private and may change.

## Forms that accept Custom Fields

Every bespoke create form now adopts `useExtensionFields`: Quotation, Project, Task, Work Package,
Subcontractor Work Order, Subcontractor Bill, Machinery, Machinery Usage, Scope Change Order, Stage Planning,
Task Progress Entry, Tender, Crew, Field Attendance, Field Employee, Subcontractor, Material Consumption,
Measurement Book, Assembly and Estimate Template. The edit screens of Project and Task do too, and the
forms that also edit (Quotation, Tender, Work Order, Bill, Consumption, Measurement Book) load saved values.

The registry key is the DocType that stores the record, which is not always the screen's name: Field Employee
saves an `Employee`, Subcontractor a `Supplier`, Material Consumption a `Stock Entry`. Register against that.
A Custom Field on `Employee`, `Supplier` or `Stock Entry` is a field of that DocType everywhere, not only on the
BuildSuite screen.

## Bespoke save APIs and Custom Fields

A bespoke form saves through a whitelisted function that copies named fields, so a Custom Field would
be dropped unless the function opts in. Core's helpers do that safely
(`buildsuite_core.sdk.custom_fields`):

- `apply_custom_fields(doc, values)` before `doc.save()`: sets a value only if the key is a Custom Field of
  that DocType, a plain value field, not read-only, and the user can write its permission level. A
  standard field (`owner`, `docstatus`, amounts) is never set through it.
- `custom_field_values(doc)` when serializing: the values the form binds back for editing.

The SPA sends them as `custom_fields` (a JSON string for type-checked functions).

### Edit screens

An edit modal on a detail page works the same way, with two extra steps: the detail view adds
`docFields(<DocType>)` to the fields it reads (so the values come back) and calls `ext.load(...)` when the
modal opens. These save through the generic resource update, so no backend change is needed.

## Core fields: rules, placement and messages (SDK 1.6)

Every field of a bespoke form has a **name**, so an extension can address it. The names are listed per
form in [extension-sdk-form-fields.md](extension-sdk-form-fields.md), generated from the forms
(`python frontend/sdk-kit/form_fields.py`), and a test fails when a new field is left without one.

```js
sdk.doctype("Quotation").on({
  fieldRules: {
    // plain objects
    internal_note: { label: "Site notes", hint: "Visible to the site team" },
    margin_percent: { hidden: true },
    // a function of the form: the rule follows the other fields as they change
    region: (ctx) => ({ required: ctx.form.project_type === "Commercial" }),
    customer_type: (ctx) => ({ readOnly: !!ctx.doc }),   // locked once saved
  },
  beforeSave(payload) {
    if (payload.margin_percent > 40) {
      throw new sdk.FieldErrors({ margin_percent: "Above the 40% ceiling" });
    }
  },
});
```

| Rule | Effect |
| --- | --- |
| `hidden` | the field is not drawn. **Refused for a field Core requires**: hiding it would make the form unsaveable, so it logs a warning and the field stays. The value is kept, only the control goes. |
| `readOnly` | the control is drawn dimmed and cannot be used |
| `label`, `hint` | replace the text Core shows |
| `required` | the asterisk shows and the save is refused, with a message under the field, while it is empty. Only fields on screen count, so a rule for a field the form does not show never blocks a save. A hidden field is not required. |

Rules from several extensions merge in registration order (later wins), and the site's own customisations
come after the apps. A rule function receives the form context (`form`, `custom`, `doc`) and is reactive.
Unknown rule keys are refused when the extension registers.

**Placement beside one field.** A named field offers `form.<DocType>.before.field.<name>` and
`form.<DocType>.after.field.<name>` (inside the field's own cell, above its label or below its hint), next to the
section anchors that place a component between sections.

**Messages under a field.** `beforeSave` may throw `sdk.FieldErrors({ name: message })`. The form stops
saving, shows each message under its field, scrolls to the first, shows the first as the toast, and clears a
field's message as soon as its value changes. A plain `Error` still shows only the toast.

Limits:

- `required` is enforced only for a field whose value is on the form's own model. For a file picker or a value that is
  shown but not edited, the rule is skipped with one console warning (check those in your own `beforeSave`).
- A value shown read-only on a detail page (the Task's Name, Description, Start and Due) has the same name as the input
  in its edit form, so one rule applies to both.

### A form of another DocType on a screen

The Task page also files progress entries and adds dependencies in dialogs. Those are other DocTypes, so each has its own
scope (`ExtensionFormScope`) and its own rules: register against **Task Progress Entry** and **Task Depends On**, not Task.
Inside a scope, `hidden`, `readOnly`, `label`, `hint`, `required`, the field slots and `FieldErrors` all work, and
`beforeSave` / `afterSave` hooks registered for that DocType run when the dialog saves. The same fields on the standalone
New Progress Entry screen share the names, so one rule applies to both. A screen of your own can do the same:

```vue
<ExtensionFormScope ref="scope" doctype="Task Depends On" :form="depForm">
  <DeskField name="lag" :label="__('Lag (days)')">...</DeskField>
</ExtensionFormScope>
<!-- before saving: await scope.value.ext.beforeSave(payload, depForm) -->
```

## Lists: columns, sorting, filters and presets

`listColumns` adds a column to every list of that DocType that is built on `DocTypeListView` or passes
`filter-doctype` / `ext-doctype` to `DeskList`: all the generic DocType lists, plus Subcontractors, Subcontractor
Bills, Machinery, Machinery Usage, Material Consumption, Rate Master, and the Subprojects, Work Packages, Tasks and BOQ
tabs of a project (and a work package's tasks). The values are not on the rows the list was given, so `DeskList`
reads them for the rows on screen in one query (by document name, up to 500 rows at a time).

```js
sdk.doctype("Project").on({
  listColumns: [{ field: "custom_region", label: "Region" }],
  // a one-click preset above the list; filters is a Frappe filter list, or a function returning one
  listFilters: [{ label: "North only", filters: [["custom_region", "=", "North"]] }],
});
```

- **Sorting.** On the lists that page on the server (every `DocTypeListView`), an extension column is a real field of the
  DocType, so it appears in the sort control under the label you gave it and the server sorts by it across all pages. On
  the hand-built lists the visible rows are sorted.
- **Filtering.** The list's *Add filter* already offers every field of the DocType, Custom Fields included, so an extension
  field can be filtered on with no extension code. `listFilters` adds named presets: chips above the list that narrow it
  with one click, combine with each other and with the other filters, and are evaluated by the server. They are offered on
  `DocTypeListView` lists.
- **Rows keyed by something other than the document name.** `DeskList` matches rows to records by their `rowKey`. A list
  whose rows are keyed differently passes `:ext-row-name="(row) => row.documentName"` (return `null` for a row that is not a
  record).

A column whose `field` Core already shows is skipped.

## Site-level customisations (no code, no app)

A **BuildSuite Customisation** record (System Manager only) customises one site as data. Core validates the
record on save and merges it into the same registries an installed app uses, after the apps, so for
anything where order matters the site wins over an app and an app over Core.

| Kind | Config | Effect |
| --- | --- | --- |
| List Column | `{doctype, field, label?, align?}` | a column on that DocType's lists |
| Form Field | `{doctype, fieldname, position?}` | a control, drawn from the Custom Field's meta, on a bespoke form |
| Workspace Tile | `{workspace, label, to, description?}` | a tile on a workspace |
| Notice | `{slot, message, tone?}` | a plain-text notice in a slot such as `page.app-home.top` |

Rules the server enforces: unknown keys are refused; `to` must be a path inside the app; a notice is text,
never HTML; a Form Field must name a **Custom Field** (create it first with Frappe's own tooling), never a
standard field. A record that stops validating later (a field deleted) is skipped, not fatal.

A Form Field control appears on the bespoke forms that adopted `useExtensionFields`; the generic DocType form
already shows every Custom Field itself. Do not declare the same field both in an app and on the site: it
would get two controls.

The same data can be written by a person in the Desk list, or by an AI or a drag-and-drop editor through
the normal document API, and it takes effect on the next page load.


## Placing a component between Core's sections (SDK 1.5)

Every section on a Core form has a stable id, and offers a slot before and after it:

    sdk.slots.add("form.Quotation.after.items", MyOfferSection);     // below the Items section
    sdk.slots.add("form.Quotation.before.items", MyQuickAddBar);     // above it

The id is the `id` on the section (`<DeskSection id="items">`); a test keeps ids unique and slot safe.
The component receives `form`, `custom` (your Custom Field values, read and write), `doc` and, on the
Quotation form, `setTerms(text)`. Detail pages offer a few named anchors too, and their components
receive `doc`, `persist(values)` and `reload()`:

    detail.Quotation.before.lines / detail.Quotation.after.lines
    detail.Assembly.after.summary

If a position you need is not addressable, use the page's `top` / `bottom` slot, or `views.wrap` /
`views.override` for a page you are replacing on purpose.

## The side panel and app-wide components (SDK 1.7)

The side panel has two groups:

| Group | Holds | Behaviour |
| --- | --- | --- |
| `main` (title "BuildSuite") | My Work (order 10, Core's Home with the open to-do count), Insights (order 40, leadership), then your items by `order` | always open |
| `workspaces` | Core's workspaces in their registry order, then your items | collapsible, closed by default, remembered per person; opens on its own while the current page is inside it |

Add an item with `sdk.nav.add`:

    sdk.nav.add({
      key: "park",                  // unique within your extension; the same key again replaces the item
      label: __("Ask Park"),
      icon: "sparkles",             // a Core icon name, or SVG markup for a 24x24 outline icon
      to: "/park",                  // a route in the app (yours or Core's)
      order: 20,                    // in "main": between My Work (10) and Insights (40)
      group: "main",                // "main" (default) or "workspaces"
      badge: () => countWaiting(),  // optional: a number, or a function (async allowed) returning one
      when: (ctx) => ctx.roles.includes("Projects Manager"),  // optional; ctx = { roles, isAdmin, canRead }
    });

- An item shows only when its route would open for the user: Core asks the router's own guards
  (`meta.workspace`, `meta.requiresAdmin`, `meta.cap`, gated reports), the same rules as a deep link.
  An item whose route does not exist is not shown. `when` can only hide more.
- A badge function is called on every navigation and every minute; a count of 0 hides the pill. The
  pill is hidden in the collapsed rail.
- `sdk.nav.setGroupTitle("main", "Park")` renames the leading group, e.g. to your product's name.

`shell.overlay` is a slot the app shell mounts once, outside every page, for components that belong
to the whole app: a floating button, a side panel beside the current page. It stays mounted across
navigation, so it keeps its state, and receives `{ routeName, routePath }` as props:

    sdk.slots.add("shell.overlay", AskButton, { when: (ctx) => ctx.routeName !== "park" });

Position it yourself (`fixed`, Core's z-index scale: the sidebar drawer is 50, dropdowns 55-56) and
use Core's colour tokens so it follows dark mode.

## Slots on the BOQ page (SDK 1.8)

The BOQ detail page (`/boq/<name>`) has three slots of its own, besides its `page.boq-detail.top` /
`.bottom`. Each renders nothing when no app fills it, so the page looks the same without them.

| Slot | Where | Props |
| --- | --- | --- |
| `boq.detail.toolbar` | the toolbar above the tree, at its end, just before "+ Add Group" | `boq`, `isEditable` |
| `boq.item.actions` | each item row's actions, the box that appears at the row's end on hover, before Edit / Delete | `item`, `boq`, `isEditable` |
| `boq.detail.side` | a column beside the tree on wide screens (1280px and up, 20rem wide); below the tree on narrower ones | `boq`, `isEditable` |

- `boq` is the page's BOQ: `{ id, status, revision, title, projectId, customer, preparedBy,
  preparedDate, approvedBy, approvedDate, baseRevisionId, sourceScoId }`.
- `item` is the tree's item: `{ id, code, description, unit, plannedQty, rate, plannedAmount,
  workPackageId, taskId, costHead, assemblyId, ... }`.
- `isEditable` is true while the BOQ is a Draft. Core's own Edit / Delete need it; your components
  are shown on approved (read-only) BOQs too, so check it yourself if your action changes the BOQ.
- A click inside `boq.item.actions` does not open or close the row.

Example:

    const { h } = sdk.vue;

    sdk.slots.add("boq.detail.toolbar", {
      props: ["boq", "isEditable"],
      setup: (props) => () =>
        h("button", { type: "button", class: "desk-link text-xs",
          onClick: () => sendToEstimator(props.boq.id) }, __("Send to estimator")),
    });

    sdk.slots.add("boq.item.actions", {
      props: ["item", "boq"],
      setup: (props) => () =>
        h("button", { type: "button", class: "px-1.5 py-0.5 text-xs hover:bg-ink-50",
          title: __("Price check"), onClick: () => priceCheck(props.item.code) }, "₹?"),
    }, { when: (ctx) => ctx.boq?.status === "Draft" });

    sdk.slots.add("boq.detail.side", BoqNotesPanel);   // receives { boq, isEditable }

## Writing components as .vue files (the build kit)

`frontend/sdk-kit/vite.mjs` builds an extension written with single-file components into one
`extension.js` (and `extension.css`). It does not bundle Vue, the router or Core: `vue`, `vue-router`,
the Desk controls, `usePermissions`/`useDoctypeMeta`/…, `__`, `showToast`, `fmtCurrency`, `fmtDate`,
`parseFrappeError` and `frappeRequest` all resolve to Core's own copies at runtime. Any other `@/…`
import fails the build, so an extension cannot depend on Core internals. See ep_custom's `frontend/` for
a complete example (`vite.config.mjs`, `src/style.css` with `@tailwind utilities;`). Declare the built
file in hooks.py with `buildsuite_frontend_extensions` (`"min_sdk": "1.5"`).

## Backend hooks: the BOQ (SDK 1.8)

An app extends the BOQ from Python by listing functions under these names in its own `hooks.py`.
Every installed app's functions run, in install order. With nothing listed, Core behaves exactly as
before. The helpers are imported from `buildsuite_core.sdk`, not from Core's modules.

| Hook | Called with | Returns | When |
| --- | --- | --- | --- |
| `buildsuite_boq_revision_created` | `(src_boq, new_boq)` (names) | nothing | after a revision is created and its tree copied and totalled |
| `buildsuite_boq_margin_tax` | `((margin, tax), boq_doc, planned)` | `(margin, tax)` | on every BOQ save, in place of the margin % / tax % maths; the per-Work-Package split then allocates what you return |
| `buildsuite_boq_contract_value` | `(value, boq_doc)` | `value` (changed) | whenever bids or projects read the BOQ's value (below) |
| `buildsuite_boq_item_rolled_up` | `(item_name)` | nothing | after a BOQ Item's rate and amounts are rolled up from its sub-items (written straight to the database, so no `doc_events` fire), before the BOQ totals are recomputed |

Functions that return a value are chained: each gets the previous one's result. Returning `None`
leaves the value unchanged.

    # acme/hooks.py
    buildsuite_boq_revision_created = ["acme.boq.copy_site_notes"]
    buildsuite_boq_contract_value = ["acme.boq.contract_value"]

    # acme/boq.py
    def contract_value(value, boq):
        value.margin_percent = boq.custom_negotiated_margin or value.margin_percent
        value.contract_value = value.planned_amount * (1 + value.margin_percent / 100)
        return value

**Helpers** (`from buildsuite_core.sdk import ...`):

- `require_boq_write(boq)`: raises `frappe.PermissionError` unless the user may write the BOQ (a name
  or doc). The same check Core's BOQ endpoints use.
- `require_boq_draft(doc)`: raises unless the BOQ is a Draft, the only status whose lines may change.
- `get_boq_contract_value(boq)`: `{planned_amount, margin_percent, margin_amount, tax_percent,
  tax_amount, contract_value}` after your `buildsuite_boq_contract_value` hooks. A Tender or
  Quotation raised from the BOQ applies `margin_percent` / `tax_percent` to its lines; a project
  created from the BOQ without an offer takes `contract_value` (with an offer, the offer's value).

**Copying custom fields.** A revision or clone copies every field of the BOQ, its groups, items and
sub-items, custom fields and an item's child tables included. Mark a custom field **No Copy** to keep
it out of copies. Status, lineage, people, dates and totals always start afresh.

**Sub-item rates.** A sub-item linked to a Rate Master copies the master's rate and unit when the
link is made or changed. Later saves, revisions and clones keep that snapshot. Taking today's rates is
the explicit **Refresh rates from Rate Master** action (`api.boq.refresh_rates`). Tick
`rate_overridden` to keep a sub-item's own rate (Refresh rates leaves it alone), or override
`BOQSubItem._snapshot_rate_master()` with `extend_doctype_class` to take the rate from elsewhere.

**Workflow settings** (Project Settings, "BOQ workflow"; both off by default):
*Require submission before approval* makes `approve_boq` refuse a Draft. *Disable assembly
explosion* makes `explode_item` refuse, keeps a template import's rate instead of exploding, and
hides the explode action on the BOQ page.

## Persona home kind (SDK 1.8)

`Persona.home_kind` (Owner / Office / Site) decides what My Work shows a persona: Owner the whole
business, Office its projects' plan and paperwork, Site the work assigned to it. Set it on a custom
persona (in a fixture or patch) to give it a home. Blank uses the built-in default
(`buildsuite_core.utils.persona.DEFAULT_HOME_KIND`), so the built-in personas behave as before.

The Dashboard (`/dashboard`) follows it too: a persona without a dashboard of its own gets the
Director's (Owner), the Project Manager's (Office) or the Site Engineer's (Site, or no kind).

## Workspaces: shortcuts and overrides (SDK 1.9)

Every BuildSuite workspace page renders its shortcut tiles from records (**BuildSuite Workspace
Shortcut**), not from code. Core seeds its own (marked **Standard**), a site edits them all in
**Settings › Workspace Setting**, and your app adds or hides them from its own `hooks.py`.

A shortcut has a label, an icon (a Core icon name such as `wrench`, see `WORKSPACE_ICON_NAMES` in
`frontend/src/utils/workspaceIcons.js`), an optional description and group heading (`section`), a sort
order, an Enabled flag, and where it goes:

- **Route**: an in-app path, filters included (`/tasks?status=Open`, `/procurement/material-requests/new`).
  A person sees it when they may open it: read permission on the DocType behind the route
  (`permissions/resource_map.SHORTCUT_ROUTE_RESOURCES`), or the roles of a bespoke report's anchor. A
  route with neither (a dashboard, your own page) shows to whoever sees the workspace.
- **External URL**: an `http(s)` address, opened in a new tab (`rel="noopener"`), shown to whoever sees
  the workspace.

**Adding and hiding shortcuts.** List them per workspace (its slug: `site-execution`, `sales`,
`estimation`, `procurement`, `stock`, `subcontract`, `workforce`, `equipment`, `project-finance`, or
any BuildSuite Workspace record):

    # acme/hooks.py
    buildsuite_workspace_shortcuts = {
        "procurement": [
            {"label": "Vendor Portal", "url": "https://vendors.acme.test", "icon": "building-2"},
            {"label": "Site Diaries", "route": "/acme/diaries", "sort_order": 15},
            {"label": "Delivery Notes", "route": "/acme/delivery-notes", "section": "Acme"},
            {"label": "Suppliers", "hidden": 1},
        ],
    }

Keys: `label` (required), `route` or `url`, and optionally `icon`, `description`, `section`,
`sort_order` (Core numbers its tiles from 1; yours default to 101, 102, … after them), `link_type`
(`"Route"` / `"External URL"`, inferred from `url`) and `hidden`.

- The shortcuts are synced when your app is installed (Frappe's `after_app_install`) and after every
  migrate. A shortcut is created only when the workspace has none with that label, tagged with your
  app (`app`), so a site's edits to it are kept and nothing is duplicated.
- `"hidden": 1` with the label of an existing shortcut (Core's or another app's) turns it off once,
  the first time your app applies it, and records that (`hidden_by_app`). A site that turns it back
  on keeps it on.
- Uninstalling your app (`after_app_uninstall`) deletes the shortcuts it added and turns back on the
  ones it hid.
- In Workspace Setting your shortcuts carry your app's tag: a site may turn them off and reorder them,
  but not edit or delete them.

**Hiding a workspace or replacing its landing page.**

    # acme/hooks.py
    buildsuite_workspace_overrides = {
        "equipment": {"hidden": 1},
        "stock": {"route": "/acme/stock"},
    }

Overrides apply when the workspace list is read (`get_visible_workspaces`), so nothing is written:
they survive migrates and end when your app is uninstalled. A hidden workspace leaves the side
panel, the app switcher and the landing pages for everyone, and its landing route redirects home.
A `route` (an in-app path) replaces where the workspace's entry opens, and its own landing route
(e.g. `/stock`) redirects there; its other pages are unchanged. Register the page itself with your
extension (`sdk.routes.add`). To keep Core's route but draw a different page there, use
`sdk.views.override("<route name>", Component)` instead (the landing route names are the slugs, e.g.
`stock`, `site-execution`).

The workspace records themselves (label, icon, order, who sees them) stay site data: Core's seed
creates missing ones and fills empty fields but never overwrites a site's changes.

## Slots on the workspace pages (SDK 1.10)

Every BuildSuite workspace landing page (`site-execution`, `sales`, `estimation`, `procurement`,
`stock`, `subcontract`, `workforce`, `equipment`, `project-finance`) has these slots, so an app can
add a widget (a count, pending approvals, a chart) to a Core workspace:

| Slot | Where |
| --- | --- |
| `workspaces.top` | every workspace page, under the title (before the dashboard tile) |
| `workspace.<slug>.top` | that page, under the title, after `workspaces.top` |
| `workspace.<slug>.shortcuts.after` | that page, right after its shortcut tiles |
| `workspace.<slug>.bottom` | that page, after its last group (Reports) |

Each component gets these props: `workspace` (the slug), `label` (the workspace's label), `access`
(the user's access hint on it: `full`, `read`, `approve`, `create-own`, `self-service`, ...) and
`route`. `shortcuts.after` also gets `shortcuts`, the tiles this user sees
(`[{ label, icon, route, external, description, section, app }]`). An empty slot renders nothing.

    // acme extension.js
    export default function register(sdk) {
        const { h } = sdk.vue;
        sdk.slots.add("workspace.procurement.top", {
            props: ["workspace", "access"],
            setup: (p) => () => h(PendingApprovals, { workspace: p.workspace }),
        });
        sdk.slots.add("workspaces.top", Banner, { when: (ctx) => ctx.access === "full" });
    }

The `when` option (as for every slot) receives the same props, so a widget can show on some
workspaces or to some users only.

## Workflow notifications on your document types (SDK 1.11)

Core's team-scoped workflow notifications (a bell and an email to the people who can act next,
limited to the project team, and the alert when nobody can act) run on the document types Core
ships workflows for. Add your own types in your app's `hooks.py`:

    doc_events = {
        "Pioneer Budget": {
            "on_change": "buildsuite_core.sdk.workflow.notify_on_workflow_change",
        },
    }

A workflow on that type then behaves like Core's: tick **Team-scoped Notifications** on the
Workflow and **Send Email On State** on the states where someone has to act. Registering a type
Core already lists is harmless: each state change is notified once. Details:
`docs/workflow-notifications.md`.

## Slots on My Work, the home page (SDK 1.12)

My Work (`/home`) is every role's home. Add widgets to it with `sdk.slots.add(name, Component)`:

| Slot | Where |
| --- | --- |
| `my-work.top` | above the Today / This week / This month tabs |
| `my-work.headline.after` | under the headline |
| `my-work.lists.after` | after the lists |
| `my-work.side` | under the to-dos |

Each component gets the props `{ horizon, persona, homeKind }`: the open tab (`today`, `week`,
`month`), the user's persona slug and its home kind (`Owner`, `Office`, `Site`, or null; see
"Persona home kind"). Use `when` to show a widget to some kinds only:

    sdk.slots.add("my-work.side", BudgetAlerts, {
        when: ({ homeKind }) => homeKind === "Owner" || homeKind === "Office",
    });

`page.app-home.top` / `.bottom` (every page has them) still work and sit outside My Work's layout.

## A workspace without a page of its own (SDK 1.13)

Your app can add a workspace without writing its landing page. Ship a **BuildSuite Workspace**
record (a fixture or a patch: slug, label, sort order, the roles that see it) and leave **Route**
empty. The workspace then opens Core's generic workspace page at `/workspaces/<slug>`, which shows:

- the label and description from the record;
- its shortcuts (add them with the `buildsuite_workspace_shortcuts` hook, or a site adds them in
  Workspace Setting), its Records and its Reports groups (Workspace Setting);
- the workspace slots `workspaces.top`, `workspace.<slug>.top`, `workspace.<slug>.shortcuts.after`
  and `workspace.<slug>.bottom`, for your own widgets.

A route the app has no page for (for example `/pioneer-budget`, set before your page exists) opens
the same page, and the side panel lists the workspace instead of hiding it. When you later add a
page at that route (`sdk.routes.add`), it takes over, and `/workspaces/<slug>` sends people to it.
As on every workspace, only users whose roles are on the record see it.

## Tabs on the Project page (SDK 1.14)

Add a tab to the Project page (budget, schedule, daily reports, billing, closure, ...) with
`sdk.project.addTab`:

    sdk.project.addTab({
        id: "budget",
        label: "Budget",
        component: BudgetTab,
        order: 35,
        count: ({ projectId }) => budgetLines.value[projectId]?.length ?? null,
        when: ({ project }) => project.status !== "Cancelled",
    });

- `id` names the tab and opens it from a link: `/core/projects/<project>#budget`. Core's own ids
  (`overview`, `subprojects`, `work-packages`, `tasks`, `stage-planning`, `boq`, `scos`,
  `attachments`, `team`) are refused with a console warning, and so is an id another app took.
  The same id again from your app replaces the tab.
- `label` is translated with `__()` when shown.
- `order` places the tab among Core's: Overview 10, Subprojects 20, Work Packages 30, Tasks 40,
  Stage Planning 50, BOQ 60, Scope Changes 70, Attachments 80, Team 90. An equal order goes after
  Core's tab; no order puts the tab after all of them.
- `count(ctx)` returns the number shown as "(N)" after the label, or null for none. It is read
  whenever the tab bar is drawn, so keep it cheap (read a value you loaded, don't fetch).
- `when(ctx)` hides the tab when it returns false. A link to a hidden tab opens Overview.

`ctx`, and the component's props, are `{ project, projectId }`. `projectId` is the Project's
name. `project` is a frozen copy of what the page loaded:

| Key | Holds |
| --- | --- |
| `id`, `code`, `name` | the Project name, its project ID, its title |
| `client`, `company`, `location` | customer, company, location |
| `status`, `priority` | the shown status and the priority |
| `type`, `projectType` | the project category and the ERPNext project type |
| `startDate`, `endDate` | expected start and end (`YYYY-MM-DD`, or null) |
| `budget`, `progress` | estimated costing and percent complete |
| `pm` | the project manager's user id |
| `isGroup`, `parentId` | whether it can hold subprojects, and its parent project |
| `custom` | your app's Custom Fields on Project (`sdk.doctype("Project").on({ fields })`) |

The tab renders inside a boundary: if it fails, only the tab's panel goes blank (the error is in
the console) and the rest of the page works. A failing `count` or `when` is logged and treated as
no count / hidden.

App tabs are not in **Page tabs** (Project Settings, or the "..." menu on a project): those
settings cover Core's tabs only. Whether an app tab shows is up to `when` and your app's own
permissions: check them in `when` (e.g. with `sdk.composables.usePermissions()`), and load the
tab's data through endpoints that check permission.

## Approval kinds in Review (SDK 1.15)

Review (and My Work's "needs you" rows) lists the decisions waiting on the signed-in person. Add
your own document types to it in your app's `hooks.py`:

    buildsuite_review_kinds = ["pioneer.review.kinds"]

Each entry names a function that returns a list of kinds (a function, so it can translate its
labels and read its settings):

    from frappe import _

    def kinds():
        return [
            {
                "key": "indent",
                "doctype": "Pioneer Indent",
                "label": _("Indents"),
                "one": _("Indent"),
                "fields": ["required_by", "total"],
                "title_field": "purpose",
                "by": "requested_by",
                "route": "/pioneer/indents/{name}",
                "checks": "pioneer.review.indent_checks",
            },
        ]

    def indent_checks(doc):
        return [{"ok": doc.total < 100000, "text": _("Under the site's spending limit")}]

| Key | Meaning |
| --- | --- |
| `key` | unique, without a colon; not one of Core's (`mr`, `stage`, `sco`, `boq`, `mb`, `expense`, `petty`) |
| `doctype` | the document type; it needs an **active Workflow** |
| `label`, `one` | the kind chip ("Indents") and one item ("Indent · IND-0001") |
| `fields` | optional: extra fields to read |
| `title_field` | optional: the item's title (default: the DocType's title field, else the name) |
| `by` | optional: the field holding who raised it (default `owner`): "Waiting on others" and send back use it |
| `route` | optional: the record's page in your app, with `{name}` (default: the generic record view) |
| `checks` | optional: a function `fn(doc)` returning `[{ "ok": bool, "text": str }]`, shown as "Review checked" |

It works like Core's material requests and stage plans. A record waits while it is in a review
state of the workflow (a state with an approve and a reject or send-back transition out of it). A
person sees it when they can read the document type and the workflow lets them take one of those
transitions (role, condition, self-approval). Approve and Send back run the workflow's
transitions; Send back also keeps the reason as a comment and gives the requester a to-do.

A kind whose key or document type is already in Review, or whose document type is missing or has
no active workflow, is left out with a warning in the log; Review keeps working. Each kind adds the
same queries as Core's workflow kinds, so keep `checks` cheap: it runs for each item on the page.
