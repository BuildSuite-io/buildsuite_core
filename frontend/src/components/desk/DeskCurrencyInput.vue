<script setup>
// Amount input: shows the value in the company currency with its grouping (₹1,20,00,000) and
// switches to the plain number while it is being edited. v-model is always a plain number.
import { computed, ref } from "vue";
import { fmtCurrency } from "@/utils/format";
import DeskInput from "@/components/desk/DeskInput.vue";

const props = defineProps({
	modelValue: { type: [String, Number], default: 0 },
});
const emit = defineEmits(["update:modelValue"]);

const editing = ref(false);
const draft = ref("");

const shown = computed(() => {
	if (editing.value) return draft.value;
	const n = Number(props.modelValue) || 0;
	return fmtCurrency(n, undefined, Number.isInteger(n) ? 0 : 2);
});

function onFocus() {
	draft.value = String(Number(props.modelValue) || 0);
	editing.value = true;
}
// A pasted "₹1,20,00,000" is accepted: everything but digits and the decimal point is dropped.
function onInput(text) {
	draft.value = text;
	emit("update:modelValue", parseFloat(text.replace(/[^\d.]/g, "")) || 0);
}
</script>

<template>
	<DeskInput
		:model-value="shown"
		inputmode="decimal"
		@update:model-value="onInput"
		@focus="onFocus"
		@blur="editing = false"
	/>
</template>
