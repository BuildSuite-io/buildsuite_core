# Insights

Insights is ask-a-question reporting. A user types a plain question, such as "supplier bill value by
supplier, top 8" or "tasks by status as a pie", and gets a chart or table built from live data. They
can reshape it with a follow-up ("as a pie", "for project X", "last month") or with the controls.

There is no AI model call. A local, rules-based parser turns the question into a structured query,
and an executor runs it over the user's own data in the browser. Every number is a real record. A
question the parser doesn't understand gets a message saying so, never a guess.

## Who can use it

- The page is at `/insights` (`frontend/src/views/InsightsView.vue`), in the side panel's main group.
- It is for **leadership**: `store.isLeadership`, which means one of BuildSuite Director,
  BuildSuite PM, System Manager or BuildSuite Administrator (`stores/index.js`, `LEADERSHIP_ROLES`).
  Anyone else is sent home.
- Each dataset is offered only when the user may read its doctype (`usePermissions().canRead`).
  Money fields at permission level 1 (a subcontractor bill's gross, a work order's total value) are
  only fetched when the user reads that level. Lists are read with the user's own permissions, so
  record rules (project team, owner, project scope) apply as everywhere else.

## How it works

```text
question ──parsePrompt──► QuerySpec ──runSpec──► chart / table
                             ▲
follow-up ──refineWithStore──┘
```

Three files:

| File | Role |
| --- | --- |
| `frontend/src/data/insightEngine.js` | The datasets, the parser and the executor |
| `frontend/src/composables/useInsightsData.js` | Fetches every dataset the user may read and shapes it into the `store` object the engine reads |
| `buildsuite_core/api/insights.py` | `line_dataset`: line-level rows (child tables) joined to their parent on the server |

### QuerySpec

```js
{ source, mode: "aggregate" | "list", measure, dimension,
  filters: { project, from, to, values, min, max }, viz, sort, limit }
```

- `measure`: `count`, `amount` (Value), `mandays`, `qty`.
- `viz`: `bar`, `column`, `line`, `donut`, `table`, `kpi`.

The parser and the executor are kept apart on purpose. If a model is added later, it only has to
produce a QuerySpec; the executor and the datasets stay as they are.

### Parser

`parsePrompt(prompt, store, base)` matches the question's words against each readable dataset's
`words` (with a small edit-distance tolerance for typos), then picks the measure, the dimension
("by month", "by supplier"), filters (project, date range, values, min and max), the chart type and
a limit ("top 8"). `refineWithStore(spec, prompt, store)` applies a follow-up to the current spec.

### Datasets

`DATASETS` in `insightEngine.js`. Each one declares:

- `label`, `words` (the terms that select it), `can(store)` (the read gate);
- `rows(store)` (live records), and accessors `date`, `amount`, `qty`, `project`;
- `measures`, `dims` (each with a label and a `get`), and `list` (columns and row shape for list
  mode).

Current datasets: Projects, Tasks, Stages, Subcontractor bills, Purchase orders, Progress entries,
Work packages, Scope changes, Work orders, Measurement books, Invoices, Supplier bills, Expenses,
Petty cash, Labour attendance, Items received, Material consumed, Item master, Machinery usage,
Field employees.

Header-level datasets are fetched in the browser with the list adapter (`pageLength: 0`, all rows).
Four line-level datasets (Items received, Material consumed, Expenses, Labour attendance) come from
`api/insights.line_dataset`. Child doctypes have no read permission of their own, so a direct client
read would fail. The endpoint reads the parents with `frappe.get_list` (the caller's permissions and
record rules), then joins only those parents' child rows.

### Starter questions

`ALL_PRESETS` (ready-made reports, shown when their dataset is readable, `availablePresets`) and
`SUGGESTIONS` (example prompts) give a first-time user something to click.

### Deep link

`/insights?q=<question>` runs the question on arrival, then clears the query string, so a link can
open straight on a report.

## Adding a dataset

1. Fetch the rows in `useInsightsData.js`, gated on a `canRead(...)` check, and expose them on the
   `store` object.
2. For child-table rows, add a branch to `line_dataset` that reads the parent with `get_list` and
   joins the children.
3. Add an entry to `DATASETS`: words, `can`, `rows`, the accessors, measures and dimensions.
4. Optionally add a preset to `ALL_PRESETS`.

## Charts

The charts are custom components inside `InsightsView.vue`. Bar, column and line show one series
in a single hue. Only the donut uses categorical colours.

## Not built

- A model-based fallback for questions the rules don't understand.
- Server-side aggregation. All grouping and totals run in the browser over the fetched rows, which
  is fine for current volumes but reads every row of each dataset.
