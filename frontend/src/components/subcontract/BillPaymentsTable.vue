<script setup>
// The payments made against a submitted Subcontractor Bill.
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	isSubmitted: { type: Boolean, required: true },
	payments: { type: Array, required: true },
});
</script>

<template>
	<!-- Payments made against this bill -->
	<div
		v-if="isSubmitted && payments.length"
		class="mb-4 bg-white border border-ink-200 rounded-lg overflow-hidden"
	>
		<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
			<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Payments") }}
			</h3>
		</div>
		<table class="w-full text-xs">
			<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
				<tr>
					<th class="text-start px-4 py-2">{{ __("Date") }}</th>
					<th class="text-start px-4 py-2">{{ __("Mode") }}</th>
					<th class="text-start px-4 py-2">{{ __("Reference") }}</th>
					<th class="text-start px-4 py-2">{{ __("Entry") }}</th>
					<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
				</tr>
			</thead>
			<tbody>
				<tr v-for="p in payments" :key="p.payment_entry" class="border-t border-ink-100">
					<td class="px-4 py-2 text-ink-500 whitespace-nowrap">
						{{ fmtDate(p.date) }}
					</td>
					<td class="px-4 py-2 text-ink-700">{{ p.mode_of_payment || "—" }}</td>
					<td class="px-4 py-2 text-ink-600">{{ p.reference_no || "—" }}</td>
					<td class="px-4 py-2">
						<DeskLink
							:to="`/app/payment-entry/${p.payment_entry}`"
							class="font-mono text-ink-700"
							>{{ p.payment_entry }}</DeskLink
						>
					</td>
					<td class="px-4 py-2 text-end tabular-nums font-medium text-ink-900">
						{{ fmtINR(p.amount) }}
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</template>
