<script setup>
// Stock Ledger (/stock/report/stock-ledger): one row per movement line, newest first, with the
// item's balance in that warehouse after it and the document behind it.
//
// Every figure comes from buildsuite_core.api.stock_ledger, which reads ERPNext's Stock Ledger
// Entry: the balance is the one ERPNext keeps over all movements, so a filtered row still shows
// the true balance. Paged on the server.
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtDate, LATN, numberLocale } from "@/utils/format";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();

// Filters live in the address, so a link from a stock entry or a balance row lands on the right
// project and item.
const q = (k) => (typeof route.query[k] === "string" ? route.query[k] : "");
const set = (k, v) =>
	router.replace({ query: { ...route.query, [k]: v || undefined, page: undefined } });
const project = computed({ get: () => q("project"), set: (v) => set("project", v) });
const warehouse = computed({ get: () => q("warehouse"), set: (v) => set("warehouse", v) });
const item = computed({ get: () => q("item"), set: (v) => set("item", v) });
const purpose = computed({ get: () => q("purpose"), set: (v) => set("purpose", v) });
const page = computed(() => Math.max(1, parseInt(q("page"), 10) || 1));
const PAGE_LENGTH = 100;

const data = ref(null);
const error = ref("");
const loading = ref(false);
let ticket = 0;
async function load() {
	const mine = ++ticket;
	loading.value = true;
	error.value = "";
	try {
		const res = await frappeRequest({
			url: "buildsuite_core.api.stock_ledger.get_ledger",
			params: {
				project: project.value,
				warehouse: warehouse.value,
				item: item.value,
				purpose: purpose.value,
				start: (page.value - 1) * PAGE_LENGTH,
				page_length: PAGE_LENGTH,
			},
		});
		if (mine === ticket) data.value = res;
	} catch (e) {
		if (mine === ticket) error.value = parseFrappeError(e).summary || __("Request failed.");
	} finally {
		if (mine === ticket) loading.value = false;
	}
}
watch([project, warehouse, item, purpose, page, useActiveCompany()], load, { immediate: true });

const rows = computed(() => data.value?.rows || []);
const total = computed(() => data.value?.total || 0);
const all = computed(() => data.value?.all || 0);
const options = computed(() => data.value?.options || { projects: [], warehouses: [], items: [] });
const PURPOSES = computed(() => data.value?.purposes || []);
const totals = computed(() => data.value?.totals || null);
const pages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_LENGTH)));
function goPage(n) {
	router.replace({ query: { ...route.query, page: n > 1 ? String(n) : undefined } });
}

const label = (list, v) => list.find((o) => o.value === v)?.label || v;
const placeName = computed(() =>
	warehouse.value
		? label(options.value.warehouses, warehouse.value)
		: label(options.value.projects, project.value)
);
const itemName = computed(() => label(options.value.items, item.value));
const num = (n) => (n ? Number(n).toLocaleString(numberLocale("INR"), LATN) : "");
const anyFilter = computed(
	() => !!(project.value || warehouse.value || item.value || purpose.value)
);
function clear() {
	router.replace({ query: {} });
}

const breadcrumbs = [
	{ label: "BuildSuite Core", to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Reports") },
	{ label: __("Stock Ledger") },
];
</script>

<template>
	<DeskPage
		:title="__('Stock Ledger')"
		:subtitle="
			__(
				'Every movement of every item, line by line, with the balance after it and the document behind it.'
			)
		"
		:breadcrumbs="breadcrumbs"
		printable
	>
		<div class="report-root">
			<div class="flex flex-wrap items-end gap-3 mb-4 print:hidden">
				<div class="w-56">
					<label
						class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Project") }}</label
					>
					<DeskSearchableSelect
						v-model="project"
						:options="options.projects"
						:placeholder="__('All projects')"
						:search-placeholder="__('Search projects…')"
						allow-clear
					/>
				</div>
				<div class="w-56">
					<label
						class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Warehouse") }}</label
					>
					<DeskSearchableSelect
						v-model="warehouse"
						:options="options.warehouses"
						:placeholder="__('All warehouses')"
						:search-placeholder="__('Search warehouses…')"
						allow-clear
					/>
				</div>
				<div class="w-64">
					<label
						class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						>{{ __("Item") }}</label
					>
					<DeskSearchableSelect
						v-model="item"
						:options="options.items"
						:placeholder="__('All items')"
						:search-placeholder="__('Search items…')"
						allow-clear
					/>
				</div>
				<div class="w-48">
					<label
						class="block text-[11px] uppercase tracking-wider text-ink-500 font-medium mb-1"
						for="ledger-purpose"
						>{{ __("Purpose") }}</label
					>
					<DeskSelect id="ledger-purpose" v-model="purpose">
						<option value="">{{ __("All purposes") }}</option>
						<option v-for="p in PURPOSES" :key="p" :value="p">{{ __(p) }}</option>
					</DeskSelect>
				</div>
				<button
					v-if="anyFilter"
					type="button"
					class="desk-link text-xs pb-2"
					@click="clear"
				>
					{{ __("Clear filters") }}
				</button>
				<span class="text-xs text-ink-500 pb-2 ms-auto tabular-nums">{{
					all === 1
						? __("{0} of {1} movement", [total, all])
						: __("{0} of {1} movements", [total, all])
				}}</span>
			</div>

			<div v-if="error" class="text-sm text-danger-700 py-4">{{ error }}</div>
			<div v-else-if="loading && !data" class="text-sm text-ink-500 py-8">
				{{ __("Loading…") }}
			</div>
			<div
				v-else-if="rows.length"
				class="report-content border border-ink-200 overflow-x-auto"
				style="border-radius: 8px"
			>
				<table class="w-full text-sm">
					<thead>
						<tr
							class="bg-ink-50 border-b border-ink-200 text-[11px] uppercase tracking-wider text-ink-500"
						>
							<th class="text-start font-medium px-3 py-2 whitespace-nowrap">
								{{ __("Date") }}
							</th>
							<th class="text-start font-medium px-3 py-2">{{ __("Warehouse") }}</th>
							<th class="text-start font-medium px-3 py-2">{{ __("Item") }}</th>
							<th class="text-start font-medium px-3 py-2">{{ __("Purpose") }}</th>
							<th class="text-end font-medium px-3 py-2">{{ __("In") }}</th>
							<th class="text-end font-medium px-3 py-2">{{ __("Out") }}</th>
							<th class="text-end font-medium px-3 py-2">{{ __("Balance") }}</th>
							<th class="text-start font-medium px-3 py-2">{{ __("Unit") }}</th>
							<th class="text-start font-medium px-3 py-2">{{ __("Document") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="r in rows"
							:key="r.id"
							class="border-b border-ink-100 last:border-b-0 hover:bg-brand-50"
						>
							<td class="px-3 py-2 text-xs text-ink-600 whitespace-nowrap">
								{{ fmtDate(r.date) }}
							</td>
							<td class="px-3 py-2 text-ink-700">{{ r.warehouse_name }}</td>
							<td class="px-3 py-2 text-ink-900">{{ r.item_name }}</td>
							<td class="px-3 py-2 text-xs text-ink-700 whitespace-nowrap">
								{{ __(r.purpose) }}
							</td>
							<td class="px-3 py-2 text-end tabular-nums text-success-700">
								{{ num(r.in_qty) }}
							</td>
							<td class="px-3 py-2 text-end tabular-nums text-danger-700">
								{{ num(r.out_qty) }}
							</td>
							<td
								class="px-3 py-2 text-end tabular-nums font-medium"
								:class="r.balance < 0 ? 'text-danger-700' : 'text-ink-900'"
							>
								{{ Number(r.balance).toLocaleString(numberLocale("INR"), LATN) }}
							</td>
							<td class="px-3 py-2 text-xs text-ink-500">{{ r.uom }}</td>
							<td class="px-3 py-2 whitespace-nowrap">
								<DeskLink v-if="r.to" :to="r.to" class="font-mono text-xs">{{
									r.voucher_no
								}}</DeskLink>
								<span v-else class="font-mono text-xs text-ink-600">{{
									r.voucher_no
								}}</span>
							</td>
						</tr>
					</tbody>
					<tfoot v-if="totals">
						<tr class="bg-ink-50 border-t border-ink-200 text-sm font-medium">
							<td class="px-3 py-2 text-ink-700" colspan="4">
								{{ __("Total for {0} in {1}", [itemName, placeName]) }}
							</td>
							<td class="px-3 py-2 text-end tabular-nums text-ink-900">
								{{ num(totals.in_qty) }}
							</td>
							<td class="px-3 py-2 text-end tabular-nums text-ink-900">
								{{ num(totals.out_qty) }}
							</td>
							<td colspan="3"></td>
						</tr>
					</tfoot>
				</table>
			</div>
			<div
				v-else
				class="border border-ink-200 px-5 py-10 text-center text-sm text-ink-500"
				style="border-radius: 8px"
			>
				<template v-if="anyFilter">{{ __("No movements match these filters.") }}</template>
				<template v-else>{{ __("No stock has moved yet.") }}</template>
			</div>

			<div
				v-if="pages > 1"
				class="flex items-center justify-end gap-3 mt-3 text-xs text-ink-600 print:hidden"
			>
				<button
					type="button"
					class="desk-link disabled:opacity-40"
					:disabled="page <= 1"
					@click="goPage(page - 1)"
				>
					<span class="bidi-arrow">←</span> {{ __("Newer") }}
				</button>
				<span class="tabular-nums">{{ __("Page {0} of {1}", [page, pages]) }}</span>
				<button
					type="button"
					class="desk-link disabled:opacity-40"
					:disabled="page >= pages"
					@click="goPage(page + 1)"
				>
					{{ __("Older") }} <span class="bidi-arrow">→</span>
				</button>
			</div>

			<p class="text-[11px] text-ink-500 mt-2">
				{{
					__(
						"Submitted documents only. A transfer shows twice: out of one warehouse and into the other. Balance is the item's quantity in that warehouse after the movement."
					)
				}}
			</p>
		</div>
	</DeskPage>
</template>
