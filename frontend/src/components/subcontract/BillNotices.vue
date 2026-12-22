<script setup>
// The notes above a Subcontractor Bill: the cancelled banner and amend lineage, the submit / Purchase
// Invoice line, outstanding or fully paid, the advance-linked confirmation and the unlinked-advance
// suggestion.
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	isCancelled: { type: Boolean, required: true },
	isSubmitted: { type: Boolean, required: true },
	submitMsg: { type: String, required: true },
	payment: { type: Object, required: true },
	adv: { type: Object, required: true },
	canLinkAdv: { type: Boolean, required: true },
	availableAdvances: { type: Array, required: true },
	unlinkedTotal: { type: Number, required: true },
	// False for someone without the bill's level-1 read (the Site Engineer): no amounts shown.
	money: { type: Boolean, default: true },
});
const emit = defineEmits(["link-advance"]);
const openLinkAdvance = () => emit("link-advance");
</script>

<template>
	<!-- Cancelled banner + amend lineage -->
	<div
		v-if="isCancelled"
		class="mb-4 px-4 py-2.5 bg-ink-100 border border-ink-200 rounded-md text-xs text-ink-600"
	>
		{{ __("This bill is") }} <span class="font-semibold">{{ __("cancelled") }}</span> —
		{{ __("its postings were reversed. Click") }}
		<span class="font-medium">{{ __("Amend") }}</span>
		{{ __("to create a corrected Draft, or Delete it.") }}
	</div>
	<div v-if="bill.amended_from" class="mb-4 text-xs text-ink-500">
		{{ __("Amended from") }}
		<RouterLink
			:to="`/subcontractor-bills/${bill.amended_from}`"
			class="text-brand-700 hover:underline"
			>{{ bill.amended_from }}</RouterLink
		>
	</div>

	<!-- Submit success + PI reference -->
	<div
		v-if="submitMsg"
		class="mb-4 px-4 py-2.5 bg-success-50 border border-success-200 rounded-md text-xs text-success-700 flex items-center gap-2"
	>
		<span class="text-sm">✓</span><span class="font-medium">{{ submitMsg }}</span>
	</div>
	<div v-else-if="bill.purchase_invoice" class="mb-4 text-xs text-ink-600">
		{{ __("Purchase Invoice") }}
		<DeskLink
			:to="`/app/purchase-invoice/${bill.purchase_invoice}`"
			class="font-mono font-medium text-ink-900"
			>{{ bill.purchase_invoice }}</DeskLink
		>
	</div>
	<div
		v-if="money && isSubmitted && payment.status !== 'Paid'"
		class="mb-4 text-xs text-ink-600"
	>
		{{ __("Outstanding") }}
		<span class="font-semibold text-ink-900 tabular-nums">{{
			fmtINR(payment.outstanding)
		}}</span>
		<span v-if="payment.paid > 0">
			·
			{{ __("paid {0} of {1}", [fmtINR(payment.paid), fmtINR(payment.invoiced)]) }}</span
		>
	</div>
	<div
		v-else-if="money && isSubmitted && payment.status === 'Paid'"
		class="mb-4 text-xs text-success-700"
	>
		{{ __("Fully paid — {0} of {1}", [fmtINR(payment.paid), fmtINR(payment.invoiced)]) }}
	</div>

	<!-- advance linked confirmation -->
	<div
		v-if="adv.msg"
		class="mb-4 px-4 py-2.5 bg-success-50 border border-success-200 rounded-md text-xs text-success-700 flex items-center gap-2"
	>
		<span class="text-sm">✓</span><span class="font-medium">{{ adv.msg }}</span>
	</div>
	<!-- unlinked-advance suggestion (submitted — the bill's PI exists) -->
	<div
		v-if="canLinkAdv && availableAdvances.length && payment.outstanding > 0.01"
		class="mb-4 px-4 py-2.5 bg-info-50 border border-info-200 rounded-md text-xs text-ink-700 flex items-center justify-between gap-3 flex-wrap"
	>
		<span>
			<span class="font-medium text-ink-900">{{
				availableAdvances.length === 1
					? __("{0} has {1} in unlinked advance payment", [
							bill.subcontractor_name,
							fmtINR(unlinkedTotal),
					  ])
					: __("{0} has {1} in unlinked advance payments", [
							bill.subcontractor_name,
							fmtINR(unlinkedTotal),
					  ])
			}}</span>
			{{
				availableAdvances.length === 1
					? __("— link it to this bill to settle the payable.")
					: __("— link them to this bill to settle the payable.")
			}}
		</span>
		<button
			type="button"
			class="text-xs px-2.5 py-1 border border-info-200 bg-white hover:bg-info-50 text-info-700 font-medium flex-shrink-0 rounded-md"
			@click="openLinkAdvance"
		>
			{{ __("Link advance →") }}
		</button>
	</div>
</template>
