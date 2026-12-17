<script setup>
// KPI strip at the top of the BOQ page: revision, groups and items, planned, actual, variance and
// who prepared / approved it. Desk density: 6 small cards, modest numbers.
import UserAvatar from "@/components/UserAvatar.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { pctOf, variancePill } from "@/composables/useBoqTree";
import { fmtINR, fmtCompactINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	boq: { type: Object, required: true },
	baseBoq: { type: Object, default: null },
	groupCount: { type: Number, default: 0 },
	totals: { type: Object, required: true },
});
</script>

<template>
	<!-- KPI strip — Desk density: 6 small cards, modest numbers -->
	<div class="grid grid-cols-2 md:grid-cols-6 gap-2 mb-4">
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Revision") }}
			</div>
			<div class="text-base font-semibold text-ink-900 mt-0.5">R{{ boq.revision }}</div>
			<div v-if="baseBoq" class="text-[10px] text-ink-500 mt-0.5">
				{{ __("from") }}
				<DeskLink :to="`/boq/${baseBoq.id}`" class="font-mono"
					>R{{ baseBoq.revision }}</DeskLink
				>
			</div>
			<div v-else class="text-[10px] text-ink-400 mt-0.5">{{ __("original") }}</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Groups · Items") }}
			</div>
			<div class="text-base font-semibold text-ink-900 mt-0.5">
				{{ groupCount }} · {{ totals.itemCount }}
			</div>
			<div class="text-[10px] text-ink-500 mt-0.5">{{ __("across this BOQ") }}</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Planned") }}
			</div>
			<div class="text-base font-semibold text-ink-900 mt-0.5 tabular-nums">
				{{ fmtCompactINR(totals.planned) }}
			</div>
			<div class="text-[10px] text-ink-500 mt-0.5 tabular-nums">
				{{ fmtINR(totals.planned) }}
			</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Actual") }}
			</div>
			<div class="text-base font-semibold text-ink-700 mt-0.5 tabular-nums">
				{{ fmtCompactINR(totals.actual) }}
			</div>
			<div class="text-[10px] text-ink-500 mt-0.5">
				{{ pctOf(totals.actual, totals.planned).toFixed(1) }}% {{ __("of plan") }}
			</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Variance") }}
			</div>
			<div
				class="text-base font-semibold mt-0.5 tabular-nums"
				:class="variancePill(totals.variancePct, totals.actual)"
			>
				{{ totals.variancePct > 0 ? "+" : "" }}{{ totals.variancePct.toFixed(1) }}%
			</div>
			<div class="text-[10px] text-ink-500 mt-0.5 tabular-nums">
				{{ fmtCompactINR(totals.variance) }} {{ __("delta") }}
			</div>
		</div>
		<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Prepared") }}
			</div>
			<div class="flex items-center gap-1 mt-1">
				<span class="text-[10px] text-ink-500 w-12 flex-shrink-0">{{
					__("Prepared")
				}}</span>
				<UserAvatar :user-id="boq.preparedBy" size="xs" />
				<span class="text-[11px] text-ink-500">{{ fmtDate(boq.preparedDate) }}</span>
			</div>
			<!-- Status decides the line: a superseded BOQ with no approver is not awaiting anything. -->
			<div v-if="boq.status === 'Draft'" class="text-[10px] text-ink-400 mt-1">
				{{ __("Draft — not yet submitted") }}
			</div>
			<div v-else-if="boq.status === 'Submitted'" class="text-[10px] text-ink-400 mt-1">
				{{ __("awaiting approval") }}
			</div>
			<div v-else-if="boq.approvedBy" class="flex items-center gap-1 mt-1">
				<span class="text-[10px] text-ink-500 w-12 flex-shrink-0">{{
					__("Approved")
				}}</span>
				<UserAvatar :user-id="boq.approvedBy" size="xs" />
				<span class="text-[11px] text-success-700">{{ fmtDate(boq.approvedDate) }}</span>
			</div>
		</div>
	</div>
</template>
