<script setup>
// Supplier bill item lines (read-only).
import { fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ bill: { type: Object, required: true } });
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);
</script>

<template>
	<!-- line items -->
	<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
			<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Items") }}
			</h3>
		</div>
		<table class="w-full text-xs">
			<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
				<tr>
					<th class="text-start px-4 py-2">{{ __("Description") }}</th>
					<th class="text-end px-4 py-2">{{ __("Qty") }}</th>
					<th class="text-start px-4 py-2">{{ __("UOM") }}</th>
					<th class="text-end px-4 py-2">{{ __("Rate") }}</th>
					<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="(l, idx) in bill.items" :key="idx" class="border-t border-ink-100">
					<td class="px-4 py-2 text-ink-900">{{ l.description }}</td>
					<td class="px-4 py-2 text-end tabular-nums text-ink-600">
						{{ l.qty }}
					</td>
					<td class="px-4 py-2 text-ink-600">{{ l.uom || "—" }}</td>
					<td class="px-4 py-2 text-end tabular-nums text-ink-600">
						{{ fmtDoc(l.rate) }}
					</td>
					<td class="px-4 py-2 text-end tabular-nums font-medium text-ink-900">
						{{ fmtDoc(l.amount) }}
					</td>
				</tr>
			</tbody>
		</table>
	</section>
</template>
