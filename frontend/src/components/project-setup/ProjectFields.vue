<script setup>
// The new project's own fields, shared by the estimate's window and the won quotation's or
// tender's. v-model is { name, code, category, startDate, endDate, pm }; other keys are kept.
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { __ } from "@/utils/translate";

const props = defineProps({ modelValue: { type: Object, required: true } });
const emit = defineEmits(["update:modelValue"]);
const set = (patch) => emit("update:modelValue", { ...props.modelValue, ...patch });
</script>

<template>
	<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
		<DeskField :label="__('Project name')" required class="sm:col-span-2">
			<DeskInput
				:model-value="modelValue.name"
				data-test="project-name"
				@update:model-value="(v) => set({ name: v })"
			/>
		</DeskField>
		<DeskField :label="__('Project ID')" :hint="__('Leave blank to number it for you.')">
			<DeskInput
				:model-value="modelValue.code"
				:placeholder="__('Auto')"
				@update:model-value="(v) => set({ code: v })"
			/>
		</DeskField>
		<DeskField :label="__('Category')">
			<DeskLinkPicker
				:model-value="modelValue.category"
				doctype="Project Category"
				label-field="name"
				value-field="name"
				:placeholder="__('Optional')"
				@update:model-value="(v) => set({ category: v })"
			/>
		</DeskField>
		<DeskField :label="__('Start date')">
			<DeskInput
				:model-value="modelValue.startDate"
				type="date"
				@update:model-value="(v) => set({ startDate: v })"
			/>
		</DeskField>
		<DeskField :label="__('End date')">
			<DeskInput
				:model-value="modelValue.endDate"
				type="date"
				@update:model-value="(v) => set({ endDate: v })"
			/>
		</DeskField>
		<DeskField :label="__('Project manager')" class="sm:col-span-2">
			<DeskLinkPicker
				:model-value="modelValue.pm"
				doctype="User"
				label-field="full_name"
				value-field="name"
				:search-fields="['full_name', 'name']"
				:placeholder="__('Optional')"
				@update:model-value="(v) => set({ pm: v })"
			/>
		</DeskField>
	</div>
</template>
