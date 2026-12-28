<script setup>
// Add or change one payment stage. `row` empty: a new one.
import { computed, ref } from "vue";
import ClaimDialog from "@/components/client-bill/ClaimDialog.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import { useDoctypeMeta } from "@/composables/useDoctypeMeta";
import { savePaymentStage } from "@/data/projectBillingApi";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	billing: { type: Object, required: true },
	row: { type: Object, default: null },
});
const emit = defineEmits(["close", "update"]);

const { selectOptions } = useDoctypeMeta("BuildSuite Payment Milestone");
const payables = computed(() => selectOptions("payable"));
const left = Math.max(
	0,
	+(100 - props.billing.milestones.reduce((a, m) => a + m.percentage, 0)).toFixed(2),
);
const form = ref({
	payment_milestone: props.row?.payment_milestone || "",
	payable: props.row?.payable || "Stage completes",
	stage_planning: props.row?.stage_planning || null,
	due_date: props.row?.due_on || "",
	percentage: props.row ? props.row.percentage : left,
	client_sign_off: !!props.row?.client_sign_off,
});
const amount = computed(
	() => (props.billing.contract_value * (Number(form.value.percentage) || 0)) / 100,
);
const notice = ref("");
const saving = ref(false);
async function save() {
	const f = form.value;
	saving.value = true;
	notice.value = "";
	try {
		const res = await savePaymentStage(
			props.projectId,
			{
				...f,
				percentage: Number(f.percentage) || 0,
				stage_planning: f.payable === "Stage completes" ? f.stage_planning : null,
				due_date: f.payable === "On a date" ? f.due_date || null : null,
				client_sign_off: f.client_sign_off ? 1 : 0,
			},
			props.row?.name,
		);
		emit("update", res);
		emit("close");
	} catch (err) {
		notice.value = err.message;
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<ClaimDialog
		:title="row ? __('Edit payment stage') : __('Add payment stage')"
		@close="emit('close')"
	>
		<div class="space-y-3">
			<DeskField :label="__('Name')" required>
				<DeskInput
					v-model="form.payment_milestone"
					:placeholder="__('e.g. Structure complete')"
				/>
			</DeskField>
			<DeskField :label="__('Payable')">
				<DeskSelect v-model="form.payable">
					<option v-for="p in payables" :key="p" :value="p">{{ __(p) }}</option>
				</DeskSelect>
			</DeskField>
			<DeskField
				v-if="form.payable === 'Stage completes'"
				:label="__('Stage')"
				:hint="
					billing.stages.length
						? ''
						: __('This project has no stages yet. Add them on its Stage Planning tab.')
				"
			>
				<DeskSearchableSelect
					v-model="form.stage_planning"
					:options="billing.stages"
					:placeholder="__('Pick a stage…')"
					:search-placeholder="__('Search stages…')"
					allow-clear
				/>
			</DeskField>
			<DeskField v-if="form.payable === 'On a date'" :label="__('Date')">
				<DeskInput v-model="form.due_date" type="date" />
			</DeskField>
			<div class="grid grid-cols-2 gap-3">
				<DeskField :label="__('Share of the contract (%)')">
					<DeskInput
						v-model="form.percentage"
						type="number"
						:min="0"
						:max="100"
						step="any"
					/>
				</DeskField>
				<DeskField :label="__('Amount')">
					<div class="text-sm text-ink-900 tabular-nums py-1.5">
						{{ fmtINR(amount) }}
					</div>
				</DeskField>
			</div>
			<label class="flex items-center gap-2 text-sm text-ink-700">
				<input v-model="form.client_sign_off" type="checkbox" class="accent-brand-600" />
				{{ __("Needs the client's sign-off before it can be billed") }}
			</label>
			<p v-if="notice" class="text-xs text-danger-700">{{ notice }}</p>
		</div>
		<template #action>
			<button
				type="button"
				class="desk-save-btn"
				data-test="save-payment-stage"
				:disabled="saving || !form.payment_milestone.trim()"
				@click="save"
			>
				{{ __("Save") }}
			</button>
		</template>
	</ClaimDialog>
</template>
