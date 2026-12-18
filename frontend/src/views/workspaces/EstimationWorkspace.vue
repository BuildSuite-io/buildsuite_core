<script setup>
// Estimation workspace — date + title, then its shortcuts (BOQ, Leads, and the "Setup" group:
// Rate Master, Assembly, Estimate Template) from the shortcut records.

import { computed } from "vue";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import { __, currentLang } from "@/utils/translate";
import { LATN_DATE } from "@/utils/format";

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
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Estimation") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.estimation.top -->
			<WorkspaceSlot workspace="estimation" position="top" />

			<WorkspaceShortcutsSection workspace="estimation" />

			<WorkspaceRecordsSection workspace="estimation" />

			<WorkspaceReportsSection workspace="estimation" />

			<WorkspaceSlot workspace="estimation" position="bottom" />
		</div>
	</div>
</template>
