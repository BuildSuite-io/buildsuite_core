<script setup>
// Supplier bill Taxes and Charges (as the prototype): the bill's tax rows; TDS is shown on its own.
import { fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	// useSupplierBillTotals().waterfall: its `taxes` is the footer total.
	waterfall: { type: Object, required: true },
});
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);
</script>

<template>
	<!-- Taxes and Charges (as the prototype): the bill's tax rows. TDS is shown on its own. -->
	<section class="bg-white border border-ink-200 rounded-lg overflow-hidden" data-bill-taxes>
		<div
			class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
		>
			<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Taxes and Charges") }}
			</h3>
			<span v-if="bill.taxes_and_charges" class="text-[11px] text-ink-500">{{
				bill.taxes_and_charges
			}}</span>
		</div>
		<table class="w-full text-xs">
			<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
				<tr>
					<th class="text-start px-4 py-2 w-8">#</th>
					<th class="text-start px-4 py-2">{{ __("Type") }}</th>
					<th class="text-start px-4 py-2">{{ __("Account Head") }}</th>
					<th class="text-end px-4 py-2">{{ __("Tax Rate") }}</th>
					<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="(t, idx) in bill.taxes" :key="idx" class="border-t border-ink-100">
					<td class="px-4 py-2 text-ink-500">{{ idx + 1 }}</td>
					<td class="px-4 py-2 text-ink-700">{{ __(t.charge_type) }}</td>
					<td class="px-4 py-2 text-ink-900">{{ t.account_head || "—" }}</td>
					<td class="px-4 py-2 text-end tabular-nums text-ink-700">
						{{ t.rate }}
					</td>
					<td class="px-4 py-2 text-end tabular-nums font-medium text-ink-900">
						{{ fmtDoc(t.tax_amount) }}
					</td>
				</tr>
				<tr v-if="!bill.taxes.length">
					<td colspan="5" class="px-4 py-3 text-center text-ink-400 italic">
						{{ __("No tax.") }}
					</td>
				</tr>
			</tbody>
			<tfoot v-if="bill.taxes.length">
				<tr class="border-t border-ink-200 bg-ink-50">
					<td
						colspan="4"
						class="px-4 py-2 text-end text-[11px] font-semibold uppercase tracking-wider text-ink-700"
					>
						{{ __("Total taxes") }}
					</td>
					<td class="px-4 py-2 text-end tabular-nums text-sm font-semibold text-ink-900">
						{{ fmtDoc(waterfall.taxes) }}
					</td>
				</tr>
			</tfoot>
		</table>
	</section>
</template>
