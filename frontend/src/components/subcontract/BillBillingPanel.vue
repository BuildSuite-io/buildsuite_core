<script setup>
// "Retention, TDS & discount": retention, the draft-only advance recovery and bill type, TDS, the
// additional discount (percentage or amount), the expense account and Save billing.
import { computed } from "vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { currencySymbol } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	editable: { type: Boolean, required: true },
	savingBilling: { type: Boolean, required: true },
});
// The discount is stored as two fields (percentage + amount); the panel toggles between them.
const discType = defineModel("discType", { type: String, required: true });
const discValue = defineModel("discValue", { type: Number, required: true });
const emit = defineEmits(["save"]);
const saveBilling = () => emit("save");

// One array per company, not a new one per render: the picker re-runs its option query whenever its
// filters change, so an inline array re-queried it on every keystroke in this panel.
const expenseAccountFilters = computed(() =>
	props.bill.company
		? [
				["root_type", "=", "Expense"],
				["is_group", "=", 0],
				["company", "=", props.bill.company],
		  ]
		: []
);
</script>

<template>
	<div class="bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Retention, TDS & discount") }}
			</h3>
		</div>
		<div class="p-4 space-y-3 text-xs">
			<div>
				<label
					class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>{{ __("Retention %") }}</label
				>
				<input
					v-model.number="bill.retention_percent"
					:readonly="!editable"
					type="number"
					min="0"
					max="20"
					step="0.5"
					class="desk-input"
				/>
			</div>
			<!-- Draft-only inputs the prototype dropped: advances can't be linked until submit, and a
					     Final bill releases retention. Once submitted they read from the waterfall instead. -->
			<div v-if="editable" class="grid grid-cols-2 gap-3">
				<div>
					<label
						class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Advance recovery") }} ({{ currencySymbol() }})</label
					>
					<input
						v-model.number="bill.advance_recovery"
						type="number"
						min="0"
						step="0.01"
						class="desk-input"
					/>
				</div>
				<div>
					<label
						class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Bill type") }}</label
					>
					<select v-model="bill.bill_type" class="desk-input">
						<option value="Normal">{{ __("Normal") }}</option>
						<option value="Final">
							{{ __("Final (release retention)") }}
						</option>
					</select>
				</div>
			</div>
			<p v-else-if="bill.bill_type === 'Final'" class="text-[10px] text-ink-500">
				{{ __("Final bill — retention released.") }}
			</p>
			<div>
				<label class="flex items-center gap-2 py-0.5"
					><input
						type="checkbox"
						v-model="bill.apply_tds"
						:disabled="!editable"
						class="accent-brand-600"
					/><span class="text-ink-800">{{ __("Apply TDS (withholding)") }}</span></label
				>
				<div v-if="bill.apply_tds" class="mt-1.5">
					<label
						class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Withholding category") }}</label
					>
					<DeskLinkPicker
						v-if="editable"
						v-model="bill.tax_withholding_category"
						doctype="Tax Withholding Category"
						label-field="name"
						value-field="name"
						:placeholder="__('Pick category…')"
						:disabled="!editable"
					/>
					<div v-else class="text-ink-900 py-1">
						{{ bill.tax_withholding_category || "—" }}
						<span class="text-ink-400">({{ bill.tds_rate || 0 }}%)</span>
					</div>
				</div>
			</div>
			<div>
				<label
					class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>{{ __("Additional Discount") }}</label
				>
				<div class="flex items-center gap-2">
					<select
						v-if="editable"
						v-model="bill.additional_discount_on"
						class="desk-input !w-32"
					>
						<option value="Net Total">{{ __("Net Total") }}</option>
						<option value="Grand Total">{{ __("Grand Total") }}</option>
					</select>
					<span v-else class="text-ink-600">{{
						__("On {0}:", [bill.additional_discount_on])
					}}</span>
					<input
						v-model.number="discValue"
						:readonly="!editable"
						type="number"
						min="0"
						step="0.01"
						class="desk-input flex-1"
					/>
					<div class="flex border border-ink-200 rounded-md overflow-hidden">
						<button
							type="button"
							:disabled="!editable"
							class="px-2.5 py-1"
							:class="
								discType === '%'
									? 'bg-brand-50 text-brand-700 font-medium'
									: 'bg-white text-ink-600'
							"
							@click="discType = '%'"
						>
							%
						</button>
						<button
							type="button"
							:disabled="!editable"
							class="px-2.5 py-1 border-s border-ink-200"
							:class="
								discType === '₹'
									? 'bg-brand-50 text-brand-700 font-medium'
									: 'bg-white text-ink-600'
							"
							@click="discType = '₹'"
						>
							{{ currencySymbol() }}
						</button>
					</div>
				</div>
				<p class="text-[10px] text-ink-400 mt-1">
					{{ __("Apply on") }}
					<span class="font-medium">{{ __("Net Total") }}</span>
					{{ __("(before tax) or") }}
					<span class="font-medium">{{ __("Grand Total") }}</span>
					{{ __("(after tax).") }}
				</p>
			</div>
			<div class="pt-3 border-t border-ink-100">
				<label
					class="block text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>{{ __("Expense account") }}</label
				>
				<DeskLinkPicker
					v-if="editable"
					v-model="bill.expense_account"
					doctype="Account"
					label-field="name"
					value-field="name"
					:filters="expenseAccountFilters"
					:placeholder="__('Default (Subcontractor Charges)')"
				/>
				<div v-else class="text-ink-900 py-1">
					{{ bill.expense_account || __("Subcontractor Charges (default)") }}
				</div>
				<p class="text-[10px] text-ink-400 mt-1">
					{{ __("Where the cost posts in the ledger.") }}
				</p>
			</div>
			<button
				v-if="editable"
				class="desk-save-btn w-full"
				:disabled="savingBilling"
				@click="saveBilling"
			>
				{{ savingBilling ? __("Saving…") : __("Save billing") }}
			</button>
		</div>
	</div>
</template>
