<script setup>
// Taxes and Charges: the company-scoped tax template picker and the editable rows (draft), each row's
// amount from the live waterfall.
import { computed } from "vue";
import { showToast } from "@/utils/appToast";
import { getTaxTemplateRows } from "@/data/subcontractApi";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	editable: { type: Boolean, required: true },
	wf: { type: Object, required: true },
});

const CHARGE_TYPES = ["On Net Total", "Actual", "On Previous Row Amount", "On Previous Row Total"];

async function onPickTemplate(tpl) {
	props.bill.taxes_and_charges = tpl;
	if (!tpl) return;
	try {
		props.bill.taxes = await getTaxTemplateRows(tpl);
	} catch (err) {
		showToast(err.message || __("Failed to load template rows"), "error");
	}
}
function addTaxRow() {
	props.bill.taxes.push({ charge_type: "On Net Total", account_head: "", rate: 0 });
}
function removeTaxRow(i) {
	props.bill.taxes.splice(i, 1);
}

// Computed, not inline: the pickers re-run their option query whenever their filters change, and an
// inline array is a new one on every render.
const templateFilters = computed(() =>
	props.bill.company ? [["company", "=", props.bill.company]] : []
);
const accountFilters = computed(() =>
	props.bill?.company
		? [
				["is_group", "=", 0],
				["company", "=", props.bill.company],
		  ]
		: [["is_group", "=", 0]]
);
</script>

<template>
	<!-- Taxes and Charges -->
	<section class="mt-6 bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div
			class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
		>
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Taxes and Charges") }}
			</h3>
			<div v-if="editable" class="flex items-center gap-2">
				<label class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">{{
					__("Template")
				}}</label>
				<div class="w-48">
					<DeskLinkPicker
						:model-value="bill.taxes_and_charges"
						doctype="Purchase Taxes and Charges Template"
						label-field="name"
						value-field="name"
						:filters="templateFilters"
						:placeholder="__('— No tax —')"
						@update:model-value="onPickTemplate"
					/>
				</div>
			</div>
			<span v-else class="text-[11px] text-ink-500">{{
				bill.taxes_and_charges || __("No tax")
			}}</span>
		</div>
		<div class="overflow-x-auto">
			<table class="w-full text-xs" style="min-width: 480px">
				<thead class="bg-white text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-start px-3 py-2 w-8">#</th>
						<th class="text-start px-3 py-2 w-40">{{ __("Type") }}</th>
						<th class="text-start px-3 py-2">{{ __("Account Head") }}</th>
						<th class="text-end px-3 py-2 w-24">{{ __("Tax Rate") }}</th>
						<th class="text-end px-3 py-2 w-32">{{ __("Amount") }}</th>
						<th v-if="editable" class="w-8"></th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="(t, i) in wf.taxRows" :key="i" class="border-t border-ink-100">
						<td class="px-3 py-1.5 text-ink-500">{{ i + 1 }}</td>
						<td class="px-3 py-1.5">
							<select
								v-if="editable"
								v-model="bill.taxes[i].charge_type"
								class="desk-input !py-1 !text-xs"
							>
								<option v-for="ct in CHARGE_TYPES" :key="ct" :value="ct">
									{{ __(ct) }}
								</option>
							</select>
							<span v-else class="text-ink-700">{{ t.charge_type }}</span>
						</td>
						<td class="px-3 py-1.5">
							<DeskLinkPicker
								v-if="editable"
								v-model="bill.taxes[i].account_head"
								doctype="Account"
								label-field="name"
								value-field="name"
								:filters="accountFilters"
								:placeholder="__('Account…')"
							/>
							<span v-else class="text-ink-900">{{ t.account_head || "—" }}</span>
						</td>
						<td class="px-3 py-1.5 text-end">
							<input
								v-if="editable"
								v-model.number="bill.taxes[i].rate"
								type="number"
								min="0"
								step="0.5"
								class="w-full bg-transparent text-end tabular-nums focus:outline-none py-1"
							/>
							<span v-else class="tabular-nums text-ink-700">{{ t.rate }}</span>
						</td>
						<td class="px-3 py-1.5 text-end tabular-nums text-ink-900 font-medium">
							{{ fmtINR(t.amount) }}
						</td>
						<td v-if="editable" class="px-2 py-1.5 text-center">
							<button
								type="button"
								class="text-ink-400 hover:text-danger-600"
								@click="removeTaxRow(i)"
							>
								✕
							</button>
						</td>
					</tr>
					<tr v-if="!wf.taxRows.length">
						<td
							:colspan="editable ? 6 : 5"
							class="px-3 py-3 text-center text-ink-400 italic"
						>
							{{ __("No tax. Pick a template or add a row.") }}
						</td>
					</tr>
				</tbody>
				<tfoot v-if="wf.taxRows.length">
					<tr class="border-t border-ink-200 bg-ink-50">
						<td
							colspan="4"
							class="px-3 py-2 text-end text-[11px] font-semibold uppercase tracking-wider text-ink-700"
						>
							{{ __("Total taxes") }}
						</td>
						<td
							class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
						>
							{{ fmtINR(wf.tax) }}
						</td>
						<td v-if="editable"></td>
					</tr>
				</tfoot>
			</table>
		</div>
		<div v-if="editable" class="px-3 py-2 border-t border-ink-100">
			<button
				type="button"
				class="text-xs text-brand-700 hover:underline"
				@click="addTaxRow"
			>
				{{ __("+ Add row") }}
			</button>
		</div>
	</section>
</template>
