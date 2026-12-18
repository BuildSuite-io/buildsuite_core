<script setup>
// The Stage Planning page's header actions: Stage Review, the workflow buttons the user's roles
// allow in the current state, Edit and Delete. The page decides what each one does.
import { __ } from "@/utils/translate";

defineProps({
	// [{ action, variant, clone? }] for the current state, already filtered by role.
	availableActions: { type: Array, default: () => [] },
	// The action running now (its button reads "…" and every workflow button is disabled).
	workflowActing: { type: String, default: null },
	canEdit: { type: Boolean, default: false },
	canDelete: { type: Boolean, default: false },
});
// action(wf): a workflow button was clicked (the page confirms or opens the reject modal).
const emit = defineEmits(["review", "action", "edit", "delete"]);
</script>

<template>
	<!-- Stage Review — available in every state; gates on a delay reason if behind -->
	<button
		type="button"
		class="text-xs px-2.5 py-1 border border-brand-200 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium dark:bg-brand-950/30 dark:border-brand-800 dark:text-brand-300 dark:hover:bg-brand-950/50"
		style="border-radius: 6px"
		@click="emit('review')"
	>
		{{ __("Stage Review") }}
	</button>

	<!-- Workflow action buttons -->
	<template v-for="wf in availableActions" :key="wf.action">
		<button
			v-if="wf.variant === 'primary'"
			type="button"
			class="desk-save-btn"
			:disabled="!!workflowActing"
			@click="emit('action', wf)"
		>
			{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
		</button>
		<button
			v-else-if="wf.variant === 'success'"
			type="button"
			class="text-xs px-2.5 py-1 bg-success-600 hover:bg-success-700 text-white font-medium"
			style="border-radius: 6px"
			:disabled="!!workflowActing"
			@click="emit('action', wf)"
		>
			{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
		</button>
		<button
			v-else-if="wf.variant === 'warning'"
			type="button"
			class="text-xs px-2.5 py-1 border border-warning-300 bg-white hover:bg-warning-50 text-warning-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
			style="border-radius: 6px"
			:disabled="!!workflowActing"
			@click="emit('action', wf)"
		>
			{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
		</button>
		<button
			v-else-if="wf.variant === 'danger'"
			type="button"
			class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
			style="border-radius: 6px"
			:disabled="!!workflowActing"
			@click="emit('action', wf)"
		>
			{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
		</button>
	</template>

	<!-- Edit only shown when the current state permits editing for this user's roles -->
	<button
		v-if="canEdit"
		type="button"
		class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
		style="border-radius: 6px"
		@click="emit('edit')"
	>
		{{ __("Edit") }}
	</button>

	<button
		v-if="canDelete"
		type="button"
		class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
		style="border-radius: 6px"
		@click="emit('delete')"
	>
		{{ __("Delete") }}
	</button>
</template>
