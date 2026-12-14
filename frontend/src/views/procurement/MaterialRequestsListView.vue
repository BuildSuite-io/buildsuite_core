<script setup>
// Material Requests — ERPNext Material Request master, in-app list via DocTypeListView.
// This app adds a mandatory parent `project` custom field, so the list carries a project
// column + filter (like PO / Receipt). Requested-by resolves from the doc owner to a name.
// Row click / New open the in-app detail + form (full CRUD lives in the Vue app now).
// The Items column ("N items · first item") is read off the lines of the rows on screen only.
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import ProcurementStatusPill from "@/components/procurement/ProcurementStatusPill.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import { useProjectNames } from "@/composables/useProjectNames";
import { useActiveCompany, activeCompanyFilter } from "@/composables/useActiveCompany";
import { fmtDate } from "@/utils/format";
import { usePermissions } from "@/composables/usePermissions";
import { getMaterialRequestItemsSummary } from "@/data/procurementApi";
import { __ } from "@/utils/translate";

const router = useRouter();
const { canCreate } = usePermissions();
const { projectName } = useProjectNames();
const activeCompany = useActiveCompany();
// Toggle-gated: [] when company awareness is off, so the list shows every company.
const baseFilters = activeCompanyFilter();

const FIELDS = [
	"name",
	"project",
	"material_request_type",
	"transaction_date",
	"schedule_date",
	"owner",
	"per_ordered",
	"status",
];
const columns = [
	{ key: "name", label: __("MR") },
	{ key: "project", label: __("Project") },
	// Not a field: the request's line count and first item, fetched per page.
	{ key: "items_summary", label: __("Items") },
	{ key: "transaction_date", label: __("Date") },
	{ key: "schedule_date", label: __("Required by") },
	{ key: "owner", label: __("Requested by") },
	{ key: "per_ordered", label: __("Ordered"), align: "right" },
	{ key: "status", label: __("Status") },
];

// {request: {count, first_item}} for the requests on screen — fetched per page (paging, filters,
// search) for rows not seen yet, in one call.
const itemsSummary = ref({});
async function onRowsChange(rows) {
	const names = (rows || []).map((r) => r.name).filter((n) => n && !(n in itemsSummary.value));
	if (!names.length) return;
	try {
		itemsSummary.value = {
			...itemsSummary.value,
			...((await getMaterialRequestItemsSummary(names)) || {}),
		};
	} catch {
		// the list still shows; only the Items column stays blank for these rows
	}
}
function itemsLabel(name) {
	const s = itemsSummary.value[name];
	if (!s) return "";
	const count = s.count === 1 ? __("{0} item", [s.count]) : __("{0} items", [s.count]);
	return s.first_item ? `${count} · ${s.first_item}` : count;
}

const statusFilter = ref("");
const projectFilter = ref("");
const requesterFilter = ref("");
const fromDate = ref("");
const toDate = ref("");
const filterValues = computed(() => ({
	status: statusFilter.value,
	project: projectFilter.value,
	requester: requesterFilter.value,
	fromDate: fromDate.value,
	toDate: toDate.value,
}));
const filterFieldMap = {
	status: "status",
	project: "project",
	requester: "owner",
	fromDate: { field: "transaction_date", op: ">=" },
	toDate: { field: "transaction_date", op: "<=" },
};

function openDetail(row) {
	router.push(`/procurement/material-requests/${row.name}`);
}
function openNew() {
	router.push("/procurement/material-requests/new");
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Procurement"), to: "/procurement" },
	{ label: __("Material Requests") },
];
</script>

<template>
	<DeskPage :title="__('Material Requests')" :breadcrumbs="breadcrumbs">
		<template #actions>
			<button
				v-if="canCreate('materialRequest')"
				type="button"
				class="desk-save-btn !text-xs"
				@click="openNew"
			>
				{{ __("+ New Request") }}
			</button>
		</template>

		<DocTypeListView
			v-if="activeCompany"
			doctype="Material Request"
			:field-order="FIELDS"
			:columns="columns"
			:search-fields="['name']"
			:base-filters="baseFilters"
			:filter-values="filterValues"
			:filter-field-map="filterFieldMap"
			cache-key="buildsuite-material-requests"
			row-key="name"
			initial-order-by="transaction_date desc"
			:search-placeholder="__('Search material request…')"
			:empty-message="__('No material requests yet.')"
			@row-click="openDetail"
			@rows-change="onRowsChange"
		>
			<template #filter-chips>
				<DeskSelect v-model="statusFilter" class="!w-44">
					<option value="">{{ __("Status: Any") }}</option>
					<option value="Draft">{{ __("Draft") }}</option>
					<option value="Pending">{{ __("Pending") }}</option>
					<option value="Partially Ordered">{{ __("Partially Ordered") }}</option>
					<option value="Ordered">{{ __("Ordered") }}</option>
					<option value="Received">{{ __("Received") }}</option>
					<option value="Stopped">{{ __("Stopped") }}</option>
					<option value="Cancelled">{{ __("Cancelled") }}</option>
				</DeskSelect>
				<div class="w-48">
					<DeskLinkPicker
						v-model="projectFilter"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:placeholder="__('All projects')"
					/>
				</div>
				<div class="w-48">
					<DeskLinkPicker
						v-model="requesterFilter"
						doctype="User"
						label-field="full_name"
						value-field="name"
						:search-fields="['full_name', 'name']"
						allow-clear
						:placeholder="__('All requesters')"
					/>
				</div>
				<input
					v-model="fromDate"
					type="date"
					:title="__('From (request date)')"
					class="text-xs px-2 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700 focus:outline-none focus:ring-2 focus:ring-brand-200"
				/>
				<input
					v-model="toDate"
					type="date"
					:title="__('To (request date)')"
					class="text-xs px-2 py-1.5 border border-ink-200 rounded-md bg-white text-ink-700 focus:outline-none focus:ring-2 focus:ring-brand-200"
				/>
			</template>

			<template #cell-name="{ row }">
				<span class="font-mono text-[11px] text-ink-600">{{ row.name }}</span>
			</template>
			<template #cell-project="{ row }">
				<span class="text-ink-700">{{ projectName(row.project) || "—" }}</span>
			</template>
			<template #cell-items_summary="{ row }">
				<span class="text-xs text-ink-600">{{ itemsLabel(row.name) }}</span>
			</template>
			<template #cell-transaction_date="{ row }">
				<span class="text-ink-500 whitespace-nowrap">{{
					fmtDate(row.transaction_date)
				}}</span>
			</template>
			<template #cell-schedule_date="{ row }">
				<span class="text-ink-500 whitespace-nowrap">{{
					row.schedule_date ? fmtDate(row.schedule_date) : "—"
				}}</span>
			</template>
			<template #cell-owner="{ row }">
				<div class="flex items-center gap-1.5">
					<UserAvatar :user-id="row.owner" size="xs" show-name />
				</div>
			</template>
			<template #cell-per_ordered="{ row }">
				<span class="tabular-nums text-ink-700"
					>{{ Math.round(row.per_ordered || 0) }}%</span
				>
			</template>
			<template #cell-status="{ row }">
				<ProcurementStatusPill :status="row.status" />
			</template>
		</DocTypeListView>
	</DeskPage>
</template>
