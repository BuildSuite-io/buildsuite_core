<script setup>
// Create a subcontractor bill from the manpower count.
//
// The app's standard modal on the dialog layer (a bottom sheet on a phone, centred from sm up).
// Pick the project or sub-project, subcontractor and work order, then the days: a date range
// ticks exactly the days inside it, or tick them one by one. Whatever stops a bill (a draft still
// open, a measured-quantity order, the wrong role) is said in the body with a link to it. The
// server does the work (create_bill_from_manpower): a book made and certified from the days, then
// a Draft bill from certified measurement.

import { computed, reactive, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import {
	createBillFromManpower,
	getBillDays,
	getBillDialogContext,
} from "@/data/subcontractorManpowerApi";
import { fmtCurrency, fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	project: { type: String, default: "" },
	subcontractor: { type: String, default: "" },
	workOrder: { type: String, default: "" },
	projects: { type: Array, default: () => [] }, // the report's project options
});
const emit = defineEmits(["close"]);
const router = useRouter();

const d = reactive({ project: "", subcontractor: "", wo: "" });
const wos = ref([]);
const picked = ref(new Set());
const from = ref("");
const to = ref("");
const billDate = ref(new Date().toISOString().slice(0, 10));
const ctx = ref({ blocker: { reason: "" }, days: [], preview: null, basis: "" });
const error = ref("");
const busy = ref(false);

// A bill from manpower is for Man-day work orders only: the others are billed from measurement.
const manDayWos = computed(() => wos.value.filter((w) => w.basis === "Man-day"));
const subOptions = computed(() => {
	const seen = new Map();
	for (const w of manDayWos.value)
		if (!seen.has(w.subcontractor))
			seen.set(w.subcontractor, {
				value: w.subcontractor,
				label: w.subcontractor_name || w.subcontractor,
			});
	return [...seen.values()];
});
const shownWos = computed(() =>
	manDayWos.value.filter((w) => !d.subcontractor || w.subcontractor === d.subcontractor)
);
const woOptions = computed(() =>
	shownWos.value.map((w) => ({
		value: w.name,
		label: `${w.name} · ${__(w.basis)}`,
	}))
);
const days = computed(() => ctx.value.days || []);
const notManDay = computed(() => !!d.wo && ctx.value.basis && ctx.value.basis !== "Man-day");

async function loadWos() {
	try {
		// A bill from manpower is for Man-day work orders of the Labour-only type; the rest are billed from
		// measurement.
		wos.value = (await getBillDialogContext(d.project, null)).work_orders.filter(
			(w) => w.basis === "Man-day" && w.delivery_type === "Labour-only"
		);
	} catch (err) {
		wos.value = [];
		error.value = err.message;
	}
	if (!shownWos.value.some((w) => w.name === d.wo)) {
		d.wo = shownWos.value.length === 1 ? shownWos.value[0].name : "";
	}
}

let previewSeq = 0;
async function loadDays(withPick) {
	error.value = "";
	if (!d.wo) {
		ctx.value = { blocker: { reason: "" }, days: [], preview: null, basis: "" };
		return;
	}
	const seq = ++previewSeq;
	try {
		const out = await getBillDays(d.wo, withPick ? [...picked.value] : null);
		if (seq !== previewSeq) return;
		ctx.value = out;
		if (!withPick) selectAllDays();
	} catch (err) {
		error.value = err.message;
	}
}

function selectAllDays() {
	picked.value = new Set(days.value.map((x) => x.entry));
	settingRange = true;
	from.value = days.value[0]?.date || "";
	to.value = days.value[days.value.length - 1]?.date || "";
	settingRange = false;
}
let settingRange = false;
// A range ticks exactly the days inside it.
watch([from, to], () => {
	if (settingRange) return;
	picked.value = new Set(
		days.value
			.filter(
				(x) => (!from.value || x.date >= from.value) && (!to.value || x.date <= to.value)
			)
			.map((x) => x.entry)
	);
});
function toggleDay(id) {
	const x = new Set(picked.value);
	if (x.has(id)) x.delete(id);
	else x.add(id);
	picked.value = x;
}
function toggleAll(on) {
	if (on) selectAllDays();
	else picked.value = new Set();
}
const allPicked = computed(
	() => days.value.length > 0 && days.value.every((x) => picked.value.has(x.entry))
);
// The preview follows the ticks.
watch(picked, () => d.wo && !notManDay.value && loadDays(true));

watch(
	() => d.project,
	() => props.open && loadWos()
);
watch(
	() => d.subcontractor,
	() => {
		if (!shownWos.value.some((w) => w.name === d.wo))
			d.wo = shownWos.value.length === 1 ? shownWos.value[0].name : "";
	}
);
watch(
	() => d.wo,
	() => loadDays(false)
);

watch(
	() => props.open,
	async (o) => {
		if (!o) return;
		error.value = "";
		d.project = props.project;
		d.subcontractor = props.subcontractor;
		await loadWos();
		if (props.workOrder) d.wo = props.workOrder;
		loadDays(false);
	},
	{ immediate: true }
);

const blocker = computed(() => ctx.value.blocker || { reason: "" });
const preview = computed(() => ctx.value.preview);
const canCreate = computed(
	() => !!d.wo && !blocker.value.reason && picked.value.size > 0 && !busy.value
);
async function create() {
	error.value = "";
	busy.value = true;
	try {
		const out = await createBillFromManpower(d.wo, [...picked.value], billDate.value);
		emit("close");
		router.push(`/subcontractor-bills/${out.bill}`);
	} catch (err) {
		error.value = err.message;
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-end sm:items-center justify-center sm:p-4"
			@click="emit('close')"
		>
			<div
				class="bg-white w-full sm:max-w-2xl max-h-[92vh] sm:max-h-[88vh] flex flex-col rounded-t-2xl sm:rounded-xl border border-ink-200 shadow-lg"
				role="dialog"
				aria-labelledby="mp-bill-title"
				@click.stop
			>
				<header
					class="px-4 sm:px-5 py-3 border-b border-ink-200 flex items-center justify-between gap-3 shrink-0"
				>
					<div>
						<h2 id="mp-bill-title" class="text-sm font-semibold text-ink-900">
							{{ __("Create bill from manpower") }}
						</h2>
						<p class="text-[11px] text-ink-500">
							{{
								__("Bills the man-days recorded on site at the work order's rates")
							}}
						</p>
					</div>
					<button
						type="button"
						class="w-9 h-9 -me-1.5 flex items-center justify-center text-ink-500 hover:text-ink-900 hover:bg-ink-50 rounded-lg"
						:aria-label="__('Close')"
						@click="emit('close')"
					>
						<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M6 18L18 6M6 6l12 12"
							/>
						</svg>
					</button>
				</header>

				<div class="px-4 sm:px-5 py-4 overflow-y-auto flex-1 space-y-4">
					<div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
						<DeskField :label="__('Project / sub-project')">
							<DeskSearchableSelect
								v-model="d.project"
								:options="projects"
								allow-clear
								:placeholder="__('All projects')"
								:search-placeholder="__('Search…')"
							/>
						</DeskField>
						<DeskField :label="__('Subcontractor')">
							<DeskSearchableSelect
								v-model="d.subcontractor"
								:options="subOptions"
								allow-clear
								:placeholder="__('Any')"
								:search-placeholder="__('Search…')"
							/>
						</DeskField>
						<DeskField :label="__('Work order')" required>
							<DeskSearchableSelect
								v-model="d.wo"
								:options="woOptions"
								:placeholder="__('Pick…')"
								:search-placeholder="__('Search…')"
							/>
						</DeskField>
					</div>

					<p v-if="!d.wo" class="text-xs text-ink-500 py-6 text-center">
						{{
							shownWos.length
								? __("Pick the work order to bill.")
								: __("No submitted work order with manpower recorded here.")
						}}
					</p>

					<template v-else>
						<div
							v-if="blocker.reason"
							class="px-3 py-2.5 rounded-md bg-warning-50 border border-warning-200 text-xs text-warning-800 flex flex-wrap items-center gap-x-3 gap-y-1"
						>
							<span class="flex-1 min-w-[200px]">{{ blocker.reason }}</span>
							<RouterLink
								v-if="blocker.bill"
								:to="`/subcontractor-bills/${blocker.bill}`"
								class="text-brand-700 font-medium hover:underline"
								@click="emit('close')"
								>{{ __("Open {0} →", [blocker.bill]) }}</RouterLink
							>
							<RouterLink
								v-else-if="blocker.work_order"
								:to="`/subcontractor-work-orders/${blocker.work_order}`"
								class="text-brand-700 font-medium hover:underline"
								@click="emit('close')"
								>{{ __("Open {0} →", [blocker.work_order]) }}</RouterLink
							>
						</div>

						<template v-if="!notManDay">
							<div class="grid grid-cols-2 sm:grid-cols-3 gap-3">
								<DeskField :label="__('From')"
									><DeskInput v-model="from" type="date"
								/></DeskField>
								<DeskField :label="__('To')"
									><DeskInput v-model="to" type="date"
								/></DeskField>
								<DeskField
									:label="__('Bill date')"
									class="col-span-2 sm:col-span-1"
								>
									<DeskInput v-model="billDate" type="date" />
								</DeskField>
							</div>

							<div class="border border-ink-200 rounded-lg overflow-hidden">
								<div
									class="px-3 py-2 bg-ink-50 border-b border-ink-200 flex items-center gap-3"
								>
									<label
										class="flex items-center gap-2 text-[11px] uppercase tracking-wider text-ink-600 font-medium cursor-pointer"
									>
										<input
											type="checkbox"
											class="w-4 h-4 accent-brand-600"
											:checked="allPicked"
											@change="toggleAll($event.target.checked)"
										/>
										{{ __("Days not billed yet") }}
									</label>
									<span class="ms-auto text-[11px] text-ink-500">{{
										__("{0} of {1} ticked", [picked.size, days.length])
									}}</span>
								</div>
								<label
									v-for="x in days"
									:key="x.entry"
									class="flex items-center gap-3 px-3 py-2.5 border-t border-ink-100 first:border-t-0 cursor-pointer hover:bg-brand-50/30 text-xs"
								>
									<input
										type="checkbox"
										class="w-4 h-4 accent-brand-600 shrink-0"
										:checked="picked.has(x.entry)"
										@change="toggleDay(x.entry)"
									/>
									<span class="flex-1 text-ink-900"
										>{{ fmtDate(x.date)
										}}<span
											v-if="(x.shift || 'Day') !== 'Day'"
											class="ms-1 text-[10px] text-ink-400"
											>{{ __(x.shift) }}</span
										></span
									>
									<span class="text-ink-500 tabular-nums w-20 text-end">{{
										x.people === 1
											? __("1 person")
											: __("{0} people", [x.people])
									}}</span>
									<span class="text-ink-700 tabular-nums w-24 text-end">{{
										__("{0} man-days", [fmtQty(x.man_days)])
									}}</span>
									<span class="text-ink-900 tabular-nums w-24 text-end">{{
										fmtCurrency(x.value)
									}}</span>
								</label>
								<p
									v-if="!days.length"
									class="px-3 py-5 text-center text-xs text-ink-400"
								>
									{{ __("Every recorded day on this order is already billed.") }}
								</p>
							</div>

							<div
								v-if="preview && preview.lines.length"
								class="border border-ink-200 rounded-lg text-xs"
							>
								<div
									v-for="l in preview.lines"
									:key="l.line"
									class="flex items-start gap-3 px-3 py-2 border-b border-ink-100"
								>
									<span class="flex-1 text-ink-900"
										>{{ l.trade
										}}<span
											v-if="l.carried"
											class="block text-[10px] text-warning-700"
											>{{
												__(
													"includes {0} already certified but not billed",
													[fmtQty(l.carried)]
												)
											}}</span
										></span
									>
									<span class="text-ink-500 tabular-nums"
										>{{ fmtQty(l.qty) }} × {{ fmtCurrency(l.rate) }}</span
									>
									<span class="text-ink-900 tabular-nums w-24 text-end">{{
										fmtCurrency(l.amount)
									}}</span>
								</div>
								<div class="flex px-3 py-1.5 text-ink-600">
									<span class="flex-1">{{ __("Gross") }}</span
									><span class="tabular-nums">{{
										fmtCurrency(preview.gross)
									}}</span>
								</div>
								<div class="flex px-3 py-1.5 text-ink-600">
									<span class="flex-1">{{
										__("Retention {0}%", [preview.retention_percent])
									}}</span
									><span class="tabular-nums"
										>− {{ fmtCurrency(preview.retention) }}</span
									>
								</div>
								<div
									class="flex px-3 py-2 border-t border-ink-200 font-semibold text-ink-900"
								>
									<span class="flex-1">{{ __("Net payable") }}</span
									><span class="tabular-nums">{{
										fmtCurrency(preview.net)
									}}</span>
								</div>
							</div>
						</template>
					</template>

					<p v-if="error" class="text-xs text-danger-700">{{ error }}</p>
				</div>

				<footer
					class="px-4 sm:px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 shrink-0"
				>
					<p class="hidden sm:block text-[10px] text-ink-500 flex-1">
						{{
							__(
								"Certifies a Measurement Book from these days in your name, then raises a Draft bill."
							)
						}}
					</p>
					<button
						type="button"
						class="text-xs px-3 h-9 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="emit('close')"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="desk-save-btn !h-9"
						:disabled="!canCreate"
						:class="!canCreate ? 'opacity-40 cursor-not-allowed' : ''"
						@click="create"
					>
						{{ busy ? __("Creating…") : __("Create draft bill") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
