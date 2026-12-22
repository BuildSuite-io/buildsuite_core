<script setup>
// New / edit Subcontractor Manpower Entry.
//
// One entry = one subcontractor, one project, one day, one shift; rows are trades. Picking the
// work order fills the rows from it (one billable row per line on a Man-day order, one info-only
// row otherwise), so the person filing only types counts. "Same as <date>" copies the counts of
// the latest submitted entry. The trade is free text with the usual names suggested; the work
// order line is the one real choice on a row (it is what bills). Save keeps a Draft; Save & submit
// submits it straight away, and on a refusal stays here editing the saved draft.

import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import { usePermissions } from "@/composables/usePermissions";
import {
	getManpowerFormContext,
	getManpowerEntry,
	getLastManpowerEntry,
	saveManpowerEntry,
	submitManpowerEntry,
} from "@/data/subcontractorManpowerApi";
import {
	blankRow,
	costCodeFromRow,
	costCodeToRow,
	defaultRowsForWorkOrder,
	isManDayBasis,
	lineCode,
	rowManDays,
	fmtQty,
} from "@/utils/subconManpower";
import { fmtDate } from "@/utils/format";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, default: null } });
const router = useRouter();
const { canCreate } = usePermissions();

const isEdit = computed(() => !!props.id);
const ctx = ref({ projects: [], work_orders: [], trades: [], shifts: [], today: "" });
const loading = ref(true);
const saving = ref(false);
const errors = ref([]);
const form = ref({
	name: null,
	project: "",
	subcontractor: "",
	work_order: "",
	date: "",
	shift: "",
	remarks: "",
	rows: [],
});
// While loading an existing entry, the narrowing watchers below must not clear its choices.
let hydrating = true;

const projectOptions = computed(() => ctx.value.projects);
const projectWos = computed(() =>
	ctx.value.work_orders.filter((w) => w.project === form.value.project)
);
const subOptions = computed(() => {
	const seen = new Map();
	for (const w of projectWos.value) {
		if (!seen.has(w.subcontractor)) {
			seen.set(w.subcontractor, {
				value: w.subcontractor,
				label: w.subcontractor_name || w.subcontractor,
			});
		}
	}
	return [...seen.values()];
});
const woOptions = computed(() =>
	projectWos.value
		.filter((w) => w.subcontractor === form.value.subcontractor)
		.map((w) => ({ value: w.name, label: `${w.name} · ${__(w.billing_basis)}` }))
);
const wo = computed(
	() => ctx.value.work_orders.find((w) => w.name === form.value.work_order) || null
);
const lineLabel = (l) => l.trade || l.scope || l.name;
const woLineOptions = computed(() =>
	(wo.value?.lines || []).map((l) => ({ value: l.name, label: lineLabel(l) }))
);
const fullDay = computed(
	() => ctx.value.projects.find((p) => p.value === form.value.project)?.full_day_hours || 8
);

// Narrowing a choice clears what no longer fits; a single option is picked for you.
watch(
	() => form.value.project,
	() => {
		if (hydrating) return;
		if (!subOptions.value.some((o) => o.value === form.value.subcontractor)) {
			form.value.subcontractor =
				subOptions.value.length === 1 ? subOptions.value[0].value : "";
		}
	}
);
watch(
	() => form.value.subcontractor,
	() => {
		if (hydrating) return;
		if (!woOptions.value.some((o) => o.value === form.value.work_order)) {
			form.value.work_order = woOptions.value.length === 1 ? woOptions.value[0].value : "";
		}
	}
);
watch(
	() => form.value.work_order,
	() => {
		if (hydrating) return;
		form.value.rows = defaultRowsForWorkOrder(wo.value);
		loadLast();
	}
);

const last = ref(null);
async function loadLast() {
	last.value = null;
	if (!form.value.project || !form.value.subcontractor) return;
	try {
		last.value = await getLastManpowerEntry(
			form.value.project,
			form.value.subcontractor,
			form.value.date
		);
	} catch {
		last.value = null;
	}
}
watch(
	() => form.value.date,
	() => !hydrating && loadLast()
);

function copyLast() {
	if (!last.value) return;
	if (last.value.work_order && woOptions.value.some((o) => o.value === last.value.work_order)) {
		hydrating = true;
		form.value.work_order = last.value.work_order;
		hydrating = false;
	}
	form.value.rows = last.value.rows.map((r) => blankRow({ ...r, billable: !!r.billable }));
}
function addRow() {
	form.value.rows.push(blankRow(lineCode((wo.value?.lines || [])[0])));
}
function removeRow(i) {
	form.value.rows.splice(i, 1);
}
// On a man-day order, typing a trade that is one of its lines picks that line for you.
function onTradeChange(r) {
	if (!wo.value || !isManDayBasis(wo.value) || r.work_order_line) return;
	const t = String(r.trade || "").toLowerCase();
	const l = (wo.value.lines || []).find((x) => String(x.trade || "").toLowerCase() === t);
	if (l) Object.assign(r, { billable: true, work_order_line: l.name, ...lineCode(l) });
}
function onLinePick(r) {
	const l = (wo.value?.lines || []).find((x) => x.name === r.work_order_line);
	if (!l) return;
	Object.assign(r, lineCode(l));
	if (!r.trade) r.trade = lineLabel(l);
}
function setCostCode(r, cc) {
	Object.assign(r, costCodeToRow(cc));
}

const totalPeople = computed(() =>
	form.value.rows.reduce((a, r) => a + (Number(r.headcount) || 0), 0)
);
const totalManDays = computed(() =>
	form.value.rows.reduce((a, r) => a + rowManDays(r, fullDay.value), 0)
);

async function save() {
	errors.value = [];
	const saved = await saveManpowerEntry({
		...form.value,
		rows: form.value.rows.map((r) => ({ ...r, billable: r.billable ? 1 : 0 })),
	});
	form.value.name = saved.name;
	return saved;
}
async function onSave() {
	saving.value = true;
	try {
		const saved = await save();
		router.push(`/subcontractor-manpower/${saved.name}`);
	} catch (err) {
		errors.value = [err.message];
	} finally {
		saving.value = false;
	}
}
async function onSaveSubmit() {
	saving.value = true;
	let saved = null;
	try {
		saved = await save();
		await submitManpowerEntry(saved.name);
		showToast(__("{0} submitted.", [saved.name]));
		router.push(`/subcontractor-manpower/${saved.name}`);
	} catch (err) {
		errors.value = err.message.split(/<br\s*\/?>/i).filter(Boolean);
		// Stay on the form, now editing the saved draft, so nothing is typed twice.
		if (saved && !isEdit.value) router.replace(`/subcontractor-manpower/${saved.name}/edit`);
	} finally {
		saving.value = false;
	}
}

onMounted(async () => {
	try {
		ctx.value = await getManpowerFormContext();
		if (props.id) {
			const e = await getManpowerEntry(props.id);
			if (e.docstatus !== 0) {
				router.replace(`/subcontractor-manpower/${props.id}`);
				return;
			}
			form.value = {
				name: e.name,
				project: e.project,
				subcontractor: e.subcontractor,
				work_order: e.work_order,
				date: e.date,
				shift: e.shift,
				remarks: e.remarks || "",
				rows: e.rows.map((r) => blankRow({ ...r })),
			};
		} else {
			const q = router.currentRoute.value.query;
			const start = q.work_order
				? ctx.value.work_orders.find((w) => w.name === q.work_order)
				: null;
			form.value.date = ctx.value.today;
			form.value.project = start?.project || q.project || "";
			form.value.subcontractor = start?.subcontractor || "";
			form.value.work_order = start?.name || "";
			form.value.shift = ctx.value.shifts?.[0] || "";
			form.value.rows = defaultRowsForWorkOrder(start);
		}
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		hydrating = false;
		loading.value = false;
		loadLast();
	}
});

const pageTitle = computed(() =>
	isEdit.value ? __("Edit {0}", [props.id]) : __("New Subcontractor Manpower")
);
const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Subcontractor Manpower"), to: "/subcontractor-manpower" },
	...(isEdit.value
		? [{ label: props.id, to: `/subcontractor-manpower/${props.id}` }, { label: __("Edit") }]
		: [{ label: __("New") }]),
]);
</script>

<template>
	<DeskPage :title="pageTitle" :breadcrumbs="breadcrumbs">
		<div
			v-if="!canCreate('subcontractorManpower')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to record subcontractor manpower.") }}
		</div>
		<div v-else-if="loading" class="text-xs text-ink-400 py-10 text-center">
			{{ __("Loading…") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="__('Save draft')"
					:saving="saving"
					@save="onSave"
					@cancel="router.back()"
				>
					<template #menu>
						<button
							type="button"
							class="text-xs px-2.5 py-1.5 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
							style="border-radius: 6px"
							:disabled="saving"
							@click="onSaveSubmit"
						>
							{{ __("Save & submit") }}
						</button>
					</template>
				</DeskActionBar>
			</template>

			<div
				v-if="errors.length"
				class="mb-4 px-4 py-3 bg-danger-50 border border-danger-200 rounded-md space-y-1"
			>
				<p v-for="(e, i) in errors" :key="i" class="text-xs text-danger-700">{{ e }}</p>
			</div>

			<DeskSection :title="__('Header')" :cols="3">
				<DeskField :label="__('Project')" required>
					<DeskSearchableSelect
						v-model="form.project"
						:options="projectOptions"
						:placeholder="__('Pick a project…')"
						:search-placeholder="__('Search projects…')"
						:disabled="isEdit"
					/>
				</DeskField>
				<DeskField
					:label="__('Subcontractor')"
					required
					:hint="__('Only subcontractors with a submitted work order on the project.')"
				>
					<DeskSearchableSelect
						v-model="form.subcontractor"
						:options="subOptions"
						:placeholder="__('Pick a subcontractor…')"
						:search-placeholder="__('Search…')"
					/>
				</DeskField>
				<DeskField :label="__('Work order')">
					<DeskSearchableSelect
						v-model="form.work_order"
						:options="woOptions"
						:placeholder="__('Pick a work order…')"
						:search-placeholder="__('Search…')"
					/>
				</DeskField>
				<DeskField :label="__('Date')" required>
					<DeskInput v-model="form.date" type="date" :max="ctx.today" />
				</DeskField>
				<DeskField :label="__('Shift')">
					<DeskSelect v-model="form.shift">
						<option v-for="s in ctx.shifts || []" :key="s" :value="s">{{ s }}</option>
					</DeskSelect>
				</DeskField>
				<DeskField
					:label="__('Full day')"
					:hint="__('From the project, else the company. Copied on submit.')"
				>
					<div class="text-sm pt-1.5 text-ink-900">{{ __("{0} hours", [fullDay]) }}</div>
				</DeskField>
			</DeskSection>

			<section class="mt-6">
				<div class="flex items-center justify-between mb-2 gap-3">
					<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
						{{ __("People on site, by trade") }}
					</h3>
					<div class="flex items-center gap-3">
						<button
							v-if="last"
							type="button"
							class="text-xs text-brand-700 hover:underline"
							:title="__('Copy the counts from {0}', [last.name])"
							@click="copyLast"
						>
							{{ __("Same as {0}", [fmtDate(last.date)]) }}
						</button>
						<button
							v-if="form.project"
							type="button"
							class="text-xs text-brand-700 hover:underline"
							@click="addRow"
						>
							{{ __("+ Add trade") }}
						</button>
					</div>
				</div>
				<div
					v-if="wo"
					class="px-3 py-2 mb-2 rounded-md text-[11px] border"
					:class="
						isManDayBasis(wo)
							? 'bg-info-50 border-info-200 text-ink-700'
							: 'bg-ink-50 border-ink-200 text-ink-600'
					"
				>
					{{
						isManDayBasis(wo)
							? __(
									"Man-day work order: these counts are what the subcontractor is paid on."
							  )
							: __(
									"Paid on measured work: these counts are a cross-check only. Tick Billable only for agreed daywork against a daywork line."
							  )
					}}
				</div>
				<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
					<table class="w-full text-xs">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2 min-w-[140px]">
									{{ __("Trade") }}
								</th>
								<th class="text-end px-3 py-2 w-24">{{ __("People") }}</th>
								<th class="text-end px-3 py-2 w-24">{{ __("OT hours") }}</th>
								<th class="text-center px-2 py-2 w-16">{{ __("Billable") }}</th>
								<th class="text-start px-3 py-2 min-w-[160px]">
									{{ __("Work order line") }}
								</th>
								<th class="text-start px-3 py-2 min-w-[160px]">
									{{ __("Cost code") }}
								</th>
								<th class="text-end px-3 py-2 w-20">{{ __("Man-days") }}</th>
								<th class="w-8"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(r, i) in form.rows"
								:key="i"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-1">
									<input
										v-model="r.trade"
										list="manpower-trades"
										class="w-full bg-transparent text-xs py-1.5 focus:outline-none"
										:placeholder="__('Mason, helper…')"
										@change="onTradeChange(r)"
									/>
								</td>
								<td class="px-3 py-1">
									<input
										v-model.number="r.headcount"
										type="number"
										min="0"
										step="1"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
									/>
								</td>
								<td class="px-3 py-1">
									<input
										v-model.number="r.overtime_hours"
										type="number"
										min="0"
										step="0.5"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
										:title="
											__('Total overtime hours for the people on this row')
										"
									/>
								</td>
								<td class="px-2 py-1 text-center">
									<input
										v-model="r.billable"
										type="checkbox"
										class="accent-brand-600"
									/>
								</td>
								<td class="px-3 py-1">
									<select
										v-if="r.billable"
										v-model="r.work_order_line"
										class="w-full bg-transparent text-xs py-1.5 focus:outline-none"
										@change="onLinePick(r)"
									>
										<option value="">{{ __("— pick the line —") }}</option>
										<option
											v-for="o in woLineOptions"
											:key="o.value"
											:value="o.value"
										>
											{{ o.label }}
										</option>
									</select>
									<span v-else class="text-ink-300">{{ __("info only") }}</span>
								</td>
								<td class="px-3 py-1">
									<!-- Cost code is set only on a billable row: until Billable is ticked it is read-only. -->
									<div
										:class="r.billable ? '' : 'opacity-50 pointer-events-none'"
										:aria-disabled="!r.billable"
									>
										<CostCodePicker
											:model-value="costCodeFromRow(r)"
											:project-id="form.project"
											:placeholder="__('Pick code…')"
											@update:model-value="(cc) => setCostCode(r, cc)"
										/>
									</div>
								</td>
								<td class="px-3 py-1 text-end tabular-nums text-ink-900">
									{{ fmtQty(rowManDays(r, fullDay)) }}
								</td>
								<td class="px-2 py-1 text-center">
									<button
										type="button"
										class="text-ink-400 hover:text-danger-600"
										:title="__('Remove')"
										@click="removeRow(i)"
									>
										✕
									</button>
								</td>
							</tr>
							<tr v-if="!form.rows.length">
								<td colspan="8" class="px-3 py-6 text-center text-ink-400">
									{{ __("Pick a work order to list its trades.") }}
								</td>
							</tr>
						</tbody>
						<tfoot>
							<tr class="border-t-2 border-ink-200 bg-ink-50">
								<td
									class="px-3 py-2 text-xs font-semibold text-ink-700 uppercase tracking-wider"
								>
									{{ __("Total") }}
								</td>
								<td
									class="px-3 py-2 text-end tabular-nums font-semibold text-ink-900"
								>
									{{ totalPeople }}
								</td>
								<td colspan="4"></td>
								<td
									class="px-3 py-2 text-end tabular-nums font-semibold text-ink-900"
								>
									{{ fmtQty(totalManDays) }}
								</td>
								<td></td>
							</tr>
						</tfoot>
					</table>
					<datalist id="manpower-trades">
						<option v-for="t in ctx.trades" :key="t" :value="t" />
					</datalist>
				</div>
				<p class="text-[10px] text-ink-400 mt-1">
					{{
						__(
							"Man-days = people + OT hours ÷ {0}. Trades left at 0 are dropped on submit.",
							[fullDay]
						)
					}}
				</p>
			</section>

			<DeskSection :title="__('Remarks')" :cols="1">
				<DeskField :label="__('Remarks')">
					<DeskTextarea
						v-model="form.remarks"
						:rows="2"
						:placeholder="
							__('Anything the QS should know: rain stoppage, short shift…')
						"
					/>
				</DeskField>
			</DeskSection>
		</DeskForm>
	</DeskPage>
</template>
