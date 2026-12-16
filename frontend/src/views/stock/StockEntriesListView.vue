<script setup>
// Stock Entry: every stock movement in one list, with a Purpose filter (prototype S480/S482).
//
//   Material Issue     what a site used (its form and page are the Material Issue ones)
//   Material Transfer  from one warehouse to another
//   Material Receipt   stock in with no purchase order
//
// Its own API, not DocTypeListView: the items are child rows, and each warehouse reads as its
// project. The purposes this role may not read never reach the page (permissions/stock_entry.py);
// the purpose filter and "+ New" offer only what useStockEntryPurposes allows.
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import DeskFilterChip from "@/components/desk/DeskFilterChip.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useProjectOptions } from "@/composables/useProjectOptions";
import { usePermissions } from "@/composables/usePermissions";
import { useDynamicFilters } from "@/composables/useDynamicFilters";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { listStockEntries } from "@/data/stockEntryApi";
import { useDataStore } from "@/stores";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();
const store = useDataStore();
const { projectOptions, projectLabel } = useProjectOptions();
const { canCreate } = usePermissions();
const { readable, creatable: creatablePurposes } = useStockEntryPurposes();

const DOCSTATUS_LABELS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };

// The purpose lives in the address (?purpose=Material Issue), so the old Material Consumption
// link, a saved tile and a shared URL all land filtered.
const purposeFilter = computed({
	get: () => (readable.value.includes(route.query.purpose) ? route.query.purpose : ""),
	set: (v) => router.replace({ query: { ...route.query, purpose: v || undefined } }),
});
const creatable = computed(() => (canCreate("stockEntry") ? creatablePurposes.value : []));

const rows = ref([]);
const totalCount = ref(0);
const loading = ref(false);
const page = ref(1);
const pageSize = ref(20);
const search = ref("");
const projectFilter = ref("");

let reqId = 0; // only the latest request wins
async function reload() {
	const my = ++reqId;
	loading.value = true;
	try {
		const res = await listStockEntries({
			start: (page.value - 1) * pageSize.value,
			page_length: pageSize.value,
			search: search.value.trim() || undefined,
			purpose: purposeFilter.value || undefined,
			project: projectFilter.value || undefined,
			filters: dynFiltersParam(),
		});
		if (my !== reqId) return;
		rows.value = res.rows || [];
		totalCount.value = res.total_count || 0;
	} catch (err) {
		if (my === reqId) showToast(err.message || __("Could not load stock entries."), "error");
	} finally {
		if (my === reqId) loading.value = false;
	}
}
function restart() {
	page.value = 1;
	reload();
}

const dynFilters = useDynamicFilters("Stock Entry", { resolveNames: false });
// ?filters=[[field, op, value], …] — a link from a figure (the Stock Dashboard) lands on exactly the
// rows it counted, applied with any filter added here.
const linkedFilters = computed(() => {
	try {
		const raw = route.query.filters;
		const arr = raw ? JSON.parse(Array.isArray(raw) ? raw[0] : raw) : [];
		return Array.isArray(arr) ? arr.filter((t) => Array.isArray(t) && t.length >= 3) : [];
	} catch {
		return []; // a malformed link shows the whole list
	}
});
function clearLinkedFilters() {
	const { filters: _f, ...rest } = route.query;
	router.replace({ query: rest });
}
const dynFiltersParam = () => {
	const all = [...linkedFilters.value, ...dynFilters.serverFilters.value];
	return all.length ? JSON.stringify(all) : undefined;
};
watch(() => JSON.stringify(dynFilters.serverFilters.value), restart);
watch(() => JSON.stringify(linkedFilters.value), restart);
let searchTimer;
watch(search, () => {
	clearTimeout(searchTimer);
	searchTimer = setTimeout(restart, 300);
});
watch([purposeFilter, projectFilter], restart);
watch(() => store.activeCompany, restart); // Stock Entry is company-scoped when awareness is on
onMounted(reload);

// A site store reads as its project; a company warehouse by its name.
const place = (p, warehouse) => (p ? p.project_name || p.warehouse_name : warehouse) || "—";

// The list is kept to what tells one movement from another; a long entry shows its first item
// and a count. The cost code and who recorded it are on the entry's own page.
const itemLine = (it) => `${it.label} ×${it.qty}${it.uom ? " " + it.uom : ""}`;
function itemsSummary(row) {
	const items = row.items || [];
	if (!items.length) return "—";
	return items.length > 1
		? __("{0} +{1} more", [itemLine(items[0]), items.length - 1])
		: itemLine(items[0]);
}
const itemsTitle = (row) => (row.items || []).map(itemLine).join("\n");

const entryRoute = (row) =>
	row.purpose === "Material Issue"
		? `/stock/material-issue/${row.name}`
		: `/stock/stock-entries/${row.name}`;

const PURPOSE_TONE = {
	"Material Issue": "bg-warning-50 text-warning-700",
	"Material Transfer": "bg-info-50 text-info-700",
	"Material Receipt": "bg-success-50 text-success-700",
};

// ---- + New: one button, the purposes this role may create -----------------------------------
const newOpen = ref(false);
const newRoute = (purpose) =>
	purpose === "Material Issue"
		? "/stock/material-issue/new"
		: { path: "/stock/stock-entries/new", query: { purpose } };
const NEW_HINT = {
	"Material Issue": "Material used at site",
	"Material Transfer": "From one project to another",
	"Material Receipt": "Opening stock, or material received with no purchase order",
};
watch(
	() => route.fullPath,
	() => (newOpen.value = false)
);

const columns = [
	{ key: "name", label: __("ID"), class: "whitespace-nowrap" },
	{ key: "posting_date", label: __("Date"), class: "whitespace-nowrap" },
	{ key: "purpose", label: __("Purpose"), class: "whitespace-nowrap" },
	{ key: "place", label: __("Project / warehouse") },
	{ key: "items", label: __("Items") },
	{ key: "docstatus", label: __("Status"), class: "whitespace-nowrap" },
];

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Stock Entry") },
];
</script>

<template>
	<DeskPage
		:title="__('Stock Entry')"
		:subtitle="
			__(
				'Every stock movement: material issued at site, transferred between projects, and received without a purchase order.'
			)
		"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<div v-if="creatable.length" class="relative">
				<RouterLink
					v-if="creatable.length === 1"
					:to="newRoute(creatable[0])"
					class="desk-save-btn !text-xs"
					data-test="stock-entry-new"
				>
					{{ __("+ New {0}", [__(creatable[0])]) }}
				</RouterLink>
				<button
					v-else
					type="button"
					class="desk-save-btn !text-xs"
					aria-haspopup="menu"
					:aria-expanded="newOpen"
					data-test="stock-entry-new"
					@click="newOpen = !newOpen"
				>
					{{ __("+ New") }}
				</button>
				<template v-if="newOpen">
					<div class="fixed inset-0 z-30" @click="newOpen = false"></div>
					<div
						class="absolute end-0 mt-1 w-72 bg-white border border-ink-200 shadow-lg z-40 py-1"
						style="border-radius: 8px"
						role="menu"
					>
						<RouterLink
							v-for="p in creatable"
							:key="p"
							:to="newRoute(p)"
							role="menuitem"
							class="block px-3 py-2 hover:bg-brand-50"
						>
							<span class="block text-sm text-ink-900">{{ __(p) }}</span>
							<span class="block text-[11px] text-ink-500">{{
								__(NEW_HINT[p])
							}}</span>
						</RouterLink>
					</div>
				</template>
			</div>
		</template>

		<DeskList
			v-model="search"
			:rows="rows"
			:columns="columns"
			row-key="name"
			ext-doctype="Stock Entry"
			:dynamic-filters="dynFilters"
			:search-placeholder="__('Search ID, item, project, warehouse…')"
			:server-paginated="true"
			:total-rows="totalCount"
			:current-page="page"
			:page-size="pageSize"
			@row-click="(row) => router.push(entryRoute(row))"
			@page-change="
				(p) => {
					if (p !== page) {
						page = p;
						reload();
					}
				}
			"
			@page-size-change="
				(s) => {
					pageSize = s;
					restart();
				}
			"
		>
			<template #filter-chips>
				<DeskFilterChip
					v-if="linkedFilters.length"
					:label="__('Filtered from a link')"
					data-test="stock-entries-linked-filters"
					@remove="clearLinkedFilters"
				/>
				<DeskFilterChip
					v-if="purposeFilter"
					:label="__('Purpose: {0}', [__(purposeFilter)])"
					@remove="purposeFilter = ''"
				/>
				<DeskSelect
					v-else-if="readable.length > 1"
					v-model="purposeFilter"
					class="!w-44"
					:aria-label="__('Purpose')"
				>
					<option value="">{{ __("All purposes") }}</option>
					<option v-for="p in readable" :key="p" :value="p">{{ __(p) }}</option>
				</DeskSelect>
				<DeskFilterChip
					v-if="projectFilter"
					:label="__('Project: {0}', [projectLabel(projectFilter) || projectFilter])"
					@remove="projectFilter = ''"
				/>
				<div v-else class="w-52">
					<DeskSearchableSelect
						v-model="projectFilter"
						:options="projectOptions"
						:placeholder="__('All projects')"
						:search-placeholder="__('Search projects…')"
					/>
				</div>
			</template>

			<template #cell-name="{ row }">
				<DeskLink :to="entryRoute(row)" class="font-mono text-xs" @click.stop>
					{{ row.name }}
				</DeskLink>
			</template>
			<template #cell-posting_date="{ row }">
				<span class="text-xs text-ink-500">{{ fmtDate(row.posting_date) || "—" }}</span>
			</template>
			<template #cell-purpose="{ row }">
				<span
					class="inline-block text-[11px] px-2 py-0.5 rounded-full"
					:class="PURPOSE_TONE[row.purpose]"
					>{{ __(row.purpose) }}</span
				>
			</template>
			<template #cell-place="{ row }">
				<span class="block min-w-[150px] text-xs text-ink-700">
					<template v-if="row.purpose === 'Material Transfer'">
						{{ place(row.from_place, row.from_warehouse) }}
						<span class="bidi-arrow text-ink-400">→</span>
						{{ place(row.to_place, row.to_warehouse) }}
					</template>
					<template v-else-if="row.purpose === 'Material Receipt'">
						{{ place(row.to_place, row.to_warehouse) }}
					</template>
					<template v-else>{{
						projectLabel(row.project) || row.project || "—"
					}}</template>
				</span>
			</template>
			<template #cell-items="{ row }">
				<span class="block min-w-[180px] text-xs text-ink-700" :title="itemsTitle(row)">{{
					itemsSummary(row)
				}}</span>
			</template>
			<template #cell-docstatus="{ row }">
				<StatusBadge :status="DOCSTATUS_LABELS[row.docstatus] || 'Draft'" size="xs" />
			</template>

			<template #empty>
				<div class="text-sm text-ink-500">
					<template v-if="loading">{{ __("Loading…") }}</template>
					<template v-else>
						{{ __("No stock entries match.") }}
						<RouterLink
							v-if="creatable.includes('Material Issue')"
							to="/stock/material-issue/new"
							class="desk-link"
							>{{ __("Record a material issue →") }}</RouterLink
						>
					</template>
				</div>
			</template>
		</DeskList>
	</DeskPage>
</template>
