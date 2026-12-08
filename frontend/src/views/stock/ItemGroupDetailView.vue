<script setup>
// One Item Group: its name, the group it sits under, whether it can have groups beneath it, and
// what it holds. Fields follow ERPNext's Item Group (item_group_name, parent_item_group,
// is_group).
//
// The root, Materials and Assets are standard groups: shown, never editable. A rename follows
// through to the items and child groups (the name is the key, as in ERPNext); a delete is refused
// while anything is still in it. The server enforces both (api.stock_masters); this page shows
// the reason it gives.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useConfirm } from "@/composables/useConfirm";
import { deleteItemGroup, getItemGroups, updateItemGroup } from "@/data/stockMastersApi";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const ASSETS_GROUP = "Assets";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const confirmDialog = useConfirm();
const { canEdit, canDelete } = usePermissions();

const groups = ref([]);
const loaded = ref(false);
const error = ref("");
const saved = ref(false);
const saving = ref(false);
async function load() {
	try {
		groups.value = (await getItemGroups()) || [];
	} catch (e) {
		error.value = e.message;
	} finally {
		loaded.value = true;
	}
}

const byName = computed(() => new Map(groups.value.map((g) => [g.name, g])));
const group = computed(() => byName.value.get(props.id) || null);
const path = computed(() => {
	const out = [];
	for (let g = group.value; g; g = byName.value.get(g.parent_item_group)) out.unshift(g.name);
	return out;
});
const isProtected = computed(() => !!group.value?.standard);
const canChange = computed(() => canEdit("itemGroup") && !isProtected.value);
const isAsset = computed(() => path.value.includes(ASSETS_GROUP));

const children = computed(() =>
	group.value
		? groups.value
				.filter((g) => g.parent_item_group === group.value.name)
				.sort((a, b) => a.name.localeCompare(b.name))
		: []
);
// Parents it may move under: a parent group, not itself and not anything beneath it.
const parentOptions = computed(() =>
	group.value
		? groups.value
				.filter(
					(g) => g.is_group && !(g.lft >= group.value.lft && g.rgt <= group.value.rgt)
				)
				.map((g) => ({ value: g.name, label: g.name }))
		: []
);

const items = ref([]);
async function loadItems(name) {
	try {
		items.value =
			(await frappeRequest({
				url: "frappe.client.get_list",
				params: {
					doctype: "Item",
					filters: { item_group: name },
					fields: ["name", "item_name", "stock_uom"],
					order_by: "item_name asc",
					limit_page_length: 0,
				},
			})) || [];
	} catch (e) {
		items.value = [];
		error.value = parseFrappeError(e).summary;
	}
}

const form = ref({ item_group_name: "", parent_item_group: "", is_group: false });
function reset(g) {
	if (g)
		form.value = {
			item_group_name: g.item_group_name || g.name,
			parent_item_group: g.parent_item_group || "",
			is_group: !!g.is_group,
		};
}
watch(group, reset, { immediate: true });
watch(
	() => props.id,
	async (id) => {
		error.value = "";
		saved.value = false;
		await load();
		loadItems(id);
	},
	{ immediate: true }
);
const dirty = computed(
	() =>
		!!group.value &&
		(form.value.item_group_name.trim() !== (group.value.item_group_name || group.value.name) ||
			(form.value.parent_item_group || "") !== (group.value.parent_item_group || "") ||
			!!form.value.is_group !== !!group.value.is_group)
);

async function save() {
	error.value = "";
	saved.value = false;
	saving.value = true;
	try {
		const res = await updateItemGroup(props.id, form.value);
		saved.value = true;
		if (res?.name && res.name !== props.id)
			router.replace(`/stock/item-groups/${encodeURIComponent(res.name)}`);
		else await load();
	} catch (e) {
		error.value = e.message;
	} finally {
		saving.value = false;
	}
}
async function del() {
	const ok = await confirmDialog({
		title: __("Delete item group?"),
		message: __('Delete "{0}"?', [group.value.name]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deleteItemGroup(props.id);
		router.push("/stock/item-groups");
	} catch (e) {
		error.value = e.message;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Item Groups"), to: "/stock/item-groups" },
	{ label: group.value?.name || props.id },
]);
</script>

<template>
	<DeskPage
		v-if="group"
		:title="group.item_group_name || group.name"
		:subtitle="path.length > 1 ? path.slice(0, -1).join(' › ') : __('Item Group')"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<span
				v-if="isProtected"
				class="text-[11px] px-2 py-0.5 bg-ink-100 text-ink-600 rounded-full"
				>{{ __("Standard group") }}</span
			>
			<button
				v-if="canChange && canDelete('itemGroup')"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700 rounded-md"
				@click="del"
			>
				{{ __("Delete") }}
			</button>
		</template>

		<DeskForm>
			<template v-if="canChange" #action-bar>
				<DeskActionBar
					:can-save="dirty"
					:saving="saving"
					@save="save"
					@cancel="router.push('/stock/item-groups')"
				>
					<template #left
						><span v-if="saved && !dirty" class="text-xs text-success-700">{{
							__("Saved")
						}}</span></template
					>
				</DeskActionBar>
			</template>

			<div
				v-if="error"
				class="mb-4 bg-danger-50 border border-danger-200 rounded-lg px-4 py-3 text-sm text-danger-700"
				role="alert"
			>
				{{ error }}
			</div>
			<div
				v-if="isProtected"
				class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
			>
				{{
					__(
						"This is a standard group. It cannot be renamed, moved or deleted. The groups under it can."
					)
				}}
			</div>
			<div
				v-if="isAsset"
				class="mb-4 px-4 py-2.5 bg-info-50 border border-info-200 rounded-md text-xs text-info-700"
			>
				{{
					__(
						"Items in this group are fixed assets, not stock: they can be requested and ordered, but they never appear on a stock entry or in the stock reports."
					)
				}}
			</div>

			<DeskSection :title="__('Group')" :cols="2">
				<DeskField :label="__('Group name')" required>
					<DeskInput v-model="form.item_group_name" :disabled="!canChange" />
				</DeskField>
				<DeskField
					v-if="group.parent_item_group"
					:label="__('Under')"
					required
					:hint="__('The group it sits beneath.')"
				>
					<DeskSearchableSelect
						v-model="form.parent_item_group"
						:options="parentOptions"
						:disabled="!canChange"
						:search-placeholder="__('Search groups…')"
					/>
				</DeskField>
				<label class="flex items-center gap-2 text-sm text-ink-700 md:col-span-2">
					<input
						v-model="form.is_group"
						type="checkbox"
						class="rounded border-ink-300"
						:disabled="!canChange"
					/>
					{{ __("A parent group (it can have groups under it)") }}
				</label>
			</DeskSection>

			<DeskSection
				v-if="children.length"
				:title="__('Groups under it ({0})', [children.length])"
				:cols="1"
			>
				<ul class="border border-ink-200 rounded-lg divide-y divide-ink-100">
					<li v-for="c in children" :key="c.name" class="px-4 py-2.5 text-sm">
						<DeskLink :to="`/stock/item-groups/${encodeURIComponent(c.name)}`">{{
							c.item_group_name || c.name
						}}</DeskLink>
					</li>
				</ul>
			</DeskSection>

			<DeskSection :title="__('Items in this group ({0})', [items.length])" :cols="1">
				<ul
					v-if="items.length"
					class="border border-ink-200 rounded-lg divide-y divide-ink-100"
				>
					<li
						v-for="it in items"
						:key="it.name"
						class="px-4 py-2.5 text-sm flex items-center gap-3"
					>
						<span class="font-mono text-xs text-ink-600 w-28 flex-shrink-0 truncate">{{
							it.name
						}}</span>
						<span class="text-ink-900 flex-1 min-w-0 truncate">{{
							it.item_name || it.name
						}}</span>
						<span class="text-xs text-ink-500">{{ it.stock_uom }}</span>
					</li>
				</ul>
				<p v-else class="text-sm text-ink-500">
					{{ __("No items are in this group itself.") }}
					<template v-if="children.length">{{
						__("The groups under it hold them.")
					}}</template>
				</p>
			</DeskSection>
		</DeskForm>
	</DeskPage>
	<div v-else-if="loaded" class="desk-page">
		<p class="text-sm text-ink-500">
			{{ error || __("Item group not found.") }}
			<DeskLink to="/stock/item-groups">{{ __("Back to Item Groups →") }}</DeskLink>
		</p>
	</div>
</template>
