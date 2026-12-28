<script setup>
// One question answered by picking a card. `options` is [{ key, label, sub }], already translated.
defineProps({
	modelValue: { type: [String, Boolean], default: "" },
	options: { type: Array, required: true },
	label: { type: String, required: true },
});
const emit = defineEmits(["update:modelValue"]);
</script>

<template>
	<div role="group" :aria-label="label">
		<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2">
			{{ label }}
		</div>
		<div
			class="grid grid-cols-1 gap-2"
			:class="options.length > 2 ? 'sm:grid-cols-3' : 'sm:grid-cols-2'"
		>
			<button
				v-for="opt in options"
				:key="String(opt.key)"
				type="button"
				class="text-start border px-3 py-2.5"
				style="border-radius: 6px"
				:class="
					modelValue === opt.key
						? 'border-brand-600 bg-brand-50'
						: 'border-ink-200 hover:bg-ink-50'
				"
				:aria-pressed="modelValue === opt.key"
				:data-test="`choice-${opt.key}`"
				@click="emit('update:modelValue', opt.key)"
			>
				<div class="text-sm font-medium text-ink-900">{{ opt.label }}</div>
				<div class="text-xs text-ink-500">{{ opt.sub }}</div>
			</button>
		</div>
	</div>
</template>
