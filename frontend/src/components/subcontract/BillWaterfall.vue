<script setup>
// The live "Net payable" waterfall: gross, discount, taxes, TDS, retention and advance recovery, then
// the advances adjusted and (submitted) paid / outstanding.
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	wf: { type: Object, required: true },
	taxRatePct: { type: Number, required: true },
	advanceAdjusted: { type: Number, required: true },
	isSubmitted: { type: Boolean, required: true },
	payment: { type: Object, required: true },
});
</script>

<template>
	<div class="bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Net payable") }}
			</h3>
		</div>
		<div class="p-4 text-xs">
			<div class="flex justify-between py-1">
				<span class="text-ink-600">{{ __("Gross bill value") }}</span
				><span class="tabular-nums font-medium">{{ fmtINR(wf.gross) }}</span>
			</div>
			<div
				v-if="bill.additional_discount_on === 'Net Total' && wf.netDiscount"
				class="flex justify-between py-1"
			>
				<span class="text-ink-500">{{ __("Less: Discount (on Net Total)") }}</span
				><span class="tabular-nums text-ink-600">({{ fmtINR(wf.netDiscount) }})</span>
			</div>
			<div class="flex justify-between py-1 border-t border-ink-100">
				<span class="text-ink-700 font-medium">{{ __("Taxable value") }}</span
				><span class="tabular-nums font-medium">{{ fmtINR(wf.taxable) }}</span>
			</div>
			<div class="flex justify-between py-1">
				<span class="text-ink-500"
					>{{ __("Add: Taxes")
					}}<span v-if="taxRatePct"> (@ {{ taxRatePct }}%)</span></span
				><span class="tabular-nums text-ink-700">+ {{ fmtINR(wf.tax) }}</span>
			</div>
			<div class="flex justify-between py-1 border-t border-ink-100">
				<span class="text-ink-700 font-medium">{{
					bill.additional_discount_on === "Grand Total"
						? __("Grand total")
						: __("Invoice value")
				}}</span
				><span class="tabular-nums font-medium">{{ fmtINR(wf.grandTotal) }}</span>
			</div>
			<template v-if="bill.additional_discount_on === 'Grand Total' && wf.grandDiscount">
				<div class="flex justify-between py-1">
					<span class="text-ink-500">{{ __("Less: Discount (on Grand Total)") }}</span
					><span class="tabular-nums text-ink-600"
						>({{ fmtINR(wf.grandDiscount) }})</span
					>
				</div>
				<div class="flex justify-between py-1 border-t border-ink-100">
					<span class="text-ink-700 font-medium">{{ __("Invoice value") }}</span
					><span class="tabular-nums font-medium">{{ fmtINR(wf.invoiceValue) }}</span>
				</div>
			</template>
			<div class="flex justify-between py-1">
				<span class="text-ink-500">{{
					__("Less: TDS withheld @ {0}%", [bill.apply_tds ? bill.tds_rate || 0 : 0])
				}}</span
				><span class="tabular-nums text-ink-600">({{ fmtINR(wf.tds) }})</span>
			</div>
			<div class="flex justify-between py-1">
				<span class="text-ink-500">{{
					__("Less: Retention held @ {0}%", [bill.retention_percent])
				}}</span>
				<span class="tabular-nums text-warning-700">({{ fmtINR(wf.retention) }})</span>
			</div>
			<div class="text-[10px] text-ink-400 -mt-0.5 mb-0.5">
				{{ __("Held on your books, released on the final bill.") }}
			</div>
			<div v-if="wf.advance" class="flex justify-between py-1">
				<span class="text-ink-500">{{ __("Less: Advance recovery") }}</span
				><span class="tabular-nums text-ink-600">({{ fmtINR(wf.advance) }})</span>
			</div>
			<div class="flex justify-between py-2 border-t-2 border-ink-200 mt-1">
				<span class="font-semibold text-ink-900">{{
					__("Net payable to subcontractor")
				}}</span>
				<span class="tabular-nums font-bold text-base text-brand-700">{{
					fmtINR(wf.netPayable)
				}}</span>
			</div>
			<!-- advances settle the payable (like payments), shown below the total -->
			<div v-if="advanceAdjusted > 0" class="flex justify-between py-1">
				<span class="text-ink-500">{{ __("Advance adjusted") }}</span
				><span class="tabular-nums text-info-700">− {{ fmtINR(advanceAdjusted) }}</span>
			</div>
			<div v-if="advanceAdjusted > 0" class="text-[10px] text-ink-400 -mt-0.5">
				{{
					isSubmitted
						? __("Settles the payable — advance payments linked below.")
						: __(
								"Settles the payable — advance payments linked below; reflects in the outstanding."
						  )
				}}
			</div>
			<template v-if="isSubmitted && advanceAdjusted > 0">
				<div class="flex justify-between py-1">
					<span class="text-ink-500">{{ __("Paid") }}</span
					><span class="tabular-nums text-ink-600">{{ fmtINR(payment.paid) }}</span>
				</div>
				<div class="flex justify-between py-1">
					<span
						class="font-medium"
						:class="
							payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'
						"
						>{{ __("Outstanding") }}</span
					><span
						class="tabular-nums font-medium"
						:class="
							payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'
						"
						>{{ fmtINR(payment.outstanding) }}</span
					>
				</div>
			</template>
		</div>
	</div>
</template>
