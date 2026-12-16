<script setup>
// Item Groups: the tree. Off the sidebar and off the landing on purpose; people arrive from the
// Items list header or from search.
//
// The tree opens and closes like the estimate page: an expand button per parent row,
// Expand all / Collapse all above it, and a click anywhere on a parent row toggles it. A search
// opens whatever holds a match. The first two levels start open.
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { usePermissions } from "@/composables/usePermissions";
import { createItemGroup, getItemGroups } from "@/data/stockMastersApi";
import { __ } from "@/utils/translate";

const { canCreate } = usePermissions();

const groups = ref([]);
const loading = ref(true);
const loadError = ref("");
const open = ref({});
async function load(first = false) {
	try {
		groups.value = (await getItemGroups()) || [];
		loadError.value = "";
		if (first)
			open.value = Object.fromEntries(
				tree.value
					.filter((g) => g.depth < 2 && g.childCount > 0)
					.map((g) => [g.name, true])
			);
	} catch (e) {
		loadError.value = e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(() => load(true));

// Rows arrive in tree order (lft); add each one's depth, child count and items at or beneath it.
const tree = computed(() => {
	const byName = new Map(groups.value.map((g) => [g.name, g]));
	const childCount = {};
	for (const g of groups.value)
		if (g.parent_item_group)
			childCount[g.parent_item_group] = (childCount[g.parent_item_group] || 0) + 1;
	return groups.value.map((g) => {
		let depth = 0;
		for (let p = g.parent_item_group; p && byName.has(p); p = byName.get(p).parent_item_group)
			depth++;
		const under = groups.value
			.filter((x) => x.lft >= g.lft && x.rgt <= g.rgt)
			.reduce((n, x) => n + (x.items || 0), 0);
		return { ...g, depth, childCount: childCount[g.name] || 0, itemsUnder: under };
	});
});
const byName = computed(() => new Map(tree.value.map((g) => [g.name, g])));
const hasChildren = (g) => g.childCount > 0;
const pathOf = (name) => {
	const out = [];
	for (let g = byName.value.get(name); g; g = byName.value.get(g.parent_item_group))
		out.unshift(g.name);
	return out;
};

const search = ref("");
const searching = computed(() => !!search.value.trim());
function toggle(g) {
	if (hasChildren(g) && !searching.value)
		open.value = { ...open.value, [g.name]: !open.value[g.name] };
}
function expandAll() {
	open.value = Object.fromEntries(tree.value.filter(hasChildren).map((g) => [g.name, true]));
}
function collapseAll() {
	open.value = {};
}

// While searching: a match, and everything above it.
const matchSet = computed(() => {
	const t = search.value.trim().toLowerCase();
	const keep = new Set();
	const hit = new Set();
	if (!t) return { keep, hit };
	for (const g of tree.value) {
		if (!(g.item_group_name || g.name).toLowerCase().includes(t)) continue;
		hit.add(g.name);
		for (const a of pathOf(g.name)) keep.add(a);
	}
	return { keep, hit };
});
const isOpen = (g) => (searching.value ? matchSet.value.keep.has(g.name) : !!open.value[g.name]);

// A row shows when every group above it is open.
const rows = computed(() =>
	tree.value.filter((g) => {
		if (searching.value && !matchSet.value.keep.has(g.name)) return false;
		for (let p = g.parent_item_group; p; p = byName.value.get(p)?.parent_item_group) {
			const parent = byName.value.get(p);
			if (!parent || !isOpen(parent)) return false;
		}
		return true;
	})
);

// ---- new group -------------------------------------------------------------------------------
const parentOptions = computed(() =>
	tree.value
		.filter((g) => g.is_group)
		.map((g) => ({
			value: g.name,
			label: g.name,
			hint: pathOf(g.name).slice(0, -1).join(" › "),
		}))
);
const defaultParent = () =>
	byName.value.get("Materials")?.is_group
		? "Materials"
		: tree.value.find((g) => !g.parent_item_group)?.name || "";
const modalOpen = ref(false);
const form = ref({ item_group_name: "", parent_item_group: "", is_group: false });
const modalError = ref("");
const saving = ref(false);
function openCreate(parent) {
	form.value = {
		item_group_name: "",
		parent_item_group: parent || defaultParent(),
		is_group: false,
	};
	modalError.value = "";
	modalOpen.value = true;
}
async function save() {
	modalError.value = "";
	if (!form.value.item_group_name.trim()) {
		modalError.value = __("Group name is required.");
		return;
	}
	saving.value = true;
	try {
		await createItemGroup(form.value);
		open.value = { ...open.value, [form.value.parent_item_group]: true };
		modalOpen.value = false;
		await load();
	} catch (e) {
		modalError.value = e.message;
	} finally {
		saving.value = false;
	}
}

const GRID = { gridTemplateColumns: "1fr 130px 90px 110px" };
const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Items"), to: "/stock/items" },
	{ label: __("Item Groups") },
];
</script>

<template>
	<DeskPage
		:title="__('Item Groups')"
		:subtitle="
			__(
				'How items are grouped. Materials holds what a site uses; Assets holds fixed assets, which are bought but never held as stock.'
			)
		"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<DeskLink to="/stock/items" class="text-xs">{{ __("Items") }}</DeskLink>
			<button
				v-if="canCreate('itemGroup')"
				type="button"
				class="desk-save-btn"
				data-test="item-group-new"
				@click="openCreate()"
			>
				{{ __("+ New Item Group") }}
			</button>
		</template>

		<div
			v-if="loadError"
			class="mb-3 bg-danger-50 border border-danger-200 rounded-lg px-4 py-3 text-sm text-danger-700"
			role="alert"
		>
			{{ loadError }}
		</div>

		<!-- Toolbar above the tree, as on the estimate page -->
		<div class="flex flex-wrap items-center gap-2 mb-1.5">
			<button
				type="button"
				class="desk-link text-xs"
				:disabled="searching"
				@click="expandAll"
			>
				{{ __("Expand all") }}
			</button>
			<span class="text-ink-300 text-xs">·</span>
			<button
				type="button"
				class="desk-link text-xs"
				:disabled="searching"
				@click="collapseAll"
			>
				{{ __("Collapse all") }}
			</button>
			<input
				v-model="search"
				type="search"
				class="desk-input !w-64 ms-2"
				:placeholder="__('Search item groups…')"
				:aria-label="__('Search item groups')"
			/>
			<span v-if="searching" class="text-xs text-ink-500">{{
				matchSet.hit.size === 1 ? __("1 match") : __("{0} matches", [matchSet.hit.size])
			}}</span>
		</div>

		<div class="border border-ink-200 rounded-lg overflow-x-auto">
			<div class="min-w-[560px]">
				<div
					class="grid items-center bg-ink-50 border-b border-ink-200 text-[11px] uppercase tracking-wider text-ink-500 font-medium"
					:style="GRID"
				>
					<div class="px-3 py-2">{{ __("Item group") }}</div>
					<div class="px-3 py-2">{{ __("Type") }}</div>
					<div class="px-3 py-2 text-end">{{ __("Items") }}</div>
					<div class="px-3 py-2"></div>
				</div>

				<div
					v-for="g in rows"
					:key="g.name"
					class="grid items-center border-b border-ink-100 last:border-b-0"
					:class="[
						hasChildren(g)
							? 'bg-ink-50 hover:bg-ink-100 cursor-pointer'
							: 'hover:bg-brand-50',
						searching && matchSet.hit.has(g.name) ? '!bg-warning-50' : '',
					]"
					:style="GRID"
					data-test="item-group-row"
					@click="toggle(g)"
				>
					<div
						class="flex items-center gap-2 px-3 py-2 min-w-0"
						:style="{ paddingInlineStart: `${12 + g.depth * 22}px` }"
					>
						<button
							v-if="hasChildren(g)"
							type="button"
							class="w-5 h-5 flex-shrink-0 inline-flex items-center justify-center rounded border transition-colors"
							:class="
								isOpen(g)
									? 'bg-brand-50 border-brand-200 text-brand-700'
									: 'bg-white border-ink-300 text-ink-600 hover:border-brand-500 hover:text-brand-700'
							"
							:aria-expanded="isOpen(g)"
							:aria-label="
								isOpen(g)
									? __('Collapse {0}', [g.name])
									: __('Expand {0}', [g.name])
							"
							:title="
								isOpen(g)
									? __('Hide the groups under it')
									: __('Show the groups under it')
							"
							@click.stop="toggle(g)"
						>
							<svg
								class="w-3.5 h-3.5 transition-transform rtl:-scale-x-100"
								:class="{ 'rotate-90 rtl:-rotate-90': isOpen(g) }"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2.25"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
							>
								<path d="m9 18 6-6-6-6" />
							</svg>
						</button>
						<span v-else class="w-5 flex-shrink-0" aria-hidden="true"></span>
						<RouterLink
							:to="`/stock/item-groups/${encodeURIComponent(g.name)}`"
							class="text-sm truncate text-ink-900 hover:text-brand-700 hover:underline"
							:class="hasChildren(g) || g.is_group ? 'font-semibold' : ''"
							@click.stop
							>{{ g.item_group_name || g.name }}</RouterLink
						>
						<span
							v-if="g.standard"
							class="text-[10px] px-1.5 py-0.5 bg-ink-100 text-ink-600 rounded flex-shrink-0"
							>{{ __("Standard") }}</span
						>
						<span
							v-if="hasChildren(g)"
							class="text-[11px] text-ink-500 flex-shrink-0"
							>{{
								g.childCount === 1
									? __("1 group")
									: __("{0} groups", [g.childCount])
							}}</span
						>
					</div>
					<div class="px-3 py-2 text-xs text-ink-600">
						{{ g.is_group ? __("Parent group") : __("Group") }}
					</div>
					<div class="px-3 py-2 text-end text-xs tabular-nums text-ink-700">
						{{ g.itemsUnder || "—" }}
					</div>
					<div class="px-3 py-2 text-end">
						<button
							v-if="g.is_group && canCreate('itemGroup')"
							type="button"
							class="desk-link text-xs whitespace-nowrap"
							:aria-label="__('Add a group under {0}', [g.name])"
							@click.stop="openCreate(g.name)"
						>
							{{ __("+ Add group") }}
						</button>
					</div>
				</div>

				<div v-if="!rows.length" class="px-4 py-8 text-center text-sm text-ink-500">
					{{ loading ? __("Loading…") : __("No item group matches.") }}
				</div>
			</div>
		</div>

		<Teleport to="body">
			<div
				v-if="modalOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
				@click.self="modalOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-md shadow-fp-lg rounded-xl flex flex-col"
					role="dialog"
					:aria-label="__('New item group')"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("New Item Group") }}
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
						<DeskField :label="__('Group name')" required :error="modalError">
							<DeskInput
								v-model="form.item_group_name"
								:placeholder="__('e.g. Waterproofing')"
							/>
						</DeskField>
						<DeskField
							:label="__('Under')"
							required
							:hint="__('The group it sits beneath.')"
						>
							<DeskSearchableSelect
								v-model="form.parent_item_group"
								:options="parentOptions"
								:search-placeholder="__('Search groups…')"
							/>
						</DeskField>
						<label class="flex items-center gap-2 text-sm text-ink-700">
							<input
								v-model="form.is_group"
								type="checkbox"
								class="rounded border-ink-300"
							/>
							{{ __("A parent group (it can have groups under it)") }}
						</label>
					</div>
					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
					>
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
							{{ __("Create") }}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>
	</DeskPage>
</template>
