<script setup>
// Deliveries (prototype SiteDeliveriesFlow, S231). Confirm, don't construct: the project's open
// purchase orders show as cards (the ones the project home's tile counts); tapping one opens the
// receipt screen with its lines pre-filled. The person never picks a supplier or an order. Orders
// on hold or closed are not deliveries to confirm.
//
// The list searches (PO id or supplier), filters (overdue, due this week, partly received) and
// sorts (latest expected first, or soonest) on the server, so they cover every order, not only the
// loaded page.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import { usePagedList } from "../usePagedList";
import { projectName, rememberProject } from "../useProjectName";
import { getFieldDeliveries } from "@/data/fieldDeliveriesApi";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	recordId: { type: String, default: "" }, // unused: an order opens the receipt screen
});
const router = useRouter();
const { canCreate } = usePermissions();

const projectTitle = ref("");
const today = new Date().toISOString().slice(0, 10);

const FILTERS = [
	{ value: "", label: __("All") },
	{ value: "overdue", label: __("Overdue") },
	{ value: "week", label: __("Due this week") },
	{ value: "partly", label: __("Partly received") },
];
const SORTS = [
	{ value: "latest", label: __("Latest first") },
	{ value: "soonest", label: __("Expected soonest") },
];
const filter = ref("");
const sort = ref("latest");

// A page at a time (20, then "Load more"); unfiltered, the total is the tile's count.
const list = usePagedList(async (args) => {
	const page = await getFieldDeliveries(props.projectId, {
		...args,
		status_filter: filter.value,
		sort: sort.value,
	});
	projectTitle.value = page.project_name;
	rememberProject(page.project, page.project_name);
	return page;
});
const { rows: orders, total, hasMore, loadingMore, loaded, loading, error, search } = list;
watch([() => props.projectId, filter, sort], list.load, { immediate: true });
const narrowed = computed(() => !!(search.value.trim() || filter.value));

const title = computed(() => projectTitle.value || projectName(props.projectId));
const base = computed(() => `/p/${encodeURIComponent(props.projectId)}/deliveries`);

function subs(po) {
	const n = po.item_count || 0;
	const count = n === 1 ? __("1 item") : __("{0} items", [n]);
	return [
		[count, po.first_item].filter(Boolean).join(" · "),
		po.schedule_date
			? __("Expected {0}", [fmtDate(po.schedule_date)])
			: __("No expected date"),
	];
}
function pill(po) {
	if (po.schedule_date && po.schedule_date < today)
		return { text: __("Overdue"), cls: "bg-danger-50 text-danger-700" };
	if (po.per_received > 0)
		return {
			text: __("{0}% in", [Math.round(po.per_received)]),
			cls: "bg-info-50 text-info-700",
		};
	return { text: __("Expected"), cls: "bg-ink-100 text-ink-700" };
}
</script>

<template>
	<div class="px-4 py-5">
		<p class="text-sm text-ink-500 mb-3">{{ title }}</p>

		<input
			v-model="search"
			type="search"
			autocomplete="off"
			:placeholder="__('Search a PO or supplier')"
			class="w-full h-12 px-4 mb-3 text-base border border-ink-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			data-field-deliveries-search
		/>
		<div
			class="flex gap-2 overflow-x-auto -mx-4 px-4 pb-3 no-scrollbar"
			data-field-deliveries-filters
		>
			<button
				v-for="f in FILTERS"
				:key="f.value"
				type="button"
				class="h-9 px-3.5 rounded-full text-sm whitespace-nowrap border flex-shrink-0"
				:class="
					filter === f.value
						? 'bg-brand-600 border-brand-600 text-white'
						: 'bg-white border-ink-200 text-ink-700 active:bg-ink-50'
				"
				:aria-pressed="filter === f.value"
				@click="filter = f.value"
			>
				{{ f.label }}
			</button>
		</div>
		<div class="flex items-center gap-2 mb-2 px-1">
			<p class="flex-1 text-[11px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("On the way") }}
			</p>
			<select
				v-model="sort"
				class="h-9 ps-2 pe-7 text-sm border border-ink-200 rounded-lg bg-white text-ink-700"
				:aria-label="__('Sort')"
				data-field-deliveries-sort
			>
				<option v-for="o in SORTS" :key="o.value" :value="o.value">{{ o.label }}</option>
			</select>
		</div>

		<p v-if="error && !orders.length" class="text-sm text-danger-700">{{ error }}</p>
		<p v-else-if="!loaded || (loading && !orders.length)" class="text-sm text-ink-500">
			{{ __("Loading…") }}
		</p>
		<div v-else-if="orders.length" class="grid gap-2 md:grid-cols-2">
			<FieldWorkCard
				v-for="po in orders"
				:key="po.name"
				:headline="po.supplier_name"
				:subs="subs(po)"
				:pill="pill(po).text"
				:pill-class="pill(po).cls"
				icon="procurement"
				@click="router.push(`${base}/${encodeURIComponent(po.name)}`)"
			/>
		</div>
		<p v-else-if="search.trim()" class="text-sm text-ink-500 px-1">
			{{ __("Nothing matches “{0}”.", [search.trim()]) }}
		</p>
		<p v-else-if="narrowed" class="text-sm text-ink-500 px-1">
			{{ __("Nothing here with this filter.") }}
		</p>
		<div v-else class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ __("Nothing on the way") }}</p>
			<p class="mt-1 text-sm text-ink-600">
				{{
					__(
						"Open purchase orders for this project appear here when the office places them."
					)
				}}
			</p>
		</div>

		<FieldLoadMore
			v-if="loaded && orders.length"
			:shown="orders.length"
			:total="total"
			:has-more="hasMore"
			:loading="loadingMore"
			@more="list.loadMore"
		/>
		<p v-if="error && orders.length" class="mt-2 text-sm text-danger-700">{{ error }}</p>

		<!-- escape hatch: never make the site user resolve a mismatch -->
		<button
			v-if="canCreate('purchaseReceipt')"
			type="button"
			class="w-full mt-4 px-4 py-3.5 min-h-[56px] rounded-2xl border-2 border-dashed border-ink-200 text-base text-ink-600 active:bg-ink-50 text-start"
			@click="router.push(`${base}/new`)"
		>
			{{ __("Something arrived without a PO →") }}
			<span class="block text-sm text-ink-400 mt-0.5">{{
				__("Capture it — the office will resolve the paperwork.")
			}}</span>
		</button>
	</div>
</template>
