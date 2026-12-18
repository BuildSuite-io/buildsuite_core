<script setup>
// Workforce landing — greeting, a DocType shortcuts grid, and a Reports group.

import { computed } from "vue";
import { RouterLink } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

const { canRead } = usePermissions();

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
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Workforce") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.workforce.top -->
			<WorkspaceSlot workspace="workforce" position="top" />

			<!-- Dashboard CTA tile -->
			<RouterLink
				v-if="canRead('fieldAttendance')"
				to="/workforce-dashboard"
				class="mb-5 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 rounded-lg group transition-all"
			>
				<div class="flex items-start gap-4">
					<div
						class="w-11 h-11 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0"
					>
						<WorkspaceIcon slug="chart-bar" :size="22" :stroke-width="1.75" />
					</div>
					<div class="flex-1 min-w-0">
						<div class="flex items-center gap-2">
							<div
								class="text-base font-semibold text-ink-900 group-hover:text-brand-700 transition-colors"
							>
								{{ __("Workforce Dashboard") }}
							</div>
							<span
								class="text-[9px] px-1.5 py-0.5 bg-brand-100 text-brand-700 font-medium uppercase tracking-wider"
								style="border-radius: 2px"
								>{{ __("Live") }}</span
							>
						</div>
						<div class="text-xs text-brand-700 mt-1 leading-snug">
							{{ __("Workers, crews, man-days and labour cost at a glance.") }}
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
			<WorkspaceShortcutsSection workspace="workforce" />

			<WorkspaceRecordsSection workspace="workforce" class="mt-8" />

			<WorkspaceReportsSection workspace="workforce" />

			<WorkspaceSlot workspace="workforce" position="bottom" />
		</div>
	</div>
</template>
