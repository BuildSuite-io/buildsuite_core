<script setup>
// Stock workspace landing (prototype S480/S481), laid out as the other workspace landings:
//   1. title strip (date + workspace name)
//   2. the Stock Dashboard tile, for whoever may open it (its report anchor)
//   3. record tiles: a name and an icon, no description; each hides for a role that can't read it
//   4. admin-added records, then the report tiles (Workspace Setting)
import { computed } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { useReportAccess } from "@/composables/useReportAccess";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const { canOpenReport } = useReportAccess();

const today = computed(() =>
	new Date().toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	})
);
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Stock") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.stock.top -->
			<WorkspaceSlot workspace="stock" position="top" />

			<!-- Stock Dashboard tile -->
			<RouterLink
				v-if="canOpenReport('/stock-dashboard')"
				to="/stock-dashboard"
				class="mb-5 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 rounded-lg transition-all group"
				data-test="stock-dashboard-tile"
			>
				<div class="flex items-start gap-4">
					<div
						class="w-11 h-11 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0"
					>
						<svg
							class="w-[22px] h-[22px]"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.75"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
							v-html="getWorkspaceIconPath('chart-bar')"
						/>
					</div>
					<div class="flex-1 min-w-0">
						<div class="flex items-center gap-2">
							<div
								class="text-base font-semibold text-ink-900 group-hover:text-brand-700 transition-colors"
							>
								{{ __("Stock Dashboard") }}
							</div>
							<span
								class="text-[9px] px-1.5 py-0.5 bg-brand-100 text-brand-700 font-medium uppercase tracking-wider rounded-sm"
								>{{ __("Live") }}</span
							>
						</div>
						<div class="text-xs text-brand-700 mt-1 leading-snug">
							{{
								__(
									"Items in stock, this week's stock entries, transfers waiting to go and issues not yet cost-coded, at a glance."
								)
							}}
						</div>
					</div>
					<div
						class="text-brand-400 group-hover:text-brand-600 transition-colors text-xl"
					>
						<span class="bidi-arrow">→</span>
					</div>
				</div>
			</RouterLink>

			<WorkspaceShortcutsSection workspace="stock" />

			<WorkspaceRecordsSection workspace="stock" />

			<WorkspaceReportsSection workspace="stock" />

			<WorkspaceSlot workspace="stock" position="bottom" />
		</div>
	</div>
</template>
