<script setup>
// Stock Dashboard (/stock-dashboard), opened from the tile on the Stock landing: KPI strip, then the
// latest stock entries and what each project store holds. Every figure comes from
// buildsuite_core.api.stock_dashboard, counted with the filters of the list it opens, so the
// number on a tile is the number on the list.
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import StatusBadge from "@/components/StatusBadge.vue";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtDate, LATN_DATE } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __, currentLang } from "@/utils/translate";

const router = useRouter();
const today = computed(() =>
	new Date().toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	})
);

const loading = ref(true);
const error = ref("");
const k = ref(null);
async function load() {
	loading.value = true;
	error.value = "";
	try {
		k.value = await frappeRequest({
			url: "buildsuite_core.api.stock_dashboard.get_dashboard",
		});
	} catch (e) {
		error.value = parseFrappeError(e).summary || __("Could not load the dashboard.");
	} finally {
		loading.value = false;
	}
}
onMounted(load);
watch(useActiveCompany(), load); // scoped to the working company

const SITE_STOCK = "/stock/report/site-stock";
const ENTRIES = "/stock/stock-entries";
// The stock-entries list with the tile's own filters, so it shows the rows the tile counts.
const entriesLink = (key) => {
	const f = k.value?.filters?.[key];
	return f ? { path: ENTRIES, query: { filters: JSON.stringify(f) } } : ENTRIES;
};
const lineSummary = (r) => (r.lines || []).map((it) => `${it.item} ×${it.qty}`).join(" · ");
const plural = (n, one, many) => (n === 1 ? one : many);
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1 flex items-center gap-2">
					<RouterLink to="/stock" class="hover:text-brand-700">{{
						__("Stock")
					}}</RouterLink>
					<span class="text-ink-300">/</span><span>{{ __("Dashboard") }}</span>
					<span class="text-ink-300 mx-2">·</span><span>{{ today }}</span>
				</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Stock Dashboard") }}</h1>
				<p class="text-xs text-ink-500 mt-1">
					{{
						__(
							"What is in stock, what moved this week, and what still needs attention."
						)
					}}
				</p>
			</div>

			<div v-if="loading && !k" class="text-sm text-ink-500 py-8">{{ __("Loading…") }}</div>
			<div v-else-if="error" class="text-sm text-danger-700 py-8">{{ error }}</div>

			<template v-else-if="k">
				<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
					<RouterLink
						:to="SITE_STOCK"
						class="card p-4 bg-white border border-ink-200 hover:border-brand-400 transition-all block"
						data-test="stock-kpi-items"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Items in stock") }}
						</div>
						<div class="text-2xl font-semibold text-ink-900 tabular-nums mt-1.5">
							{{ k.items_in_stock }}
						</div>
						<div class="text-[10px] text-ink-500 mt-1">
							{{ __("Across all project stores") }}
						</div>
					</RouterLink>
					<component
						:is="k.can_read_entries ? RouterLink : 'div'"
						:to="k.can_read_entries ? entriesLink('entries_this_week') : undefined"
						class="card p-4 bg-white border border-ink-200 hover:border-brand-400 transition-all block"
						data-test="stock-kpi-week"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Stock entries this week") }}
						</div>
						<div class="text-2xl font-semibold text-info-700 tabular-nums mt-1.5">
							{{ k.entries_this_week }}
						</div>
						<div class="text-[10px] text-ink-500 mt-1">
							{{ __("Submitted in the last 7 days") }}
						</div>
					</component>
					<component
						:is="k.can_read_entries ? RouterLink : 'div'"
						:to="k.can_read_entries ? entriesLink('draft_transfers') : undefined"
						class="card p-4 bg-white border border-ink-200 hover:border-brand-400 transition-all block"
						data-test="stock-kpi-transfers"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Transfers in draft") }}
						</div>
						<div
							class="text-2xl font-semibold tabular-nums mt-1.5"
							:class="k.draft_transfers ? 'text-warning-700' : 'text-ink-900'"
						>
							{{ k.draft_transfers }}
						</div>
						<div class="text-[10px] text-ink-500 mt-1">{{ __("Not sent yet") }}</div>
					</component>
					<component
						:is="k.can_read_entries && k.filters.uncoded_issues ? RouterLink : 'div'"
						:to="
							k.can_read_entries && k.filters.uncoded_issues
								? entriesLink('uncoded_issues')
								: undefined
						"
						class="card p-4 bg-white border border-ink-200 hover:border-brand-400 transition-all block"
						data-test="stock-kpi-uncoded"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Issues without a cost code") }}
						</div>
						<div
							class="text-2xl font-semibold tabular-nums mt-1.5"
							:class="k.uncoded_issues ? 'text-warning-700' : 'text-ink-900'"
						>
							{{ k.uncoded_issues || 0 }}
						</div>
						<div class="text-[10px] text-ink-500 mt-1">
							{{ __("Not costed to the estimate") }}
						</div>
					</component>
				</div>

				<div class="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
					<div
						class="card p-0 bg-white border border-ink-200 overflow-hidden rounded-xl"
					>
						<div
							class="px-4 py-3 border-b border-ink-100 bg-gradient-to-r from-brand-50 to-white flex items-center gap-2"
						>
							<svg
								class="w-4 h-4 text-brand-700"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								v-html="getWorkspaceIconPath('package')"
							/>
							<h2 class="text-sm font-semibold text-ink-900">
								{{ __("Recent stock entries") }}
							</h2>
							<RouterLink
								v-if="k.can_read_entries"
								:to="ENTRIES"
								class="ms-auto text-xs text-brand-700 hover:underline"
								>{{ __("View all") }} <span class="bidi-arrow">→</span></RouterLink
							>
						</div>
						<ul v-if="k.recent.length" class="divide-y divide-ink-100">
							<li
								v-for="r in k.recent"
								:key="r.name"
								class="px-4 py-3 hover:bg-brand-50 cursor-pointer"
								@click="router.push(r.to)"
							>
								<div class="flex items-baseline justify-between gap-2">
									<span class="text-sm text-ink-900 font-medium truncate">{{
										lineSummary(r)
									}}</span>
									<span class="text-xs text-ink-500 flex-shrink-0">{{
										fmtDate(r.date)
									}}</span>
								</div>
								<div
									class="text-[11px] text-ink-500 mt-0.5 flex items-center gap-1.5 flex-wrap"
								>
									<StatusBadge :status="r.status" size="xs" />
									<span>· {{ __(r.purpose) }} · {{ r.where }}</span>
								</div>
							</li>
						</ul>
						<div v-else class="px-4 py-8 text-center text-xs text-ink-500 italic">
							{{ __("No stock entries yet.") }}
						</div>
					</div>

					<div
						class="card p-0 bg-white border border-ink-200 overflow-hidden rounded-xl"
					>
						<div
							class="px-4 py-3 border-b border-ink-100 bg-gradient-to-r from-info-50 to-white flex items-center gap-2"
						>
							<svg
								class="w-4 h-4 text-info-700"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								v-html="getWorkspaceIconPath('layout-grid')"
							/>
							<h2 class="text-sm font-semibold text-ink-900">
								{{ __("Stock by warehouse") }}
							</h2>
							<RouterLink
								:to="SITE_STOCK"
								class="ms-auto text-xs text-brand-700 hover:underline"
								>{{ __("Material at site") }}
								<span class="bidi-arrow">→</span></RouterLink
							>
						</div>
						<ul v-if="k.by_store.length" class="divide-y divide-ink-100">
							<li
								v-for="p in k.by_store"
								:key="p.project || '-'"
								class="px-4 py-3 hover:bg-brand-50 cursor-pointer"
								@click="
									router.push(
										p.project
											? { path: SITE_STOCK, query: { project: p.project } }
											: SITE_STOCK
									)
								"
							>
								<div class="flex items-baseline justify-between gap-2">
									<span class="text-sm text-ink-900 font-medium truncate">{{
										p.name
									}}</span>
									<span
										class="text-xs tabular-nums text-ink-900 font-medium flex-shrink-0"
										>{{
											__(plural(p.in_stock, "{0} item", "{0} items"), [
												p.in_stock,
											])
										}}</span
									>
								</div>
								<div class="text-[11px] text-ink-500 mt-0.5">
									{{ p.code
									}}<span v-if="p.out" class="text-warning-700">
										· {{ __("{0} run out", [p.out]) }}</span
									>
								</div>
							</li>
						</ul>
						<div v-else class="px-4 py-8 text-center text-xs text-ink-500 italic">
							{{ __("Nothing in stock in any warehouse.") }}
						</div>
					</div>
				</div>
			</template>
		</div>
	</div>
</template>
