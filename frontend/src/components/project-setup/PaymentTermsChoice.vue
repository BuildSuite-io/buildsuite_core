<script setup>
// A won quotation or tender carries payment terms: ask whether they go to the project. "Not now"
// leaves them on the offer, and the project's Billing tab offers them later.
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import PaymentTerms from "@/components/project-setup/PaymentTerms.vue";
import { __ } from "@/utils/translate";

defineProps({
	modelValue: { type: Boolean, default: true },
	milestones: { type: Array, required: true },
});
const emit = defineEmits(["update:modelValue"]);
</script>

<template>
	<div v-if="milestones.length" data-test="payment-terms-choice">
		<ChoiceCards
			:label="__('Transfer the payment terms to the project?')"
			:model-value="modelValue"
			:options="[
				{
					key: true,
					label: __('Yes, transfer them'),
					sub: __('{0} milestone(s) go to the project.', [milestones.length]),
				},
				{
					key: false,
					label: __('Not now'),
					sub: __('Add them later from the project\'s Billing tab.'),
				},
			]"
			@update:model-value="(v) => emit('update:modelValue', v)"
		/>
		<PaymentTerms
			class="mt-2 max-h-48 overflow-y-auto"
			:class="modelValue ? '' : 'opacity-60'"
			:milestones="milestones"
		/>
	</div>
</template>
