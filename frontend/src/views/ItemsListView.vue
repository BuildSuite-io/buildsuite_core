<script setup>
// Items — the ERPNext Item master, under the Stock workspace. Row click opens the edit dialog
// straight from the row object (the list already fetches every field the form needs), for a role
// that may edit items. Item Groups are off the sidebar and the landing; the header link is the way
// in. Picking a parent group in the filter shows everything beneath it.

import { computed, ref } from "vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DeskFilterChip from "@/components/desk/DeskFilterChip.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import ItemFormModal from "@/components/ItemFormModal.vue";
import { usePermissions } from "@/composables/usePermissions";
import { __ } from "@/utils/translate";
import { fmtINR } from "@/utils/format";

const { canCreate, canEdit, canRead } = usePermissions();

const ITEM_FIELDS = [
	"name",
	"item_name",
	"item_group",
	"stock_uom",
	"standard_rate",
	"custom_rate_master",
	"is_stock_item",
	"is_fixed_asset",
	"disabled",
];

const columns = [
	// `name` is the docname, which for Item is the item_code.
	{ key: "name", label: __("Code") },
	{ key: "item_name", label: __("Item") },
	{ key: "item_group", label: __("Group") },
	{ key: "stock_uom", label: __("UOM") },
	{ key: "standard_rate", label: __("Standard rate"), align: "right" },
	{ key: "custom_rate_master", label: __("Rate Master") },
	{ key: "disabled", label: __("Status") },
];

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Items") },
];

const groupFilter = ref("");
const filterValues = computed(() => ({ itemGroup: groupFilter.value }));

const listRef = ref(null);
const formOpen = ref(false);
const editingItem = ref(null);

function openNew() {
	editingItem.value = null;
	formOpen.value = true;
}

function openEdit(row) {
	if (!canEdit("item")) return;
	editingItem.value = row;
	formOpen.value = true;
}
</script>

<template>
	<DeskPage
		:title="__('Items')"
		:subtitle="__('The item master behind material requests, purchase orders and receipts.')"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<DeskLink v-if="canRead('itemGroup')" to="/stock/item-groups" class="text-xs">{{
				__("Item Groups")
			}}</DeskLink>
			<button
				v-if="canCreate('item')"
				type="button"
				class="desk-save-btn !text-xs"
				@click="openNew"
			>
				{{ __("+ New Item") }}
			</button>
		</template>

		<DocTypeListView
			ref="listRef"
			doctype="Item"
			:field-order="ITEM_FIELDS"
			:columns="columns"
			:search-fields="['name', 'item_name', 'item_group']"
			:filter-values="filterValues"
			:filter-field-map="{
				itemGroup: { field: 'item_group', op: 'descendants of (inclusive)' },
			}"
			cache-key="buildsuite-items"
			row-key="name"
			initial-order-by="item_name asc"
			:search-placeholder="__('Search item, code, group…')"
			@row-click="openEdit"
		>
			<template #filter-chips>
				<DeskLinkPicker
					v-if="!groupFilter"
					v-model="groupFilter"
					class="!w-56"
					doctype="Item Group"
					:page-length="10"
					:placeholder="__('Group: Any')"
				/>
				<DeskFilterChip
					v-else
					:label="__('Group')"
					:value="groupFilter"
					@remove="groupFilter = ''"
				/>
			</template>

			<template #cell-name="{ row }">
				<span class="font-mono text-xs text-ink-700">{{ row.name }}</span>
			</template>

			<template #cell-item_name="{ row }">
				<span class="text-ink-900 font-medium">{{ row.item_name || row.name }}</span>
			</template>

			<template #cell-item_group="{ row }">
				<span class="text-ink-700">{{ row.item_group || "—" }}</span>
				<span
					v-if="row.is_fixed_asset"
					class="ml-1 text-[10px] px-1.5 py-0.5 bg-info-50 text-info-700 rounded"
					>{{ __("Fixed asset") }}</span
				>
			</template>

			<template #cell-stock_uom="{ row }">
				<span class="text-ink-700">{{ row.stock_uom || "—" }}</span>
			</template>

			<template #cell-standard_rate="{ row }">
				<span class="tabular-nums text-ink-700">
					{{ row.standard_rate ? fmtINR(row.standard_rate) : "—" }}
				</span>
			</template>

			<template #cell-custom_rate_master="{ row }">
				<span class="font-mono text-[11px] text-ink-500">
					{{ row.custom_rate_master || "—" }}
				</span>
			</template>

			<template #cell-disabled="{ row }">
				<StatusBadge :status="row.disabled ? 'Disabled' : 'Active'" />
			</template>
		</DocTypeListView>

		<ItemFormModal
			:open="formOpen"
			:item="editingItem"
			@close="formOpen = false"
			@saved="listRef?.reload()"
		/>
	</DeskPage>
</template>
