<script setup>
// The "Reports" group for a workspace — report tiles configured per workspace in
// Workspace Setting, each opening the report's route (in-app or, when `external`, a
// Desk URL). Extracted from the individual workspace landings (Estimation, Procurement,
// Workforce, Subcontract, Site Execution) so they share one implementation — including
// the loading skeleton, which replaces the previous blank-gap-then-pop-in.
//
// `enabled` lets a caller gate the whole group behind an extra condition (Project Finance
// only shows reports once ledger finance is available); it stays hidden while false.
import { ref, computed, onMounted } from "vue";
import { useRoute } from "vue-router";
import WorkspaceShortcut from "@/components/WorkspaceShortcut.vue";
import TileGridSkeleton from "@/components/workspaces/TileGridSkeleton.vue";
import { getWorkspaceReports } from "@/data/workspaceSettingApi";
import { tilesFor } from "@/sdk/registry";
import { __ } from "@/utils/translate";
import { pageTitleFor } from "@/router";

const props = defineProps({
	workspace: { type: String, required: true },
	enabled: { type: Boolean, default: true },
	// Top margin utility — landings use mt-8; a caller mid-layout can pass e.g. "mb-4".
	spacing: { type: String, default: "mt-8" },
});

const route = useRoute();
const reports = ref([]);
const loading = ref(true);

onMounted(async () => {
	try {
		reports.value = await getWorkspaceReports(props.workspace);
	} catch {
		reports.value = [];
	} finally {
		loading.value = false;
	}
});

// Tiles installed apps add to this workspace (sdk.workspaces.addTile), after the configured reports.
const extensionTiles = computed(() => tilesFor(props.workspace));

const show = computed(
	() =>
		props.enabled &&
		(loading.value || reports.value.length > 0 || extensionTiles.value.length > 0)
);

// Carry the tile's description into the report route so the report page can show it as its
// subtitle (otherwise ReportView falls back to a generic label), and, for the generic report
// page (/reports/view/...), the workspace it was opened from so its breadcrumb points back here
// (ReportView reads `from` + `fromLabel`). Bespoke report pages set their own breadcrumbs.
function reportTo(r) {
	if (r.external || !r.route) return r.route;
	const params = new URLSearchParams();
	if (r.description) params.set("desc", r.description);
	if (r.route.startsWith("/reports/view/")) {
		params.set("from", route.path);
		params.set("fromLabel", pageTitleFor(route) || props.workspace);
	}
	const qs = params.toString();
	if (!qs) return r.route;
	return `${r.route}${r.route.includes("?") ? "&" : "?"}${qs}`;
}
</script>

<template>
	<div v-if="show" :class="spacing">
		<h2 class="text-[11px] font-semibold uppercase tracking-wider text-ink-700 mb-2">
			{{ __("Reports") }}
		</h2>
		<div class="border-t border-ink-200 mb-3"></div>
		<TileGridSkeleton v-if="loading" :count="3" with-description />
		<div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
			<WorkspaceShortcut
				v-for="(r, i) in reports"
				:key="i"
				:icon="r.icon"
				:label="r.label"
				:description="r.description"
				:to="r.external ? null : reportTo(r)"
				:href="r.external ? r.route : null"
			>
				<template #badge>
					<span
						class="text-[9px] px-1 py-0.5 bg-ink-100 text-ink-600 font-medium uppercase tracking-wider"
						style="border-radius: 2px"
						>{{ __("Report") }}</span
					>
				</template>
			</WorkspaceShortcut>
			<WorkspaceShortcut
				v-for="t in extensionTiles"
				:key="t.id"
				:icon="t.icon"
				:label="t.label"
				:description="t.description"
				:to="t.to"
			/>
		</div>
	</div>
</template>
