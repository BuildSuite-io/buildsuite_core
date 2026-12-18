<script setup>
// Subcontract workspace landing — mirrors the prototype's
// SubcontractorWorkspace: greeting strip, a prominent Subcontractor
// Dashboard CTA, a DocType shortcuts grid, and a Reports group.
//
// First pass ships Subcontractors + Work Orders. Measurement Books and
// Subcontractor Bills generate a Purchase Invoice on submit (see the bill detail view).

import { computed } from "vue";
import { RouterLink } from "vue-router";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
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
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Subcontractors") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.subcontract.top -->
			<WorkspaceSlot workspace="subcontract" position="top" />

			<!-- Subcontractor Dashboard CTA tile -->
			<RouterLink
				to="/subcontract-dashboard"
				class="mb-5 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 rounded-lg transition-all group"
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
								{{ __("Subcontractor Dashboard") }}
							</div>
							<span
								class="text-[9px] px-1.5 py-0.5 bg-brand-100 text-brand-700 font-medium uppercase tracking-wider rounded-sm"
								>{{ __("Live") }}</span
							>
						</div>
						<div class="text-xs text-brand-700 mt-1 leading-snug">
							{{
								__(
									"Open commitments, work order momentum and active subcontractors at a glance."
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

			<!-- Shortcuts grid -->
			<WorkspaceShortcutsSection workspace="subcontract" />

			<WorkspaceRecordsSection workspace="subcontract" />

			<WorkspaceReportsSection workspace="subcontract" />

			<WorkspaceSlot workspace="subcontract" position="bottom" />
		</div>
	</div>
</template>
