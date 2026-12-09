<script setup>
// Attendance on a phone (prototype SiteAttendanceFlow, S231/S493): the project's sheets first,
// then the form at ?new=1. The same sheet as the full app's New Field Attendance:
//   - the header sets every row: Status, Overtime hours, an optional cost code and a note;
//   - each worker can then differ: their own status and overtime. Absent clears overtime; the
//     server refuses the rest (an Overtime Only row needs hours, and so on);
//   - workers come from the project roster, a crew, the last sheet on this project, or one at a
//     time.
// Submit is save then submit through the full app's endpoints (api.field_attendance). A refused
// submit deletes the draft, so a retry never leaves a second sheet, and shows the server's reasons.
//
// The header-drives-the-rows rule is the full app's (useAttendanceSheet), not a copy of it.
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import FieldStepper from "../components/FieldStepper.vue";
import FieldSheet from "../components/FieldSheet.vue";
import FieldCostCodePicker from "../components/FieldCostCodePicker.vue";
import { projectName, rememberProject } from "../useProjectName";
import { useAttendanceSheet } from "@/composables/useAttendanceSheet";
import { usePermissions } from "@/composables/usePermissions";
import { saveFieldAttendance, submitFieldAttendance } from "@/data/fieldAttendanceApi";
import {
	getAttendanceContext,
	listAttendanceSheets,
	searchWorkers,
} from "@/data/fieldAttendanceAppApi";
import { usePagedList } from "../usePagedList";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import { deleteRecord } from "@/data/doctypeRecordApi";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });
const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();
const creating = computed(() => route.query.new === "1");

// ---- the project's sheets, a page at a time ------------------------------------
const sheets = usePagedList((page) => listAttendanceSheets(props.projectId, page));

// ---- what the form starts from (roster, crews, last day), read when the form opens ----
const ctx = ref(null);
const loadError = ref("");
async function loadContext() {
	loadError.value = "";
	try {
		ctx.value = await getAttendanceContext(props.projectId);
		rememberProject(props.projectId, ctx.value.project_name);
	} catch (err) {
		loadError.value = err.message;
	}
}
watch(
	() => props.projectId,
	() => {
		ctx.value = null;
		sheets.load();
	},
	{ immediate: true }
);
watch(
	() => creating.value && !ctx.value,
	(need) => need && loadContext(),
	{ immediate: true }
);

const today = computed(() => ctx.value?.today || "");
const roster = computed(() => ctx.value?.roster || []);
const crews = computed(() => ctx.value?.crews || []);
const lastSheet = computed(() => ctx.value?.last_sheet || null);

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

// ---- the sheet -----------------------------------------------------------------
const errors = ref([]);
const busy = ref(false);
// No project on the object handed to useAttendanceSheet: the project is fixed here and its roster
// comes with the context above, so the composable must not fetch it a second time.
const form = reactive({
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

// A fresh form starts where the full app's Bulk Select would: the last day's people, else the
// roster. Once per opening, when the context is in.
function resetForm() {
	Object.assign(form, {
		status: "Present",
		overtime_hours: 0,
		comments: "",
		cost_code: null,
		crew: "",
		employee_list: [],
	});
	errors.value = [];
	if (lastSheet.value) loadLastDay();
	else loadRoster();
}
watch(
	() => creating.value && !!ctx.value,
	(ready) => ready && resetForm(),
	{ immediate: true }
);

// ---- crew sheet --------------------------------------------------------------
const crewOpen = ref(false);
function loadCrew(c) {
	form.crew = c.name;
	addWorkers(c.members || []);
	crewOpen.value = false;
}
const crewName = computed(() => {
	if (!form.crew) return "";
	return crews.value.find((c) => c.name === form.crew)?.crew_name || form.crew;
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

// ---- summary + submit -------------------------------------------------------
const counts = computed(() => {
	const c = { present: 0, half: 0, absent: 0, otHours: 0 };
	for (const r of form.employee_list) {
		if (r.status === "Present") c.present++;
		else if (r.status === "Half Day") c.half++;
		else if (r.status === "Absent") c.absent++;
		c.otHours += Number(r.overtime_hours) || 0;
	}
	return c;
});
const submitLabel = computed(() => {
	if (!form.employee_list.length) return __("Add workers to submit");
	const parts = [__("{0} present", [counts.value.present + counts.value.half])];
	if (counts.value.absent) parts.push(__("{0} absent", [counts.value.absent]));
	if (counts.value.otHours) parts.push(__("{0} h OT", [counts.value.otHours]));
	return __("Submit · {0}", [parts.join(", ")]);
});

// The server's reasons, one per line (Frappe joins several messages with <br>).
const reasons = (msg) =>
	String(msg || "")
		.split(/<br\s*\/?>|\n/i)
		.map((s) => s.trim())
		.filter(Boolean);

async function submit() {
	errors.value = [];
	busy.value = true;
	const headOt = form.status === "Absent" ? 0 : Number(form.overtime_hours) || 0;
	let saved = null;
	try {
		saved = await saveFieldAttendance({
			project: props.projectId,
			date: today.value,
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
		await submitFieldAttendance(saved.name);
	} catch (err) {
		// Roll the draft back so a retry does not leave a second sheet.
		if (saved) await deleteRecord("Field Attendance", saved.name).catch(() => {});
		errors.value = reasons(err.message);
		if (!errors.value.length) errors.value = [__("Could not save attendance.")];
		busy.value = false;
		window.scrollTo({ top: 0, behavior: "smooth" });
		return;
	}
	busy.value = false;
	showToast(__("Attendance submitted for {0} workers", [form.employee_list.length]));
	await router.replace({ path: route.path }); // back to the sheets, today's on top
	ctx.value = null; // today's sheet changes tomorrow's "last day"
	sheets.load();
}

// ---- past sheets on this project (a sheet is the project's, not one person's) --
const SHEET_STATE = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const SHEET_PILL = {
	0: "bg-warning-50 text-warning-700",
	1: "bg-success-50 text-success-700",
	2: "bg-danger-50 text-danger-700",
};
const pastRows = computed(() =>
	sheets.rows.value.map((a) => ({
		key: a.name,
		headline: fmtDate(a.date),
		subs: [
			[
				__("{0} present", [a.present]),
				a.absent ? __("{0} absent", [a.absent]) : "",
				a.overtime_hours ? __("{0} h overtime", [a.overtime_hours]) : "",
			]
				.filter(Boolean)
				.join(" · "),
			a.crew_name || "",
		],
		pill: __(SHEET_STATE[a.docstatus] || "Draft"),
		pillClass: SHEET_PILL[a.docstatus] || "bg-ink-100 text-ink-700",
	}))
);
</script>

<template>
	<FieldRecordList
		v-if="!creating"
		:title="__('Attendance sheets')"
		:rows="pastRows"
		:new-label="__('+ Mark today\'s attendance')"
		:can-create="canCreate('fieldAttendance')"
		:empty-title="sheets.error.value || __('No attendance on this project yet')"
		:loading="sheets.loading.value"
		:total="sheets.total.value"
		:has-more="sheets.hasMore.value"
		:loading-more="sheets.loadingMore.value"
		@more="sheets.loadMore"
	/>
	<template v-else>
		<div>
			<p v-if="loadError" class="px-4 py-5 text-sm text-danger-700">{{ loadError }}</p>
			<p v-else-if="!ctx" class="px-4 py-5 text-sm text-ink-500">{{ __("Loading…") }}</p>
			<FieldForm
				v-else
				:context="[
					{
						label: __('Project'),
						value: ctx.project_name || projectName(projectId) || projectId,
					},
					{ label: __('Date'), value: fmtDate(today) },
					...(crewName ? [{ label: __('Crew'), value: crewName }] : []),
				]"
				:primary-label="submitLabel"
				:disabled="!form.employee_list.length"
				:busy="busy"
				@submit="submit"
			>
				<div
					v-if="errors.length"
					class="bg-danger-50 rounded-2xl px-4 py-3 space-y-1"
					data-att-errors
				>
					<p v-for="(e, i) in errors" :key="i" class="text-sm text-danger-700">
						{{ e }}
					</p>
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
							@click="crewOpen = true"
						>
							{{ __("Load a crew") }}
						</button>
						<button
							type="button"
							class="min-h-[44px] rounded-xl border border-ink-200 text-sm text-ink-700 active:bg-ink-50 px-2 disabled:opacity-40"
							:disabled="!lastSheet"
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
							class="border border-ink-200 rounded-2xl px-3 py-3"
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
									class="w-11 h-11 -mr-1 -mt-1 flex items-center justify-center text-ink-400 active:text-danger-600"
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
							<p
								v-if="r.status === 'Overtime Only'"
								class="text-xs text-ink-500 mt-1"
							>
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
								{{
									__("Load the project roster or a crew, or add one at a time.")
								}}
							</p>
						</div>
					</div>
				</section>
			</FieldForm>

			<FieldSheet
				v-if="crewOpen"
				:title="__('Load a crew')"
				:sub="__('Its members are added to the sheet.')"
				@close="crewOpen = false"
			>
				<ul class="pb-3">
					<li v-for="c in crews" :key="c.name" class="border-b border-ink-100">
						<button
							type="button"
							class="w-full text-left px-4 py-3 min-h-[56px] active:bg-brand-50"
							@click="loadCrew(c)"
						>
							<span class="block text-base text-ink-900">{{ c.crew_name }}</span>
							<span class="block text-sm text-ink-500"
								>{{ __("{0} members", [(c.members || []).length])
								}}<template v-if="c.trade"> · {{ c.trade }}</template></span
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
							class="w-full flex items-center gap-3 text-left px-4 py-3 min-h-[56px] active:bg-brand-50"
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
</template>
