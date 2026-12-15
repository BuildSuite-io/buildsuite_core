<script setup>
// The "Worker" and "Wages" field blocks, shared by the New and Detail screens.

import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { useContractorOptions } from "@/composables/useContractorOptions";

defineProps({
	form: { type: Object, required: true },
	errors: { type: Object, default: () => ({}) },
	// The code is the record id, so it is fixed once the worker exists.
	isExisting: { type: Boolean, default: false },
});

const { contractorOptions } = useContractorOptions();
</script>

<template>
	<DeskSection id="worker" :title="__('Worker')" :cols="3">
		<DeskField
			name="employee"
			:label="__('Employee code')"
			hint="Auto (HR-EMP-#####) if blank."
		>
			<DeskInput v-model="form.employee" placeholder="HR-EMP-00015" :disabled="isExisting" />
		</DeskField>
		<DeskField name="first_name" :label="__('First name')" required :error="errors.first_name">
			<DeskInput v-model="form.first_name" />
		</DeskField>
		<DeskField name="last_name" :label="__('Last name')">
			<DeskInput v-model="form.last_name" />
		</DeskField>
		<DeskField name="gender" :label="__('Gender')" required :error="errors.gender">
			<DeskLinkPicker
				v-model="form.gender"
				doctype="Gender"
				:placeholder="__('Select gender')"
				:error="errors.gender"
			/>
		</DeskField>

		<DeskField
			name="date_of_birth"
			:label="__('Date of birth')"
			required
			:error="errors.date_of_birth"
		>
			<DeskInput v-model="form.date_of_birth" type="date" />
		</DeskField>
		<DeskField
			name="date_of_joining"
			:label="__('Date of joining')"
			required
			:error="errors.date_of_joining"
		>
			<DeskInput v-model="form.date_of_joining" type="date" />
		</DeskField>
		<DeskField name="status" :label="__('Status')">
			<!-- ERPNext also has Suspended and Left, but Left demands a
			     relieving date this form doesn't collect, so it can never save. -->
			<DeskSelect v-model="form.status">
				<option value="Active">{{ __("Active") }}</option>
				<option value="Inactive">{{ __("Inactive") }}</option>
			</DeskSelect>
		</DeskField>

		<DeskField name="custom_trade" :label="__('Trade')">
			<DeskLinkPicker
				v-model="form.custom_trade"
				doctype="Labour Trade"
				label-field="trade"
				:search-fields="['trade', 'name']"
				:placeholder="__('Select trade')"
			/>
		</DeskField>
		<DeskField
			name="custom_contractor"
			:label="__('Contractor')"
			hint="Labour contractor, if engaged through one. Leave blank if engaged directly."
		>
			<!-- Clearable on purpose: blank is a meaningful value here (engaged
			     directly), and DeskLinkPicker has no way to get back to blank. -->
			<DeskSearchableSelect
				v-model="form.custom_contractor"
				:options="contractorOptions"
				:placeholder="__('— Engaged directly —')"
				search-placeholder="Search suppliers…"
				allow-clear
			/>
		</DeskField>
		<DeskField name="cell_number" :label="__('Phone')">
			<DeskInput v-model="form.cell_number" />
		</DeskField>
		<DeskField name="company" :label="__('Company')" required :error="errors.company">
			<DeskLinkPicker
				v-model="form.company"
				doctype="Company"
				:placeholder="__('Select company')"
				:error="errors.company"
			/>
		</DeskField>
	</DeskSection>

	<DeskSection id="wages" :title="__('Wages')" :cols="2">
		<DeskField
			name="custom_wage"
			:label="__('Daily wage')"
			required
			hint="Daily wage — read at attendance posting."
			:error="errors.custom_wage"
		>
			<DeskInput v-model.number="form.custom_wage" type="number" min="0" />
		</DeskField>
		<DeskField
			name="custom_wage_for_overtime"
			:label="__('Overtime wage')"
			hint="Overtime wage per hour."
		>
			<DeskInput v-model.number="form.custom_wage_for_overtime" type="number" min="0" />
		</DeskField>
	</DeskSection>
</template>
