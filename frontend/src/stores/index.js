// App-wide UI state: the persona, theme and active company (UI preferences kept in localStorage
// under their own keys), the sidebar workspaces, the badge counts, the Project tab template and the
// Company list. Records themselves are read from Frappe by each view (data/*Api.js, adapters).

import { defineStore } from "pinia";
import { useSessionStore } from "@/stores/session";
import { ROLES } from "@/data/roles";
import { getVisibleWorkspaces } from "@/data/workspaceSettingApi";
import { myUnreadTodoCount, myOpenTodoCount } from "@/data/todoApi";
import { getReviewCount } from "@/data/reviewApi";
import { myUnseenNotificationCount } from "@/data/notificationApi";
import { getProjectSettings, setProjectSettings } from "@/data/projectSettingsApi";
import {
	listCompanies,
	setActiveCompanyRemote,
	getCompanyContext,
	renameCompany,
} from "@/data/companyApi";
import { setDisplayCurrency } from "@/utils/format";
import { colourClass, colourNameForClass } from "@/utils/companyColours";
import { insertRecord, deleteRecord } from "@/data/doctypeRecordApi";
import {
	setActiveCompany as setActiveCompanyScope,
	setCompanyAwareness,
} from "@/composables/useActiveCompany";

// Deterministic colour for a company id → one of the existing Tailwind badge classes. Real
// Company records carry no colour field, so the switcher pill / list badge derive one from
// the docname via a stable char-sum hash (same id always maps to the same colour).
const COMPANY_COLOURS = [
	"bg-violet-600",
	"bg-blue-600",
	"bg-amber-600",
	"bg-emerald-600",
	"bg-rose-600",
	"bg-cyan-600",
	"bg-brand-600",
	"bg-ink-600",
];
function colourForId(id) {
	const key = String(id || "");
	let sum = 0;
	for (let i = 0; i < key.length; i++) sum += key.charCodeAt(i);
	return COMPANY_COLOURS[sum % COMPANY_COLOURS.length];
}

// A persona an admin created, in the shape of a ROLES entry (what currentRole returns).
function customPersonaRole(persona) {
	return {
		id: persona.id,
		name: persona.name,
		shortName: persona.name,
		description: "",
		color: "bg-ink-600",
	};
}

// The clickable prototype kept its demo records under this key; hydrate() clears it from
// browsers that still carry it.
const PROTOTYPE_DATA_KEY = "buildsuite:data:v1";
// UI preferences, each under its own key.
const ROLE_STORAGE_KEY = "buildsuite:role";
const DEFAULT_ROLE = "admin";
// Backend role names behind the role-based UI gates. Persona → role: admin → System Manager,
// bsa → BuildSuite Administrator, director → BuildSuite Director, pm → BuildSuite PM,
// accountant → BuildSuite Accountant.
const SYSTEM_MANAGER_ROLE = "System Manager";
const BSA_ROLE = "BuildSuite Administrator";
const DIRECTOR_ROLE = "BuildSuite Director";
const PM_ROLE = "BuildSuite PM";
const ACCOUNTANT_ROLE = "BuildSuite Accountant";
// Leadership = the Insights / oversight audience (Director / PM / the two admin roles).
const LEADERSHIP_ROLES = [DIRECTOR_ROLE, PM_ROLE, SYSTEM_MANAGER_ROLE, BSA_ROLE];
// The active company.
const COMPANY_STORAGE_KEY = "buildsuite:company";
// Light / dark theme.
const THEME_STORAGE_KEY = "buildsuite:theme";
const DEFAULT_THEME = "light";

function loadRoleFromStorage() {
	try {
		return localStorage.getItem(ROLE_STORAGE_KEY);
	} catch (e) {
		console.warn("Failed to read role from localStorage:", e);
		return null;
	}
}

function saveRoleToStorage(roleId) {
	try {
		localStorage.setItem(ROLE_STORAGE_KEY, roleId);
	} catch (e) {
		console.warn("Failed to persist role:", e);
	}
}

function loadCompanyFromStorage() {
	try {
		return localStorage.getItem(COMPANY_STORAGE_KEY);
	} catch (e) {
		console.warn("Failed to read active company from localStorage:", e);
		return null;
	}
}

function saveCompanyToStorage(companyId) {
	try {
		localStorage.setItem(COMPANY_STORAGE_KEY, companyId);
	} catch (e) {
		console.warn("Failed to persist active company:", e);
	}
}

function loadThemeFromStorage() {
	try {
		return localStorage.getItem(THEME_STORAGE_KEY);
	} catch (e) {
		console.warn("Failed to read theme from localStorage:", e);
		return null;
	}
}
function saveThemeToStorage(theme) {
	try {
		localStorage.setItem(THEME_STORAGE_KEY, theme);
	} catch (e) {
		console.warn("Failed to persist theme:", e);
	}
}

export const useDataStore = defineStore("data", {
	state: () => ({
		hydrated: false,
		// Unread to-dos allocated to the current user — the top-nav To-dos badge (api.todo).
		unreadTodoCount: 0,
		// Open to-dos allocated to the current user, read or not — the side panel's My Work badge.
		openTodoCount: 0,
		// Decisions waiting on me: the side panel's Review badge (api.review.get_review_count).
		reviewCount: 0,
		// Unseen (unread) notifications for the current user — the top-nav bell badge (api.notification).
		unseenNotificationCount: 0,
		// Site-wide Project page-tab template (api.project_settings). { tabs: { tabId: shown } };
		// a tab is shown unless explicitly false. Per-project overrides live on the project itself.
		projectSettings: { tabs: {} },
		// Company awareness master switch (BuildSuite Core Settings). Off = single-company:
		// the topbar switcher is hidden and lists/pickers are not company-scoped.
		multiCompanyEnabled: false,
		// Active persona id, kept under ROLE_STORAGE_KEY.
		role: DEFAULT_ROLE,
		// The logged-in user's persona when an admin created it ({ id, name, baseRole }), else null.
		// Set by setPersona; `role` then holds its id.
		customPersona: null,
		// Active company id (resolved by loadCompanies), kept under COMPANY_STORAGE_KEY.
		activeCompany: null,
		// Light / dark theme, kept under THEME_STORAGE_KEY.
		theme: DEFAULT_THEME,
		// Sidebar workspaces the logged-in user may see — loaded from the backend registry
		// on boot (loadWorkspaces). Each: {slug, label, icon, route, order, access}.
		workspaces: [],
		// Companies master list (Company DocType, loadCompanies).
		companies: [],
	}),

	getters: {
		// ===== Role system (see src/data/roles.js, CLAUDE.md §12) =====
		currentRole: (s) =>
			ROLES.find((r) => r.id === s.role) ||
			(s.customPersona?.id === s.role ? customPersonaRole(s.customPersona) : null) ||
			ROLES.find((r) => r.id === DEFAULT_ROLE),
		// The built-in persona id the per-persona UI defaults (e.g. Home quick actions) key on: the
		// active persona when it is built in, else the one a custom persona's roles are closest to.
		baseRole: (s) =>
			ROLES.some((r) => r.id === s.role)
				? s.role
				: s.customPersona?.id === s.role
				? s.customPersona.baseRole || null
				: null,
		// Workspace slugs visible to the logged-in user, ordered — sourced from the backend
		// registry (api.workspace_setting.get_visible_workspaces), loaded on boot into
		// `workspaces`. Replaces the old client WORKSPACE_VISIBILITY / WORKSPACE_ORDER matrices.
		visibleWorkspaces: (s) => s.workspaces.map((w) => w.slug),
		// A tab's site-wide default: shown unless the template explicitly says false. Unknown tabs
		// fail OPEN so a later-added tab never silently vanishes. A project overrides this for
		// itself (resolved in the project view from its own tabOverrides).
		siteProjectTabVisible: (s) => (tabId) => s.projectSettings?.tabs?.[tabId] !== false,
		// Function getter: the cosmetic access hint ('full' | 'read' | …) for a workspace, or
		// null if the user can't see it. Visibility itself is the backend's call, not this.
		workspaceAccess: (s) => (slug) =>
			s.workspaces.find((w) => w.slug === slug)?.access ?? null,
		// Full backend workspace record (label/icon/route/group/order) for a slug — lets the
		// sidebar read metadata from the one backend source.
		workspaceInfo: (s) => (slug) => s.workspaces.find((w) => w.slug === slug) || null,

		// ===== Company (§14) =====
		// Full company object for the active id (defensive — falls back to the first
		// company if the active id has been removed from the slice).
		currentCompany: (s) =>
			s.companies.find((c) => c.id === s.activeCompany) || s.companies[0] || null,
		companyById: (s) => (id) => s.companies.find((c) => c.id === id) || null,
		// Per §14.3 the UI hides the company switcher / column / select when there's
		// only one company — single-company users never see the field.
		isMultiCompany: (s) => s.multiCompanyEnabled && s.companies.length > 1,

		// ===== Role helpers =====
		// System Manager (admin) gating per §12.1. Settings tiles like Users /
		// Custom Fields / Workflows hide for non-admin per Session 32 design.
		// Session 34: admin-like predicate. BSA (BuildSuite Administrator) and the
		// System Manager (admin) both see admin-only Settings tiles. Per §12.1 they
		// coexist — Admin owns Frappe-platform admin, BSA owns BuildSuite-product
		// admin. Both gate the same Settings tiles.
		//
		// Sourced from the user's REAL backend roles (session.access.roles), NOT the
		// dev-switchable persona (store.role): the RoleSwitcher can't reveal admin UI, and
		// the flag matches what the server-side admin endpoints (_require_admin) actually
		// enforce. admin persona → System Manager role; BSA persona → BuildSuite Administrator.
		isAdmin: () => {
			const roles = useSessionStore().access?.roles || [];
			return roles.includes(SYSTEM_MANAGER_ROLE) || roles.includes(BSA_ROLE);
		},
		// Narrower getter for BSA-only surfaces (Workspace Structure Settings is
		// the canonical example — only BSA can reconfigure workspace shortcuts).
		isBSA: () => useSessionStore().access?.roles?.includes(BSA_ROLE) ?? false,
		// Does the user hold this backend role? For feature toggles that gate on a specific
		// responsibility (e.g. Payments management → Accountant) rather than admin-ness.
		hasRole: () => (roleName) => useSessionStore().access?.roles?.includes(roleName) ?? false,
		// Leadership audience — Insights + oversight dashboards. Backend-role based, like isAdmin.
		isLeadership: () => {
			const roles = useSessionStore().access?.roles || [];
			return LEADERSHIP_ROLES.some((r) => roles.includes(r));
		},
		// (Workspace shortcut getters retired — shortcuts now come from the backend registry
		// via api.workspace_setting.get_workspace_shortcuts.)
	},

	actions: {
		// Restore the UI preferences (persona, theme). Idempotent: called on mount and by the router.
		hydrate() {
			if (this.hydrated) return;
			// Defensive: if the stored id is no longer in ROLES, fall back to admin.
			const storedRole = loadRoleFromStorage();
			const validRoleIds = ROLES.map((r) => r.id);
			this.role =
				storedRole && validRoleIds.includes(storedRole) ? storedRole : DEFAULT_ROLE;
			const storedTheme = loadThemeFromStorage();
			this.theme =
				storedTheme === "dark" || storedTheme === "light" ? storedTheme : DEFAULT_THEME;
			try {
				localStorage.removeItem(PROTOTYPE_DATA_KEY);
			} catch {
				/* storage unavailable: nothing to clear */
			}
			this.hydrated = true;
		},

		// ===== Role (UI preference, persisted to ROLE_STORAGE_KEY) =====
		setRole(roleId) {
			const validRoleIds = ROLES.map((r) => r.id);
			if (!validRoleIds.includes(roleId)) return;
			this.role = roleId;
			saveRoleToStorage(roleId);
		},
		// The logged-in user's persona (data/roles.resolvePersona). A custom persona — one an admin
		// created — is held for the session only: it is not in ROLES, so it is never persisted as
		// the switcher's choice, and the next load resolves it from the backend again.
		setPersona(resolved) {
			if (!resolved) return;
			if (!resolved.custom) {
				this.customPersona = null;
				this.setRole(resolved.id);
				return;
			}
			this.customPersona = resolved.custom;
			this.role = resolved.custom.id;
		},

		// ===== Theme (UI preference, persisted to THEME_STORAGE_KEY) =====
		setTheme(theme) {
			if (theme !== "light" && theme !== "dark") return;
			this.theme = theme;
			saveThemeToStorage(theme);
		},
		toggleTheme() {
			this.setTheme(this.theme === "dark" ? "light" : "dark");
		},

		// ===== Companies — REAL ERPNext Company DocType =====
		// Loads every Company via the backend and maps it to the store shape the
		// four company views expect ({id, name, shortName, description, color}).
		// Real Company has no shortName/colour/description, so we derive them:
		// shortName from `abbr`, colour from a deterministic id hash. Then resolves
		// the active company: the persisted choice (if still present) → the row the
		// backend marks is_default → the first row.
		// Load the user's visible workspaces from the backend registry (sidebar visibility +
		// order + metadata). Called on boot after the session is established. On failure the
		// sidebar is simply empty rather than crashing.
		async loadWorkspaces() {
			try {
				// Normalise the backend rows to the metadata shape the sidebar consumes
				// ({name, icon, to, desc}) — this is the single source, replacing the
				// former client WORKSPACE_META copies.
				this.workspaces = ((await getVisibleWorkspaces()) || []).map((w) => ({
					slug: w.slug,
					name: w.label,
					icon: w.icon,
					// No route of its own: the generic workspace page (router: "workspace").
					to: w.route || `/workspaces/${w.slug}`,
					// An installed app moved this workspace's landing page (buildsuite_workspace_overrides).
					routeOverridden: !!w.route_overridden,
					defaultRoute: w.default_route || w.route,
					order: w.order,
					access: w.access,
					desc: w.description || "",
				}));
			} catch (e) {
				this.workspaces = [];
				console.warn("Failed to load workspaces:", e);
			}
		},

		// Refresh the to-do badge counts (top-nav unread, side panel open). Called on boot, on
		// opening a to-do, and after the To-dos view mutates.
		async loadTodoCount() {
			const [unread, open] = await Promise.allSettled([
				myUnreadTodoCount(),
				myOpenTodoCount(),
			]);
			this.unreadTodoCount = (unread.status === "fulfilled" && unread.value) || 0;
			this.openTodoCount = (open.status === "fulfilled" && open.value) || 0;
		},

		// Refresh the Review badge. Called on boot, on every navigation and each minute (DeskShell), and
		// after a decision. The server caches the count for a minute, so this stays cheap.
		async loadReviewCount() {
			try {
				this.reviewCount = Number(await getReviewCount()) || 0;
			} catch {
				this.reviewCount = 0;
			}
		},

		// Refresh the unseen-notification badge. Called on boot, on opening a notification, and after
		// the bell / notifications view marks things read.
		async loadNotificationCount() {
			try {
				this.unseenNotificationCount = (await myUnseenNotificationCount()) || 0;
			} catch {
				this.unseenNotificationCount = 0;
			}
		},

		// Load the site-wide Project tab template on boot. On failure the template is left empty,
		// so every tab shows (fail-open) rather than the project view rendering blank.
		async loadProjectSettings() {
			try {
				this.projectSettings = (await getProjectSettings()) || { tabs: {} };
				if (!this.projectSettings.tabs) this.projectSettings.tabs = {};
			} catch (e) {
				this.projectSettings = { tabs: {} };
				console.warn("Failed to load project settings:", e);
			}
		},

		// Persist the template (admin only) and reflect it locally.
		async updateProjectSettings(tabs) {
			this.projectSettings = (await setProjectSettings(tabs)) || { tabs: { ...tabs } };
			if (!this.projectSettings.tabs) this.projectSettings.tabs = { ...tabs };
			return this.projectSettings;
		},

		async loadCompanies() {
			// Load the awareness flag alongside the companies, and sync it to the useActiveCompany
			// composable so its picker/list filters gate on the same value the switcher does.
			try {
				const ctx = await getCompanyContext();
				this.multiCompanyEnabled = !!ctx?.multi_company_enabled;
				// Set the display currency early (before the list loads) so the first paint is right.
				if (ctx?.default_currency) setDisplayCurrency(ctx.default_currency);
			} catch {
				this.multiCompanyEnabled = false;
			}
			setCompanyAwareness(this.multiCompanyEnabled);
			const rows = await listCompanies();
			const mapped = (rows || []).map((r) => ({
				id: r.id,
				name: r.name,
				shortName: r.abbr || r.name,
				description: "",
				// The saved brand colour, else one derived from the id so the pill is never blank.
				color: colourClass(r.colour) || colourForId(r.id),
				colourName: r.colour || colourNameForClass(colourForId(r.id)),
				colourSaved: !!r.colour,
				fullDayHours: r.full_day_hours ?? null,
				logo: r.logo,
				currency: r.currency || null,
				projectCount: r.project_count ?? 0,
			}));
			this.companies = mapped;
			const ids = mapped.map((c) => c.id);
			const stored = loadCompanyFromStorage();
			const defaultRow = (rows || []).find((r) => r.is_default);
			this.activeCompany =
				stored && ids.includes(stored) ? stored : defaultRow?.id || mapped[0]?.id || null;
			// Keep the picker-scope seam in step with the resolved active company.
			if (this.activeCompany) setActiveCompanyScope(this.activeCompany);
			// Render all amounts in the resolved company's currency (authoritative over the early ctx set).
			const activeRow = mapped.find((c) => c.id === this.activeCompany);
			if (activeRow?.currency) setDisplayCurrency(activeRow.currency);
			// Reconcile the server-side default to the resolved choice — otherwise a stored
			// (localStorage) preference that differs from the backend is_default leaves the
			// frontend on B while default_company() still returns A, so backend-scoped reads
			// (and new-record company defaults) disagree with the UI.
			if (this.activeCompany && this.activeCompany !== defaultRow?.id) {
				setActiveCompanyRemote(this.activeCompany).catch((e) =>
					console.warn("Failed to reconcile active company server-side:", e)
				);
			}
			return mapped;
		},

		// ===== Active company (UI preference, persisted to COMPANY_STORAGE_KEY) =====
		// Local set + own localStorage key (same independent-persistence pattern as
		// setRole). Additionally pushes the choice to the server (so default_company()
		// and every company-scoped guard follow the switcher) and updates the
		// picker-scope ref so bound DeskLinkPickers re-query for the new company.
		async setActiveCompany(companyId) {
			if (!this.companies.find((c) => c.id === companyId)) return;
			// Persist server-side FIRST, then flip the reactive state. Company-scoped list/report
			// reads that take no company arg (they rely on the server default_company()) re-query
			// off the reactive change via watchers — if we flipped first with the POST still in
			// flight, those reads could race it and return the OLD company's rows. Awaiting removes
			// the race in the normal case; on failure we still switch locally so the UI stays
			// responsive (client-side picker filters carry the explicit company anyway).
			try {
				await setActiveCompanyRemote(companyId);
			} catch (e) {
				console.warn("Failed to persist active company server-side:", e);
			}
			this.activeCompany = companyId;
			saveCompanyToStorage(companyId);
			setActiveCompanyScope(companyId);
			// Switch the display currency to the newly-selected company's.
			const picked = this.companies.find((c) => c.id === companyId);
			if (picked?.currency) setDisplayCurrency(picked.currency);
		},

		// ===== Company CRUD — REAL ERPNext Company DocType =====
		// Companies are org-wide masters (§14.4) — not project-scoped. CRUD goes
		// through the generic frappe.client.* doctype adapter; permissions +
		// LinkExistsError are enforced server-side. Each mutation refreshes the
		// slice via loadCompanies() so derived fields (shortName/colour) stay
		// consistent. `name` (docname) is immutable in ERPNext, so id never changes.
		async addCompany(data) {
			const created = await insertRecord({
				doctype: "Company",
				company_name: data.name,
				abbr: data.abbr,
				default_currency: data.currency || "INR",
				country: data.country || "India",
			});
			await this.loadCompanies();
			const id = created?.name;
			return (
				this.companies.find((c) => c.id === id) || {
					id,
					name: created?.company_name || data.name,
					shortName: created?.abbr || data.abbr || data.name,
					description: "",
					color: colourForId(id),
				}
			);
		},
		async updateCompany(id, patch) {
			// The name is the only identity field that can change. The Short name (ERPNext's `abbr`)
			// is set once: ERPNext bakes it into the company's account, cost centre and warehouse
			// names ("Cash - XC") and refuses to change it, so it isn't sent. colour + description
			// are store-derived and saved elsewhere.
			// The company is named after its name, so a new name is a rename (the server keeps
			// every link, the Letter Head and company_name in step) and the id changes with it.
			const current = this.companies.find((c) => c.id === id);
			let newId = id;
			const wanted = (patch.name || "").trim();
			if (wanted && wanted !== (current?.name || id)) {
				newId = (await renameCompany(id, wanted)).company;
				if (this.activeCompany === id) this.activeCompany = newId;
			}
			await this.loadCompanies();
			return this.companies.find((c) => c.id === newId) || null;
		},
		async deleteCompany(id) {
			try {
				await deleteRecord("Company", id);
			} catch (e) {
				// Server refuses when any document links to the company (LinkExistsError).
				// Keep the shape the detail view's guard renders (it lists linked projects
				// from its own computed; we don't need to re-fetch them here).
				return { ok: false, reason: "referenced", projects: [] };
			}
			await this.loadCompanies();
			return { ok: true };
		},
	},
});
