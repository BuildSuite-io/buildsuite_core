<script setup>
// Site Execution workspace landing — Vue-styled per §12.4. M1 ships this as
// one of the 3 Vue surfaces (locked by Block-A decision 2). Greeting + role-
// filtered shortcuts grid, no Number Cards / Quick Lists / charts per §13.2.
//
// Architectural win: shortcuts are NOT hardcoded — they come from the backend
// registry (BuildSuite Workspace Shortcut, filtered server-side by
// get_workspace_shortcuts to what the user may open under Frappe permissions —
// read on the DocType behind each tile). Who sees a tile is changed in Role
// Permission Manager, not on the tile.
//
// Session 35 — EXPLORATORY DESIGN VISUALISATION (additive, NOT M1 scope):
//   1. A prominent Project Dashboard tile rendered ABOVE the shortcuts grid,
//      gated to "owner" roles (Director / PM / Admin / Accountant / BSA).
//      Routes to /app/project-dashboard (Vue composite landing inside Desk).
//   2. A separate "Reports" group rendered BELOW the shortcuts grid with 5
//      hardcoded Frappe-style report tiles. Each tile routes to
//      /app/reports/:slug (a Desk-styled stub).
//
// Both additions are HARDCODED here — in production they would be configured
// via Workspace Structure Settings DocType records (tile_type discriminator,
// per-tile role visibility, dashboard / report references). The hardcoding
// is deliberate and clearly marked: these are visual mockups for stakeholder
// review of dashboard + report layout, not production architecture.

import { computed, ref, onMounted } from "vue";
import { RouterLink } from "vue-router";
import { __, currentLang } from "@/utils/translate";
import { useDataStore } from "@/stores";
import UserAvatar from "@/components/UserAvatar.vue";
import WorkspaceShortcut from "@/components/WorkspaceShortcut.vue";
import TileGridSkeleton from "@/components/workspaces/TileGridSkeleton.vue";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { getWorkspaceShortcuts } from "@/data/workspaceSettingApi";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { LATN_DATE } from "@/utils/format";

const store = useDataStore();

// Shortcuts come from the backend registry (BuildSuite Workspace Shortcut), filtered
// server-side by Frappe permissions on what each one opens.
const shortcuts = ref([]);
const shortcutsLoaded = ref(false);

const today = computed(() => {
	const d = new Date();
	return d.toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	});
});

// --- Session 35 additive: Project Dashboard tile -------------------------
// "Owner" roles that should see the portfolio dashboard tile. Hardcoded
// here per the exploratory-visualisation framing; production would put this
// on the workspace tile's `roles` child-table column.
// Project dashboard = the oversight audience (leadership + the Accountant), from backend roles.
const showProjectDashboard = computed(
	() => store.isLeadership || store.hasRole("BuildSuite Accountant")
);

// Reports now render through the shared <WorkspaceReportsSection>, which owns its own
// fetch + skeleton. This view only loads the shortcuts grid.
onMounted(async () => {
	try {
		shortcuts.value = await getWorkspaceShortcuts("site-execution");
	} catch {
		shortcuts.value = [];
	} finally {
		shortcutsLoaded.value = true;
	}
});
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<!-- Title strip — workspace name as the heading; date eyebrow only -->
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Site Execution") }}</h1>
			</div>

			<!-- Admin hint banner — hidden by default; only an admin / System Manager (who can
			     reconfigure) sees it. Configure opens the Workspace Setting page. -->
			<div
				v-if="store.isAdmin"
				class="mb-5 px-3 py-2 bg-brand-50 border border-brand-100 text-[11px] text-brand-700 flex items-center justify-between"
				style="border-radius: 6px"
			>
				<span>{{
					__(
						"Customize shortcuts shown on this workspace — reorder, hide per role, or add new ones."
					)
				}}</span>
				<RouterLink
					to="/settings/workspaces"
					class="font-medium hover:underline whitespace-nowrap ms-3"
				>
					{{ __("Configure") }} <span class="bidi-arrow">→</span>
				</RouterLink>
			</div>

			<!-- Session 35 additive — Project Dashboard tile (owner-gated, hardcoded) -->
			<RouterLink
				v-if="showProjectDashboard"
				to="/project-dashboard"
				class="mb-5 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 transition-all group"
				style="border-radius: 8px"
			>
				<div class="flex items-start gap-4">
					<div
						class="w-10 h-10 rounded-lg bg-white/80 text-brand-700 flex items-center justify-center flex-shrink-0"
					>
						<svg
							class="w-5 h-5"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.8"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('chart-line')"
						/>
					</div>
					<div class="flex-1 min-w-0">
						<div class="flex items-center gap-2">
							<div
								class="text-base font-semibold text-ink-900 group-hover:text-brand-700 transition-colors dark:text-[#F5F5F5]"
							>
								{{ __("Project Dashboard") }}
							</div>
							<span
								class="text-[9px] px-1.5 py-0.5 bg-brand-100 text-brand-700 font-medium uppercase tracking-wider"
								style="border-radius: 2px"
								>{{ __("Owner view") }}</span
							>
						</div>
						<div class="text-xs text-brand-700 mt-1 leading-snug">
							{{
								__(
									"Portfolio health, top risks, and high-value approvals at a glance."
								)
							}}
						</div>
					</div>
					<svg
						class="w-5 h-5 text-brand-400 group-hover:text-brand-600 transition-colors rtl:-scale-x-100"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<path d="m9 6 6 6-6 6" />
					</svg>
				</div>
			</RouterLink>

			<!-- Shortcuts grid — filtered by Frappe permissions on the backend. Tiles use the
           shared <WorkspaceShortcut> component so every workspace landing renders
           the same tile shape. -->
			<!-- Loading — placeholders match the tile shape so shortcuts swap in without shift. -->
			<TileGridSkeleton v-if="!shortcutsLoaded" :count="5" />

			<div
				v-else-if="shortcuts.length"
				class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3"
			>
				<!-- Per the prototype (S50), DocType shortcut tiles render WITHOUT a
				     description — only the Reports group below carries subtext. -->
				<WorkspaceShortcut
					v-for="sc in shortcuts"
					:key="sc.route"
					:to="sc.route"
					:icon="sc.icon"
					:label="__(sc.label)"
				/>
			</div>

			<!-- No shortcuts (none configured, or none visible to this user) -->
			<div
				v-else
				class="bg-white border border-ink-200 px-4 py-6 text-center"
				style="border-radius: 8px"
			>
				<div class="text-sm text-ink-500 mb-1">
					{{ __("No Site Execution shortcuts available.") }}
				</div>
				<RouterLink
					v-if="store.isAdmin"
					to="/settings/workspaces"
					class="text-xs text-brand-700 hover:underline"
				>
					{{ __("Configure shortcuts") }} <span class="bidi-arrow">→</span>
				</RouterLink>
			</div>

			<WorkspaceRecordsSection workspace="site-execution" />

			<!-- Reports group — configured in Workspace Setting; shared component owns its
           own fetch + loading skeleton. -->
			<WorkspaceReportsSection workspace="site-execution" />
		</div>
	</div>
</template>
