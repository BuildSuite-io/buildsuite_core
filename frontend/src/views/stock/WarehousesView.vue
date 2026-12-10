<script setup>
// Warehouses (Stock workspace). Two kinds on one list:
//   Site store          one per project, made with the project. It can be renamed; it goes when
//                       its project is deleted.
//   Company warehouse   a central store or a yard, added here. No project.
// Server-paged (the warehouse list can be long); "Items in stock" is asked for the rows on screen
// only (api.stock_masters). Rows open a small dialog (rename; delete for a company warehouse). A
// reader who may not edit goes to the warehouse's Material at site instead.
import { computed, ref } from "vue";
import { useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskFilterChip from "@/components/desk/DeskFilterChip.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import { useDataStore } from "@/stores";
import { usePermissions } from "@/composables/usePermissions";
import { useProjectNames } from "@/composables/useProjectNames";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { useConfirm } from "@/composables/useConfirm";
import { useReportAccess } from "@/composables/useReportAccess";
import {
	createWarehouse,
	deleteWarehouse,
	getItemsInStock,
	renameWarehouse,
} from "@/data/stockMastersApi";
import { __ } from "@/utils/translate";

const store = useDataStore();
const router = useRouter();
const confirmDialog = useConfirm();
const { canCreate, canEdit, canDelete } = usePermissions();
const { projectName } = useProjectNames();
const activeCompany = useActiveCompany();

const SITE_STORE = "Site store";
const COMPANY_WAREHOUSE = "Company warehouse";
const kindOf = (w) => (w.project ? SITE_STORE : COMPANY_WAREHOUSE);
const multiCompany = computed(() => !!store.multiCompanyEnabled);

const FIELDS = ["name", "warehouse_name", "project", "company"];
// Stock-holding warehouses only: the groups (Projects, a project's group, All Warehouses) are
// ERPNext's tree, not places stock sits.
const baseFilters = [
	["is_group", "=", 0],
	["disabled", "=", 0],
];
// Type: a site store has a project, a company warehouse has none.
const kind = ref("");
const KIND_VALUE = { [SITE_STORE]: "set", [COMPANY_WAREHOUSE]: "not set" };
const filterValues = computed(() => ({ kind: KIND_VALUE[kind.value] || "" }));
const filterFieldMap = { kind: { field: "project", op: "is" } };

const columns = computed(() => [
	{ key: "warehouse_name", label: __("Warehouse") },
	{ key: "kind", label: __("Type"), class: "whitespace-nowrap" },
	{ key: "project", label: __("Project") },
	...(multiCompany.value
		? [{ key: "company", label: __("Company"), class: "whitespace-nowrap" }]
		: []),
	{
		key: "items_in_stock",
		label: __("Items in stock"),
		align: "right",
		class: "whitespace-nowrap",
	},
]);

// Items in stock, for the rows on screen.
const inStock = ref({});
const loadError = ref("");
async function onRowsChange(rows) {
	const names = (rows || []).map((r) => r.name).filter((n) => n && !(n in inStock.value));
	if (!names.length) return;
	try {
		inStock.value = { ...inStock.value, ...((await getItemsInStock(names)) || {}) };
		loadError.value = "";
	} catch (e) {
		loadError.value = e.message; // the list still shows; only the count stays blank
	}
}
const listRef = ref(null);
function reload() {
	inStock.value = {};
	listRef.value?.reload();
}

// A warehouse's stock opens the Stock Ledger narrowed to it: every movement, with the balance after.
const { canOpenReport } = useReportAccess();
const canOpenLedger = computed(() => canOpenReport("/stock/report/stock-ledger"));
const balanceLink = (w) => ({
	path: "/stock/report/stock-ledger",
	query: { warehouse: w.name },
});

// ---- create / rename dialog -------------------------------------------------------------------
const modalOpen = ref(false);
const editing = ref(null);
const form = ref({ warehouse_name: "", company: "" });
const modalError = ref("");
const saving = ref(false);
function openCreate() {
	editing.value = null;
	form.value = { warehouse_name: "", company: activeCompany.value || "" };
	modalError.value = "";
	modalOpen.value = true;
}
function onRowClick(row) {
	if (!canEdit("warehouse")) {
		if (canOpenLedger.value) router.push(balanceLink(row));
		return;
	}
	editing.value = row;
	form.value = { warehouse_name: row.warehouse_name, company: row.company };
	modalError.value = "";
	modalOpen.value = true;
}
async function save() {
	modalError.value = "";
	if (!form.value.warehouse_name.trim()) {
		modalError.value = __("Warehouse name is required.");
		return;
	}
	saving.value = true;
	try {
		if (editing.value) await renameWarehouse(editing.value.name, form.value.warehouse_name);
		else await createWarehouse(form.value.warehouse_name, form.value.company || null);
		modalOpen.value = false;
		reload();
	} catch (e) {
		modalError.value = e.message;
	} finally {
		saving.value = false;
	}
}
async function del() {
	const ok = await confirmDialog({
		title: __("Delete warehouse?"),
		message: __('Delete "{0}"?', [editing.value.warehouse_name]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deleteWarehouse(editing.value.name);
		modalOpen.value = false;
		reload();
	} catch (e) {
		modalError.value = e.message;
	}
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Warehouse") },
];
</script>

<template>
	<DeskPage
		:title="__('Warehouse')"
		:subtitle="
			__(
				'Where stock is held. Every project has its own site store; company warehouses are shared stores such as a central store or a yard.'
			)
		"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<button
				v-if="canCreate('warehouse')"
				type="button"
				class="desk-save-btn"
				data-test="warehouse-new"
				@click="openCreate"
			>
				{{ __("+ New Warehouse") }}
			</button>
		</template>

		<div
			v-if="loadError"
			class="mb-3 bg-danger-50 border border-danger-200 rounded-lg px-4 py-3 text-sm text-danger-700"
			role="alert"
		>
			{{ loadError }}
		</div>

		<DocTypeListView
			ref="listRef"
			doctype="Warehouse"
			:field-order="FIELDS"
			:columns="columns"
			:search-fields="['warehouse_name']"
			:link-search="[{ field: 'project', doctype: 'Project', titleField: 'project_name' }]"
			:base-filters="baseFilters"
			:filter-values="filterValues"
			:filter-field-map="filterFieldMap"
			cache-key="buildsuite-warehouses"
			row-key="name"
			initial-order-by="warehouse_name asc"
			:search-placeholder="__('Search warehouse or project…')"
			:empty-message="__('No warehouse matches.')"
			@row-click="onRowClick"
			@rows-change="onRowsChange"
		>
			<template #filter-chips>
				<DeskFilterChip
					v-if="kind"
					:label="__('Type')"
					:value="__(kind)"
					@remove="kind = ''"
				/>
				<DeskSelect v-else v-model="kind" class="!w-48" :aria-label="__('Type')">
					<option value="">{{ __("All types") }}</option>
					<option :value="SITE_STORE">{{ __(SITE_STORE) }}</option>
					<option :value="COMPANY_WAREHOUSE">{{ __(COMPANY_WAREHOUSE) }}</option>
				</DeskSelect>
			</template>

			<template #cell-warehouse_name="{ row }">
				<span class="text-ink-900 font-medium">{{ row.warehouse_name }}</span>
			</template>
			<template #cell-kind="{ row }">
				<span
					class="text-[11px] px-2 py-0.5 rounded-full"
					:class="row.project ? 'bg-info-50 text-info-700' : 'bg-ink-100 text-ink-700'"
					>{{ __(kindOf(row)) }}</span
				>
			</template>
			<template #cell-project="{ row }">
				<DeskLink
					v-if="row.project"
					:to="`/projects/${row.project}`"
					class="text-xs"
					@click.stop
					>{{ projectName(row.project) }}</DeskLink
				>
				<span v-else class="text-ink-400">—</span>
			</template>
			<template #cell-company="{ row }">
				<span class="text-xs text-ink-600">{{
					store.companyById(row.company)?.shortName || row.company
				}}</span>
			</template>
			<template #cell-items_in_stock="{ row }">
				<DeskLink
					v-if="row.name in inStock && canOpenLedger"
					:to="balanceLink(row)"
					class="text-xs tabular-nums"
					@click.stop
					>{{ inStock[row.name] }}</DeskLink
				>
				<span v-else-if="row.name in inStock" class="text-xs tabular-nums">{{
					inStock[row.name]
				}}</span>
				<span v-else class="text-ink-400">…</span>
			</template>
		</DocTypeListView>

		<Teleport to="body">
			<div
				v-if="modalOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
				@click.self="modalOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-md shadow-fp-lg rounded-xl flex flex-col"
					role="dialog"
					:aria-label="editing ? __('Edit warehouse') : __('New warehouse')"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ editing ? __("Edit Warehouse") : __("New Warehouse") }}
						</h2>
						<button
							type="button"
							class="text-ink-500 hover:text-ink-900"
							:aria-label="__('Close')"
							@click="modalOpen = false"
						>
							✕
						</button>
					</header>
					<div class="px-4 py-4 space-y-3">
						<DeskField :label="__('Warehouse name')" required :error="modalError">
							<DeskInput
								v-model="form.warehouse_name"
								:placeholder="__('e.g. Central Store')"
							/>
						</DeskField>
						<DeskField
							v-if="multiCompany"
							:label="__('Company')"
							required
							:hint="
								editing
									? __('Fixed once the warehouse exists.')
									: __('Material moves only between warehouses of one company.')
							"
						>
							<DeskSelect v-model="form.company" :disabled="!!editing">
								<option v-for="c in store.companies" :key="c.id" :value="c.id">
									{{ c.name }}
								</option>
							</DeskSelect>
						</DeskField>
						<p
							v-if="editing?.project"
							class="text-[11px] text-ink-600 bg-ink-50 border border-ink-200 rounded-md px-2.5 py-2"
						>
							{{
								__(
									"This is the site store of {0}. Purchase receipts and material issues on that project use it. It can be renamed, and it goes when the project is deleted.",
									[projectName(editing.project)]
								)
							}}
						</p>
						<p v-else-if="!editing" class="text-[11px] text-ink-600">
							{{
								__(
									"A company warehouse has no project. Stock reaches it by a Material Receipt or a transfer. Site stores are made with their project."
								)
							}}
						</p>
					</div>
					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-between"
					>
						<button
							v-if="editing && !editing.project && canDelete('warehouse')"
							type="button"
							class="text-xs px-3 py-1.5 border border-danger-200 text-danger-700 rounded-md hover:bg-danger-50"
							@click="del"
						>
							{{ __("Delete") }}
						</button>
						<span v-else></span>
						<div class="flex items-center gap-2">
							<button
								type="button"
								class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
								@click="modalOpen = false"
							>
								{{ __("Cancel") }}
							</button>
							<button
								type="button"
								class="text-xs desk-save-btn"
								:disabled="saving"
								@click="save"
							>
								{{ editing ? __("Save") : __("Create") }}
							</button>
						</div>
					</footer>
				</div>
			</div>
		</Teleport>
	</DeskPage>
</template>
