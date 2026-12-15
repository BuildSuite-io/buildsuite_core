<script setup>
// Attendance on a phone (prototype SiteAttendanceFlow, S231/S493). Four screens on one flow:
//   - the list (/p/:projectId/attendance): the project's sheets, newest first, searched (sheet id
//     or a worker) and filtered by status on the server; each row opens the sheet;
//   - the record view (/p/:projectId/attendance/:recordId): read-only, every worker with status,
//     overtime and cost code, the totals, and the one action bar (FieldRecordActions: Edit a
//     draft, Submit or the workflow's actions, Cancel, Delete, as the person may);
//   - the form, new (?new=1) or editing a draft (:recordId?edit=1). The same sheet as the full
//     app's New Field Attendance: a date (today by default), a header that sets every row (status,
//     overtime, cost code, note), then each worker on their own. A new sheet starts EMPTY; workers
//     come from the roster, a crew, the last sheet ("Same as last day", only when tapped) or one
//     at a time. Saving makes a DRAFT and opens its view, where it is submitted.
//
// The rules are the server's (FieldAttendance.validate): a worker already marked enough for the day
// on another submitted sheet is refused there, each named on its own line, shown under that worker.
// The header-drives-the-rows rule is the full app's (useAttendanceSheet), not a copy of it.
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldSheet from "../components/FieldSheet.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName, rememberProject } from "../useProjectName";
import { useAttendanceSheet } from "@/composables/useAttendanceSheet";
import { usePermissions } from "@/composables/usePermissions";
import { getFieldAttendance, saveFieldAttendance } from "@/data/fieldAttendanceApi";
import {
	getAttendanceContext,
	listAttendanceSheets,
	searchWorkers,
} from "@/data/fieldAttendanceAppApi";
import { usePagedList } from "../usePagedList";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import { costCodeFromDoc } from "@/utils/costCode";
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

const mode = computed(() => {
	if (props.recordId) return route.query.edit === "1" ? "edit" : "view";
	return route.query.new === "1" ? "new" : "list";
});
const formOpen = computed(() => mode.value === "new" || mode.value === "edit");
const listPath = computed(() => `/p/${encodeURIComponent(props.projectId)}/attendance`);
const recordPath = (name) => `${listPath.value}/${encodeURIComponent(name)}`;

// ---- statuses, and the one summary line used everywhere (list, form, view) -------------
const STATUSES = [
	{ value: "Present", short: "Present" },
	{ value: "Half Day", short: "Half day" },
	{ value: "Absent", short: "Absent" },
	{ value: "Overtime Only", short: "OT only" },
];
const STATUS_TONE = {
	Present: "bg-success-600 border-success-600 text-white",
	"Half Day": "bg-info-600 border-info-600 text-white",
	Absent: "bg-danger-600 border-danger-600 text-white",
	"Overtime Only": "bg-warning-600 border-warning-600 text-white",
};
const STATUS_PILL = {
	Present: "bg-success-50 text-success-700",
	"Half Day": "bg-info-50 text-info-700",
	Absent: "bg-danger-50 text-danger-700",
	"Overtime Only": "bg-warning-50 text-warning-700",
};

// The same counts as the server's _counts (api.field_attendance_app): each status on its own.
function countRows(rows) {
	const c = { present: 0, half_day: 0, absent: 0, overtime_only: 0, overtime_hours: 0 };
	for (const r of rows || []) {
		if (r.status === "Present") c.present++;
		else if (r.status === "Half Day") c.half_day++;
		else if (r.status === "Absent") c.absent++;
		else if (r.status === "Overtime Only") c.overtime_only++;
		c.overtime_hours += Number(r.overtime_hours) || 0;
	}
	return c;
}
// "1 present · 1 half day · 2 absent · 3 h OT"; a status nobody has is left out.
function summary(c) {
	return [
		c.present ? __("{0} present", [c.present]) : "",
		c.half_day ? __("{0} half day", [c.half_day]) : "",
		c.absent ? __("{0} absent", [c.absent]) : "",
		c.overtime_only ? __("{0} OT only", [c.overtime_only]) : "",
		c.overtime_hours ? __("{0} h OT", [Math.round(c.overtime_hours * 100) / 100]) : "",
	]
		.filter(Boolean)
		.join(" · ");
}

// "2026-12-09 10:41:22.123" -> "09 Dec 2026, 10:41"
const when = (s) => (s ? `${fmtDate(String(s).slice(0, 10))}, ${String(s).slice(11, 16)}` : "");

const SHEET_STATE = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const SHEET_PILL = {
	0: "bg-warning-50 text-warning-700",
	1: "bg-success-50 text-success-700",
	2: "bg-danger-50 text-danger-700",
};

// ---- the list: a page at a time, status and search on the server ------------------------
const STATUS_FILTERS = [
	{ value: "", label: __("All") },
	{ value: "draft", label: __("Draft") },
	{ value: "submitted", label: __("Submitted") },
	{ value: "cancelled", label: __("Cancelled") },
];
const statusFilter = ref("");
const sheets = usePagedList((page) =>
	listAttendanceSheets(props.projectId, { status: statusFilter.value, ...page })
);
watch(statusFilter, () => sheets.load());
watch(
	() => [props.projectId, mode.value],
	([, m]) => m === "list" && sheets.load(),
	{ immediate: true }
);
const listRows = computed(() =>
	sheets.rows.value.map((a) => ({
		key: a.name,
		headline: fmtDate(a.date),
		subs: [
			summary(a) || __("No workers"),
			[a.name, a.crew_name, a.owner_name].filter(Boolean).join(" · "),
		],
		pill: __(SHEET_STATE[a.docstatus] || "Draft"),
		pillClass: SHEET_PILL[a.docstatus] || "bg-ink-100 text-ink-700",
		to: recordPath(a.name),
	}))
);

// ---- one sheet (view and edit) -------------------------------------------------
const sheet = ref(null);
const sheetError = ref("");
async function loadSheet() {
	const id = props.recordId;
	sheetError.value = "";
	try {
		const d = await getFieldAttendance(id);
		if (props.recordId === id) sheet.value = d;
	} catch (err) {
		if (props.recordId === id) sheetError.value = err.message;
	}
}
watch(
	() => props.recordId,
	(id) => {
		sheet.value = null;
		if (id) loadSheet();
	},
	{ immediate: true }
);
const viewCounts = computed(() => countRows(sheet.value?.employee_list));
function onChanged() {
	loadSheet();
}
function onDeleted() {
	router.replace(listPath.value);
}
function startEdit() {
	router.push({ path: recordPath(props.recordId), query: { edit: "1" } });
}

// ---- what the form starts from (roster, crews), read when the form opens -------
const ctx = ref(null);
const lastSheet = ref(null); // the last sheet before the form's date
const lastFor = ref(""); // the date lastSheet was read for
const loadError = ref("");
async function loadContext() {
	loadError.value = "";
	try {
		ctx.value = await getAttendanceContext(props.projectId);
		lastSheet.value = ctx.value.last_sheet || null;
		lastFor.value = ctx.value.date;
		rememberProject(props.projectId, ctx.value.project_name);
	} catch (err) {
		loadError.value = err.message;
	}
}
watch(
	() => props.projectId,
	() => {
		ctx.value = null;
	}
);
watch(
	() => formOpen.value && !ctx.value,
	(need) => need && loadContext(),
	{ immediate: true }
);
const roster = computed(() => ctx.value?.roster || []);
const crews = computed(() => ctx.value?.crews || []);

// "Same as last day" copies the last sheet before the sheet's date, read again when the date moves.
async function refreshLast(date) {
	if (!date || date === lastFor.value) return;
	lastFor.value = date;
	try {
		const c = await getAttendanceContext(props.projectId, date);
		if (lastFor.value === date) lastSheet.value = c.last_sheet || null;
	} catch {
		// Only costs the "Same as last day" button.
		if (lastFor.value === date) lastSheet.value = null;
	}
}

// ---- the form ------------------------------------------------------------------
const errors = ref([]);
const busy = ref(false);
// No project on the object handed to useAttendanceSheet: the project is fixed here and its roster
// comes with the context above, so the composable must not fetch it a second time.
const form = reactive({
	date: "",
	status: "Present",
	overtime_hours: 0,
	comments: "",
	cost_code: null,
	crew: "",
	employee_list: [],
});
const {
	inTable,
	addWorkers: addRows,
	setHeaderStatus,
	setHeaderOvertime,
	setHeaderComments,
	setHeaderCostCode,
} = useAttendanceSheet(() => form);
watch(
	() => formOpen.value && form.date,
	(d) => d && refreshLast(d)
);

// Code and trade for the line under each worker's name (the row itself holds only the id).
const trades = reactive({});
function addWorkers(workers) {
	for (const w of workers) if (w.trade) trades[w.employee] = w.trade;
	addRows(workers);
}
function setRowStatus(r, v) {
	r.status = v;
	if (v === "Absent") r.overtime_hours = 0;
}
function removeRow(r) {
	form.employee_list = form.employee_list.filter((x) => x !== r);
}
function clearAll() {
	form.employee_list = [];
}
function loadRoster() {
	addWorkers(roster.value);
}
function loadLastDay() {
	const last = lastSheet.value;
	if (!last) return;
	if (last.crew && !form.crew) form.crew = last.crew;
	addWorkers(last.employees || []);
}

// A new sheet starts EMPTY on today; an edited draft starts from what it holds. Once per opening.
let filled = "";
function fillNew() {
	Object.assign(form, {
		date: ctx.value.today,
		status: "Present",
		overtime_hours: 0,
		comments: "",
		cost_code: null,
		crew: "",
		employee_list: [],
	});
	errors.value = [];
}
function fillFrom(d) {
	Object.assign(form, {
		date: d.date,
		status: d.status || "Present",
		overtime_hours: Number(d.overtime_hours) || 0,
		comments: d.comments || "",
		cost_code: costCodeFromDoc(d),
		crew: d.crew || "",
		employee_list: (d.employee_list || []).map((r) => ({
			employee: r.employee,
			employee_name: r.employee_name,
			status: r.status,
			overtime_hours: Number(r.overtime_hours) || 0,
			comments: r.comments || "",
			cost_code: costCodeFromDoc(r),
		})),
	});
	errors.value = [];
}
watch(
	() => [mode.value, !!ctx.value, sheet.value],
	([m, ready, d]) => {
		if (!formOpen.value) {
			filled = "";
			return;
		}
		if (!ready) return;
		if (m === "new" && filled !== "new") {
			filled = "new";
			fillNew();
		} else if (m === "edit" && d && d.name === props.recordId && filled !== d.name) {
			// Only a draft is edited; anything else opens in view.
			if (d.docstatus !== 0) {
				router.replace(recordPath(d.name));
				return;
			}
			filled = d.name;
			fillFrom(d);
		}
	},
	{ immediate: true }
);

// ---- crew sheet: every member, crews with nobody in them are not offered --------
const crewOpen = ref(false);
function loadCrew(c) {
	form.crew = c.name;
	const before = form.employee_list.length;
	addWorkers(c.members || []);
	crewOpen.value = false;
	showToast(__("{0} workers added from {1}", [form.employee_list.length - before, c.crew_name]));
}
const onSheet = (c) => (c.members || []).filter((m) => inTable.value.has(m.employee)).length;
const crewName = computed(() => {
	if (!form.crew) return "";
	return (
		crews.value.find((c) => c.name === form.crew)?.crew_name ||
		sheet.value?.crew_name ||
		form.crew
	);
});

// ---- add one worker (searched on the server, the roster first) -------------------
const addOpen = ref(false);
// A page at a time, searched on the server; the workers already on the sheet are left out there,
// so "Showing 20 of 134" counts only who can still be added.
const workers = usePagedList((page) =>
	searchWorkers(props.projectId, { exclude: [...inTable.value], ...page })
);
watch(addOpen, (open) => {
	if (!open) return;
	if (workers.search.value) workers.search.value = ""; // reloads through the search watcher
	else workers.load();
});
function addOne(e) {
	addWorkers([e]);
	// Gone from the picker here and, as it is now excluded, from the next page too.
	workers.rows.value = workers.rows.value.filter((w) => w.employee !== e.employee);
	workers.total.value = Math.max(workers.total.value - 1, 0);
}

// ---- save as a draft -------------------------------------------------------------
const formCounts = computed(() => countRows(form.employee_list));
const saveLabel = computed(() => {
	if (!form.employee_list.length) return __("Add workers to save");
	return __("Save draft · {0}", [summary(formCounts.value)]);
});

// The server's reasons, one per line (Frappe joins several messages with <br>).
const reasons = (msg) =>
	String(msg || "")
		.split(/<br\s*\/?>|\n/i)
		.map((s) => s.trim())
		.filter(Boolean);
// A line the server wrote about one worker starts with their name ("Ravi K: Already marked...").
function rowError(r) {
	const names = [r.employee_name, r.employee].filter(Boolean).map((n) => `${n}:`);
	return errors.value.find((e) => names.some((n) => e.startsWith(n))) || "";
}
const sheetErrors = computed(() =>
	errors.value.filter((e) => !form.employee_list.some((r) => rowError(r) === e))
);
const rowErrorCount = computed(() => form.employee_list.filter((r) => rowError(r)).length);

async function save() {
	errors.value = [];
	busy.value = true;
	const headOt = form.status === "Absent" ? 0 : Number(form.overtime_hours) || 0;
	let saved = null;
	try {
		saved = await saveFieldAttendance({
			...(mode.value === "edit" ? { name: props.recordId } : {}),
			project: props.projectId,
			date: form.date,
			status: form.status,
			overtime_hours: headOt,
			comments: form.comments,
			crew: form.crew || "",
			cost_code: form.cost_code || null,
			employee_list: form.employee_list.map((r) => ({
				employee: r.employee,
				status: r.status,
				overtime_hours: r.status === "Absent" ? 0 : Number(r.overtime_hours) || 0,
				comments: r.comments || "",
				cost_code: r.cost_code || null,
			})),
		});
	} catch (err) {
		errors.value = reasons(err.message);
		if (!errors.value.length) errors.value = [__("Could not save attendance.")];
		busy.value = false;
		window.scrollTo({ top: 0, behavior: "smooth" });
		return;
	}
	busy.value = false;
	showToast(__("{0} saved as a draft", [saved.name]));
	sheet.value = saved;
	await router.replace(recordPath(saved.name));
}
</script>

<template>
	<!-- the list -->
	<FieldRecordList
		v-if="mode === 'list'"
		:title="__('Attendance sheets')"
		:rows="listRows"
		:new-label="__('+ Mark attendance')"
		:can-create="canCreate('fieldAttendance')"
		:empty-title="sheets.error.value || __('No attendance on this project yet')"
		:loading="sheets.loading.value"
		:total="sheets.total.value"
		:has-more="sheets.hasMore.value"
		:loading-more="sheets.loadingMore.value"
		searchable
		:search="sheets.search.value"
		:search-placeholder="__('Worker or sheet id')"
		:filters="STATUS_FILTERS"
		:filter="statusFilter"
		@update:search="(v) => (sheets.search.value = v)"
		@update:filter="(v) => (statusFilter = v)"
		@more="sheets.loadMore"
	/>

	<!-- one sheet, read-only, with its action bar -->
	<div v-else-if="mode === 'view'" class="px-4 pt-4 field-page-pad" data-att-view>
		<p v-if="sheetError" class="py-5 text-sm text-danger-700">{{ sheetError }}</p>
		<p v-else-if="!sheet" class="py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else>
			<div class="bg-ink-50 rounded-2xl px-4 py-3 mb-4 space-y-1">
				<div class="flex items-center gap-2">
					<p class="flex-1 text-base font-semibold text-ink-900">{{ sheet.name }}</p>
					<span
						class="text-xs px-2.5 py-1 rounded-full"
						:class="SHEET_PILL[sheet.docstatus] || 'bg-ink-100 text-ink-700'"
						>{{ __(SHEET_STATE[sheet.docstatus] || "Draft") }}</span
					>
				</div>
				<div
					v-for="c in [
						{ label: __('Date'), value: fmtDate(sheet.date) },
						{
							label: __('Project'),
							value: sheet.project_name || projectName(projectId) || projectId,
						},
						...(sheet.crew
							? [{ label: __('Crew'), value: sheet.crew_name || sheet.crew }]
							: []),
						...(sheet.cost_code_label
							? [{ label: __('Cost code'), value: sheet.cost_code_label }]
							: []),
						...(sheet.comments ? [{ label: __('Note'), value: sheet.comments }] : []),
						{
							label: __('Marked by'),
							value: [sheet.owner_name, when(sheet.creation)]
								.filter(Boolean)
								.join(' · '),
						},
					]"
					:key="c.label"
					class="flex items-baseline gap-2 text-sm"
				>
					<span class="text-ink-500 flex-shrink-0">{{ c.label }}</span>
					<span class="text-ink-900 font-medium min-w-0 break-words">{{ c.value }}</span>
				</div>
			</div>

			<!-- totals -->
			<div class="grid grid-cols-3 gap-2 mb-4" data-att-totals>
				<div
					v-for="t in [
						{ label: __('Workers'), value: (sheet.employee_list || []).length },
						{ label: __('Present'), value: viewCounts.present },
						{ label: __('Half day'), value: viewCounts.half_day },
						{ label: __('Absent'), value: viewCounts.absent },
						{ label: __('OT only'), value: viewCounts.overtime_only },
						{
							label: __('Overtime'),
							value: __('{0} h', [
								Math.round(viewCounts.overtime_hours * 100) / 100,
							]),
						},
					]"
					:key="t.label"
					class="border border-ink-200 rounded-2xl px-3 py-2"
				>
					<p class="text-xs text-ink-500">{{ t.label }}</p>
					<p class="text-lg font-semibold text-ink-900 tabular-nums">{{ t.value }}</p>
				</div>
			</div>

			<p class="text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-2 px-1">
				{{ __("Workers ({0})", [(sheet.employee_list || []).length]) }}
			</p>
			<div class="grid gap-2 md:grid-cols-2">
				<div
					v-for="r in sheet.employee_list"
					:key="r.name || r.employee"
					class="border border-ink-200 rounded-2xl px-4 py-3 bg-white"
					data-att-view-row
				>
					<div class="flex items-start gap-2">
						<div class="flex-1 min-w-0">
							<p class="text-base font-medium text-ink-900 truncate">
								{{ r.employee_name || r.employee }}
							</p>
							<p class="text-xs text-ink-500 truncate">{{ r.employee }}</p>
						</div>
						<span
							class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap"
							:class="STATUS_PILL[r.status] || 'bg-ink-100 text-ink-700'"
							>{{ __(r.status) }}</span
						>
					</div>
					<p
						v-if="Number(r.overtime_hours) || r.cost_code_label || r.comments"
						class="mt-1 text-sm text-ink-600 break-words"
					>
						{{
							[
								Number(r.overtime_hours)
									? __("{0} h overtime", [Number(r.overtime_hours)])
									: "",
								r.cost_code_label,
								r.comments,
							]
								.filter(Boolean)
								.join(" · ")
						}}
					</p>
				</div>
			</div>
		</template>
		<FieldRecordActions
			v-if="sheet"
			doctype="Field Attendance"
			:name="recordId"
			:noun="__('attendance sheet')"
			@edit="startEdit"
			@changed="onChanged"
			@deleted="onDeleted"
		/>
	</div>

	<!-- the form: new, or editing a draft -->
	<div v-else>
		<p v-if="loadError" class="px-4 py-5 text-sm text-danger-700">{{ loadError }}</p>
		<p v-else-if="mode === 'edit' && sheetError" class="px-4 py-5 text-sm text-danger-700">
			{{ sheetError }}
		</p>
		<p v-else-if="!ctx || (mode === 'edit' && !sheet)" class="px-4 py-5 text-sm text-ink-500">
			{{ __("Loading…") }}
		</p>
		<FieldForm
			v-else
			:context="[
				{
					label: __('Project'),
					value: ctx.project_name || projectName(projectId) || projectId,
				},
				...(mode === 'edit' ? [{ label: __('Sheet'), value: recordId }] : []),
				...(crewName ? [{ label: __('Crew'), value: crewName }] : []),
			]"
			:primary-label="saveLabel"
			:disabled="!form.employee_list.length || !form.date"
			:busy="busy"
			@submit="save"
		>
			<div
				v-if="errors.length"
				class="bg-danger-50 rounded-2xl px-4 py-3 space-y-1"
				data-att-errors
			>
				<p v-if="rowErrorCount" class="text-sm font-medium text-danger-700">
					{{
						__("{0} workers can't be marked on this date: see below.", [rowErrorCount])
					}}
				</p>
				<p v-for="(e, i) in sheetErrors" :key="i" class="text-sm text-danger-700">
					{{ e }}
				</p>
			</div>

			<div>
				<label class="block text-sm font-medium text-ink-700 mb-2" for="att-date">{{
					__("Date")
				}}</label>
				<input
					id="att-date"
					v-model="form.date"
					type="date"
					required
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					data-att-date
				/>
			</div>

			<!-- header: for everyone -->
			<section class="border border-ink-200 rounded-2xl p-4 space-y-4" data-att-header>
				<div>
					<p class="text-sm font-medium text-ink-700">{{ __("For everyone") }}</p>
					<p class="text-xs text-ink-500">
						{{ __("Sets every worker below. Change a worker after.") }}
					</p>
				</div>
				<div class="grid grid-cols-2 gap-2">
					<button
						v-for="s in STATUSES"
						:key="s.value"
						type="button"
						class="min-h-[44px] rounded-xl border text-sm font-medium"
						:class="
							form.status === s.value
								? STATUS_TONE[s.value]
								: 'border-ink-200 text-ink-700 active:bg-ink-50'
						"
						:data-att-head-status="s.value"
						@click="setHeaderStatus(s.value)"
					>
						{{ __(s.value) }}
					</button>
				</div>
				<div>
					<p class="text-sm text-ink-700 mb-2">{{ __("Overtime hours") }}</p>
					<FieldStepper
						v-if="form.status !== 'Absent'"
						:model-value="Number(form.overtime_hours) || 0"
						:min="0"
						:max="16"
						:step="0.5"
						:unit="' h'"
						:quick-chips="[0, 1, 2, 4]"
						compact
						@update:model-value="setHeaderOvertime"
					/>
					<p v-else class="text-sm text-ink-500">
						{{ __("None: an absent worker has no overtime.") }}
					</p>
				</div>
				<div>
					<p class="text-sm text-ink-700 mb-2">
						{{ __("Cost code") }}
						<span class="text-ink-400">{{ __("(optional)") }}</span>
					</p>
					<FieldCostCodePicker
						:model-value="form.cost_code"
						:project-id="projectId"
						@update:model-value="setHeaderCostCode"
					/>
				</div>
				<div>
					<p class="text-sm text-ink-700 mb-2">
						{{ __("Note") }}
						<span class="text-ink-400">{{ __("(optional)") }}</span>
					</p>
					<input
						:value="form.comments"
						type="text"
						:placeholder="__('e.g. rain stopped work at 3 pm')"
						class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
						@input="setHeaderComments($event.target.value)"
					/>
				</div>
			</section>

			<!-- where the workers come from -->
			<section>
				<div class="flex items-baseline justify-between mb-2">
					<p class="text-sm font-medium text-ink-700">
						{{ __("Workers ({0})", [form.employee_list.length]) }}
					</p>
					<button
						v-if="form.employee_list.length"
						type="button"
						class="text-sm text-ink-500 min-h-[44px] px-2"
						@click="clearAll"
					>
						{{ __("Clear all") }}
					</button>
				</div>
				<div class="grid grid-cols-2 gap-2 mb-3">
					<button
						type="button"
						class="min-h-[44px] rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50 px-2 disabled:opacity-40"
						:disabled="!roster.length"
						data-att-roster
						@click="loadRoster"
					>
						{{ __("Project roster ({0})", [roster.length]) }}
					</button>
					<button
						type="button"
						class="min-h-[44px] rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50 px-2 disabled:opacity-40"
						:disabled="!crews.length"
						data-att-crew
						@click="crewOpen = true"
					>
						{{ __("Load a crew") }}
					</button>
					<button
						type="button"
						class="min-h-[44px] rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50 px-2 disabled:opacity-40"
						:disabled="!lastSheet"
						data-att-last
						@click="loadLastDay"
					>
						{{ __("Same as last day") }}
					</button>
					<button
						type="button"
						class="min-h-[44px] rounded-xl border border-brand-200 bg-brand-50 text-sm font-medium text-brand-700 active:bg-brand-100 px-2"
						data-att-add
						@click="addOpen = true"
					>
						{{ __("+ Add worker") }}
					</button>
				</div>

				<div class="grid gap-3 md:grid-cols-2">
					<div
						v-for="r in form.employee_list"
						:key="r.employee"
						class="border rounded-2xl px-3 py-3"
						:class="rowError(r) ? 'border-danger-300 bg-danger-50' : 'border-ink-200'"
						data-att-row
					>
						<div class="flex items-start gap-2 mb-2">
							<div class="flex-1 min-w-0">
								<p class="text-base font-medium text-ink-900 truncate">
									{{ r.employee_name || r.employee }}
								</p>
								<p class="text-xs text-ink-500 truncate">
									{{
										[r.employee, trades[r.employee]]
											.filter(Boolean)
											.join(" · ")
									}}
								</p>
							</div>
							<button
								type="button"
								class="w-11 h-11 -me-1 -mt-1 flex items-center justify-center text-ink-400 active:text-danger-600"
								:aria-label="__('Remove {0}', [r.employee_name || r.employee])"
								@click="removeRow(r)"
							>
								<svg
									width="18"
									height="18"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									aria-hidden="true"
								>
									<path d="M18 6 6 18M6 6l12 12" />
								</svg>
							</button>
						</div>
						<p
							v-if="rowError(r)"
							class="text-sm text-danger-700 mb-2"
							data-att-row-error
						>
							{{ rowError(r) }}
						</p>
						<div class="grid grid-cols-4 gap-1">
							<button
								v-for="s in STATUSES"
								:key="s.value"
								type="button"
								class="min-h-[44px] rounded-lg border text-[13px] font-medium px-0.5 leading-tight"
								:class="
									r.status === s.value
										? STATUS_TONE[s.value]
										: 'border-ink-200 text-ink-600 active:bg-ink-50'
								"
								@click="setRowStatus(r, s.value)"
							>
								{{ __(s.short) }}
							</button>
						</div>
						<div v-if="r.status !== 'Absent'" class="mt-3">
							<span class="block text-sm text-ink-600 mb-1">{{
								__("Overtime hours")
							}}</span>
							<FieldStepper
								:model-value="Number(r.overtime_hours) || 0"
								:min="0"
								:max="16"
								:step="0.5"
								:unit="' h'"
								compact
								@update:model-value="(v) => (r.overtime_hours = v)"
							/>
						</div>
						<p v-if="r.status === 'Overtime Only'" class="text-xs text-ink-500 mt-1">
							{{
								__(
									"Overtime only is for a worker already marked present today on another sheet. Enter the hours."
								)
							}}
						</p>
					</div>
					<div
						v-if="!form.employee_list.length"
						class="bg-ink-50 rounded-2xl px-4 py-8 text-center"
					>
						<p class="text-base font-medium text-ink-900">
							{{ __("No workers yet") }}
						</p>
						<p class="mt-1 text-sm text-ink-600">
							{{ __("Load the project roster or a crew, or add one at a time.") }}
						</p>
					</div>
				</div>
			</section>
		</FieldForm>

		<FieldSheet
			v-if="crewOpen"
			:title="__('Load a crew')"
			:sub="__('All its members are added to the sheet.')"
			@close="crewOpen = false"
		>
			<ul class="pb-3">
				<li v-for="c in crews" :key="c.name" class="border-b border-ink-100">
					<button
						type="button"
						class="w-full text-start px-4 py-3 min-h-[56px] active:bg-brand-50"
						data-att-crew-option
						@click="loadCrew(c)"
					>
						<span class="block text-base text-ink-900">{{ c.crew_name }}</span>
						<span class="block text-sm text-ink-500"
							>{{ __("{0} members", [(c.members || []).length])
							}}<template v-if="c.trade"> · {{ c.trade }}</template
							><template v-if="onSheet(c)">
								· {{ __("{0} already on the sheet", [onSheet(c)]) }}</template
							></span
						>
					</button>
				</li>
			</ul>
		</FieldSheet>

		<FieldSheet
			v-if="addOpen"
			:title="__('Add a worker')"
			:sub="__('People on this project\'s roster come first.')"
			tall
			@close="addOpen = false"
		>
			<div class="px-4 pt-3 pb-2 sticky top-0 bg-white">
				<input
					v-model="workers.search.value"
					type="search"
					:placeholder="__('Name, code or trade')"
					class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl bg-white text-ink-900 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
			</div>
			<ul class="pb-3">
				<li
					v-for="e in workers.rows.value"
					:key="e.employee"
					class="border-b border-ink-100"
				>
					<button
						type="button"
						class="w-full flex items-center gap-3 text-start px-4 py-3 min-h-[56px] active:bg-brand-50"
						@click="addOne(e)"
					>
						<span class="flex-1 min-w-0">
							<span class="block text-base text-ink-900 truncate">{{
								e.employee_name
							}}</span>
							<span class="block text-sm text-ink-500 truncate">{{
								[e.employee, e.trade].filter(Boolean).join(" · ")
							}}</span>
						</span>
						<span
							v-if="e.on_roster"
							class="text-[11px] px-2 py-0.5 rounded-full bg-brand-50 text-brand-700 flex-shrink-0"
							>{{ __("On roster") }}</span
						>
						<span class="text-brand-700 text-xl flex-shrink-0">+</span>
					</button>
				</li>
				<li
					v-if="workers.loading.value && !workers.rows.value.length"
					class="px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ __("Loading…") }}
				</li>
				<li
					v-else-if="workers.error.value"
					class="px-4 py-8 text-center text-sm text-danger-700"
				>
					{{ workers.error.value }}
				</li>
				<li
					v-else-if="!workers.rows.value.length"
					class="px-4 py-8 text-center text-sm text-ink-500"
				>
					{{ __("Nobody else matches.") }}
				</li>
			</ul>
			<div class="px-4 pb-3">
				<FieldLoadMore
					:shown="workers.rows.value.length"
					:total="workers.total.value"
					:has-more="workers.hasMore.value"
					:loading="workers.loadingMore.value"
					@more="workers.loadMore"
				/>
			</div>
			<template #footer>
				<button
					type="button"
					class="w-full h-12 rounded-xl bg-ink-900 text-white text-base font-semibold"
					@click="addOpen = false"
				>
					{{ __("Done") }}
				</button>
			</template>
		</FieldSheet>
	</div>
</template>
