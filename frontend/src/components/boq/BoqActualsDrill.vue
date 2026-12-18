<script setup>
// Actuals drill-down (R1) — the source documents behind a group / item Actual. `drill` is
// { title, subtitle, entries, total, loading }; the page loads it (useBoqCosts). Tabs split out
// machinery usage, labour attendance and timesheets; each entry opens its source document.
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import { fmtINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	drill: { type: Object, required: true },
});
const emit = defineEmits(["close"]);
const router = useRouter();

const drillTab = ref("all"); // "all" | "machinery" | "labour" | "timesheets"
const machineryEntries = computed(() =>
	(props.drill?.entries || []).filter((e) => e.source_doctype === "Machinery Usage")
);
const machineryTotal = computed(() => machineryEntries.value.reduce((t, e) => t + e.amount, 0));
const LABOUR_SOURCES = ["Labour Attendance Register", "Overtime Attendance Register"];
// Labour is one reading of the registers, split by how it was captured: attendance sheets under
// "Labour attendance", timesheets under "Timesheets".
const allLabourEntries = computed(() =>
	(props.drill?.entries || []).filter((e) => LABOUR_SOURCES.includes(e.source_doctype))
);
const labourEntries = computed(() =>
	allLabourEntries.value.filter((e) =>
		drillTab.value === "timesheets" ? e.source === "Timesheet" : e.source !== "Timesheet"
	)
);
const labourTotal = computed(() => labourEntries.value.reduce((t, e) => t + e.amount, 0));

// Navigate to the source document an entry was derived from. In-app where a screen exists,
// else the Desk form in a new tab.
function openActualSource(e) {
	if (e.source_doctype === "Subcontractor Bill") {
		router.push(`/subcontractor-bills/${e.source_name}`);
	} else if (e.source_doctype === "Machinery Usage") {
		router.push(`/machinery-usage/${e.source_name}`);
	} else if (LABOUR_SOURCES.includes(e.source_doctype)) {
		router.push(
			e.source === "Timesheet"
				? `/timesheets/${e.timesheet}`
				: `/field-attendance/${e.field_attendance}`
		);
	} else if (e.source_doctype === "Stock Entry") {
		window.open(`/app/stock-entry/${encodeURIComponent(e.source_name)}`, "_blank", "noopener");
	} else if (e.source_doctype === "Expense Entry") {
		window.open(
			`/app/expense-entry/${encodeURIComponent(e.source_name)}`,
			"_blank",
			"noopener"
		);
	} else if (e.source_doctype === "Journal Entry") {
		window.open(
			`/app/journal-entry/${encodeURIComponent(e.source_name)}`,
			"_blank",
			"noopener"
		);
	}
}
const COST_TYPE_TONE = {
	Material: "bg-info-50 text-info-700",
	Subcontract: "bg-brand-50 text-brand-700",
	Overhead: "bg-warning-50 text-warning-700",
	Labour: "bg-success-50 text-success-700",
	Plant: "bg-ink-100 text-ink-700",
};
</script>

<template>
	<!-- Actuals drill-down (R1) — the source documents behind a group / item Actual -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-2xl shadow-xl rounded-xl"
			@click.stop
		>
			<header
				class="px-4 py-3 border-b border-ink-200 flex items-start justify-between gap-3"
			>
				<div class="min-w-0">
					<h2 class="text-sm font-semibold text-ink-900 truncate">
						{{ drill.title }}
					</h2>
					<p class="text-[11px] text-ink-500">{{ drill.subtitle }}</p>
				</div>
				<button
					type="button"
					class="text-ink-400 hover:text-ink-900 flex-shrink-0"
					@click="emit('close')"
				>
					✕
				</button>
			</header>
			<div class="px-4 py-3">
				<div v-if="drill.loading" class="py-8 text-center text-xs text-ink-400">
					{{ __("Loading…") }}
				</div>
				<div
					v-else-if="!drill.entries.length"
					class="py-8 text-center text-xs text-ink-400"
				>
					{{ __("No source documents yet — this actual is “— pending”.") }}
				</div>
				<div v-if="!drill.loading && drill.entries.length" class="flex gap-1 mb-3">
					<button
						v-for="t in [
							{ key: 'all', label: __('All') },
							{ key: 'machinery', label: __('Machinery usage') },
							{ key: 'labour', label: __('Labour attendance') },
							{ key: 'timesheets', label: __('Timesheets') },
						]"
						:key="t.key"
						type="button"
						class="text-xs px-2.5 py-1 rounded-full border"
						:class="
							drillTab === t.key
								? 'bg-brand-50 text-brand-700 border-brand-200'
								: 'text-ink-600 border-ink-200 hover:bg-ink-50'
						"
						@click="drillTab = t.key"
					>
						{{ t.label }}
					</button>
				</div>
				<template
					v-if="
						(drillTab === 'labour' || drillTab === 'timesheets') &&
						drill.entries.length
					"
				>
					<div
						v-if="!labourEntries.length"
						class="py-8 text-center text-xs text-ink-400"
					>
						{{
							drillTab === "timesheets"
								? __("No timesheet is coded to this cost code.")
								: __("No labour attendance is coded to this cost code.")
						}}
					</div>
					<table v-else class="w-full text-xs">
						<thead
							class="text-[10px] uppercase tracking-wider text-ink-500 border-b border-ink-200"
						>
							<tr>
								<th class="text-start py-2 pe-2">{{ __("Worker") }}</th>
								<th class="text-start py-2 pe-2">
									{{ __("Day / overtime") }}
								</th>
								<th class="text-end py-2 pe-2">{{ __("Rate") }}</th>
								<th class="text-end py-2">{{ __("Amount") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="e in labourEntries"
								:key="e.source_doctype + e.source_name"
								class="border-b border-ink-100 last:border-0"
							>
								<td class="py-2 pe-2">
									<button
										type="button"
										class="text-brand-700 hover:underline text-start"
										@click="openActualSource(e)"
									>
										{{ e.employee_name }}
									</button>
									<div class="text-[10px] text-ink-400">
										<span class="font-mono">{{
											e.field_attendance || e.timesheet
										}}</span>
										<span v-if="e.date"> · {{ fmtDate(e.date) }}</span>
									</div>
								</td>
								<td class="py-2 pe-2 text-ink-600 whitespace-nowrap">
									{{ e.kind === "Overtime" ? __("Overtime") : __(e.kind) }}
									· {{ e.quantity }} {{ e.unit }}
								</td>
								<td class="py-2 pe-2 text-end tabular-nums text-ink-600">
									{{ fmtINR(e.rate) }}
								</td>
								<td class="py-2 text-end tabular-nums text-ink-900 font-medium">
									{{ fmtINR(e.amount) }}
								</td>
							</tr>
						</tbody>
						<tfoot>
							<tr class="border-t-2 border-ink-200">
								<td
									colspan="3"
									class="py-2 text-end text-[11px] font-semibold text-ink-700 uppercase tracking-wider"
								>
									{{
										drillTab === "timesheets"
											? __("Timesheets total")
											: __("Labour total")
									}}
								</td>
								<td
									class="py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
								>
									{{ fmtINR(labourTotal) }}
								</td>
							</tr>
						</tfoot>
					</table>
				</template>
				<template v-else-if="drillTab === 'machinery' && drill.entries.length">
					<div
						v-if="!machineryEntries.length"
						class="py-8 text-center text-xs text-ink-400"
					>
						{{ __("No machinery usage is coded to this cost code.") }}
					</div>
					<table v-else class="w-full text-xs">
						<thead
							class="text-[10px] uppercase tracking-wider text-ink-500 border-b border-ink-200"
						>
							<tr>
								<th class="text-start py-2 pe-2">{{ __("Machine") }}</th>
								<th class="text-start py-2 pe-2">{{ __("Time used") }}</th>
								<th class="text-end py-2 pe-2">{{ __("Rate") }}</th>
								<th class="text-end py-2 pe-2">{{ __("Fuel") }}</th>
								<th class="text-end py-2">{{ __("Amount") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="e in machineryEntries"
								:key="e.source_name"
								class="border-b border-ink-100 last:border-0"
							>
								<td class="py-2 pe-2">
									<button
										type="button"
										class="text-brand-700 hover:underline text-start"
										@click="openActualSource(e)"
									>
										{{ e.machine_name }}
									</button>
									<div class="text-[10px] text-ink-400">
										<span class="font-mono">{{ e.source_name }}</span>
										<span v-if="e.date"> · {{ fmtDate(e.date) }}</span>
									</div>
								</td>
								<td class="py-2 pe-2 text-ink-600 whitespace-nowrap">
									{{ e.quantity }} {{ e.unit }}
								</td>
								<td class="py-2 pe-2 text-end tabular-nums text-ink-600">
									{{ fmtINR(e.rate) }}
								</td>
								<td class="py-2 pe-2 text-end tabular-nums text-ink-600">
									{{ fmtINR(e.fuel) }}
								</td>
								<td class="py-2 text-end tabular-nums text-ink-900 font-medium">
									{{ fmtINR(e.amount) }}
								</td>
							</tr>
						</tbody>
						<tfoot>
							<tr class="border-t-2 border-ink-200">
								<td
									colspan="4"
									class="py-2 text-end text-[11px] font-semibold text-ink-700 uppercase tracking-wider"
								>
									{{ __("Machinery total") }}
								</td>
								<td
									class="py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
								>
									{{ fmtINR(machineryTotal) }}
								</td>
							</tr>
						</tfoot>
					</table>
				</template>
				<table v-else-if="drill.entries.length" class="w-full text-xs">
					<thead
						class="text-[10px] uppercase tracking-wider text-ink-500 border-b border-ink-200"
					>
						<tr>
							<th class="text-start py-2 pe-2">{{ __("Type") }}</th>
							<th class="text-start py-2 pe-2">{{ __("Source document") }}</th>
							<th class="text-start py-2 pe-2">{{ __("Party") }}</th>
							<th class="text-start py-2 pe-2">{{ __("Date") }}</th>
							<th class="text-end py-2">{{ __("Amount") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="(e, i) in drill.entries"
							:key="i"
							class="border-b border-ink-100 last:border-0"
						>
							<td class="py-2 pe-2">
								<span
									class="text-[10px] px-1.5 py-0.5 rounded-full whitespace-nowrap"
									:class="
										COST_TYPE_TONE[e.cost_type] || 'bg-ink-100 text-ink-700'
									"
									>{{ __(e.cost_type) }}</span
								>
							</td>
							<td class="py-2 pe-2">
								<button
									type="button"
									class="text-brand-700 hover:underline text-start"
									@click="openActualSource(e)"
								>
									{{ e.source_doctype }} ·
									<span class="font-mono">{{ e.source_name }}</span>
								</button>
								<div v-if="e.label" class="text-[10px] text-ink-400 truncate">
									{{ e.label }}
								</div>
							</td>
							<td class="py-2 pe-2 text-ink-600">{{ e.party || "—" }}</td>
							<td class="py-2 pe-2 text-ink-500 whitespace-nowrap">
								{{ e.date ? fmtDate(e.date) : "—" }}
							</td>
							<td class="py-2 text-end tabular-nums text-ink-900 font-medium">
								{{ fmtINR(e.amount) }}
							</td>
						</tr>
					</tbody>
					<tfoot>
						<tr class="border-t-2 border-ink-200">
							<td
								colspan="4"
								class="py-2 text-end text-[11px] font-semibold text-ink-700 uppercase tracking-wider"
							>
								{{ __("Total actual") }}
							</td>
							<td
								class="py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
							>
								{{ fmtINR(drill.total) }}
							</td>
						</tr>
					</tfoot>
				</table>
				<p class="text-[10px] text-ink-400 mt-3">
					{{
						__(
							"Every rail resolves through the cost code. Cancelling a source removes its entry — the log shows live cost only. A machinery usage log counts once submitted and drops out when cancelled. Labour counts from the attendance registers a submitted Field Attendance creates; rows without a cost code do not post."
						)
					}}
				</p>
			</div>
		</div>
	</div>
</template>
