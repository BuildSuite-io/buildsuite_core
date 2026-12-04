// The extension registries: what installed apps have added to the SPA. Reactive, so a page that
// renders a slot or a tile group updates when an extension registers (including a later one).
// Core reads these through ExtensionSlot / WorkspaceReportsSection; extensions write them through
// the SDK object they receive (sdk/index.js), never directly.

import { shallowReactive, markRaw } from "vue";

const slots = shallowReactive({}); // slot name -> [{ id, extension, component, when }]
const workspaceTiles = shallowReactive({}); // workspace slug -> [{ id, extension, ...tile }]
let nextId = 1;

export function addSlot(extension, name, component, opts = {}) {
	if (!name || !component) throw new Error("slots.add needs a slot name and a component");
	const item = {
		id: `${extension}:${name}:${nextId++}`,
		extension,
		component: markRaw(component),
		when: typeof opts.when === "function" ? opts.when : null,
		order: Number(opts.order) || 0,
	};
	slots[name] = [...(slots[name] || []), item].sort((a, b) => a.order - b.order);
}

export function slotsFor(name) {
	return slots[name] || [];
}

export function addWorkspaceTile(extension, workspace, tile) {
	if (!workspace || !tile?.label || !tile?.to) {
		throw new Error("workspaces.addTile needs a workspace slug and a tile with label and to");
	}
	const list = workspaceTiles[workspace] || [];
	if (list.some((t) => t.extension === extension && t.to === tile.to)) return;
	workspaceTiles[workspace] = [...list, { id: `${extension}:${tile.to}`, extension, ...tile }];
}

export function tilesFor(workspace) {
	return workspaceTiles[workspace] || [];
}

// ---- Views: replace or wrap a Core page, by its route name --------------------------------------
const viewOverrides = {}; // route name -> component
const viewWrappers = {}; // route name -> component that renders props.original

function setView(table, kind, extension, name, component) {
	if (!name || !component) throw new Error(`views.${kind} needs a route name and a component`);
	if (table[name]) {
		console.warn(
			`[buildsuite] "${extension}" replaces an earlier views.${kind} for "${name}"`
		);
	}
	table[name] = markRaw(component);
}

export const setViewOverride = (extension, name, component) =>
	setView(viewOverrides, "override", extension, name, component);
export const setViewWrapper = (extension, name, component) =>
	setView(viewWrappers, "wrap", extension, name, component);
export const viewOverride = (name) => viewOverrides[name] || null;
export const viewWrapper = (name) => viewWrappers[name] || null;

// ---- DocType hooks: defaults / onLoad / beforeSave / afterSave on the generic form --------------
const docHooks = {}; // doctype ("*" for every one) -> [{ extension, ...hooks }]
const HOOKS = ["defaults", "onLoad", "beforeSave", "afterSave"];

export function addDocHooks(extension, doctype, hooks) {
	if (!doctype || !hooks) throw new Error("doctype(...).on needs a doctype and a hooks object");
	const unknown = Object.keys(hooks).filter(
		(k) =>
			k !== "fields" &&
			k !== "listColumns" &&
			k !== "listFilters" &&
			k !== "fieldRules" &&
			!HOOKS.includes(k)
	);
	if (unknown.length) throw new Error(`unknown DocType hook(s): ${unknown.join(", ")}`);
	for (const [field, rule] of Object.entries(hooks.fieldRules || {})) {
		if (typeof rule === "function") continue; // checked when it runs
		const bad = Object.keys(rule || {}).filter((k) => !FIELD_RULE_KEYS.includes(k));
		if (bad.length) {
			throw new Error(
				`fieldRules.${field}: unknown rule(s) ${bad.join(
					", "
				)} (allowed: ${FIELD_RULE_KEYS.join(", ")})`
			);
		}
	}
	for (const preset of hooks.listFilters || []) {
		if (
			!preset?.label ||
			!(Array.isArray(preset.filters) || typeof preset.filters === "function")
		) {
			throw new Error(
				"listFilters needs { label, filters } (filters: a Frappe filter array or a function)"
			);
		}
	}
	(docHooks[doctype] ||= []).push({ extension, ...hooks });
}

// ---- Field rules: change how a Core field behaves on a form (SDK 1.6) ---------------------------
export const FIELD_RULE_KEYS = ["hidden", "readOnly", "label", "hint", "required"];

/** The error an extension throws from beforeSave to put a message on specific fields:
 *  throw new FieldErrors({ region: "Pick a region" }). The form shows each message under its field
 *  and stops the save; `message` (default: the first one) is the toast. */
export class FieldErrors extends Error {
	constructor(errors, message) {
		const list = Object.values(errors || {}).filter(Boolean);
		super(
			message ||
				(list.length > 1
					? `${list[0]} (+${list.length - 1} more)`
					: list[0] || "Check the form")
		);
		this.name = "FieldErrors";
		this.errors = { ...errors };
	}
}

/** The rule the extensions set for one field of a doctype's form, merged in registration order
 *  (later wins). A rule may be a function of the form context, so it can depend on other fields:
 *  fieldRules: { region: (ctx) => ({ required: ctx.form.project_type === "Commercial" }) }. */
export function fieldRule(doctype, name, context) {
	const out = {};
	for (const entry of [...(docHooks["*"] || []), ...(docHooks[doctype] || [])]) {
		let rule = entry.fieldRules?.[name];
		if (typeof rule === "function") {
			try {
				rule = rule(context);
			} catch (error) {
				console.warn(
					`[buildsuite] extension "${entry.extension}" rule for ${name} failed`,
					error
				);
				rule = null;
			}
		}
		if (!rule || typeof rule !== "object") continue;
		for (const key of FIELD_RULE_KEYS) if (key in rule) out[key] = rule[key];
	}
	return out;
}

/** The field names any extension has a rule for on a doctype. */
export function fieldRuleNames(doctype) {
	return [
		...new Set(
			[...(docHooks["*"] || []), ...(docHooks[doctype] || [])].flatMap((h) =>
				Object.keys(h.fieldRules || {})
			)
		),
	];
}

/** A field's current value on a form: an extension's Custom Field first, else the form's own model
 *  (under the field name, or its camelCase twin: forms name some keys fullDayHours, the field is
 *  full_day_hours). */
export function fieldValue(context, name) {
	if (context.custom && name in context.custom) return context.custom[name];
	const form = context.form || {};
	if (name in form) return form[name];
	return form[name.replace(/_(\w)/g, (_, c) => c.toUpperCase())];
}

/** The Custom Field names the extensions declare for a doctype (hooks.fields). */
export function docFields(doctype) {
	return [
		...new Set(
			[...(docHooks["*"] || []), ...(docHooks[doctype] || [])].flatMap((h) => h.fields || [])
		),
	];
}

/** The extra list columns the extensions declare for a doctype (hooks.listColumns):
 *  [{ field, label, align?, render?(value, row) }]. Lists show them after Core's own columns. */
export function listColumns(doctype) {
	const seen = new Set();
	return [...(docHooks["*"] || []), ...(docHooks[doctype] || [])]
		.flatMap((h) => h.listColumns || [])
		.filter((c) => c?.field && !seen.has(c.field) && seen.add(c.field));
}

/** Preset filters the extensions offer on a doctype's lists (hooks.listFilters): chips above the list
 *  that narrow it with one click. [{ key, label, filters }] where filters is a Frappe filter list
 *  ([["field", "=", "value"], ...]) or a function returning one (called each time the list queries). */
export function listFilterPresets(doctype) {
	const seen = new Set();
	return [...(docHooks["*"] || []), ...(docHooks[doctype] || [])]
		.flatMap((h) => h.listFilters || [])
		.filter((p) => p?.label && !seen.has(p.label) && seen.add(p.label))
		.map((p) => ({ key: p.label, label: p.label, filters: p.filters }));
}

/** Run one hook of every extension registered for the doctype (and for "*"), in order. A failing
 *  beforeSave stops the save and shows its message; a failure in any other hook is logged only. */
export async function runDocHook(doctype, hook, ...args) {
	for (const entry of [...(docHooks["*"] || []), ...(docHooks[doctype] || [])]) {
		if (typeof entry[hook] !== "function") continue;
		try {
			await entry[hook](...args);
		} catch (error) {
			if (hook === "beforeSave") throw error;
			console.warn(`[buildsuite] extension "${entry.extension}" ${hook} failed`, error);
		}
	}
}

// ---- Settings tiles: a tile on the Settings page (for a page the extension registers itself) ----
const settingsTiles = shallowReactive([]); // { id, extension, group, label, to, description?, icon? }

export function addSettingsTile(extension, group, tile) {
	if (!group || !tile?.label || !tile?.to) {
		throw new Error("settings.addTile needs a group and a tile with label and to");
	}
	if (settingsTiles.some((t) => t.extension === extension && t.to === tile.to)) return;
	settingsTiles.push({ id: `${extension}:${tile.to}`, extension, group, ...tile });
}

export const settingsTilesList = () => settingsTiles;

// ---- Navigation: items in the side panel (SDK 1.7) ----------------------------------------------
// The side panel has a leading group ("main": My Work, Insights, then these) and a "workspaces"
// group (Core's workspaces, then these). DeskShell shows an item only when its route would open
// for the user (the router's own guards) and its `when` allows it.
export const NAV_GROUPS = ["main", "workspaces"];
const navItems = shallowReactive([]); // { id, extension, key, label, icon, to, order, group, badge, when }
const navGroupTitles = shallowReactive({}); // group key -> title an extension gave it

export function addNavItem(extension, item) {
	if (!item?.key || !item?.label || !item?.to) {
		throw new Error("nav.add needs { key, label, to }");
	}
	const group = item.group || "main";
	if (!NAV_GROUPS.includes(group)) {
		throw new Error(`nav.add: unknown group "${group}" (allowed: ${NAV_GROUPS.join(", ")})`);
	}
	const badge = item.badge ?? null;
	if (badge !== null && typeof badge !== "function" && typeof badge !== "number") {
		throw new Error("nav.add: badge must be a number or a function returning one");
	}
	if (item.when != null && typeof item.when !== "function") {
		throw new Error("nav.add: when must be a function");
	}
	const entry = {
		id: `${extension}:${item.key}`,
		extension,
		key: String(item.key),
		label: String(item.label),
		icon: item.icon || null,
		to: item.to,
		order: Number(item.order) || 0,
		group,
		badge,
		when: item.when || null,
	};
	// Registering the same key again replaces the item, so an extension can update it.
	const at = navItems.findIndex((n) => n.id === entry.id);
	if (at >= 0) navItems.splice(at, 1, entry);
	else navItems.push(entry);
}

export const navItemsList = () => navItems;

export function setNavGroupTitle(extension, group, title) {
	if (!NAV_GROUPS.includes(group) || !title) {
		throw new Error(`nav.setGroupTitle needs a group (${NAV_GROUPS.join(", ")}) and a title`);
	}
	if (navGroupTitles[group] && navGroupTitles[group] !== title) {
		console.warn(`[buildsuite] "${extension}" renames the "${group}" nav group`);
	}
	navGroupTitles[group] = String(title);
}

export const navGroupTitle = (group) => navGroupTitles[group] || null;
