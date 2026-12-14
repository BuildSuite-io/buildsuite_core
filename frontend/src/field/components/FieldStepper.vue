<script setup>
// A number on a phone (prototype SiteStepper): big - and + around a large field, and quick-set
// chips (e.g. 25/50/75/100 for progress). Typing is the fallback. The unit sits beside the number,
// never over the + button.
//
// `whole`: the unit takes whole numbers only (UOM "Must be Whole Number"): - and + step by one and
// any value is rounded. A typed value out of range (or a fraction in a whole unit) is set to what
// is kept, and the field shows that value, so the screen matches what is saved.
import { computed } from "vue";

const props = defineProps({
	modelValue: { type: Number, default: 0 },
	min: { type: Number, default: 0 },
	max: { type: Number, default: Infinity },
	step: { type: Number, default: 1 },
	unit: { type: String, default: "" },
	quickChips: { type: Array, default: () => [] },
	compact: { type: Boolean, default: false }, // the smaller one, for line rows
	whole: { type: Boolean, default: false }, // whole numbers only (step 1, rounded)
});
const emit = defineEmits(["update:modelValue"]);

const stepBy = computed(() => (props.whole ? 1 : props.step));

function clamp(v) {
	let n = Number(v);
	if (Number.isNaN(n)) return props.min;
	if (props.whole) n = Math.round(n);
	n = Math.min(props.max, Math.max(props.min, n));
	// A whole unit's max can itself be a fraction (an over-receipt allowance): keep to whole steps.
	if (props.whole && !Number.isInteger(n)) n = Math.floor(n);
	return n;
}
function set(v) {
	emit("update:modelValue", clamp(v));
}
// While typing: keep what the person types unless it is out of range or a fraction in a whole
// unit; then the field shows the value kept. An empty field is left alone until it loses focus.
function onInput(event) {
	const raw = event.target.value;
	const kept = clamp(raw);
	emit("update:modelValue", kept);
	if (raw !== "" && Number(raw) !== kept) event.target.value = String(kept);
}
function onChange(event) {
	event.target.value = String(clamp(event.target.value));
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
				@click="set(val - stepBy)"
			>
				−
			</button>
			<div class="flex items-baseline gap-1 min-w-0">
				<input
					type="number"
					:value="val"
					:inputmode="whole ? 'numeric' : 'decimal'"
					class="text-center font-semibold text-ink-900 bg-transparent border-b-2 border-ink-200 focus:border-brand-500 focus:outline-none tabular-nums"
					:class="compact ? 'text-xl w-16 py-1' : 'text-3xl w-24 py-1.5'"
					:min="min"
					:max="max === Infinity ? undefined : max"
					:step="stepBy"
					@input="onInput"
					@change="onChange"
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
				@click="set(val + stepBy)"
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
