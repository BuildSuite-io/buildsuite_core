<script setup>
// The Subcontractor Bill's summary strip: Work Order (or subcontractor), date, gross, retention and
// net payable.
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	bill: { type: Object, required: true },
	wf: { type: Object, required: true },
	retPct: { type: Number, required: true },
	// False for someone without the bill's level-1 read (the Site Engineer): no amounts shown.
	money: { type: Boolean, default: true },
});
</script>

<template>
	<!-- Summary strip -->
	<div class="grid grid-cols-2 gap-2 mb-4" :class="money ? 'md:grid-cols-5' : 'md:grid-cols-2'">
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ bill.is_direct ? __("Subcontractor") : __("Work Order") }}
			</div>
			<DeskLink
				v-if="!bill.is_direct"
				:to="`/subcontractor-work-orders/${encodeURIComponent(bill.work_order)}`"
				class="text-sm mt-0.5 block"
				>{{ bill.work_order }}</DeskLink
			>
			<div v-else class="text-sm text-ink-900 mt-0.5">{{ bill.subcontractor_name }}</div>
			<div class="text-[10px] text-ink-500">
				{{ bill.is_direct ? __("Direct bill · no WO") : bill.delivery_type }}
			</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Date") }}
			</div>
			<div class="text-sm text-ink-900 mt-0.5">{{ fmtDate(bill.date) }}</div>
			<div
				v-if="bill.supplier_invoice_no || bill.supplier_invoice_date"
				class="text-[10px] text-ink-500 mt-0.5"
			>
				{{ __("Subcontractor inv:") }}
				<span class="text-ink-700 font-medium">{{ bill.supplier_invoice_no || "—" }}</span>
				<template v-if="bill.supplier_invoice_date">
					· {{ fmtDate(bill.supplier_invoice_date) }}</template
				>
			</div>
		</div>
		<template v-if="money">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Gross this period") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ fmtINR(wf.gross) }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Retention") }}
				</div>
				<div class="text-base font-semibold text-warning-700 tabular-nums mt-0.5">
					{{ fmtINR(wf.retention) }}
				</div>
				<div class="text-[10px] text-ink-500">{{ __("{0}% withheld", [retPct]) }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Net payable") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ fmtINR(wf.netPayable) }}
				</div>
			</div>
		</template>
	</div>
</template>
