<script setup>
// Supplier bill TDS & discount (left) and the Net payable waterfall (right), as the prototype.
// The figures come from useSupplierBillTotals (ERPNext's own totals and TDS).
import { fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	payment: { type: Object, required: true },
	tds: { type: Object, required: true },
	waterfall: { type: Object, required: true },
	advanceAdjusted: { type: Number, default: 0 },
	isSubmitted: { type: Boolean, default: false },
});
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);
</script>

<template>
	<!-- TDS & discount (left) · Net payable waterfall (right), as the prototype -->
	<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
		<section class="bg-white border border-ink-200 rounded-lg overflow-hidden self-start">
			<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
				<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
					{{ __("TDS & discount") }}
				</h3>
			</div>
			<div class="p-4 space-y-3 text-xs">
				<div>
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("TDS (withholding)") }}
					</div>
					<div v-if="tds.apply_tds && tds.category" class="text-ink-900">
						{{ tds.category }}
						<span v-if="tds.rate" class="text-ink-400">({{ tds.rate }}%)</span>
					</div>
					<div v-else class="text-ink-500">{{ __("Not applied") }}</div>
					<p v-if="tds.note" class="text-[10px] text-ink-500 mt-1">
						{{ __("Nothing withheld: {0}.", [__(tds.note)]) }}
					</p>
				</div>
				<div>
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("Additional Discount") }}
					</div>
					<div v-if="waterfall.discount" class="text-ink-900">
						{{
							__("On {0}: {1}", [
								__(bill.additional_discount_on || "Net Total"),
								Number(bill.discount_amount) > 0
									? fmtDoc(bill.discount_amount)
									: `${Number(bill.additional_discount_percentage) || 0}%`,
							])
						}}
					</div>
					<div v-else class="text-ink-500">{{ __("None") }}</div>
				</div>
				<p v-if="!isSubmitted" class="text-[10px] text-ink-400">
					{{ __("Change taxes, TDS and discount by editing the draft.") }}
				</p>
			</div>
		</section>

		<section class="bg-white border border-ink-200 rounded-lg overflow-hidden self-start">
			<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
				<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
					{{ __("Net payable") }}
				</h3>
			</div>
			<div class="p-4 text-xs">
				<div class="flex justify-between py-1">
					<span class="text-ink-600">{{ __("Net total") }}</span
					><span class="tabular-nums font-medium">{{ fmtDoc(waterfall.gross) }}</span>
				</div>
				<div v-if="waterfall.netDiscount" class="flex justify-between py-1">
					<span class="text-ink-500">{{ __("Less: Discount (on Net Total)") }}</span
					><span class="tabular-nums text-ink-600"
						>({{ fmtDoc(waterfall.netDiscount) }})</span
					>
				</div>
				<div class="flex justify-between py-1 border-t border-ink-100">
					<span class="text-ink-700 font-medium">{{ __("Taxable value") }}</span
					><span class="tabular-nums font-medium">{{ fmtDoc(waterfall.taxable) }}</span>
				</div>
				<div class="flex justify-between py-1">
					<span class="text-ink-500">{{ __("Add: Taxes") }}</span
					><span class="tabular-nums text-ink-700">+ {{ fmtDoc(waterfall.taxes) }}</span>
				</div>
				<div class="flex justify-between py-1 border-t border-ink-100">
					<span class="text-ink-700 font-medium">{{
						waterfall.grandDiscount ? __("Grand total") : __("Invoice value")
					}}</span
					><span class="tabular-nums font-medium">{{
						fmtDoc(waterfall.grandTotal)
					}}</span>
				</div>
				<template v-if="waterfall.grandDiscount">
					<div class="flex justify-between py-1">
						<span class="text-ink-500">{{
							__("Less: Discount (on Grand Total)")
						}}</span
						><span class="tabular-nums text-ink-600"
							>({{ fmtDoc(waterfall.grandDiscount) }})</span
						>
					</div>
					<div class="flex justify-between py-1 border-t border-ink-100">
						<span class="text-ink-700 font-medium">{{ __("Invoice value") }}</span
						><span class="tabular-nums font-medium">{{
							fmtDoc(waterfall.invoiceValue)
						}}</span>
					</div>
				</template>
				<div v-if="tds.apply_tds" class="flex justify-between py-1">
					<span class="text-ink-500">{{
						tds.rate
							? __("Less: TDS withheld @ {0}%", [tds.rate])
							: __("Less: TDS withheld")
					}}</span
					><span class="tabular-nums text-ink-600">({{ fmtDoc(tds.amount) }})</span>
				</div>
				<div class="flex justify-between py-2 border-t-2 border-ink-200 mt-1">
					<span class="font-semibold text-ink-900">{{
						__("Net payable to supplier")
					}}</span
					><span class="tabular-nums font-bold text-base text-brand-700">{{
						fmtDoc(waterfall.netPayable)
					}}</span>
				</div>
				<div v-if="advanceAdjusted > 0" class="flex justify-between py-1">
					<span class="text-ink-500">{{ __("Advance adjusted") }}</span
					><span class="tabular-nums text-info-700"
						>− {{ fmtDoc(advanceAdjusted) }}</span
					>
				</div>
				<template v-if="isSubmitted">
					<div class="flex justify-between py-1">
						<span class="text-ink-500">{{ __("Paid") }}</span
						><span class="tabular-nums text-ink-600">{{ fmtDoc(payment.paid) }}</span>
					</div>
					<div
						class="flex justify-between py-1 font-medium"
						:class="
							payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'
						"
					>
						<span>{{ __("Outstanding") }}</span
						><span class="tabular-nums">{{ fmtDoc(payment.outstanding) }}</span>
					</div>
				</template>
				<div v-else-if="advanceAdjusted > 0" class="text-[10px] text-ink-400">
					{{ __("Settles the payable when the bill is submitted.") }}
				</div>
			</div>
		</section>
	</div>
</template>
