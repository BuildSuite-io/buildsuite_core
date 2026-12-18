<script setup>
import { computed } from "vue";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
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
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Sales") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.sales.top -->
			<WorkspaceSlot workspace="sales" position="top" />

			<WorkspaceShortcutsSection workspace="sales" />

			<WorkspaceReportsSection workspace="sales" />

			<WorkspaceSlot workspace="sales" position="bottom" />
		</div>
	</div>
</template>
