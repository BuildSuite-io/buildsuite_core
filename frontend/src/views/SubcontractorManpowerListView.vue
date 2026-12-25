<script setup>
// Subcontractor Manpower — the daily count of each subcontractor's people on site. One row per
// day, per subcontractor, per shift on a project. Read per job and per period: "who was on site"
// and "what hasn't gone into a Measurement Book yet" (the Measured column, kept in step by the
// book on the server).

import { computed, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useReportAccess } from "@/composables/useReportAccess";
import { fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { __ } from "@/utils/translate";

const router = useRouter();
const { canCreate } = usePermissions();
const { canOpenReport } = useReportAccess();
const LABOUR_COUNT = "/subcontract/report/labour-count";

const projectFilter = ref("");
const subcontractorFilter = ref("");
const statusFilter = ref("");
const fromFilter = ref("");
const toFilter = ref("");
// A date range that starts after it ends matches nothing, so the screen says so.
const periodInvalid = computed(
	() => !!fromFilter.value && !!toFilter.value && fromFilter.value > toFilter.value
);

const filterValues = computed(() => ({
	project: projectFilter.value,
	subcontractor: subcontractorFilter.value,
	docstatus: statusFilter.value,
	from: fromFilter.value,
	to: toFilter.value,
}));

// More than a day between the day recorded and the day filed: the counts a subcontractor disputes.
function filedLate(row) {
	if (!row.date || !row.submitted_on) return false;
	const d0 = new Date(`${row.date}T00:00:00Z`).getTime();
	const d1 = new Date(`${String(row.submitted_on).slice(0, 10)}T00:00:00Z`).getTime();
	return Math.round((d1 - d0) / 86400000) > 1;
}

const MEASURED_CLASS = {
	"In MB": "text-success-700",
	Part: "text-warning-700",
	"Not yet": "text-warning-700",
	"Info only": "text-ink-400",
};

const columns = [
	{ key: "name", label: __("Entry"), fields: ["name", "shift", "submitted_on"] },
	{ key: "date", label: __("Date"), fields: ["date", "shift", "submitted_on"] },
	{
		key: "subcontractor",
		label: __("Subcontractor"),
		fields: ["subcontractor", "subcontractor_name", "work_order"],
	},
	{ key: "project", label: __("Project") },
	{ key: "total_headcount", label: __("People"), align: "right" },
	{ key: "total_man_days", label: __("Man-days"), align: "right" },
	{ key: "measured_status", label: __("Measured"), fields: ["measured_status", "docstatus"] },
	{ key: "docstatus", label: __("Status") },
];

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Subcontractor Manpower") },
];
const STATUS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
</script>

<template>
	<DeskPage
		:title="__('Subcontractor Manpower')"
		:subtitle="__('The daily count of each subcontractor\'s people on site')"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<RouterLink
				v-if="canOpenReport(LABOUR_COUNT)"
				:to="LABOUR_COUNT"
				class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 font-medium"
				style="border-radius: 6px"
				>{{ __("Labour count & dues") }}</RouterLink
			>
			<RouterLink
				v-if="canCreate('subcontractorManpower')"
				to="/subcontractor-manpower/new"
				class="desk-save-btn !text-xs"
				>{{ __("+ New") }}</RouterLink
			>
		</template>

		<DocTypeListView
			doctype="Subcontractor Manpower Entry"
			:field-order="[
				'name',
				'date',
				'subcontractor',
				'project',
				'total_headcount',
				'total_man_days',
				'measured_status',
				'docstatus',
			]"
			:columns="columns"
			:filter-values="filterValues"
			:filter-field-map="{
				project: 'project',
				subcontractor: 'subcontractor',
				docstatus: 'docstatus',
				from: { field: 'date', op: '>=' },
				to: { field: 'date', op: '<=' },
			}"
			:search-fields="['name', 'subcontractor_name', 'work_order']"
			cache-key="buildsuite-subcontractor-manpower-list"
			row-key="name"
			:search-placeholder="__('Search entry, subcontractor, work order')"
			:empty-message="__('No manpower recorded yet.')"
			@row-click="(row) => router.push(`/subcontractor-manpower/${row.name}`)"
		>
			<template #filter-chips>
				<label class="flex items-center gap-1.5">
					<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
						__("Project")
					}}</span>
					<DeskLinkPicker
						v-model="projectFilter"
						class="!w-52"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:search-fields="['project_name', 'name']"
						:placeholder="__('All projects')"
						allow-clear
					/>
				</label>
				<label class="flex items-center gap-1.5">
					<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
						__("Subcontractor")
					}}</span>
					<DeskLinkPicker
						v-model="subcontractorFilter"
						class="!w-52"
						doctype="Supplier"
						:filters="{ supplier_type: 'Subcontractor' }"
						:placeholder="__('All')"
						allow-clear
					/>
				</label>
				<label class="flex items-center gap-1.5">
					<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
						__("Status")
					}}</span>
					<DeskSelect v-model="statusFilter" class="!w-36">
						<option value="">{{ __("Any") }}</option>
						<option value="0">{{ __("Draft") }}</option>
						<option value="1">{{ __("Submitted") }}</option>
						<option value="2">{{ __("Cancelled") }}</option>
					</DeskSelect>
				</label>
				<label class="flex items-center gap-1.5">
					<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
						__("Date")
					}}</span>
					<DeskInput v-model="fromFilter" type="date" class="!w-36" />
					<span class="text-[11px] text-ink-400">{{ __("to") }}</span>
					<DeskInput v-model="toFilter" type="date" class="!w-36" />
					<span
						v-if="periodInvalid"
						class="text-xs text-danger-700"
						role="alert"
						data-test="period-error"
					>
						{{ __("The From date is after the To date.") }}
					</span>
				</label>
			</template>

			<template #cell-name="{ row }">
				<DeskLink
					:to="`/subcontractor-manpower/${row.name}`"
					class="font-mono text-xs"
					@click.stop
				>
					{{ row.name }}
				</DeskLink>
			</template>
			<template #cell-date="{ row }">
				<span class="text-xs text-ink-700">{{ fmtDate(row.date) }}</span>
				<span
					v-if="(row.shift || 'Day') !== 'Day'"
					class="ms-1 text-[10px] text-ink-400"
					>{{ __(row.shift) }}</span
				>
				<span
					v-if="filedLate(row)"
					class="ms-1.5 text-[10px] px-1.5 py-0.5 rounded-full bg-warning-50 text-warning-700"
					>{{ __("filed late") }}</span
				>
			</template>
			<template #cell-subcontractor="{ row }">
				<span class="text-xs text-ink-900">{{
					row.subcontractor_name || row.subcontractor
				}}</span>
				<span class="block text-[10px] text-ink-500">{{ row.work_order }}</span>
			</template>
			<template #cell-total_headcount="{ row }">
				<span class="text-xs tabular-nums text-ink-700">{{
					row.total_headcount || 0
				}}</span>
			</template>
			<template #cell-total_man_days="{ row }">
				<span class="text-xs tabular-nums text-ink-900 font-medium">{{
					fmtQty(row.total_man_days)
				}}</span>
			</template>
			<template #cell-measured_status="{ row }">
				<span
					v-if="row.docstatus !== 1 || !row.measured_status"
					class="text-[11px] text-ink-300"
					>—</span
				>
				<span v-else class="text-[11px]" :class="MEASURED_CLASS[row.measured_status]">{{
					__(row.measured_status)
				}}</span>
			</template>
			<template #cell-docstatus="{ row }">
				<StatusBadge :status="STATUS[row.docstatus] || 'Draft'" size="xs" />
			</template>
		</DocTypeListView>
	</DeskPage>
</template>
