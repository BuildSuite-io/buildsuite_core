<script setup>
// Subcontractor headcount on a phone (prototype SiteSubconManpowerFlow, S471/S476). Screens:
//   Someone who reads headcounts but may not record them (the office) sees the same screens
//   read-only: no Record, Record another or form.
//   - the day (/p/:projectId/subcontractors): the subcontractors with a submitted work order on
//     this project, the same set the project home's tile counts (get_subcontractor_day), each
//     Record / Draft / Done; below it the project's Recent entries, searched and filtered (date,
//     subcontractor, status) on the server. A card with entries opens them: one entry opens its
//     view, several open the subcontractor's day (?sub=<subcontractor>);
//   - the form (?new=1&sub=<subcontractor>, or :recordId?edit=1 for a draft): the count per
//     trade with - / +, "Same as <date>" fills the last submitted counts. The trades come from the
//     work order, so nobody picks codes or lines on site: a man-day order's trades bill, anything
//     else is count only. Saving makes a DRAFT and opens its view;
//   - the record view (/p/:projectId/subcontractors/:recordId): headcount per trade with the work
//     order lines, who recorded it and when, and the one action bar (FieldRecordActions), where it
//     is submitted. "+ Record another" while a shift is still free today.
//
// The rule is the entry's own: one SUBMITTED entry per subcontractor, project, day and shift
// (checked on submit). A shift that already has an entry is not offered for another.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import { projectName, rememberProject } from "../useProjectName";
import { getSubcontractorDay, listManpowerEntries } from "@/data/fieldAttendanceAppApi";
import { usePagedList } from "../usePagedList";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import { usePermissions } from "@/composables/usePermissions";
import {
	getLastManpowerEntry,
	getManpowerEntry,
	saveManpowerEntry,
} from "@/data/subcontractorManpowerApi";
import {
	SHIFTS,
	blankRow,
	defaultRowsForWorkOrder,
	fmtQty,
	isManDayBasis,
	lineCode,
} from "@/utils/subconManpower";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	recordId: { type: String, default: "" },
});
const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();
const mayRecord = computed(() => canCreate("subcontractorManpower"));

const flowPath = computed(() => `/p/${encodeURIComponent(props.projectId)}/subcontractors`);
const recordPath = (name) => `${flowPath.value}/${encodeURIComponent(name)}`;
const mode = computed(() => {
	if (props.recordId) return route.query.edit === "1" ? "edit" : "view";
	if (route.query.new === "1" && route.query.sub && mayRecord.value) return "new";
	if (route.query.sub) return "sub";
	return "day";
});
const formOpen = computed(() => mode.value === "new" || mode.value === "edit");

const STATE = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const PILL = {
	0: "bg-warning-50 text-warning-700",
	1: "bg-success-50 text-success-700",
	2: "bg-danger-50 text-danger-700",
};
// "2026-12-09 10:41:22.123" -> "09 Dec 2026, 10:41"
const when = (s) => (s ? `${fmtDate(String(s).slice(0, 10))}, ${String(s).slice(11, 16)}` : "");
const people = (n) => (Number(n) === 1 ? __("{0} person", [n]) : __("{0} people", [n || 0]));

// The day's header (today, "X of Y recorded" over ALL the subcontractors, the trade suggestions),
// from whichever page or form read came last.
const day = ref(null);
function keep(res) {
	day.value = res;
	rememberProject(props.projectId, res.project_name);
	return res;
}
const today = computed(() => day.value?.today || "");

// ---- the day: the subcontractors, a page at a time ---------------------------------------
const list = usePagedList(async (page) => keep(await getSubcontractorDay(props.projectId, page)));

// ---- Recent entries: the project's entries, filtered on the server ------------------------
const STATUS_FILTERS = [
	{ value: "", label: __("All") },
	{ value: "draft", label: __("Draft") },
	{ value: "submitted", label: __("Submitted") },
	{ value: "cancelled", label: __("Cancelled") },
];
const recentStatus = ref("");
const recentDate = ref("");
const recentSub = ref("");
const recentSubs = ref([]);
const recent = usePagedList(async (page) => {
	const res = await listManpowerEntries(props.projectId, {
		subcontractor: recentSub.value,
		date: recentDate.value,
		status: recentStatus.value,
		...page,
	});
	if (res.subcontractors) recentSubs.value = res.subcontractors;
	return res;
});
watch([recentStatus, recentDate, recentSub], () => recent.load());

watch(
	() => [props.projectId, mode.value],
	([, m]) => {
		if (m !== "day") return;
		list.load();
		recent.load();
	},
	{ immediate: true }
);

// A card opens what is recorded today: one entry its view, several the subcontractor's day; with
// nothing yet, the form.
function pick(s) {
	const entries = s.entries || [];
	const another = mayRecord.value && !!s.free_shifts?.length;
	if (!entries.length && another) {
		router.push({ path: flowPath.value, query: { new: "1", sub: s.subcontractor } });
	} else if (entries.length === 1 && !another) {
		router.push(recordPath(entries[0].name));
	} else {
		router.push({ path: flowPath.value, query: { sub: s.subcontractor } });
	}
}
function cardState(s) {
	if (s.done) return "done";
	if ((s.entries || []).some((e) => e.docstatus === 0)) return "draft";
	return "open";
}
function recordAnother(sub) {
	router.push({ path: flowPath.value, query: { new: "1", sub } });
}
function backToDay() {
	router.replace(flowPath.value);
}

// ---- one subcontractor today (the form's work orders, the ?sub= panel, "Record another") ----
const pickedSub = ref(null);
const subError = ref("");
async function loadSub(sub) {
	subError.value = "";
	pickedSub.value = null;
	try {
		const res = keep(
			await getSubcontractorDay(props.projectId, { subcontractor: sub, page_length: 1 })
		);
		const s = res.rows[0] || null;
		if (!s) throw new Error(__("This subcontractor has no submitted work order here."));
		pickedSub.value = s;
		return s;
	} catch (err) {
		subError.value = err.message;
		return null;
	}
}
const subOfRoute = computed(() => {
	if (mode.value === "new" || mode.value === "sub") return route.query.sub;
	if (mode.value === "edit") return entry.value?.subcontractor || "";
	return "";
});

// ---- one entry (view and edit) ------------------------------------------------------------
const entry = ref(null);
const entryError = ref("");
async function loadEntry() {
	const id = props.recordId;
	entryError.value = "";
	try {
		const d = await getManpowerEntry(id);
		if (props.recordId === id) entry.value = d;
	} catch (err) {
		if (props.recordId === id) entryError.value = err.message;
	}
}
watch(
	() => props.recordId,
	(id) => {
		entry.value = null;
		if (id) loadEntry();
	},
	{ immediate: true }
);
// "+ Record another" on today's entry: only when a shift is still free for that subcontractor.
const viewSub = ref(null);
watch(
	() => [mode.value, entry.value],
	async ([m, d]) => {
		viewSub.value = null;
		if (m !== "view" || !d || !mayRecord.value) return;
		try {
			const res = keep(
				await getSubcontractorDay(props.projectId, {
					subcontractor: d.subcontractor,
					page_length: 1,
				})
			);
			if (d.date === res.today && entry.value === d) viewSub.value = res.rows[0] || null;
		} catch {
			// Only costs the "Record another" button.
		}
	}
);
function startEdit() {
	router.push({ path: recordPath(props.recordId), query: { edit: "1" } });
}

// ---- the form -----------------------------------------------------------------------------
const wos = computed(() => pickedSub.value?.work_orders || []);
const woId = ref("");
const shift = ref("Day");
const rows = ref([]);
const errors = ref([]);
const busy = ref(false);
const yesterday = ref(null);
let rowKey = 0;
const keyed = (r) => ({ ...r, _key: ++rowKey });
const subWos = computed(() => wos.value.filter((w) => w.subcontractor === subOfRoute.value));
const wo = computed(() => wos.value.find((w) => w.name === woId.value) || null);
const formDate = computed(() => (mode.value === "edit" ? entry.value?.date : today.value) || "");
// The shifts this entry may take: the free ones, plus its own when editing.
const shiftsOpen = computed(() => {
	const free = new Set(pickedSub.value?.free_shifts || []);
	if (mode.value === "edit" && entry.value) free.add(entry.value.shift || "Day");
	return SHIFTS.filter((s) => free.has(s));
});

let filled = "";
async function openForm() {
	const key = mode.value === "edit" ? `edit:${props.recordId}` : `new:${route.query.sub}`;
	if (filled === key) return;
	filled = key;
	errors.value = [];
	addingTrade.value = false;
	showOt.value = false;
	yesterday.value = null;
	const sub = subOfRoute.value;
	const s = await loadSub(sub);
	if (!s || filled !== key) return;
	if (mode.value === "edit") {
		const d = entry.value;
		woId.value = d.work_order || "";
		shift.value = d.shift || "Day";
		rows.value = (d.rows || []).map((r) =>
			keyed(
				blankRow({
					trade: r.trade,
					headcount: Number(r.headcount) || 0,
					overtime_hours: Number(r.overtime_hours) || 0,
					billable: !!r.billable,
					work_order_line: r.work_order_line || "",
					cost_code_type: r.cost_code_type || "",
					cost_code_group: r.cost_code_group || "",
					cost_code_item: r.cost_code_item || "",
					cost_code_label: r.cost_code_label || "",
				})
			)
		);
		showOt.value = rows.value.some((r) => r.overtime_hours);
	} else {
		if (!s.free_shifts?.length) {
			// Every shift is recorded today: open what is there instead.
			router.replace({ path: flowPath.value, query: { sub } });
			return;
		}
		shift.value = s.free_shifts[0];
		// A man-day order first, as it is the one paid on this count.
		const first = subWos.value.find(isManDayBasis) || subWos.value[0];
		woId.value = first?.name || "";
		rows.value = defaultRowsForWorkOrder(first).map(keyed);
	}
	try {
		const last = await getLastManpowerEntry(props.projectId, sub, formDate.value);
		if (filled === key) yesterday.value = last;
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

async function save() {
	errors.value = [];
	busy.value = true;
	let saved = null;
	try {
		saved = await saveManpowerEntry({
			...(mode.value === "edit" ? { name: props.recordId } : {}),
			project: props.projectId,
			subcontractor: subOfRoute.value,
			work_order: woId.value,
			date: formDate.value,
			shift: shift.value,
			rows: rows.value.map(({ _key, ...r }) => ({ ...r, billable: r.billable ? 1 : 0 })),
		});
	} catch (err) {
		errors.value = reasons(err.message);
		if (!errors.value.length) errors.value = [__("Could not save the headcount.")];
		busy.value = false;
		window.scrollTo({ top: 0, behavior: "smooth" });
		return;
	}
	busy.value = false;
	showToast(__("{0} saved as a draft", [saved.name]));
	entry.value = saved;
	await router.replace(recordPath(saved.name));
}

const primaryLabel = computed(() => __("Save draft · {0}", [people(total.value)]));

// Last, so everything openForm touches is declared before the immediate run.
watch(
	() => [mode.value, route.query.sub, entry.value],
	([m, , d]) => {
		if (m === "sub") {
			filled = "";
			loadSub(route.query.sub);
			return;
		}
		if (!formOpen.value) {
			filled = "";
			return;
		}
		if (m === "edit") {
			if (!d || d.name !== props.recordId) return;
			// Only a draft is edited; anything else opens in view.
			if (d.docstatus !== 0) {
				router.replace(recordPath(d.name));
				return;
			}
		}
		openForm();
	},
	{ immediate: true }
);
</script>

<template>
	<div>
		<!-- the day, then Recent entries -->
		<template v-if="mode === 'day'">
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
					class="w-full flex items-center gap-3 border rounded-2xl px-4 py-3 min-h-[64px] text-start"
					:class="
						cardState(s) === 'done'
							? 'border-success-200 bg-success-50 active:bg-success-100'
							: 'border-ink-200 bg-white active:bg-ink-50'
					"
					data-subcon-card
					@click="pick(s)"
				>
					<span class="flex-1 min-w-0">
						<span class="block text-base font-medium text-ink-900 truncate">{{
							s.subcontractor_name
						}}</span>
						<span class="block text-sm text-ink-500">{{
							cardState(s) === "done"
								? __("{0} people recorded", [s.headcount])
								: cardState(s) === "draft"
								? __("Draft saved, not submitted")
								: s.trade
						}}</span>
					</span>
					<span
						class="text-sm font-semibold px-3 py-1.5 rounded-full"
						:class="
							cardState(s) === 'done'
								? 'bg-success-100 text-success-700'
								: 'bg-warning-50 text-warning-700'
						"
						>{{
							cardState(s) === "done"
								? __("Done")
								: cardState(s) === "draft"
								? __("Draft")
								: mayRecord
								? __("Record")
								: __("Not recorded")
						}}</span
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

				<!-- Recent entries -->
				<section class="pt-4" data-subcon-recent>
					<p
						class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1"
					>
						{{ __("Recent entries") }}
					</p>
					<input
						v-model="recent.search.value"
						type="search"
						autocomplete="off"
						:placeholder="__('Entry, subcontractor or work order')"
						class="w-full h-12 px-4 mb-2 text-base border border-ink-200 rounded-xl bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					/>
					<div class="grid grid-cols-2 gap-2 mb-2">
						<input
							v-model="recentDate"
							type="date"
							:aria-label="__('Date')"
							class="h-11 px-3 text-sm border border-ink-200 rounded-xl bg-white text-ink-900"
						/>
						<select
							v-model="recentSub"
							:aria-label="__('Subcontractor')"
							class="h-11 px-2 text-sm border border-ink-200 rounded-xl bg-white text-ink-900"
						>
							<option value="">{{ __("All subcontractors") }}</option>
							<option v-for="o in recentSubs" :key="o.value" :value="o.value">
								{{ o.label }}
							</option>
						</select>
					</div>
					<div class="flex gap-2 overflow-x-auto -mx-4 px-4 pb-3 no-scrollbar">
						<button
							v-for="f in STATUS_FILTERS"
							:key="f.value"
							type="button"
							class="h-9 px-3.5 rounded-full text-sm whitespace-nowrap border flex-shrink-0"
							:class="
								recentStatus === f.value
									? 'bg-brand-600 border-brand-600 text-white'
									: 'bg-white border-ink-200 text-ink-700 active:bg-ink-50'
							"
							:aria-pressed="recentStatus === f.value"
							@click="recentStatus = f.value"
						>
							{{ f.label }}
						</button>
					</div>
					<p v-if="recent.error.value" class="text-sm text-danger-700 px-1">
						{{ recent.error.value }}
					</p>
					<p
						v-else-if="recent.loading.value && !recent.rows.value.length"
						class="text-sm text-ink-500 px-1"
					>
						{{ __("Loading…") }}
					</p>
					<div v-else-if="recent.rows.value.length" class="grid gap-2 md:grid-cols-2">
						<button
							v-for="e in recent.rows.value"
							:key="e.name"
							type="button"
							class="w-full text-start bg-white border border-ink-200 rounded-2xl px-4 py-3 flex items-start gap-3 active:bg-ink-50"
							data-subcon-entry
							@click="router.push(recordPath(e.name))"
						>
							<span class="flex-1 min-w-0">
								<span
									class="block text-base font-medium text-ink-900 break-words"
									>{{ e.subcontractor_name }}</span
								>
								<span class="block text-sm text-ink-500 mt-0.5">{{
									[fmtDate(e.date), __(e.shift), people(e.total_headcount)].join(
										" · "
									)
								}}</span>
								<span class="block text-sm text-ink-500 mt-0.5 break-words">{{
									[e.name, e.owner_name].filter(Boolean).join(" · ")
								}}</span>
							</span>
							<span
								class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap flex-shrink-0"
								:class="PILL[e.docstatus] || 'bg-ink-100 text-ink-700'"
								>{{ __(STATE[e.docstatus] || "Draft") }}</span
							>
						</button>
					</div>
					<p v-else class="text-sm text-ink-500 px-1">
						{{ __("No entries match.") }}
					</p>
					<FieldLoadMore
						v-if="recent.rows.value.length"
						:shown="recent.rows.value.length"
						:total="recent.total.value"
						:has-more="recent.hasMore.value"
						:loading="recent.loadingMore.value"
						@more="recent.loadMore"
					/>
				</section>
			</div>
		</template>

		<!-- one subcontractor's entries today -->
		<div v-else-if="mode === 'sub'" class="px-4 py-5 space-y-3" data-subcon-sub>
			<p v-if="subError" class="text-sm text-danger-700">{{ subError }}</p>
			<p v-else-if="!pickedSub" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
			<template v-else>
				<p class="text-base font-semibold text-ink-900">
					{{ pickedSub.subcontractor_name }}
				</p>
				<p class="text-sm text-ink-600">{{ fmtDate(today) }}</p>
				<button
					v-for="e in pickedSub.entries"
					:key="e.name"
					type="button"
					class="w-full text-start bg-white border border-ink-200 rounded-2xl px-4 py-3 flex items-start gap-3 active:bg-ink-50"
					@click="router.push(recordPath(e.name))"
				>
					<span class="flex-1 min-w-0">
						<span class="block text-base font-medium text-ink-900">{{
							[__(e.shift), people(e.total_headcount)].join(" · ")
						}}</span>
						<span class="block text-sm text-ink-500 mt-0.5">{{
							[e.name, e.owner_name, when(e.creation)].filter(Boolean).join(" · ")
						}}</span>
					</span>
					<span
						class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap"
						:class="PILL[e.docstatus] || 'bg-ink-100 text-ink-700'"
						>{{ __(STATE[e.docstatus] || "Draft") }}</span
					>
				</button>
				<p v-if="!pickedSub.entries.length" class="text-sm text-ink-500">
					{{ __("Nothing recorded today that you can open.") }}
				</p>
				<button
					v-if="mayRecord && pickedSub.free_shifts.length"
					type="button"
					class="w-full h-12 rounded-xl border border-brand-200 bg-brand-50 text-base font-semibold text-brand-700 active:bg-brand-100"
					data-subcon-another
					@click="recordAnother(pickedSub.subcontractor)"
				>
					{{ __("+ Record another") }}
				</button>
				<p v-else-if="mayRecord" class="text-sm text-ink-500">
					{{ __("Every shift is recorded today.") }}
				</p>
			</template>
		</div>

		<!-- one entry, read-only, with its action bar -->
		<div v-else-if="mode === 'view'" class="px-4 pt-4 field-page-pad" data-subcon-view>
			<p v-if="entryError" class="py-5 text-sm text-danger-700">{{ entryError }}</p>
			<p v-else-if="!entry" class="py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
			<template v-else>
				<div class="bg-ink-50 rounded-2xl px-4 py-3 mb-4 space-y-1">
					<div class="flex items-center gap-2">
						<p class="flex-1 text-base font-semibold text-ink-900">{{ entry.name }}</p>
						<span
							class="text-xs px-2.5 py-1 rounded-full"
							:class="PILL[entry.docstatus] || 'bg-ink-100 text-ink-700'"
							>{{ __(entry.status) }}</span
						>
					</div>
					<div
						v-for="c in [
							{ label: __('Subcontractor'), value: entry.subcontractor_name },
							{
								label: __('Project'),
								value: entry.project_name || projectName(projectId) || projectId,
							},
							{ label: __('Date'), value: fmtDate(entry.date) },
							{ label: __('Shift'), value: __(entry.shift) },
							{
								label: __('Work order'),
								value: [entry.work_order, __(entry.billing_basis || '')]
									.filter(Boolean)
									.join(' · '),
							},
							{
								label: __('Recorded by'),
								value: [entry.filed_by_name, when(entry.created_on)]
									.filter(Boolean)
									.join(' · '),
							},
							...(entry.submitted_on
								? [{ label: __('Submitted'), value: when(entry.submitted_on) }]
								: []),
							...(entry.remarks
								? [{ label: __('Note'), value: entry.remarks }]
								: []),
						]"
						:key="c.label"
						class="flex items-baseline gap-2 text-sm"
					>
						<span class="text-ink-500 flex-shrink-0">{{ c.label }}</span>
						<span class="text-ink-900 font-medium min-w-0 break-words">{{
							c.value
						}}</span>
					</div>
				</div>

				<div class="grid grid-cols-2 gap-2 mb-4">
					<div class="border border-ink-200 rounded-2xl px-3 py-2">
						<p class="text-xs text-ink-500">{{ __("People") }}</p>
						<p class="text-lg font-semibold text-ink-900 tabular-nums">
							{{ entry.total_headcount || 0 }}
						</p>
					</div>
					<div class="border border-ink-200 rounded-2xl px-3 py-2">
						<p class="text-xs text-ink-500">{{ __("Man-days") }}</p>
						<p class="text-lg font-semibold text-ink-900 tabular-nums">
							{{ fmtQty(entry.total_man_days) }}
						</p>
					</div>
				</div>

				<p class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1">
					{{ __("Headcount per trade") }}
				</p>
				<div class="space-y-2">
					<div
						v-for="r in entry.rows"
						:key="r.name"
						class="border border-ink-200 rounded-2xl px-4 py-3 bg-white"
						data-subcon-view-row
					>
						<div class="flex items-baseline gap-3">
							<span
								class="flex-1 min-w-0 text-base font-medium text-ink-900 truncate"
								>{{ r.trade }}</span
							>
							<span class="text-lg font-semibold tabular-nums text-ink-900">{{
								r.headcount
							}}</span>
						</div>
						<p class="text-sm text-ink-500 mt-0.5 break-words">
							{{
								[
									r.billable
										? r.line_label
											? __("Paid per man-day · {0}", [r.line_label])
											: __("Paid per man-day")
										: __("Count only"),
									Number(r.overtime_hours)
										? __("{0} h overtime", [Number(r.overtime_hours)])
										: "",
									__("{0} man-days", [fmtQty(r.man_days)]),
								]
									.filter(Boolean)
									.join(" · ")
							}}
						</p>
					</div>
					<p v-if="!entry.rows.length" class="text-sm text-ink-500">
						{{ __("No trades recorded.") }}
					</p>
				</div>

				<button
					v-if="viewSub && viewSub.free_shifts.length"
					type="button"
					class="mt-4 w-full h-12 rounded-xl border border-brand-200 bg-brand-50 text-base font-semibold text-brand-700 active:bg-brand-100"
					data-subcon-another
					@click="recordAnother(entry.subcontractor)"
				>
					{{ __("+ Record another") }}
				</button>
			</template>
			<FieldRecordActions
				v-if="entry"
				doctype="Subcontractor Manpower Entry"
				:name="recordId"
				:noun="__('headcount')"
				@edit="startEdit"
				@changed="loadEntry"
				@deleted="backToDay"
			/>
		</div>

		<!-- the form: new, or editing a draft -->
		<template v-else>
			<p v-if="subError" class="px-4 py-5 text-sm text-danger-700">{{ subError }}</p>
			<p v-else-if="mode === 'edit' && entryError" class="px-4 py-5 text-sm text-danger-700">
				{{ entryError }}
			</p>
			<p v-else-if="!pickedSub" class="px-4 py-5 text-sm text-ink-500">
				{{ __("Loading…") }}
			</p>
			<FieldForm
				v-else
				:context="[
					{
						label: __('Project'),
						value: day?.project_name || projectName(projectId) || projectId,
					},
					{ label: __('Subcontractor'), value: pickedSub.subcontractor_name },
					{ label: __('Date'), value: fmtDate(formDate) },
					...(mode === 'edit' ? [{ label: __('Entry'), value: recordId }] : []),
				]"
				:primary-label="primaryLabel"
				:disabled="!total"
				:busy="busy"
				@submit="save"
			>
				<div v-if="errors.length" class="bg-danger-50 rounded-2xl px-4 py-3 space-y-1">
					<p v-for="(e, i) in errors" :key="i" class="text-sm text-danger-700">
						{{ e }}
					</p>
				</div>

				<div class="flex items-center gap-2">
					<button
						v-if="yesterday"
						type="button"
						class="flex-1 text-sm font-medium text-brand-700 px-3 py-2 rounded-xl border border-brand-200 bg-brand-50"
						@click="sameAsYesterday"
					>
						{{ __("Same as {0}", [fmtDate(yesterday.date)]) }}
					</button>
				</div>

				<div v-if="shiftsOpen.length > 1" class="grid grid-cols-2 gap-2" data-subcon-shift>
					<button
						v-for="sh in shiftsOpen"
						:key="sh"
						type="button"
						class="min-h-[44px] rounded-xl border text-sm font-medium"
						:class="
							shift === sh
								? 'bg-brand-600 border-brand-600 text-white'
								: 'border-ink-200 text-ink-700 active:bg-ink-50'
						"
						@click="shift = sh"
					>
						{{ __("{0} shift", [__(sh)]) }}
					</button>
				</div>
				<p v-else class="text-sm text-ink-600">{{ __("{0} shift", [__(shift)]) }}</p>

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
									>{{
										r.billable ? __("Paid per man-day") : __("Count only")
									}}</span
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
						<div
							v-if="showOt"
							class="mt-2 flex items-center gap-2 text-sm text-ink-600"
						>
							<span class="flex-1">{{
								__("Overtime hours (all {0} together)", [r.headcount])
							}}</span>
							<input
								v-model.number="r.overtime_hours"
								type="number"
								inputmode="decimal"
								min="0"
								class="w-20 border border-ink-200 rounded-lg px-2 py-1.5 text-end tabular-nums bg-white text-ink-900"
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
								class="w-full text-start px-4 py-3 min-h-[48px] text-base text-brand-700 active:bg-brand-50"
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
								class="w-full text-start px-4 py-3 min-h-[48px] text-base text-ink-900 active:bg-brand-50"
								@click="addTradeRow(t)"
							>
								{{ t }}
							</button>
						</li>
					</ul>
					<button
						type="button"
						class="text-sm text-ink-600"
						@click="addingTrade = false"
					>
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
		</template>
	</div>
</template>
