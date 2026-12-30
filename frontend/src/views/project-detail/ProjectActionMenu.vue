<script setup>
// The project page's title-row actions (DeskPage #actions): the Schedule link, Edit, the ⋯ menu
// (Import project template, Page tabs, Book material cost, Delete project) and Dashboard, the page's one filled button. The page opens the dialogs.
import { ref } from "vue";
import { RouterLink } from "vue-router";
import { usePermissions } from "@/composables/usePermissions";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import { useDataStore } from "@/stores";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

defineProps({
	resolvedProjectId: { type: String, default: "" },
});
const emit = defineEmits(["edit", "import-template", "page-tabs", "expense-booking", "delete"]);

const { canEdit, canDelete } = usePermissions();
const store = useDataStore();
// Title-row ⋯ menu — Delete lives here (matches prototype S299; Edit stays visible).
const menuOpen = ref(false);
</script>

<template>
	<!-- Schedule + Edit stay visible; Delete moves behind a ⋯ menu (matches prototype
	     S299 — Edit is reached constantly, Delete happens once in a project's life). -->
	<RouterLink
		:to="`/schedule?project=${resolvedProjectId}`"
		class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1.5"
		style="border-radius: 6px"
	>
		<svg
			class="w-3 h-3 text-ink-400"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="1.8"
			stroke-linecap="round"
			stroke-linejoin="round"
			aria-hidden="true"
			v-html="getWorkspaceIconPath('calendar')"
		/>
		{{ __("Schedule") }}
	</RouterLink>
	<button
		v-if="canEdit('project')"
		type="button"
		class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
		style="border-radius: 6px"
		@click="emit('edit')"
	>
		{{ __("Edit") }}
	</button>
	<div v-if="canEdit('project') || canDelete('project')" class="relative">
		<button
			type="button"
			class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-600 flex items-center"
			style="border-radius: 6px"
			aria-haspopup="menu"
			:aria-expanded="menuOpen"
			:title="__('More actions')"
			@click="menuOpen = !menuOpen"
		>
			<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
				<circle cx="5" cy="12" r="1.6" />
				<circle cx="12" cy="12" r="1.6" />
				<circle cx="19" cy="12" r="1.6" />
			</svg>
		</button>
		<div v-if="menuOpen" class="fixed inset-0 z-30" @click="menuOpen = false"></div>
		<div
			v-if="menuOpen"
			class="absolute end-0 top-full mt-1 w-44 bg-white border border-ink-200 shadow-fp-lg z-40 py-1"
			style="border-radius: 8px"
			role="menu"
		>
			<button
				v-if="canEdit('project')"
				type="button"
				role="menuitem"
				class="w-full text-start px-3 py-1.5 text-xs text-ink-700 hover:bg-ink-50"
				@click="
					menuOpen = false;
					emit('import-template');
				"
			>
				{{ __("Import project template") }}
			</button>
			<button
				v-if="canEdit('project')"
				type="button"
				role="menuitem"
				class="w-full text-start px-3 py-1.5 text-xs text-ink-700 hover:bg-ink-50"
				@click="
					menuOpen = false;
					emit('page-tabs');
				"
			>
				{{ __("Page tabs") }}
			</button>
			<button
				v-if="canEdit('project')"
				type="button"
				role="menuitem"
				class="w-full text-start px-3 py-1.5 text-xs text-ink-700 hover:bg-ink-50"
				data-test="open-expense-booking"
				@click="
					menuOpen = false;
					emit('expense-booking');
				"
			>
				{{ __("Book material cost") }}
			</button>
			<div
				v-if="canEdit('project') && canDelete('project')"
				class="my-1 border-t border-ink-100"
			></div>
			<button
				v-if="canDelete('project')"
				type="button"
				role="menuitem"
				class="w-full text-start px-3 py-1.5 text-xs text-danger-700 hover:bg-danger-50"
				@click="
					menuOpen = false;
					emit('delete');
				"
			>
				{{ __("Delete project") }}
			</button>
		</div>
	</div>
	<!-- Last in the row; on a phone, a full-width row of its own above the others. -->
	<RouterLink
		v-if="store.isLeadership && resolvedProjectId"
		:to="`/projects/${resolvedProjectId}/dashboard`"
		data-test="project-dashboard-link"
		class="desk-save-btn inline-flex items-center justify-center gap-1.5 order-first w-full !py-2.5 !text-sm sm:order-none sm:w-auto sm:!py-1.5 sm:!text-xs"
	>
		<WorkspaceIcon slug="chart-line" :size="14" />
		{{ __("Dashboard") }}
	</RouterLink>
</template>
