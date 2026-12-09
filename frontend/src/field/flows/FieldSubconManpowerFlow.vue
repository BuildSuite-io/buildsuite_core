<script setup>
// Subcontractor headcount on a phone (prototype SiteSubconManpowerFlow, S471/S476). Once a day,
// per subcontractor: tap the subcontractor, set the count per trade with - / +, submit. "Same as
// <date>" fills the last submitted counts, so most days are two taps. The trades come from the
// work order, so nobody picks codes or lines on site: a man-day order's trades bill, anything
// else is count only.
//
// The list is the subcontractors with a submitted work order on this project, the same set the
// project home's tile counts (api.field_attendance_app.get_subcontractor_day). The count is the
// form, at ?new=1&sub=<subcontractor>. Submit is save then submit through the full app's
// endpoints (api.subcontractor_manpower); a refused submit deletes the draft, so a retry leaves
// nothing half-filed, and shows the server's reasons.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import { projectName, rememberProject } from "../useProjectName";
import { getSubcontractorDay } from "@/data/fieldAttendanceAppApi";
import { usePagedList } from "../usePagedList";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import {
	deleteManpowerEntry,
	getLastManpowerEntry,
	saveManpowerEntry,
	submitManpowerEntry,
} from "@/data/subcontractorManpowerApi";
import {
	blankRow,
	defaultRowsForWorkOrder,
	isManDayBasis,
	lineCode,
} from "@/utils/subconManpower";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const route = useRoute();

// The day's header (today, "X of Y recorded" over ALL the subcontractors, the trade suggestions),
// from whichever page or form read came last.
const day = ref(null);
function keep(res) {
	day.value = res;
	rememberProject(props.projectId, res.project_name);
	return res;
}
// The subcontractors, a page at a time.
const list = usePagedList(async (page) => keep(await getSubcontractorDay(props.projectId, page)));
watch(() => props.projectId, list.load, { immediate: true });

const today = computed(() => day.value?.today || "");

// ---- which subcontractor (the route holds it, so Back returns to the list) ----
const picked = computed(() => (route.query.new === "1" && route.query.sub) || null);
function pick(s) {
	if (s.done) return;
	router.push({ path: route.path, query: { new: "1", sub: s.subcontractor } });
}
function backToList() {
	router.replace({ path: route.path });
}
// The form reads its subcontractor afresh (it may not be on a loaded page, and may have been
// recorded since).
const pickedSub = ref(null);
const formError = ref("");
const wos = computed(() => pickedSub.value?.work_orders || []);

const woId = ref("");
const rows = ref([]);
const errors = ref([]);
const busy = ref(false);
const yesterday = ref(null);
let rowKey = 0;
const keyed = (r) => ({ ...r, _key: ++rowKey });

const subWos = computed(() => wos.value.filter((w) => w.subcontractor === picked.value));
const wo = computed(() => wos.value.find((w) => w.name === woId.value) || null);

// Opening the form for a subcontractor: a man-day order first, as it is the one paid on this count.
async function openForm(sub) {
	errors.value = [];
	formError.value = "";
	addingTrade.value = false;
	showOt.value = false;
	yesterday.value = null;
	pickedSub.value = null;
	let s = null;
	try {
		const res = keep(
			await getSubcontractorDay(props.projectId, { subcontractor: sub, page_length: 1 })
		);
		s = res.rows[0] || null;
	} catch (err) {
		formError.value = err.message;
		return;
	}
	if (picked.value !== sub) return; // left meanwhile
	if (!s || s.done) {
		// Recorded already, or not one of this project's: back to the list.
		backToList();
		return;
	}
	pickedSub.value = s;
	const first = subWos.value.find(isManDayBasis) || subWos.value[0];
	woId.value = first?.name || "";
	rows.value = defaultRowsForWorkOrder(first).map(keyed);
	try {
		const last = await getLastManpowerEntry(props.projectId, sub, today.value);
		if (picked.value === sub) yesterday.value = last;
	} catch {
		// Only costs the "Same as" button.
	}
}

function changeWo(id) {
	woId.value = id;
	rows.value = defaultRowsForWorkOrder(wo.value).map(keyed);
}
function sameAsYesterday() {
	const y = yesterday.value;
	if (!y) return;
	if (y.work_order && subWos.value.some((w) => w.name === y.work_order))
		woId.value = y.work_order;
	rows.value = (y.rows || []).map((r) =>
		keyed(blankRow({ ...r, billable: !!r.billable, overtime_hours: 0 }))
	);
}
function bump(r, d) {
	r.headcount = Math.max(0, (Number(r.headcount) || 0) + d);
}
const total = computed(() => rows.value.reduce((a, r) => a + (Number(r.headcount) || 0), 0));
const showOt = ref(false);

// A trade not on the work order (a welder turned up today): picked from the suggestions, or typed.
// It is count only unless it is one of a man-day order's lines.
const addingTrade = ref(false);
const tradeSearch = ref("");
const tradeOptions = computed(() => {
	const have = new Set(rows.value.map((r) => String(r.trade || "").toLowerCase()));
	const t = tradeSearch.value.trim().toLowerCase();
	return (day.value?.trades || [])
		.filter((x) => !have.has(x.toLowerCase()))
		.filter((x) => !t || x.toLowerCase().includes(t))
		.slice(0, 30);
});
const typedIsNew = computed(() => {
	const t = tradeSearch.value.trim().toLowerCase();
	if (!t) return false;
	const known = [...(day.value?.trades || []), ...rows.value.map((r) => r.trade || "")];
	return !known.some((x) => String(x).toLowerCase() === t);
});
function startAddTrade() {
	tradeSearch.value = "";
	addingTrade.value = true;
}
function addTradeRow(t) {
	const trade = String(t || "").trim();
	if (!trade) return;
	const lines = wo.value?.lines || [];
	const line = isManDayBasis(wo.value)
		? lines.find((l) => String(l.trade || "").toLowerCase() === trade.toLowerCase())
		: null;
	rows.value.push(
		keyed(
			blankRow({
				trade,
				headcount: 1,
				billable: !!line,
				work_order_line: line?.name || "",
				...lineCode(line || lines[0]),
			})
		)
	);
	addingTrade.value = false;
}

// The server's reasons, one per line (Frappe joins several messages with <br>).
const reasons = (msg) =>
	String(msg || "")
		.split(/<br\s*\/?>|\n/i)
		.map((s) => s.trim())
		.filter(Boolean);

async function submit() {
	errors.value = [];
	busy.value = true;
	const name = pickedSub.value?.subcontractor_name || picked.value;
	const people = total.value;
	let saved = null;
	try {
		saved = await saveManpowerEntry({
			project: props.projectId,
			subcontractor: picked.value,
			work_order: woId.value,
			date: today.value,
			shift: "Day",
			rows: rows.value.map(({ _key, ...r }) => ({ ...r, billable: r.billable ? 1 : 0 })),
		});
		await submitManpowerEntry(saved.name);
	} catch (err) {
		// No half-filed drafts left behind on a retry.
		if (saved) await deleteManpowerEntry(saved.name).catch(() => {});
		errors.value = reasons(err.message);
		if (!errors.value.length) errors.value = [__("You cannot record subcontractor manpower.")];
		busy.value = false;
		window.scrollTo({ top: 0, behavior: "smooth" });
		return;
	}
	busy.value = false;
	showToast(__("{0} people recorded for {1}", [people, name]));
	backToList();
	list.load();
}

const primaryLabel = computed(() =>
	total.value === 1
		? __("Submit — {0} person", [total.value])
		: __("Submit — {0} people", [total.value])
);
// Last, so everything openForm touches is declared before the immediate run.
watch(picked, (p) => p && openForm(p), { immediate: true });
</script>

<template>
	<div>
		<!-- Step 1: who is on site today -->
		<template v-if="!picked">
			<p v-if="list.error.value" class="px-4 py-5 text-sm text-danger-700">
				{{ list.error.value }}
			</p>
			<p v-else-if="!list.loaded.value" class="px-4 py-5 text-sm text-ink-500">
				{{ __("Loading…") }}
			</p>
			<div v-else class="px-4 py-5 space-y-3">
				<p class="text-sm text-ink-600">
					{{ fmtDate(today) }} ·
					{{ __("{0} of {1} recorded", [day?.recorded || 0, day?.count || 0]) }}
				</p>
				<button
					v-for="s in list.rows.value"
					:key="s.subcontractor"
					type="button"
					class="w-full flex items-center gap-3 border rounded-2xl px-4 py-3 min-h-[64px] text-left"
					:class="
						s.done
							? 'border-success-200 bg-success-50'
							: 'border-ink-200 bg-white active:bg-ink-50'
					"
					@click="pick(s)"
				>
					<span class="flex-1 min-w-0">
						<span class="block text-base font-medium text-ink-900 truncate">{{
							s.subcontractor_name
						}}</span>
						<span class="block text-sm text-ink-500">{{
							s.done ? __("{0} people recorded", [s.headcount]) : s.trade
						}}</span>
					</span>
					<span
						class="text-sm font-semibold px-3 py-1.5 rounded-full"
						:class="
							s.done
								? 'bg-success-100 text-success-700'
								: 'bg-warning-50 text-warning-700'
						"
						>{{ s.done ? __("Done") : __("Record") }}</span
					>
				</button>
				<p v-if="!list.rows.value.length" class="text-sm text-ink-500 text-center py-6">
					{{ __("No subcontractor has a submitted work order on this project.") }}
				</p>
				<FieldLoadMore
					:shown="list.rows.value.length"
					:total="list.total.value"
					:has-more="list.hasMore.value"
					:loading="list.loadingMore.value"
					@more="list.loadMore"
				/>
			</div>
		</template>

		<p v-else-if="formError" class="px-4 py-5 text-sm text-danger-700">{{ formError }}</p>
		<p v-else-if="!pickedSub" class="px-4 py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>

		<!-- Step 2: the count -->
		<FieldForm
			v-else
			:context="[
				{
					label: __('Project'),
					value: day?.project_name || projectName(projectId) || projectId,
				},
				{ label: __('Subcontractor'), value: pickedSub.subcontractor_name },
				{ label: __('Date'), value: fmtDate(today) },
			]"
			:primary-label="primaryLabel"
			:disabled="!total"
			:busy="busy"
			@submit="submit"
		>
			<div v-if="errors.length" class="bg-danger-50 rounded-2xl px-4 py-3 space-y-1">
				<p v-for="(e, i) in errors" :key="i" class="text-sm text-danger-700">{{ e }}</p>
			</div>

			<div class="flex items-center gap-2">
				<button
					type="button"
					class="text-sm text-ink-600 px-3 py-2 rounded-xl border border-ink-200"
					@click="backToList"
				>
					{{ __("← Back") }}
				</button>
				<button
					v-if="yesterday"
					type="button"
					class="flex-1 text-sm font-medium text-brand-700 px-3 py-2 rounded-xl border border-brand-200 bg-brand-50"
					@click="sameAsYesterday"
				>
					{{ __("Same as {0}", [fmtDate(yesterday.date)]) }}
				</button>
			</div>

			<select
				v-if="subWos.length > 1"
				:value="woId"
				class="w-full border border-ink-200 rounded-xl px-3 py-3 text-base bg-white text-ink-900"
				@change="changeWo($event.target.value)"
			>
				<option v-for="w in subWos" :key="w.name" :value="w.name">
					{{ w.name }} · {{ __(w.billing_basis || "Measured Quantity") }}
				</option>
			</select>

			<div class="space-y-2">
				<div
					v-for="r in rows"
					:key="r._key"
					class="border border-ink-200 rounded-2xl px-4 py-3 bg-white"
				>
					<div class="flex items-center gap-3">
						<span class="flex-1 min-w-0">
							<span class="block text-base font-medium text-ink-900 truncate">{{
								r.trade
							}}</span>
							<span
								class="block text-xs"
								:class="r.billable ? 'text-info-700' : 'text-ink-400'"
								>{{ r.billable ? __("Paid per man-day") : __("Count only") }}</span
							>
						</span>
						<button
							type="button"
							class="w-11 h-11 rounded-xl border border-ink-200 text-xl text-ink-700 active:bg-ink-100"
							:aria-label="__('Decrease')"
							@click="bump(r, -1)"
						>
							−
						</button>
						<input
							v-model.number="r.headcount"
							type="number"
							inputmode="numeric"
							min="0"
							class="w-14 text-center text-xl font-semibold tabular-nums border-0 bg-transparent text-ink-900 focus:outline-none"
						/>
						<button
							type="button"
							class="w-11 h-11 rounded-xl border border-ink-200 text-xl text-ink-700 active:bg-ink-100"
							:aria-label="__('Increase')"
							@click="bump(r, 1)"
						>
							+
						</button>
					</div>
					<div v-if="showOt" class="mt-2 flex items-center gap-2 text-sm text-ink-600">
						<span class="flex-1">{{
							__("Overtime hours (all {0} together)", [r.headcount])
						}}</span>
						<input
							v-model.number="r.overtime_hours"
							type="number"
							inputmode="decimal"
							min="0"
							class="w-20 border border-ink-200 rounded-lg px-2 py-1.5 text-right tabular-nums bg-white text-ink-900"
						/>
					</div>
				</div>
			</div>
			<div
				v-if="addingTrade"
				class="border border-brand-200 bg-brand-50 rounded-2xl px-4 py-3 space-y-2"
			>
				<p class="text-sm text-ink-700">
					{{ __("Which trade? Type a new one if it is not in the list.") }}
				</p>
				<input
					v-model="tradeSearch"
					type="search"
					:placeholder="__('Search or type a new trade…')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					@keydown.enter.prevent="typedIsNew && addTradeRow(tradeSearch)"
				/>
				<ul class="max-h-60 overflow-y-auto bg-white rounded-xl border border-ink-200">
					<li v-if="typedIsNew" class="border-b border-ink-100">
						<button
							type="button"
							class="w-full text-left px-4 py-3 min-h-[48px] text-base text-brand-700 active:bg-brand-50"
							@click="addTradeRow(tradeSearch)"
						>
							{{ __("+ Add trade “{0}”", [tradeSearch.trim()]) }}
						</button>
					</li>
					<li
						v-for="t in tradeOptions"
						:key="t"
						class="border-b border-ink-100 last:border-b-0"
					>
						<button
							type="button"
							class="w-full text-left px-4 py-3 min-h-[48px] text-base text-ink-900 active:bg-brand-50"
							@click="addTradeRow(t)"
						>
							{{ t }}
						</button>
					</li>
				</ul>
				<button type="button" class="text-sm text-ink-600" @click="addingTrade = false">
					{{ __("Cancel") }}
				</button>
			</div>
			<button
				v-else
				type="button"
				class="w-full text-sm font-medium text-brand-700 px-3 py-3 rounded-2xl border border-dashed border-brand-300"
				@click="startAddTrade"
			>
				{{ __("+ Add a trade") }}
			</button>
			<button type="button" class="text-sm text-brand-700" @click="showOt = !showOt">
				{{ showOt ? __("Hide overtime") : __("+ Overtime worked") }}
			</button>
		</FieldForm>
	</div>
</template>
