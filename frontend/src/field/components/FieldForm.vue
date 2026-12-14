<script setup>
// One screen, one job (prototype SiteForm). What the form already knows (project, task, cost
// code...) shows READ-ONLY at the top, never as inputs. Fields stack full width in the default
// slot. The main action is a FIXED BOTTOM BUTTON.
defineProps({
	context: { type: Array, default: () => [] }, // [{ label, value }]
	primaryLabel: { type: String, required: true },
	disabled: { type: Boolean, default: false },
	busy: { type: Boolean, default: false },
	blockNote: { type: String, default: "" }, // why it cannot be submitted (above the button)
	readOnly: { type: Boolean, default: false }, // the person may only look: no button, the note says why
});
defineEmits(["submit"]);
</script>

<template>
	<div class="px-4 pt-4 field-page-pad">
		<div v-if="context.length" class="bg-ink-50 rounded-2xl px-4 py-3 mb-4 space-y-1">
			<div v-for="c in context" :key="c.label" class="flex items-baseline gap-2 text-sm">
				<span class="text-ink-500 flex-shrink-0">{{ c.label }}</span>
				<span class="text-ink-900 font-medium min-w-0 truncate">{{ c.value }}</span>
			</div>
		</div>

		<div class="space-y-5">
			<slot />
		</div>

		<div v-if="!readOnly || blockNote" class="fixed bottom-0 inset-x-0 z-40">
			<div class="field-col bg-white border-t border-ink-200 field-action-bar">
				<p
					v-if="blockNote"
					class="text-sm px-1"
					:class="readOnly ? 'text-ink-600' : 'text-danger-700 mb-2'"
					data-field-block-note
				>
					{{ blockNote }}
				</p>
				<button
					v-if="!readOnly"
					type="button"
					class="w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700 disabled:opacity-40"
					:disabled="disabled || busy"
					data-field-submit
					@click="$emit('submit')"
				>
					{{ busy ? __("Saving…") : primaryLabel }}
				</button>
			</div>
		</div>
	</div>
</template>
