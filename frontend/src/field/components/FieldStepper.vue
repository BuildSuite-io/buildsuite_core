<script setup>
// A number on a phone (prototype SiteStepper): big - and + around a large field, and quick-set
// chips (e.g. 25/50/75/100 for progress). Typing is the fallback. The unit sits beside the number,
// never over the + button.
import { computed } from "vue";

const props = defineProps({
	modelValue: { type: Number, default: 0 },
	min: { type: Number, default: 0 },
	max: { type: Number, default: Infinity },
	step: { type: Number, default: 1 },
	unit: { type: String, default: "" },
	quickChips: { type: Array, default: () => [] },
	compact: { type: Boolean, default: false }, // the smaller one, for line rows
});
const emit = defineEmits(["update:modelValue"]);

function clamp(v) {
	const n = Number(v);
	if (Number.isNaN(n)) return props.min;
	return Math.min(props.max, Math.max(props.min, n));
}
function set(v) {
	emit("update:modelValue", clamp(v));
}
const val = computed(() => props.modelValue);
</script>

<template>
	<div>
		<div class="flex items-center justify-center gap-2">
			<button
				type="button"
				class="rounded-xl border border-ink-200 text-ink-700 flex items-center justify-center active:bg-ink-50 flex-shrink-0"
				:class="compact ? 'w-11 h-11 text-xl' : 'w-12 h-12 text-2xl'"
				:aria-label="__('Decrease')"
				@click="set(val - step)"
			>
				−
			</button>
			<div class="flex items-baseline gap-1 min-w-0">
				<input
					type="number"
					:value="val"
					inputmode="decimal"
					class="text-center font-semibold text-ink-900 bg-transparent border-b-2 border-ink-200 focus:border-brand-500 focus:outline-none tabular-nums"
					:class="compact ? 'text-xl w-16 py-1' : 'text-3xl w-24 py-1.5'"
					:min="min"
					:max="max === Infinity ? undefined : max"
					:step="step"
					@input="set($event.target.value)"
				/>
				<span
					v-if="unit"
					class="text-sm text-ink-500 whitespace-nowrap truncate max-w-[4.5rem]"
					data-stepper-unit
					>{{ unit.trim() }}</span
				>
			</div>
			<button
				type="button"
				class="rounded-xl border border-ink-200 text-ink-700 flex items-center justify-center active:bg-ink-50 flex-shrink-0"
				:class="compact ? 'w-11 h-11 text-xl' : 'w-12 h-12 text-2xl'"
				:aria-label="__('Increase')"
				@click="set(val + step)"
			>
				+
			</button>
		</div>
		<div v-if="quickChips.length" class="flex gap-2 justify-center mt-3 flex-wrap">
			<button
				v-for="c in quickChips"
				:key="c"
				type="button"
				class="px-4 py-2 min-h-[40px] rounded-full border text-sm font-medium tabular-nums"
				:class="
					val === c
						? 'bg-brand-600 border-brand-600 text-white'
						: 'border-ink-200 text-ink-700 active:bg-ink-50'
				"
				@click="set(c)"
			>
				{{ c }}{{ unit }}
			</button>
		</div>
	</div>
</template>
