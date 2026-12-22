<script setup>
// The fields for how a task's progress is measured: a percentage, or a quantity with its unit and
// total (prototype S513/S514). On the task forms only: a progress entry just reads them. Sits
// directly in a DeskSection's grid. v-model is the draft { byQty, uom, total }
// (utils/progressMeasure.js).
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: Object, required: true },
	errors: { type: Object, default: () => ({}) }, // { measure?, uom?, total? }
	// Progress is recorded: percentage or unit are fixed, the total is not.
	locked: { type: Boolean, default: false },
});
const emit = defineEmits(["update:modelValue"]);
const set = (patch) => emit("update:modelValue", { ...props.modelValue, ...patch });
</script>

<template>
	<DeskField
		name="progress_measure"
		:label="__('Measure progress in')"
		:error="errors.measure"
		:hint="
			locked
				? __('Fixed: progress is already recorded in it.')
				: __(
						'Pick a percentage or a unit, such as m³ or nos. It can change until the first progress is recorded. Lists and reports still show %.'
				  )
		"
	>
		<!-- a select gives back text, so the options are words, never booleans -->
		<DeskSelect
			:disabled="locked"
			:model-value="modelValue.byQty ? 'quantity' : 'percent'"
			data-test="measure-kind"
			@update:model-value="(v) => set({ byQty: v === 'quantity' })"
		>
			<option value="percent">{{ __("Percentage (%)") }}</option>
			<option value="quantity">{{ __("A quantity") }}</option>
		</DeskSelect>
	</DeskField>
	<template v-if="modelValue.byQty">
		<DeskField name="progress_uom" :label="__('Unit')" required :error="errors.uom">
			<DeskLinkPicker
				:model-value="modelValue.uom"
				doctype="UOM"
				:disabled="locked"
				:placeholder="__('— Select unit —')"
				data-test="measure-uom"
				@update:model-value="(v) => set({ uom: v })"
			/>
		</DeskField>
		<DeskField
			name="progress_total_qty"
			:label="__('Total quantity')"
			required
			:error="errors.total"
			:hint="
				modelValue.uom
					? __('The whole task, in {0}.', [modelValue.uom])
					: __('The whole task, in the unit.')
			"
		>
			<DeskInput
				:model-value="modelValue.total"
				data-test="measure-total"
				type="number"
				min="0"
				step="any"
				@update:model-value="(v) => set({ total: v })"
			/>
		</DeskField>
	</template>
</template>
