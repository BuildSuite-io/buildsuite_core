<script setup>
// The frame of a claim's windows: title, a scrolling body and a foot with Cancel.
import { __ } from "@/utils/translate";

defineProps({
	title: { type: String, required: true },
	sub: { type: String, default: "" },
	wide: { type: Boolean, default: false },
});
const emit = defineEmits(["close"]);
</script>

<template>
	<Teleport to="body">
		<div
			class="fixed inset-0 bg-ink-900/50 z-[60] flex items-center justify-center p-4"
			@click.self="emit('close')"
		>
			<div
				class="bg-white w-full border border-ink-200 shadow-fp-lg flex flex-col"
				:class="wide ? 'max-w-3xl' : 'max-w-lg'"
				style="border-radius: 12px; max-height: calc(100dvh - 2rem)"
				role="dialog"
				aria-modal="true"
				:aria-label="title"
			>
				<div class="px-5 py-3 border-b border-ink-200">
					<h2 class="text-sm font-semibold text-ink-900">{{ title }}</h2>
					<p v-if="sub" class="text-[11px] text-ink-500">{{ sub }}</p>
				</div>
				<div class="overflow-auto px-5 py-3 flex-1 min-h-0"><slot /></div>
				<div class="px-5 py-3 border-t border-ink-200 flex items-center gap-2">
					<span class="text-sm font-semibold tabular-nums me-auto"
						><slot name="total"
					/></span>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700"
						@click="emit('close')"
					>
						{{ __("Cancel") }}
					</button>
					<slot name="action" />
				</div>
			</div>
		</div>
	</Teleport>
</template>
