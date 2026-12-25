<script setup>
// Tick items from the Item master and add them to a quotation or a tender in one go.
//
// Emits `add` with the ticked Item records, in the order they were ticked; the form turns each
// into its own line shape. Ticks survive a search, so several items can be found one after
// another. An item already on the document says so but can be added again: the same tile is often
// quoted twice, for two rooms.
//
// Searched and paged on the server, because an item master can run to thousands. Left out:
// fixed assets (what the company works with, not what it sells), variant templates, items
// closed to sales, and the generic service item every line hangs off.

import { computed, nextTick, ref, watch } from "vue";
import { watchDebounced } from "@vueuse/core";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { fmtCurrency } from "@/utils/format";
import { serverErrorMessage } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	// The document's lines, to say which items are already on it.
	lines: { type: Array, default: () => [] },
});
const emit = defineEmits(["update:open", "add"]);

const PAGE = 50;
const search = ref("");
const picked = ref([]);
const error = ref("");
const searchRef = ref(null);

const itemsRes = useDocTypeList("Item", {
	fields: ["name", "item_name", "item_group", "stock_uom", "standard_rate"],
	filters: {
		disabled: 0,
		is_fixed_asset: 0,
		has_variants: 0,
		is_sales_item: 1,
		name: ["!=", "Professional Services"],
	},
	orderBy: "item_group asc, item_name asc",
	pageLength: PAGE,
	auto: false,
	onError: (err) => (error.value = serverErrorMessage(err) || __("Could not load the items.")),
});

const items = computed(() => itemsRes.data || []);
const loading = computed(() => itemsRes.list.loading);
const groups = computed(() => {
	const out = [];
	for (const item of items.value) {
		if (out.at(-1)?.name !== item.item_group) out.push({ name: item.item_group, rows: [] });
		out.at(-1).rows.push(item);
	}
	return out;
});

const pickedNames = computed(() => new Set(picked.value.map((i) => i.name)));
const onDocument = computed(
	() => new Set(props.lines.filter((l) => l.source === "Item").map((l) => l.source_ref))
);
const allShownPicked = computed(
	() => items.value.length > 0 && items.value.every((i) => pickedNames.value.has(i.name))
);

function load() {
	error.value = "";
	const words = search.value.trim().split(/\s+/).filter(Boolean);
	const like = ["like", `%${words.join("%")}%`];
	itemsRes.update({
		start: 0,
		orFilters: words.length ? { name: like, item_name: like, item_group: like } : undefined,
	});
	itemsRes.list.fetch();
}

watch(
	() => props.open,
	(isOpen) => {
		if (!isOpen) return;
		search.value = "";
		picked.value = [];
		load();
		nextTick(() => searchRef.value?.focus());
	}
);
watchDebounced(search, () => props.open && load(), { debounce: 250 });

function toggle(item) {
	picked.value = pickedNames.value.has(item.name)
		? picked.value.filter((i) => i.name !== item.name)
		: [...picked.value, item];
}

function toggleAllShown() {
	const shown = new Set(items.value.map((i) => i.name));
	picked.value = allShownPicked.value
		? picked.value.filter((i) => !shown.has(i.name))
		: [...picked.value, ...items.value.filter((i) => !pickedNames.value.has(i.name))];
}

function close() {
	emit("update:open", false);
}

function submit() {
	if (!picked.value.length) return;
	emit("add", picked.value);
	close();
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-4 overflow-y-auto"
			@click="close"
			@keydown.esc="close"
		>
			<div
				class="bg-white w-full max-w-2xl mt-10 shadow-fp-lg"
				style="border-radius: 12px"
				role="dialog"
				aria-modal="true"
				:aria-label="__('Add items')"
				data-test="item-lines-modal"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-100 flex items-center justify-between gap-3"
				>
					<div>
						<div class="text-sm font-semibold text-ink-900">{{ __("Add items") }}</div>
						<div class="text-[11px] text-ink-500">
							{{
								__(
									"Tick the items to add. Each comes in with its unit and standard rate; set the quantity in the table."
								)
							}}
						</div>
					</div>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900 text-xl leading-none px-1"
						:title="__('Close')"
						@click="close"
					>
						&times;
					</button>
				</header>

				<div class="px-5 py-3 border-b border-ink-100">
					<input
						ref="searchRef"
						v-model="search"
						type="search"
						class="desk-input w-full"
						:placeholder="__('Search item, code, group…')"
						:aria-label="__('Search item, code, group…')"
						data-test="item-lines-search"
					/>
				</div>

				<div class="overflow-y-auto" style="max-height: 55vh">
					<label
						v-if="items.length"
						class="flex items-center gap-3 px-5 py-2 border-b border-ink-100 text-xs text-ink-600 cursor-pointer hover:bg-ink-50"
					>
						<input
							type="checkbox"
							class="accent-brand-600"
							:checked="allShownPicked"
							@change="toggleAllShown"
						/>
						{{ __("Select all {0} shown", [items.length]) }}
					</label>

					<template v-for="g in groups" :key="g.name">
						<div class="px-5 py-1.5 bg-ink-50 text-[11px] font-medium text-ink-500">
							{{ g.name }}
						</div>
						<label
							v-for="i in g.rows"
							:key="i.name"
							class="flex items-center gap-3 px-5 py-2 border-b border-ink-100 cursor-pointer hover:bg-ink-50"
							:class="pickedNames.has(i.name) ? 'bg-brand-50' : ''"
							data-test="item-lines-row"
						>
							<input
								type="checkbox"
								class="accent-brand-600 shrink-0"
								:checked="pickedNames.has(i.name)"
								@change="toggle(i)"
							/>
							<span class="flex-1 min-w-0">
								<span class="block text-sm text-ink-900">{{
									i.item_name || i.name
								}}</span>
								<span class="block text-[11px] text-ink-500">
									<span class="font-mono">{{ i.name }}</span>
									<span v-if="onDocument.has(i.name)" class="text-info-700">
										· {{ __("already added") }}
									</span>
								</span>
							</span>
							<span class="text-end shrink-0">
								<span class="block text-sm tabular-nums text-ink-900">{{
									i.standard_rate ? fmtCurrency(i.standard_rate) : __("No rate")
								}}</span>
								<span class="block text-[11px] text-ink-500">{{
									i.stock_uom
								}}</span>
							</span>
						</label>
					</template>

					<div v-if="items.length && itemsRes.hasNextPage" class="px-5 py-3 text-center">
						<button
							type="button"
							class="text-xs text-brand-700 hover:underline disabled:opacity-50"
							:disabled="loading"
							@click="itemsRes.next()"
						>
							{{ __("Load more") }}
						</button>
					</div>
					<p v-if="error" class="px-5 py-8 text-center text-xs text-danger-700">
						{{ error }}
					</p>
					<p
						v-else-if="!items.length"
						class="px-5 py-8 text-center text-xs text-ink-500"
					>
						{{ loading ? __("Loading…") : __("No items found.") }}
					</p>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-100 flex items-center justify-between gap-2"
				>
					<span class="text-xs text-ink-500">{{
						__("{0} selected", [picked.length])
					}}</span>
					<span class="flex items-center gap-2">
						<button
							type="button"
							class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
							style="border-radius: 6px"
							@click="close"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="desk-save-btn !text-xs disabled:opacity-50"
							:disabled="!picked.length"
							data-test="item-lines-add"
							@click="submit"
						>
							{{ __("Add items") }}
						</button>
					</span>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
