<script setup>
// The Manpower tab on a Subcontractor Work Order.
//
// Per line (man-day order) or per trade (any other order): days on site, man-days recorded, how
// much is already in a Measurement Book and how much isn't. On a submitted man-day order,
// "Measure from manpower log" drafts a Measurement Book from the unmeasured rows in a date range;
// the QS certifies it as usual and the bill follows from certified measurement.

import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import DeskLink from "@/components/desk/DeskLink.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { getWorkOrderManpower, measureFromManpower } from "@/data/subcontractorManpowerApi";
import { fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { __ } from "@/utils/translate";

const props = defineProps({ workOrder: { type: String, required: true } });
const emit = defineEmits(["count"]);
const router = useRouter();

const data = ref(null);
const from = ref("");
const to = ref(new Date().toISOString().slice(0, 10));
const error = ref("");
const busy = ref(false);

async function load() {
	try {
		data.value = await getWorkOrderManpower(props.workOrder, from.value, to.value);
		emit("count", data.value.entries.length);
	} catch (err) {
		error.value = err.message;
	}
}
onMounted(load);
watch([from, to], load);

const proposalQty = computed(() =>
	(data.value?.proposal || []).reduce((a, e) => a + (Number(e.quantity) || 0), 0)
);

async function onMeasure() {
	error.value = "";
	busy.value = true;
	try {
		const out = await measureFromManpower(props.workOrder, from.value, to.value);
		router.push(`/measurement-books/${out.measurement_book}`);
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}
const STATUS_LABEL = { Draft: "Draft", Submitted: "Submitted", Cancelled: "Cancelled" };
</script>

<template>
	<section v-if="data">
		<div class="flex items-center justify-between mb-2 gap-3">
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Manpower on site") }}
			</h3>
			<button
				v-if="data.can_record"
				type="button"
				class="text-xs text-brand-700 hover:underline"
				@click="
					router.push(
						`/subcontractor-manpower/new?work_order=${encodeURIComponent(workOrder)}`
					)
				"
			>
				{{ __("+ Record manpower") }}
			</button>
		</div>

		<div
			class="px-3 py-2 mb-3 rounded-md text-[11px] border"
			:class="
				data.man_day
					? 'bg-info-50 border-info-200 text-ink-700'
					: 'bg-ink-50 border-ink-200 text-ink-600'
			"
		>
			<template v-if="data.man_day">
				<span class="font-medium text-ink-900">{{ __("Man-day order.") }}</span>
				{{
					__(
						"The daily manpower count is the quantity: measure it into a Measurement Book, certify it, then bill."
					)
				}}
			</template>
			<template v-else>
				<span class="font-medium text-ink-900">{{
					__("{0} order.", [__(data.billing_basis)])
				}}</span>
				{{
					__(
						"Paid on measured work. The manpower count is a cross-check only and is never billed, unless a row is marked billable daywork."
					)
				}}
			</template>
		</div>

		<div
			v-if="data.summary.length"
			class="bg-white border border-ink-200 rounded-lg overflow-x-auto mb-4"
		>
			<table class="w-full text-xs">
				<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-left px-3 py-2">
							{{ data.man_day ? __("Line") : __("Trade") }}
						</th>
						<th class="text-right px-3 py-2">{{ __("Days on site") }}</th>
						<th class="text-right px-3 py-2">{{ __("Man-days recorded") }}</th>
						<th class="text-right px-3 py-2">{{ __("In a Measurement Book") }}</th>
						<th class="text-right px-3 py-2">{{ __("Not yet measured") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="s in data.summary" :key="s.key" class="border-t border-ink-100">
						<td class="px-3 py-2 text-ink-900">
							{{ s.label }}
							<span v-if="!s.billable" class="ml-1 text-[10px] text-ink-400">{{
								__("info only")
							}}</span>
							<span v-if="s.billable" class="block text-[10px] text-ink-500">{{
								__("{0} {1} awarded", [fmtQty(s.awarded), s.uom || ""])
							}}</span>
						</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-700">
							{{ s.days }}
						</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-900 font-medium">
							{{ fmtQty(s.man_days) }}
						</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-700">
							{{ s.billable ? fmtQty(s.in_mb) : "—" }}
						</td>
						<td
							class="px-3 py-2 text-right tabular-nums"
							:class="
								s.billable && s.not_in_mb
									? 'text-warning-700 font-medium'
									: 'text-ink-400'
							"
						>
							{{ s.billable ? fmtQty(s.not_in_mb) : "—" }}
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<div v-else class="text-xs text-ink-400 italic mb-4">
			{{ __("No manpower submitted yet against this work order.") }}
		</div>

		<div v-if="data.can_measure" class="bg-white border border-ink-200 rounded-lg p-3 mb-4">
			<div class="flex flex-wrap items-end gap-3">
				<div>
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("From") }}
					</div>
					<input v-model="from" type="date" class="desk-input w-40" />
				</div>
				<div>
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("To") }}
					</div>
					<input v-model="to" type="date" class="desk-input w-40" />
				</div>
				<div class="text-xs text-ink-600 pb-1.5">
					{{
						data.proposal.length
							? data.proposal.length === 1
								? __("{0} unmeasured man-days on 1 line", [fmtQty(proposalQty)])
								: __("{0} unmeasured man-days on {1} lines", [
										fmtQty(proposalQty),
										data.proposal.length,
								  ])
							: __("No unmeasured manpower in this range")
					}}
					<span v-if="data.unmeasured && !data.proposal.length" class="text-ink-400">
						· {{ __("{0} unmeasured in total", [fmtQty(data.unmeasured)]) }}</span
					>
				</div>
				<button
					type="button"
					class="desk-save-btn ml-auto"
					:disabled="!data.proposal.length || busy"
					:class="!data.proposal.length ? 'opacity-40 cursor-not-allowed' : ''"
					@click="onMeasure"
				>
					{{ __("Measure from manpower log") }}
				</button>
			</div>
			<p class="text-[10px] text-ink-400 mt-2">
				{{
					__(
						"Creates a Draft Measurement Book. A row can only go into one book; delete the book to free its rows again."
					)
				}}
			</p>
		</div>
		<p v-if="error" class="text-xs text-danger-700 mb-3">{{ error }}</p>

		<h4 class="text-[11px] uppercase tracking-wider font-semibold text-ink-600 mb-2">
			{{ __("Daily entries ({0})", [data.entries.length]) }}
		</h4>
		<div
			v-if="data.entries.length"
			class="bg-white border border-ink-200 rounded-lg overflow-x-auto"
		>
			<table class="w-full text-xs">
				<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-left px-3 py-2">{{ __("Entry") }}</th>
						<th class="text-left px-3 py-2">{{ __("Date") }}</th>
						<th class="text-right px-3 py-2">{{ __("People") }}</th>
						<th class="text-right px-3 py-2">{{ __("Man-days") }}</th>
						<th class="text-left px-3 py-2">{{ __("Status") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="e in data.entries"
						:key="e.name"
						class="border-t border-ink-100 hover:bg-brand-50/30 cursor-pointer"
						@click="router.push(`/subcontractor-manpower/${e.name}`)"
					>
						<td class="px-3 py-2">
							<DeskLink :to="`/subcontractor-manpower/${e.name}`" @click.stop>{{
								e.name
							}}</DeskLink>
						</td>
						<td class="px-3 py-2 text-ink-500">
							{{ fmtDate(e.date)
							}}<span
								v-if="(e.shift || 'Day') !== 'Day'"
								class="ml-1 text-[10px] text-ink-400"
								>{{ __(e.shift) }}</span
							><span
								v-if="e.filed_late"
								class="ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700"
								>{{ __("filed late") }}</span
							>
						</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-700">
							{{ e.total_headcount || 0 }}
						</td>
						<td class="px-3 py-2 text-right tabular-nums text-ink-900">
							{{ fmtQty(e.total_man_days) }}
						</td>
						<td class="px-3 py-2">
							<StatusBadge :status="STATUS_LABEL[e.status]" size="xs" />
						</td>
					</tr>
				</tbody>
			</table>
		</div>
	</section>
	<p v-else-if="error" class="text-xs text-danger-700">{{ error }}</p>
</template>
