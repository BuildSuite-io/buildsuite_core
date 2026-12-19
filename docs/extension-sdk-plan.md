# Extension SDK: what is not built yet

Status: the SDK is built and merged (SDK 1.15). How to use it is in
[extension-sdk-guide.md](extension-sdk-guide.md). This file keeps only the parts of the original
design that are not built, and the decisions still open. Build an item when an extension needs it.

## Python SDK helpers

Designed as thin wrappers in `buildsuite_core.sdk`, not built:

- `seed_workflow(definition)`: Core's workflow seeding (`seed_workflows`), generalised for an app.
- `grant_permissions(doctype, role_map)`: an idempotent DocPerm helper that knows the permission
  matrix. It must only add what is missing, never re-apply the matrix on a live site.
- `register_report(name, roles, route)`: a report anchor plus access, so a report shows in the right
  workspace for the right roles.
- `register_workspace_tile(workspace, tile)`: server-side tiles. The `buildsuite_workspace_shortcuts`
  hook covers most of this need already.
- `default_company()` and `project_company(project)` exported through the SDK (today they are Core
  internals).
- A way for an app to add its DocTypes to the project scope registry
  (`permissions/project_scope.REGISTRY`) through the SDK.
- Test helpers: a base test class and persona logins for the permission matrix.

## Versioning

- A changelog for the SDK surface. Today the history is the comment on `SDK_VERSION` in
  `frontend/src/sdk/index.js`.
- A CI check that fails when the public surface (the `sdk` object, `buildsuite_core.sdk.__all__`, the
  hooks) changes without a version bump.

## Forms

- Reordering Core fields on a form.
- Field rules in site-level customisations (today rules come from apps only).
- Custom Field controls (`fields`) inside a form scope (`ExtensionFormScope`), for example the Task
  page's progress and dependency dialogs. Rules, slots, errors and save hooks already work there.
- A settings page that is a Single DocType gets the generic form layout only. A bespoke layout needs
  `views.override` or a page of the app's own.

## Lists

- Preset filters (`listFilters`) on the hand-built lists. Today they show on `DocTypeListView` lists
  only.
- A filter field defined by an extension that is not a field of the DocType.
- Saved views per user.

## Site-level customisations

The first slice is built (List Column, Form Field, Workspace Tile and Notice records). Not built:

- an editor or onboarding page (a person edits the JSON in the Desk list today);
- an AI authoring endpoint, and drag-and-drop;
- customisations per user or per role;
- more kinds: form sections, field order, field rules, list filters, saved views;
- versioning and export of a site's customisations;
- applying a change without a page reload.

Decided: site records stay data only. View overrides, wraps, DocType hooks and slot components stay
code in installed apps.

## Other registries

- Theme: an extension point for colours and branding. Designed as "later"; nothing built.

## Open decisions

1. **Trust.** Extension code shares Vue, the router and the store with full access. That is fine for
   apps the team or partners write. If customers or an AI author code, the SDK needs a restricted
   store facade and per-extension permissions. Decide before any code-authoring editor.
2. **Public surface size.** Start small: adding to the SDK is cheap, removing it needs a major
   version.

## Verification still to add

- The permission matrix tests with an extension installed.
- A migrate on a site with the demo extension installed leaves an admin's edits intact.
