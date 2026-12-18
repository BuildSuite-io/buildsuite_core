<script setup>
// Equipment (plant & machinery) workspace landing — mirrors the demo: the Equipment Dashboard
// tile, the shortcuts (Machinery Register, Machinery Usage) and the Reports group (Machinery
// utilisation, Equipment register), the last two from their records like every workspace.
import { computed } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const today = computed(() => {
	const d = new Date();
	return d.toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	});
});
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Equipment") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.equipment.top -->
			<WorkspaceSlot workspace="equipment" position="top" />

			<!-- Equipment Dashboard CTA tile -->
			<RouterLink
				to="/equipment-dashboard"
				class="mb-5 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 rounded-lg group transition-all"
			>
				<div class="flex items-start gap-4">
					<div
						class="w-11 h-11 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0"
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
							v-html="getWorkspaceIconPath('chart-bar')"
						/>
					</div>
					<div class="flex-1 min-w-0">
						<div class="flex items-center gap-2">
							<div
								class="text-base font-semibold text-ink-900 group-hover:text-brand-700 transition-colors"
							>
								{{ __("Equipment Dashboard") }}
							</div>
							<span
								class="text-[9px] px-1.5 py-0.5 bg-brand-100 text-brand-700 font-medium uppercase tracking-wider"
								style="border-radius: 2px"
								>{{ __("Live") }}</span
							>
						</div>
						<div class="text-xs text-brand-700 mt-1 leading-snug">
							{{ __("Plant register, utilisation and equipment cost at a glance.") }}
						</div>
					</div>
					<div
						class="text-brand-400 group-hover:text-brand-600 transition-colors text-xl"
					>
						<span class="bidi-arrow">→</span>
					</div>
				</div>
			</RouterLink>

			<!-- Shortcuts grid -->
			<WorkspaceShortcutsSection workspace="equipment" />

			<WorkspaceRecordsSection workspace="equipment" />

			<!-- Reports group — Machinery utilisation and Equipment register, configured in
			     Workspace Setting like every other workspace's. (Fuel & running cost was dropped,
			     prototype S314: fuel is captured per usage entry and already in the utilisation.) -->
			<WorkspaceReportsSection workspace="equipment" />

			<WorkspaceSlot workspace="equipment" position="bottom" />
		</div>
	</div>
</template>
