<script setup>
// How a new project is billed, filled in from the won offer's payment terms. When those terms are
// `transferred`, a method that would leave them out is not offered.
import { computed, watch } from "vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import { billingMethods, CLAIMS, methodForTerms, RUNNING, STAGES } from "@/utils/projectBilling";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: String, default: "" },
	milestones: { type: Array, default: () => [] },
	transferred: { type: Boolean, default: true },
});
const emit = defineEmits(["update:modelValue"]);
const options = computed(() =>
	billingMethods().filter((m) => {
		if (!props.transferred || !props.milestones.length) return true;
		if (m.key === CLAIMS) return false;
		return m.key !== STAGES || !props.milestones.some((r) => r.payable === RUNNING);
	}),
);
watch(
	() => [methodForTerms(props.milestones), props.transferred],
	([method]) => emit("update:modelValue", method),
	{ immediate: true },
);
</script>

<template>
	<ChoiceCards
		data-test="billing-method-choice"
		:label="__('How is this project billed?')"
		:options="options"
		:model-value="modelValue"
		@update:model-value="(v) => emit('update:modelValue', v)"
	/>
</template>
