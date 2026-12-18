<script setup>
// The Stage details card (project + description) and the read-only Dependencies section.
import { __ } from "@/utils/translate";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { useProjectNames } from "@/composables/useProjectNames";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";

defineProps({
	stage: { type: Object, required: true },
	// { id, name } once the project has loaded, else null.
	project: { type: Object, default: null },
	// { stage id: { stageName, ... } } — this project's stages, to name each dependency.
	stagesById: { type: Object, default: () => ({}) },
});

const { projectName } = useProjectNames();
</script>

<template>
	<!-- Stage details card -->
	<section
		class="bg-white border border-ink-200 overflow-hidden mb-5 dark:bg-[#242424] dark:border-ink-700"
		style="border-radius: 12px"
	>
		<header
			class="px-5 py-3 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center gap-2 dark:from-brand-950/30 dark:to-[#242424] dark:border-ink-700"
		>
			<svg
				class="w-4 h-4 text-brand-700"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="1.8"
				stroke-linecap="round"
				stroke-linejoin="round"
				aria-hidden="true"
				v-html="getWorkspaceIconPath('info')"
			/>
			<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
				{{ __("Stage details") }}
			</h2>
		</header>
		<div class="p-5 space-y-4">
			<div>
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Project") }}
				</div>
				<div class="text-sm mt-1">
					<DeskLink v-if="project" :to="`/projects/${project.id}`">{{
						project.name
					}}</DeskLink>
					<span v-else class="text-ink-500">{{ projectName(stage.project) }}</span>
				</div>
			</div>
			<div>
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Description") }}
				</div>
				<div class="text-sm text-ink-700 mt-1 whitespace-pre-line dark:text-ink-300">
					{{ stage.description || "—" }}
				</div>
			</div>
		</div>
	</section>

	<!-- Dependencies -->
	<DeskSection id="dependencies" :title="__('Dependencies')">
		<div class="md:col-span-2">
			<div v-if="(stage.dependencies || []).length" class="flex flex-wrap gap-1.5">
				<DeskLink
					v-for="depId in stage.dependencies"
					:key="depId"
					:to="`/stage-plannings/${depId}`"
					class="text-[11px] px-2 py-0.5 bg-brand-50 text-brand-700 font-medium hover:no-underline dark:bg-brand-950/30 dark:text-brand-300"
					style="border-radius: 9999px"
					>{{ stagesById[depId]?.stageName || depId }}</DeskLink
				>
			</div>
			<div v-else class="text-xs text-ink-400 italic">
				{{ __("No dependencies · this stage can start independently.") }}
			</div>
		</div>
	</DeskSection>
</template>
