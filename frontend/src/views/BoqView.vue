<script setup>
// BOQ list — the generic DocTypeListView (server paging, sort, the Add-filter editor) over the BOQ
// doctype. The KPI strip counts / sums on the server, and Actual + Variance are layered onto the
// visible page from the cost-code actuals log (not the stored actual_amount).

import { computed, ref, watch } from "vue";
import { frappeRequest } from "frappe-ui-frappe-request";
import { useRouter } from "vue-router";
import { createBoqFromTemplate, getActualsTotals } from "@/utils/boqApi";
import { createDataAdapter } from "@/data/adapters";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import ChoiceCards from "@/components/desk/ChoiceCards.vue";
import TemplateImportForm from "@/components/estimation/TemplateImportForm.vue";
import DeskFilterChip from "@/components/desk/DeskFilterChip.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useListCounts } from "@/composables/useListCounts";
import { activeCompanyFilter } from "@/composables/useActiveCompany";
import { fmtCompactINR, fmtINR, currencySymbol } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();
const adapter = createDataAdapter();
const { canCreate, canEdit } = usePermissions();
// Scope the Project pickers to the active company; re-queries when the switcher changes.
const companyFilter = activeCompanyFilter();

const projectFilter = ref("");
const statusFilter = ref("");
// Estimates (no project yet) and project BOQs are one doctype — one list with a scope filter.
const scopeFilter = ref("");
const showNew = ref(false);
// `for` decides what is being made: an estimate priced before the work is won (customer + title,
// no project), or a revision under a project that already exists. Same doctype either way.
// `start`: an empty BOQ, one filled from an estimate template (its size and copies are the second
// step), or an empty one that opens on the Excel import.
const blankForm = () => ({
	for: "estimate",
	projectId: "",
	title: "",
	customer: "",
	start: "blank",
});
const newForm = ref(blankForm());
const step = ref("form"); // "form" | "template"
const picked = ref({ templateId: "", options: {} });
const plan = ref(null);
const creating = ref(false);

// Projects (for filter labels + the new-BOQ picker).
const projectsRes = useDocTypeList("Project", {
	fields: ["name", "project_name", "custom_project_id", "parent_project", "project_category"],
	orderBy: "project_name asc",
	// Fetch all projects so every BOQ row resolves its project name + code (a
	// `pageLength: 0` is treated as the default page of 20, which left rows
	// falling back to the raw project id). Explicit high cap = "effectively all".
	pageLength: 5000,
	cache: "buildsuite-boq-projects",
});
const projectsMap = computed(() => {
	const map = {};
	for (const p of projectsRes.data || []) {
		map[p.name] = {
			name: p.project_name || p.name,
			code: p.custom_project_id || "",
			category: p.project_category || "",
		};
	}
	return map;
});
function projectName(id) {
	return projectsMap.value[id]?.name || id;
}

// Customers — for the new-BOQ customer picker label + resolving an estimate's customer name in
// the list (the BOQ stores the Customer link id).
const customersRes = useDocTypeList("Customer", {
	fields: ["name", "customer_name"],
	orderBy: "customer_name asc",
	pageLength: 5000,
	cache: "buildsuite-boq-customers",
});
const customersMap = computed(() => {
	const map = {};
	for (const c of customersRes.data || []) map[c.name] = c.customer_name || c.name;
	return map;
});
function customerName(id) {
	return id ? customersMap.value[id] || id : "";
}

// Filters: the chips map onto BOQ fields; "estimate vs project" is whether a project is set.
const baseFilters = computed(() =>
	scopeFilter.value === "estimate"
		? [["project", "is", "not set"]]
		: scopeFilter.value === "project"
		? [["project", "is", "set"]]
		: []
);
const filterValues = computed(() => ({
	project: projectFilter.value,
	status: statusFilter.value,
}));

// Actual is COST, not progress: the stored BOQ.actual_amount is task-progress earned value
// (0 until a task-linked recalc runs), which disagreed with the BOQ page — that reads the
// cost-code actuals log (Material + Subcontract + Expense + JV by cost code, per project). Pull
// the same per-project totals here so the list reconciles with the page (R2). Actuals are a
// project quantity, so every revision of a project shows the same actual; an estimate (no
// project) has none. Fetched for the visible page and for the approved BOQs behind the KPIs,
// accumulated in one map.
const actualsByProject = ref({});
async function loadActuals(projectIds) {
	const missing = [...new Set(projectIds.filter(Boolean))].filter(
		(pid) => !(pid in actualsByProject.value)
	);
	if (!missing.length) return;
	try {
		const totals = (await getActualsTotals(missing)) || {};
		const next = { ...actualsByProject.value };
		for (const pid of missing) next[pid] = totals[pid] || 0;
		actualsByProject.value = next;
	} catch {
		/* leave unresolved — the cell shows 0 */
	}
}
const pageRows = ref([]);
function onRowsChange(rows) {
	pageRows.value = rows;
	loadActuals(rows.map((b) => b.project));
}
// A row as the cells read it: stored fields + the derived Actual / Variance.
function boqTotals(row) {
	const planned = Number(row.planned_amount) || 0;
	const actual = row.project ? actualsByProject.value[row.project] || 0 : 0;
	const variance = actual - planned;
	return {
		planned,
		actual,
		variancePct: planned ? (variance / planned) * 100 : 0,
	};
}

// KPI strip — counts and the approved total on the server, over every BOQ (company-scoped).
const { counts } = useListCounts("BOQ", () => ({
	total: [],
	draft: [["status", "=", "Draft"]],
	submitted: [["status", "=", "Submitted"]],
}));
const approved = ref([]); // [{ name, project, planned_amount }]
async function loadApproved() {
	try {
		approved.value =
			(await frappeRequest({
				url: "frappe.client.get_list",
				params: {
					doctype: "BOQ",
					fields: ["name", "project", "planned_amount"],
					filters: [["status", "=", "Approved"], ...companyFilter.value],
					limit_page_length: 0,
				},
			})) || [];
	} catch {
		approved.value = [];
	}
	loadActuals(approved.value.map((b) => b.project));
}
watch(() => JSON.stringify(companyFilter.value), loadApproved, { immediate: true });

const kpis = computed(() => {
	const totalPlanned = approved.value.reduce((a, b) => a + (Number(b.planned_amount) || 0), 0);
	const totalActual = approved.value.reduce(
		(a, b) => a + (b.project ? actualsByProject.value[b.project] || 0 : 0),
		0
	);
	const variance = totalActual - totalPlanned;
	return {
		active: approved.value.length,
		draft: counts.value.draft ?? 0,
		submitted: counts.value.submitted ?? 0,
		totalPlanned,
		totalActual,
		variance,
		variancePct: totalPlanned ? (variance / totalPlanned) * 100 : 0,
	};
});

function variancePill(pct) {
	if (Math.abs(pct) < 0.5) return "text-ink-500";
	return pct > 0 ? "text-danger-700" : "text-success-700";
}

// Backend stores "Superseded"; the prototype renames it to "Replaced" for display.
function statusLabel(s) {
	return s === "Superseded" ? __("Replaced") : __(s);
}

function openNew() {
	newForm.value = blankForm();
	step.value = "form";
	picked.value = { templateId: "", options: {} };
	plan.value = null;
	showNew.value = true;
}
// An estimate needs a title (it is how it is found until it has a project); a project BOQ needs a
// project (its title can auto-name). Distinct from the `canCreate('boq')` permission gate.
const formValid = computed(() =>
	newForm.value.for === "estimate" ? !!newForm.value.title.trim() : !!newForm.value.projectId
);
const newProjectCategory = computed(() =>
	newForm.value.for === "project"
		? projectsMap.value[newForm.value.projectId]?.category || ""
		: ""
);
const canConfirm = computed(
	() =>
		formValid.value &&
		!creating.value &&
		(step.value === "form" || (!!plan.value && !plan.value.issue))
);
async function createBoq() {
	if (!canConfirm.value) return;
	const fromTemplate = newForm.value.start === "template";
	if (fromTemplate && step.value === "form") {
		step.value = "template";
		return;
	}
	creating.value = true;
	try {
		const forProject = newForm.value.for === "project";
		const title = forProject
			? newForm.value.title?.trim() || `${projectName(newForm.value.projectId)} — BOQ`
			: newForm.value.title.trim();
		const payload = forProject
			? { project: newForm.value.projectId, title }
			: { project: null, customer: newForm.value.customer || null, title };
		const name = fromTemplate
			? (
					await createBoqFromTemplate(
						picked.value.templateId,
						picked.value.options,
						Object.fromEntries(Object.entries(payload).filter(([, v]) => v))
					)
			  ).boq
			: (await adapter.create("BOQ", payload)).name;
		showNew.value = false;
		router.push(newForm.value.start === "excel" ? `/boq/${name}/import` : `/boq/${name}`);
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to create BOQ"), "error");
	} finally {
		creating.value = false;
	}
}

function onRowClick(row) {
	router.push(`/boq/${row.name}`);
}

// Derived columns name the stored fields their cells read, so those are fetched.
const columns = [
	{ key: "name", label: __("ID") },
	{ key: "project", label: __("Project"), fields: ["project", "customer"] },
	{ key: "revision", label: __("Rev."), align: "center" },
	{ key: "status", label: __("Status") },
	{ key: "planned_amount", label: __("Planned"), align: "right" },
	{ key: "actual", label: __("Actual"), align: "right", fields: ["project"] },
	{
		key: "variance",
		label: __("Variance"),
		align: "right",
		fields: ["project", "planned_amount"],
	},
];

const breadcrumbs = [{ label: __("BuildSuite Core"), to: "/" }, { label: __("BOQ") }];
const shown = ref(0);
const subtitle = computed(() =>
	counts.value.total == null
		? ""
		: __("{0} of {1} · estimation", [shown.value, counts.value.total])
);
</script>

<template>
	<DeskPage :title="__('Bill of Quantities')" :subtitle="subtitle" :breadcrumbs="breadcrumbs">
		<template #actions>
			<DeskLink
				to="/rate-master"
				class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50"
				style="border-radius: 2px"
				>{{ __("{0} Rate Master", [currencySymbol()]) }}</DeskLink
			>
			<button v-if="canCreate('boq')" type="button" class="desk-save-btn" @click="openNew">
				{{ __("+ New BOQ") }}
			</button>
		</template>

		<!-- KPI strip -->
		<div class="grid grid-cols-2 md:grid-cols-5 gap-2 mb-4">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Approved") }}
				</div>
				<div class="text-base font-semibold text-success-700 mt-0.5">
					{{ kpis.active }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Drafts") }}
				</div>
				<div class="text-base font-semibold text-ink-700 mt-0.5">{{ kpis.draft }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Submitted") }}
				</div>
				<div class="text-base font-semibold text-warning-700 mt-0.5">
					{{ kpis.submitted }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Total planned") }}
				</div>
				<div class="text-base font-semibold text-ink-900 mt-0.5 tabular-nums">
					{{ fmtCompactINR(kpis.totalPlanned) }}
				</div>
				<div class="text-[10px] text-ink-500 mt-0.5">{{ __("approved BOQs") }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 2px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Variance") }}
				</div>
				<div
					class="text-base font-semibold mt-0.5 tabular-nums"
					:class="variancePill(kpis.variancePct)"
				>
					{{ kpis.variancePct > 0 ? "+" : "" }}{{ kpis.variancePct.toFixed(1) }}%
				</div>
				<div class="text-[10px] text-ink-500 mt-0.5">
					{{ __("{0} delta", [fmtCompactINR(kpis.variance)]) }}
				</div>
			</div>
		</div>

		<DocTypeListView
			doctype="BOQ"
			:field-order="['name', 'project', 'customer', 'revision', 'status', 'planned_amount']"
			:columns="columns"
			:base-filters="baseFilters"
			:filter-values="filterValues"
			:filter-field-map="{ project: 'project', status: 'status' }"
			:search-fields="['name', 'title']"
			:link-search="[
				{ field: 'customer', doctype: 'Customer', titleField: 'customer_name' },
				{ field: 'project', doctype: 'Project', titleField: 'project_name' },
			]"
			initial-order-by="creation desc"
			cache-key="buildsuite-boq-list"
			row-key="name"
			:search-placeholder="__('Search BOQ id, title, project, customer…')"
			@row-click="onRowClick"
			@rows-change="onRowsChange"
			@total-change="shown = $event"
		>
			<template #filter-chips>
				<DeskSelect v-model="scopeFilter" class="!w-48">
					<option value="">{{ __("Estimates and BOQs") }}</option>
					<option value="estimate">{{ __("Estimates only") }}</option>
					<option value="project">{{ __("Project BOQs only") }}</option>
				</DeskSelect>

				<template v-if="scopeFilter !== 'estimate'">
					<div v-if="!projectFilter" class="w-48">
						<DeskLinkPicker
							v-model="projectFilter"
							doctype="Project"
							label-field="project_name"
							value-field="name"
							:search-fields="['project_name', 'custom_project_id', 'name']"
							:filters="companyFilter"
							:placeholder="__('Project: Any')"
						/>
					</div>
					<DeskFilterChip
						v-else
						:label="__('Project')"
						:value="projectName(projectFilter)"
						@remove="projectFilter = ''"
					/>
				</template>

				<DeskSelect v-if="!statusFilter" v-model="statusFilter" class="!w-36">
					<option value="">{{ __("Status: Any") }}</option>
					<option value="Draft">{{ __("Draft") }}</option>
					<option value="Submitted">{{ __("Submitted") }}</option>
					<option value="Approved">{{ __("Approved") }}</option>
					<option value="Superseded">{{ __("Replaced") }}</option>
				</DeskSelect>
				<DeskFilterChip
					v-else
					:label="__('Status')"
					:value="statusLabel(statusFilter)"
					@remove="statusFilter = ''"
				/>
			</template>

			<template #cell-name="{ row }">
				<DeskLink :to="`/boq/${row.name}`" @click.stop class="font-mono text-xs">{{
					row.name
				}}</DeskLink>
			</template>
			<template #cell-project="{ row }">
				<div class="text-xs">
					<template v-if="!row.project">
						<div class="text-ink-900">{{ customerName(row.customer) || "—" }}</div>
						<div class="text-ink-500">{{ __("Estimate · not yet won") }}</div>
					</template>
					<template v-else>
						<div class="text-ink-900">{{ projectName(row.project) }}</div>
						<div class="font-mono text-ink-400">
							{{ projectsMap[row.project]?.code || "" }}
						</div>
					</template>
				</div>
			</template>
			<template #cell-revision="{ row }">
				<span
					class="font-mono text-xs px-1.5 py-0.5 bg-ink-100 text-ink-700"
					style="border-radius: 2px"
					>R{{ row.revision }}</span
				>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge :status="row.status" />
			</template>
			<template #cell-planned_amount="{ row }">
				<span class="tabular-nums text-ink-900">{{ fmtINR(boqTotals(row).planned) }}</span>
			</template>
			<template #cell-actual="{ row }">
				<span class="tabular-nums text-ink-700">{{ fmtINR(boqTotals(row).actual) }}</span>
			</template>
			<template #cell-variance="{ row }">
				<span class="tabular-nums" :class="variancePill(boqTotals(row).variancePct)">
					{{ boqTotals(row).variancePct > 0 ? "+" : ""
					}}{{ boqTotals(row).variancePct.toFixed(1) }}%
				</span>
			</template>

			<template #empty>
				<div class="text-sm text-ink-500">{{ __("No BOQs match these filters.") }}</div>
			</template>
		</DocTypeListView>

		<!-- New BOQ modal -->
		<div
			v-if="showNew"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
			@click="showNew = false"
		>
			<div
				class="bg-white border border-ink-200 shadow-fp-lg w-full flex flex-col"
				:class="step === 'template' ? 'max-w-3xl' : 'max-w-md'"
				style="border-radius: 12px; max-height: calc(100vh - 2rem)"
				role="dialog"
				:aria-label="__('New BOQ')"
				@click.stop
			>
				<div class="px-4 py-3 border-b border-ink-200 flex items-center">
					<h2 class="text-sm font-semibold text-ink-900">
						{{ step === "template" ? __("New BOQ from a template") : __("New BOQ") }}
					</h2>
					<button
						type="button"
						@click="showNew = false"
						class="ms-auto text-ink-400 hover:text-ink-900"
						:aria-label="__('Close')"
					>
						✕
					</button>
				</div>
				<div v-if="step === 'template'" class="p-4 overflow-y-auto flex-1 min-h-0">
					<TemplateImportForm
						v-model="picked"
						v-model:plan="plan"
						:project-category="newProjectCategory"
					/>
				</div>
				<div v-else class="p-4 space-y-3 overflow-y-auto flex-1 min-h-0">
					<!-- The one question that decides the rest of the form: an estimate has no
					     project yet; a project BOQ has one already. -->
					<DeskField :label="__('What is this for')" required>
						<div class="space-y-2">
							<button
								type="button"
								class="w-full text-start border px-3 py-2.5"
								style="border-radius: 6px"
								:class="
									newForm.for === 'estimate'
										? 'border-brand-600 bg-brand-50'
										: 'border-ink-200'
								"
								@click="newForm.for = 'estimate'"
							>
								<div class="text-sm font-medium text-ink-900">
									{{ __("Work we have not won yet") }}
								</div>
								<div class="text-xs text-ink-500">
									{{
										__(
											"Price it, bid it, and attach it to a project if it lands"
										)
									}}
								</div>
							</button>
							<button
								type="button"
								class="w-full text-start border px-3 py-2.5"
								style="border-radius: 6px"
								:class="
									newForm.for === 'project'
										? 'border-brand-600 bg-brand-50'
										: 'border-ink-200'
								"
								@click="newForm.for = 'project'"
							>
								<div class="text-sm font-medium text-ink-900">
									{{ __("An existing project") }}
								</div>
								<div class="text-xs text-ink-500">
									{{ __("A revision of that project's BOQ") }}
								</div>
							</button>
						</div>
					</DeskField>

					<DeskField v-if="newForm.for === 'project'" :label="__('Project')" required>
						<DeskLinkPicker
							v-model="newForm.projectId"
							doctype="Project"
							label-field="project_name"
							value-field="name"
							:search-fields="['project_name', 'custom_project_id', 'name']"
							:filters="companyFilter"
							:placeholder="__('Select a project')"
						/>
					</DeskField>

					<DeskField
						v-else
						:label="__('Customer')"
						:hint="
							__(
								'Who it is being priced for. Optional, but it is how you will find it later.'
							)
						"
					>
						<DeskLinkPicker
							v-model="newForm.customer"
							doctype="Customer"
							label-field="customer_name"
							value-field="name"
							:search-fields="['customer_name', 'name']"
							:placeholder="__('Pick a customer…')"
						/>
					</DeskField>

					<DeskField
						:label="__('Title')"
						:required="newForm.for === 'estimate'"
						:hint="
							newForm.for === 'estimate'
								? __(
										'What the job is — this is how the estimate is identified until it has a project.'
								  )
								: __('Leave blank to auto-name.')
						"
					>
						<DeskInput
							v-model="newForm.title"
							:placeholder="__('e.g. Whitefield villa — interior fit-out')"
						/>
					</DeskField>

					<!-- Lines need the right to change a BOQ's lines, which a Director has not. -->
					<ChoiceCards
						v-if="canEdit('boqItem')"
						v-model="newForm.start"
						:label="__('How do you want to start?')"
						:options="[
							{
								key: 'blank',
								label: __('Blank'),
								sub: __('Add groups and lines yourself.'),
							},
							{
								key: 'template',
								label: __('From a template'),
								sub: __('A standard package or typical floor.'),
							},
							{
								key: 'excel',
								label: __('From Excel'),
								sub: __('Upload or paste a sheet.'),
							},
						]"
					/>
				</div>
				<div class="px-4 py-2 border-t border-ink-200 flex items-center justify-end gap-2">
					<button
						v-if="step === 'template'"
						type="button"
						class="me-auto text-xs text-ink-600 hover:text-ink-900 px-2 py-1"
						@click="step = 'form'"
					>
						{{ __("Back") }}
					</button>
					<button
						type="button"
						@click="showNew = false"
						class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						@click="createBoq"
						class="desk-save-btn"
						data-test="new-boq-confirm"
						:disabled="!canConfirm"
					>
						{{
							creating
								? __("Creating…")
								: newForm.start === "template" && step === "form"
								? __("Next")
								: __("Create draft")
						}}
					</button>
				</div>
			</div>
		</div>
	</DeskPage>
</template>
