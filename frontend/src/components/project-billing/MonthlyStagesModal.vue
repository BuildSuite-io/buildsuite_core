<script setup>
// The same bill every month (maintenance, a consultancy fee): one dated payment stage a month.
import { computed, ref } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { addMonthlyStages } from "@/data/projectBillingApi";
import { toDateInputValue } from "@/utils/dateInput";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	billing: { type: Object, required: true },
});
const emit = defineEmits(["close", "update"]);

const form = ref({
	payment_milestone: __("Monthly fee"),
	first_date: toDateInputValue(new Date()),
	months: 12,
	percentage: Math.max(
		0,
		+(100 - props.billing.milestones.reduce((a, m) => a + m.percentage, 0)).toFixed(2),
	),
	client_sign_off: false,
});
const each = computed(() => {
	const months = Math.round(Number(form.value.months) || 0);
	const share = Number(form.value.percentage) || 0;
	return months > 0 ? (props.billing.contract_value * share) / 100 / months : 0;
});
const notice = ref("");
const saving = ref(false);
async function save() {
	saving.value = true;
	notice.value = "";
	try {
		emit(
			"update",
			await addMonthlyStages(props.projectId, {
				...form.value,
				months: Math.round(Number(form.value.months) || 0),
				percentage: Number(form.value.percentage) || 0,
				client_sign_off: form.value.client_sign_off ? 1 : 0,
			}),
		);
		emit("close");
	} catch (err) {
		notice.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<ClaimDialog :title="__('Repeat every month')" @close="emit('close')">
		<div class="space-y-3">
			<DeskField :label="__('Name')" required>
				<DeskInput
					v-model="form.payment_milestone"
					:placeholder="__('e.g. Monthly maintenance fee')"
				/>
			</DeskField>
			<div class="grid grid-cols-2 gap-3">
				<DeskField :label="__('First bill on')">
					<DeskInput v-model="form.first_date" type="date" />
				</DeskField>
				<DeskField :label="__('Number of months')">
					<DeskInput v-model="form.months" type="number" :min="2" :max="60" />
				</DeskField>
				<DeskField
					:label="__('Share of the contract (%)')"
					:hint="__('All the months together.')"
				>
					<DeskInput
						v-model="form.percentage"
						type="number"
						:min="0"
						:max="100"
						step="any"
					/>
				</DeskField>
				<DeskField :label="__('Each month')">
					<div class="text-sm text-ink-900 tabular-nums py-1.5">{{ fmtINR(each) }}</div>
				</DeskField>
			</div>
			<label class="flex items-center gap-2 text-sm text-ink-700">
				<input v-model="form.client_sign_off" type="checkbox" class="accent-brand-600" />
				{{ __("Needs the client's sign-off each month") }}
			</label>
			<p v-if="notice" class="text-xs text-danger-700">{{ notice }}</p>
		</div>
		<template #action>
			<button
				type="button"
				class="desk-save-btn"
				data-test="save-monthly-stages"
				:disabled="saving"
				@click="save"
			>
				{{ __("Add") }}
			</button>
		</template>
	</ClaimDialog>
</template>
