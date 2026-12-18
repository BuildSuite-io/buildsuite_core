// The public JS SDK. An extension receives one of these in its `register(sdk)` call; this file is
// the whole contract. Anything not reachable from here is private and may change in any release.
// Bump SDK_VERSION's major when the surface changes incompatibly, its minor when it only grows
// (the Python SDK carries the same number: buildsuite_core.sdk.SDK_VERSION).

import * as vue from "vue";
import * as vueRouter from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskList from "@/components/desk/DeskList.vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import ExtensionFormScope from "@/components/ExtensionFormScope.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useDoctypeMeta } from "@/composables/useDoctypeMeta";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { useFormErrors } from "@/composables/useFormErrors";
import { useConfirm } from "@/composables/useConfirm";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { showToast } from "@/utils/appToast";
import { fmtCurrency, fmtDate } from "@/utils/format";
import { parseFrappeError } from "@/utils/frappeError";
import { frappeRequest } from "frappe-ui-frappe-request";
import { __ } from "@/utils/translate";
import { decorateRecord } from "@/data/search";
import {
	addSlot,
	addWorkspaceTile,
	addDocHooks,
	addSettingsTile,
	addNavItem,
	setNavGroupTitle,
	FieldErrors,
	setViewOverride,
	setViewWrapper,
	addProjectTab,
} from "@/sdk/registry";

export const SDK_VERSION = "1.15"; // 1.1: views.override/wrap, doctype().on, form slots; 1.2: settings.addTile, useExtensionFields; 1.3: doctype().on({ listColumns }); 1.4: site-level customisations; 1.5: section anchors, detail anchors, shared runtime for built extensions; 1.6: field rules, field anchors, field-level errors, form scopes, list sorting / preset filters / more lists; 1.7: nav.add / nav.setGroupTitle, the shell.overlay slot, utils.recordRoute; 1.8: BOQ page slots, BOQ backend hooks; 1.9: workspace shortcut + override hooks; 1.10: workspace page slots; 1.11: workflow notifications on an app's own document types (Python); 1.12: My Work slots with persona and home kind; 1.13: generic workspace page; 1.14: project page tabs; 1.15: Review approval kinds from apps (Python)

/** The parts every extension shares, the same for all of them. Also published as
 *  globalThis.__buildsuite before extensions load, so an extension built with its own bundler
 *  (frontend kit: vite plugin) resolves `vue`, `vue-router` and `@/…` imports to Core's copies. */
export const runtime = {
	// Core's own copies of Vue and the router, so an extension shares one reactivity system and
	// one router with the app instead of bundling a second.
	vue,
	vueRouter,

	// Reusable controls, the same ones Core's own pages are built from.
	controls: {
		DeskPage,
		DeskForm,
		DeskSection,
		DeskField,
		DeskInput,
		DeskSelect,
		DeskTextarea,
		DeskLinkPicker,
		DeskActionBar,
		DeskList,
		ExtensionSlot,
		ExtensionFormScope,
	},

	composables: {
		usePermissions,
		useDoctypeMeta,
		useDocTypeList,
		useFormErrors,
		useConfirm,
		useActiveCompany,
		useExtensionFields,
	},

	// `request` calls a whitelisted method: request({ url: "app.module.fn", params }).
	utils: {
		__,
		showToast,
		fmtCurrency,
		fmtDate,
		parseFrappeError,
		request: frappeRequest,
		FieldErrors,
		// (1.7) The app route that opens a record: its own page for the record types Core has one
		// for, else the generic record view. recordRoute("Material Request", "MAT-MR-0001").
		recordRoute: (doctype, name) => decorateRecord({ doctype, name }).to,
	},
};

/** The SDK object handed to one extension. `router` is the app router (routes are added to it). */
export function createSdk(extension, router) {
	return {
		version: SDK_VERSION,
		extension,
		FieldErrors,

		...runtime,

		routes: {
			/** A page inside the app shell: a vue-router record. `meta` guards apply as for Core
			 *  routes (meta.requiresAdmin, meta.workspace, meta.cap). */
			add(route) {
				if (!route?.path || !route?.component) {
					throw new Error("routes.add needs a path and a component");
				}
				router.addRoute("shell", route);
			},
		},

		slots: {
			/** Add a component to a named slot. Every page built on DeskPage (most of them) has page.<route-name>.top and
			 *  page.<route-name>.bottom (DeskPage). `opts.when(context)` shows it conditionally;
			 *  `opts.order` sorts several extensions.
			 *  shell.overlay (1.7) is mounted once by the app shell, outside every page, for app-wide
			 *  components such as a floating button or a side panel; it stays mounted across
			 *  navigation, so it keeps its state. Its context is { routeName, routePath }. */
			add(name, component, opts) {
				addSlot(extension, name, component, opts);
			},
		},

		views: {
			/** Replace a Core page. `name` is its route name (see the router). */
			override(name, component) {
				setViewOverride(extension, name, component);
			},
			/** Render around a Core page. The wrapper gets the route's props plus `original`:
			 *  render it with h(props.original, attrs). */
			wrap(name, wrapper) {
				setViewWrapper(extension, name, wrapper);
			},
		},

		/** Hooks on the generic DocType form: sdk.doctype("ToDo").on({ defaults, onLoad,
		 *  beforeSave(payload, form), afterSave(doc, { isNew }) }). "*" matches every doctype.
		 *  defaults(form, context) and onLoad(form, doc, context) also get the form's context, whose
		 *  `custom` holds the extension's Custom Field values (write them to set defaults).
		 *  Slots on that form: form.<DocType>.top and form.<DocType>.bottom, and beside every section
		 *  that has an id: form.<DocType>.before.<id> / .after.<id> (e.g. form.Quotation.after.items).
		 *  Detail pages: detail.Quotation.before.lines / .after.lines, detail.Assembly.after.summary
		 *  (the component gets `doc`, `persist(values)` and `reload()`).
		 *  List columns: on({ listColumns: [{ field, label, align?, render?(value, row) }] }) adds a
		 *  column to that doctype's lists (any list whose rows are keyed by the document name); it is
		 *  also a sort option on server-paged lists. on({ listFilters: [{ label, filters }] }) offers a
		 *  one-click preset filter chip above that doctype's list (filters: a Frappe filter list or a function).
		 *  Fields (1.6): every field of a bespoke form has a name (docs/extension-sdk-form-fields.md).
		 *  on({ fieldRules: { <name>: { hidden, readOnly, label, hint, required } } }) changes how a
		 *  Core field behaves; a rule may be a function of the form context, e.g.
		 *  { region: (ctx) => ({ required: ctx.form.project_type === "Commercial" }) }. A field Core
		 *  requires cannot be hidden. Slots beside one field: form.<DocType>.before.field.<name> /
		 *  .after.field.<name>. To put a message under a field from beforeSave:
		 *  throw new sdk.FieldErrors({ region: "Pick a region" }). */
		doctype(doctype) {
			return {
				on(hooks) {
					addDocHooks(extension, doctype, hooks);
				},
			};
		},

		settings: {
			/** A tile on the Settings page: addTile("Acme", { label, to, description?, icon? }).
			 *  A page that is just a Single DocType needs no JavaScript: declare it in hooks.py
			 *  (buildsuite_settings_pages) instead. */
			addTile(group, tile) {
				addSettingsTile(extension, group, tile);
			},
		},

		workspaces: {
			/** A tile on a workspace landing: { label, to, description?, icon? }. */
			addTile(workspace, tile) {
				addWorkspaceTile(extension, workspace, tile);
			},
		},

		nav: {
			/** An item in the side panel (1.7): { key, label, icon?, to, order?, group?, badge?, when? }.
			 *  `group` is "main" (default: the leading group; Core's My Work is order 10 and Insights
			 *  40) or "workspaces" (after Core's workspaces). `icon` is a Core icon name (e.g.
			 *  "sparkles") or SVG markup for a 24x24 outline icon. `badge` is a number, or a function
			 *  (async allowed) returning one; it is re-read on every navigation and every minute, and
			 *  hidden at 0. `when(context)` hides the item when it returns false; context is
			 *  { roles, isAdmin, canRead }. The item also shows only when its route would open for the
			 *  user (the router's guards). The same key again replaces the item. */
			add(item) {
				addNavItem(extension, item);
			},
			/** Rename a side panel group: setGroupTitle("main", "Park"). Core's default is "BuildSuite". */
			setGroupTitle(group, title) {
				setNavGroupTitle(extension, group, title);
			},
		},

		project: {
			/** A tab on the Project page (1.14): { id, label, component, order?, count?, when? }.
			 *  The component gets { project, projectId } (project: a frozen copy of what the page
			 *  loaded, see docs/extension-sdk-guide.md). `order` places it among Core's tabs
			 *  (Overview 10, Subprojects 20, ... Team 90; a tie goes after Core's; none: after all
			 *  of them). count(ctx) returns the "(N)" after the label, or null; when(ctx) hides the
			 *  tab when false; ctx is { project, projectId }. Opens by hash (#<id>). Core's tab ids
			 *  are refused. The same id again replaces the tab. */
			addTab(tab) {
				addProjectTab(extension, tab);
			},
		},
	};
}
