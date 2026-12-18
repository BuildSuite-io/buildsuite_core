<script setup>
// Supplier bill summary strip: supplier, project, bill total (with the company-currency
// equivalent for a foreign-currency bill), outstanding / status, and the supplier's invoice no.
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtDate, fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	payment: { type: Object, required: true },
	state: { type: String, default: "" },
	isSubmitted: { type: Boolean, default: false },
});
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);
</script>

<template>
	<!-- summary strip -->
	<div class="grid grid-cols-2 md:grid-cols-4 gap-3">
		<div class="border border-ink-200 rounded-lg p-3">
			<div class="text-[10px] uppercase tracking-wider text-ink-500">
				{{ __("Supplier") }}
			</div>
			<div class="text-sm font-medium text-ink-900 mt-0.5">
				{{ bill.supplier_name }}
			</div>
			<div v-if="bill.supplier_gstin" class="text-[10px] font-mono text-ink-400 mt-0.5">
				{{ bill.supplier_gstin }}
			</div>
		</div>
		<div class="border border-ink-200 rounded-lg p-3">
			<div class="text-[10px] uppercase tracking-wider text-ink-500">
				{{ __("Project") }}
			</div>
			<DeskLink v-if="bill.project" :to="`/projects/${bill.project}`" class="text-sm">{{
				bill.project_name || bill.project
			}}</DeskLink>
			<div v-else class="text-sm text-ink-500 mt-0.5">—</div>
		</div>
		<div class="border border-ink-200 rounded-lg p-3">
			<div class="text-[10px] uppercase tracking-wider text-ink-500">
				{{ __("Bill total") }}
			</div>
			<div class="text-sm font-semibold text-ink-900 tabular-nums mt-0.5">
				{{ fmtDoc(bill.grand_total) }}
			</div>
			<div
				v-if="bill.currency && bill.currency !== bill.company_currency"
				class="text-[11px] text-ink-500 tabular-nums mt-0.5"
			>
				≈ {{ fmtCurrency(bill.base_grand_total, bill.company_currency) }}
				<span class="text-ink-400">@ {{ bill.conversion_rate }}</span>
			</div>
		</div>
		<div class="border border-ink-200 rounded-lg p-3">
			<div class="text-[10px] uppercase tracking-wider text-ink-500">
				{{ isSubmitted ? __("Outstanding") : __("Status") }}
			</div>
			<div
				v-if="isSubmitted"
				class="text-sm font-semibold tabular-nums mt-0.5"
				:class="payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'"
			>
				{{ fmtDoc(payment.outstanding) }}
			</div>
			<div v-else class="text-sm text-ink-700 mt-0.5">{{ __(state) }}</div>
		</div>
	</div>
	<div v-if="bill.bill_no" class="text-xs text-ink-500">
		{{ __("Supplier invoice") }}
		<span class="font-medium text-ink-700">{{ bill.bill_no }}</span
		><span v-if="bill.bill_date"> · {{ fmtDate(bill.bill_date) }}</span>
	</div>
</template>
