<script setup>
// TASK-116: a subproject's clickable "Subproject of" banner, linking to its master (parent) project.
import { useRouter } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

defineProps({
	project: { type: Object, required: true },
	parentName: { type: String, default: "" },
	parentStatus: { type: String, default: "" },
});

const router = useRouter();
</script>

<template>
	<button
		v-if="project.parentId"
		type="button"
		class="mb-3 w-full flex items-center gap-2 px-3 py-2 bg-brand-50 border border-brand-200 rounded-lg text-start hover:bg-brand-100 transition-colors group"
		@click="router.push(`/projects/${project.parentId}`)"
	>
		<svg
			class="w-4 h-4 text-brand-700 flex-shrink-0"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="1.8"
			stroke-linecap="round"
			stroke-linejoin="round"
			aria-hidden="true"
			v-html="getWorkspaceIconPath('building-2')"
		/>
		<span class="text-xs text-ink-600">{{ __("Subproject of") }}</span>
		<span
			class="text-sm font-semibold text-ink-900 group-hover:text-brand-700 transition-colors truncate"
			>{{ parentName }}</span
		>
		<StatusBadge v-if="parentStatus" :status="parentStatus" size="xs" class="flex-shrink-0" />
		<span class="ms-auto text-brand-700 text-xs flex-shrink-0">{{ __("Open parent →") }}</span>
	</button>
</template>
