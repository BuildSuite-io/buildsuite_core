<script setup>
// Payment terms as a list: each milestone, when it falls due, its share and amount.
import { fmtINR, fmtNumber } from "@/utils/format";
import { payableLabel } from "@/utils/projectSetup";

defineProps({ milestones: { type: Array, required: true } });
</script>

<template>
	<ul class="border border-ink-200 divide-y divide-ink-100 rounded-md">
		<li
			v-for="(m, i) in milestones"
			:key="i"
			class="flex items-center gap-3 px-3 py-1.5 text-xs"
		>
			<span class="flex-1 min-w-0">
				<span class="text-ink-900">{{ m.payment_milestone }}</span>
				<span class="block text-[11px] text-ink-500">{{ payableLabel(m) }}</span>
			</span>
			<span class="tabular-nums text-ink-600">{{ fmtNumber(m.percentage) }}%</span>
			<span class="tabular-nums text-ink-900 min-w-[6rem] text-end">{{
				fmtINR(m.amount)
			}}</span>
		</li>
	</ul>
</template>
