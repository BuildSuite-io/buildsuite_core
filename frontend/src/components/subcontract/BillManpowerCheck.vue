<script setup>
// The manpower check on a Subcontractor Bill.
//
// Man-day order: per line, man-days claimed to date (certified measurement) against man-days the
// site recorded up to the end of the bill's period. Both cumulative, so a measurement that
// straddles two bills raises no false alarm. Off by more than the tolerance = flagged. It warns;
// the QS decides. Any other order: man-days on site in the bill period, by trade, and the quantity
// billed per man-day. Hidden when there is nothing to say (no manpower, or no right to read it).

import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { getBillManpowerCheck } from "@/data/subcontractorManpowerApi";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: String, required: true },
	// Bumped by the bill page after a save, so the check follows the bill's new lines.
	version: { type: [String, Number], default: 0 },
});
const { canRead } = usePermissions();
const c = ref(null);

async function load() {
	if (!canRead("subcontractorManpower")) return;
	try {
		c.value = await getBillManpowerCheck(props.bill);
	} catch {
		c.value = null;
	}
}
onMounted(load);
watch(() => [props.bill, props.version], load);

const isManDay = computed(() => c.value?.basis === "Man-day");
const show = computed(() => c.value && (isManDay.value || c.value.period_man_days > 0));
const signed = (n) => `${n > 0 ? "+" : ""}${fmtQty(n)}`;
</script>

<template>
	<section
		v-if="show"
		class="mt-6 bg-white border rounded-lg overflow-hidden"
		:class="c.flagged ? 'border-warning-300' : 'border-ink-200'"
	>
		<div
			class="px-4 py-2 border-b flex items-center justify-between gap-3"
			:class="c.flagged ? 'bg-warning-50 border-warning-200' : 'bg-ink-50 border-ink-200'"
		>
			<h3
				class="text-xs uppercase tracking-wider font-semibold"
				:class="c.flagged ? 'text-warning-800' : 'text-ink-700'"
			>
				{{
					c.flagged
						? __("Manpower check: claimed doesn't match the site record")
						: __("Manpower check")
				}}
			</h3>
			<RouterLink
				to="/subcontractor-manpower"
				class="text-[11px] text-brand-700 hover:underline"
				>{{ __("Manpower log") }}</RouterLink
			>
		</div>

		<template v-if="isManDay">
			<div class="px-4 py-2 text-[11px] text-ink-600 border-b border-ink-100">
				{{
					__(
						"Man-days claimed to date (certified measurement) against man-days the site recorded up to {0}. Flagged when they differ by more than {1}%.",
						[fmtDate(c.period_to), c.tolerance_pct]
					)
				}}
			</div>
			<div class="overflow-x-auto">
				<table class="w-full text-xs">
					<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
						<tr>
							<th class="text-left px-3 py-2">{{ __("Line") }}</th>
							<th class="text-right px-3 py-2">{{ __("Claimed to date") }}</th>
							<th class="text-right px-3 py-2">{{ __("Recorded on site") }}</th>
							<th class="text-right px-3 py-2">{{ __("Difference") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="l in c.lines"
							:key="l.line"
							class="border-t border-ink-100"
							:class="l.flagged ? 'bg-warning-50/50' : ''"
						>
							<td class="px-3 py-2 text-ink-900">{{ l.label }}</td>
							<td class="px-3 py-2 text-right tabular-nums">
								{{ fmtQty(l.claimed) }}
							</td>
							<td class="px-3 py-2 text-right tabular-nums">
								{{ fmtQty(l.recorded) }}
							</td>
							<td
								class="px-3 py-2 text-right tabular-nums font-medium"
								:class="l.flagged ? 'text-warning-700' : 'text-ink-500'"
							>
								{{ signed(l.diff) }}
								<span class="text-[10px]"
									>({{ l.pct > 0 ? "+" : "" }}{{ l.pct }}%)</span
								>
							</td>
						</tr>
					</tbody>
				</table>
			</div>
		</template>

		<template v-else>
			<div class="px-4 py-3 text-xs text-ink-700 flex flex-wrap gap-x-6 gap-y-1">
				<span
					><span class="text-ink-500">{{ __("Bill period") }}</span>
					{{
						c.period_from
							? __("{0} to {1}", [fmtDate(c.period_from), fmtDate(c.period_to)])
							: __("up to {0}", [fmtDate(c.period_to)])
					}}</span
				>
				<span
					><span class="text-ink-500">{{ __("On site") }}</span>
					{{
						__("{0} man-days over {1} days", [fmtQty(c.period_man_days), c.entries])
					}}</span
				>
				<span v-if="c.qty_per_man_day != null"
					><span class="text-ink-500">{{ __("Billed") }}</span>
					<span class="font-medium text-ink-900">{{
						__("{0} {1} per man-day", [fmtQty(c.qty_per_man_day), c.uom])
					}}</span></span
				>
				<span v-for="(md, trade) in c.by_trade" :key="trade" class="text-ink-500"
					>{{ trade }}: {{ fmtQty(md) }}</span
				>
			</div>
			<p class="px-4 pb-3 text-[10px] text-ink-400">
				{{
					__(
						"Paid on measured work: the manpower is a cross-check. An output per man-day far from what the trade normally does is worth a look before certifying."
					)
				}}
			</p>
		</template>
	</section>
</template>
