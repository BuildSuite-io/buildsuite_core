<script setup>
// "How is this template measured?", asked when a template is created and changed from its Edit
// window. v-model is the form object; the fields it writes are measure_by, repeat_unit, size_uom
// and base_size.
import { computed, useId } from "vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { REPEAT_UNITS, SIZE_UOMS } from "@/utils/estimateTemplate";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: Object, required: true },
	error: { type: String, default: "" },
});
const emit = defineEmits(["update:modelValue"]);
const set = (patch) => emit("update:modelValue", { ...props.modelValue, ...patch });
const by = computed(() => props.modelValue.measure_by || "Fixed");
const what = computed(() => (props.modelValue.repeat_unit?.trim() || __("Unit")).toLowerCase());
const uid = useId();

function pick(value) {
	const patch = { measure_by: value };
	if (value === "Unit" && !props.modelValue.repeat_unit) patch.repeat_unit = "Floor";
	if (value !== "Fixed" && !props.modelValue.size_uom) patch.size_uom = "sq ft";
	set(patch);
}
</script>

<template>
	<div class="space-y-4" data-test="template-measure">
		<ChoiceCards
			:label="__('How is this template measured?')"
			:model-value="by"
			:options="[
				{
					key: 'Fixed',
					label: __('Fixed package'),
					sub: __('The same scope every time, such as a modular kitchen.'),
				},
				{
					key: 'Size',
					label: __('By size'),
					sub: __('Quantities grow with a size, such as a house per sq ft.'),
				},
				{
					key: 'Unit',
					label: __('Repeating unit'),
					sub: __('Added many times, such as a typical floor or a flat.'),
				},
			]"
			@update:model-value="pick"
		/>
		<div v-if="by !== 'Fixed'" class="grid grid-cols-1 sm:grid-cols-3 gap-4">
			<DeskField
				v-if="by === 'Unit'"
				name="repeat_unit"
				:label="__('What repeats')"
				required
				:hint="__('Names each copy: Floor 3, Floor 4.')"
			>
				<input
					class="desk-input"
					:list="`${uid}-unit`"
					:value="modelValue.repeat_unit"
					data-test="measure-unit"
					@input="set({ repeat_unit: $event.target.value })"
				/>
				<datalist :id="`${uid}-unit`">
					<option v-for="u in REPEAT_UNITS" :key="u" :value="__(u)" />
				</datalist>
			</DeskField>
			<DeskField
				name="base_size"
				:label="by === 'Unit' ? __('Size of one {0}', [what]) : __('Base size')"
				:required="by === 'Size'"
				:hint="
					by === 'Unit'
						? __('Optional. Lets the size change on import.')
						: __('The quantities on the template are for this size.')
				"
			>
				<DeskInput
					type="number"
					:min="0"
					step="any"
					:model-value="modelValue.base_size ?? ''"
					data-test="measure-size"
					@update:model-value="(v) => set({ base_size: v })"
				/>
			</DeskField>
			<DeskField
				name="size_uom"
				:label="__('Unit of size')"
				:required="by === 'Size'"
				:hint="__('Pick one or type your own.')"
			>
				<input
					class="desk-input"
					:list="`${uid}-uom`"
					:value="modelValue.size_uom"
					data-test="measure-uom"
					@input="set({ size_uom: $event.target.value })"
				/>
				<datalist :id="`${uid}-uom`">
					<option v-for="u in SIZE_UOMS" :key="u" :value="u" />
				</datalist>
			</DeskField>
		</div>
		<p v-if="error" class="text-xs text-danger-700">{{ error }}</p>
	</div>
</template>
