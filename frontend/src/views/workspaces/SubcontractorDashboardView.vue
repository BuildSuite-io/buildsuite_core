<script setup>
// Subcontractor Dashboard — rolls the Work Order, Subcontractor, Measurement
// Book and Subcontractor Bill slices into KPI cards + recent-activity panels.
// Mirrors the prototype's SubcontractorDashboardView. All lists come through
// useDocTypeList (get_list), so counts + totals are permission-scoped to the
// projects the signed-in user can see.

import { computed } from "vue";
import { RouterLink } from "vue-router";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { useDataStore } from "@/stores";
import { useProjectNames } from "@/composables/useProjectNames";
import { usePermissions } from "@/composables/usePermissions";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import StatusBadge from "@/components/StatusBadge.vue";
import { fmtDate, fmtINR, fmtCompactINR, LATN, LATN_DATE, numberLocale } from "@/utils/format";
import { __, currentLang } from "@/utils/translate";

const today = computed(() => {
	const d = new Date();
	return d.toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	});
});

const { projectName } = useProjectNames();
const store = useDataStore();
// A work order's value is permission level 1: the site team read quantities only, so it is not
// asked for (the list read would be refused) and no value or % billed shows for them.
const { canReadLevel } = usePermissions();
const canReadRates = computed(() => canReadLevel("subcontractorWorkOrder", 1));
// A bill's money (gross, retention, net payable) is level 1 on the bill the same way: the Site
// Engineer sees the bills, not what they are worth.
const canReadBillMoney = computed(() => canReadLevel("subcontractorBill", 1));
// Client-side company scope (this dashboard fetches all + counts client-side): filter to the
// working company when awareness is on, else pass through (all companies).
function scoped(rows) {
	if (!store.multiCompanyEnabled || !store.activeCompany) return rows || [];
	return (rows || []).filter((r) => r.company === store.activeCompany);
}

const wosRes = useDocTypeList("Subcontractor Work Order", {
	fields: [
		"company",
		"name",
		"subcontractor",
		"subcontractor_name",
		"project",
		"date",
		"delivery_type",
		...(canReadRates.value ? ["total_value"] : []),
		// The WO has no `status` field — fetching it returned nothing, which left the panel empty.
		// Status is derived from docstatus (Draft / Submitted / Cancelled), like the WO list view.
		"docstatus",
		"modified",
	],
	orderBy: "modified desc",
	pageLength: 0,
	cache: "buildsuite-subcontract-wo-dashboard",
});
function woStatus(wo) {
	return { 0: "Draft", 1: "Submitted", 2: "Cancelled" }[wo.docstatus] || "Draft";
}
const mbsRes = useDocTypeList("Measurement Book", {
	fields: ["company", "name", "project", "work_order", "date", "measured_total", "status"],
	orderBy: "date desc",
	pageLength: 0,
	cache: "buildsuite-measurement-book-dashboard",
});
// Client billing (Sales Invoices) — the "Client billed to date" tile, next to subcontractor billing.
const sisRes = useDocTypeList("Sales Invoice", {
	fields: ["company", "name", "grand_total"],
	orderBy: "modified desc",
	pageLength: 0,
	cache: "buildsuite-sales-invoice-sc-dashboard",
});
const billsRes = useDocTypeList("Subcontractor Bill", {
	fields: [
		"company",
		"name",
		"ra_no",
		"subcontractor_name",
		"project",
		"work_order",
		"date",
		"status",
		...(canReadBillMoney.value ? ["gross", "retention_amount", "net_payable"] : []),
		"modified",
	],
	orderBy: "modified desc",
	pageLength: 0,
	cache: "buildsuite-subcontractor-bill-dashboard",
});

const wos = computed(() => scoped(wosRes.data));
const bills = computed(() => scoped(billsRes.data));
const recentMBs = computed(() => scoped(mbsRes.data).slice(0, 5));
const recentWorkOrders = computed(() => wos.value.slice(0, 6));
const recentBills = computed(() => bills.value.slice(0, 6));

// Open = a submitted (committed) work order; a draft isn't a commitment yet, a cancelled one is gone.
const openWos = computed(() => wos.value.filter((w) => w.docstatus === 1));
const openWosValue = computed(() =>
	openWos.value.reduce((a, w) => a + (Number(w.total_value) || 0), 0)
);
// Active subcontractors = distinct suppliers holding a submitted work order. Suppliers are
// company-agnostic (no `company` field), so the count is company-scoped through the work order.
const activeSubs = computed(
	() => new Set(openWos.value.map((w) => w.subcontractor).filter(Boolean)).size
);

const totalBilledToDate = computed(() =>
	bills.value.reduce((a, b) => a + (Number(b.gross) || 0), 0)
);
const totalClientBilled = computed(() =>
	scoped(sisRes.data).reduce((a, s) => a + (Number(s.grand_total) || 0), 0)
);
const totalRetentionHeld = computed(() =>
	bills.value.reduce((a, b) => a + (Number(b.retention_amount) || 0), 0)
);

// Billed-to-date rolled up per work order, so each WO row can show progress.
const billedByWorkOrder = computed(() => {
	const map = {};
	for (const b of bills.value) {
		if (!b.work_order) continue;
		map[b.work_order] = (map[b.work_order] || 0) + (Number(b.gross) || 0);
	}
	return map;
});
function woBilled(name) {
	return billedByWorkOrder.value[name] || 0;
}
function woPercent(wo) {
	const total = Number(wo.total_value) || 0;
	if (total <= 0) return 0;
	return Math.round((woBilled(wo.name) / total) * 100);
}
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<!-- Header strip -->
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1 flex items-center gap-2">
					<RouterLink to="/subcontract" class="hover:text-brand-700">{{
						__("Subcontractors")
					}}</RouterLink>
					<span class="text-ink-300">/</span>
					<span>{{ __("Dashboard") }}</span>
					<span class="text-ink-300 mx-2">·</span>
					<span>{{ today }}</span>
				</div>
				<h1 class="text-2xl font-semibold text-ink-900">
					{{ __("Subcontractor Dashboard") }}
				</h1>
				<p class="text-xs text-ink-500 mt-1">
					{{
						__(
							"Open commitments, billing momentum, and certified measurements at a glance."
						)
					}}
				</p>
			</div>

			<!-- KPI strip — each card links to its list (with the relevant filter pre-applied). -->
			<div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3 mb-6">
				<RouterLink
					to="/subcontractor-work-orders?filter.docstatus=1"
					class="p-4 bg-white border border-ink-200 rounded-lg block hover:border-brand-300 transition-colors"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Open work orders") }}
					</div>
					<div class="flex items-baseline gap-2 mt-1.5">
						<div class="text-2xl font-semibold text-ink-900 tabular-nums">
							{{ openWos.length }}
						</div>
						<div v-if="canReadRates" class="text-xs text-ink-500 tabular-nums">
							{{ fmtCompactINR(openWosValue) }}
						</div>
					</div>
					<div class="text-[10px] text-ink-400 mt-1">
						{{ __("Submitted commitments") }}
					</div>
				</RouterLink>
				<RouterLink
					v-if="canReadBillMoney"
					to="/subcontractor-bills"
					class="p-4 bg-white border border-ink-200 rounded-lg block hover:border-brand-300 transition-colors"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Billed to date") }}
					</div>
					<div class="text-2xl font-semibold text-ink-900 tabular-nums mt-1.5">
						{{ fmtCompactINR(totalBilledToDate) }}
					</div>
					<div class="text-[10px] text-ink-400 mt-1">
						{{ __("Sum across all bills") }}
					</div>
				</RouterLink>
				<RouterLink
					to="/project-finance/invoices"
					class="p-4 bg-white border border-ink-200 rounded-lg block hover:border-brand-300 transition-colors"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Client billed to date") }}
					</div>
					<div class="text-2xl font-semibold text-ink-900 tabular-nums mt-1.5">
						{{ fmtCompactINR(totalClientBilled) }}
					</div>
					<div class="text-[10px] text-ink-400 mt-1">
						{{ __("Sales invoices to clients") }}
					</div>
				</RouterLink>
				<RouterLink
					v-if="canReadBillMoney"
					to="/subcontractor-bills"
					class="p-4 bg-white border border-ink-200 rounded-lg block hover:border-brand-300 transition-colors"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Retention held") }}
					</div>
					<div class="text-2xl font-semibold text-warning-700 tabular-nums mt-1.5">
						{{ fmtCompactINR(totalRetentionHeld) }}
					</div>
					<div class="text-[10px] text-ink-400 mt-1">
						{{ __("Withheld pending defect-liability period") }}
					</div>
				</RouterLink>
				<RouterLink
					to="/subcontractors"
					class="p-4 bg-white border border-ink-200 rounded-lg block hover:border-brand-300 transition-colors"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Active subcontractors") }}
					</div>
					<div class="text-2xl font-semibold text-ink-900 tabular-nums mt-1.5">
						{{ activeSubs }}
					</div>
					<div class="text-[10px] text-ink-400 mt-1">
						{{ __("With a submitted work order") }}
					</div>
				</RouterLink>
			</div>

			<!-- Recent work orders + Recent bills -->
			<div class="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
				<!-- Recent work orders -->
				<div class="bg-white border border-ink-200 overflow-hidden rounded-xl">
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
							v-html="getWorkspaceIconPath('clipboard-list')"
						/>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("Recent work orders") }}
						</h2>
						<RouterLink
							to="/subcontractor-work-orders"
							class="ms-auto text-xs text-brand-700 hover:underline"
							>{{ __("View all →") }}</RouterLink
						>
					</div>
					<ul v-if="recentWorkOrders.length" class="divide-y divide-ink-100">
						<li v-for="wo in recentWorkOrders" :key="wo.name" class="px-4 py-3">
							<div class="flex items-baseline justify-between gap-2">
								<RouterLink
									:to="`/subcontractor-work-orders/${encodeURIComponent(
										wo.name
									)}`"
									class="text-sm text-ink-900 font-medium hover:text-brand-700 truncate"
								>
									{{ wo.subcontractor_name || wo.name }}
								</RouterLink>
								<span
									v-if="canReadRates"
									class="text-xs tabular-nums text-ink-700"
									>{{ fmtCompactINR(wo.total_value) }}</span
								>
							</div>
							<div
								class="text-[11px] text-ink-500 mt-0.5 truncate flex items-center gap-1.5 flex-wrap"
							>
								<StatusBadge :status="woStatus(wo)" size="xs" />
								<span>· {{ projectName(wo.project) }}</span>
								<span class="text-ink-400">· {{ fmtDate(wo.date) }}</span>
								<span v-if="wo.delivery_type" class="text-ink-400"
									>· {{ wo.delivery_type }}</span
								>
							</div>
							<div v-if="canReadBillMoney" class="text-[11px] text-ink-500 mt-0.5">
								<template v-if="canReadRates">
									<span class="text-ink-700 tabular-nums"
										>{{ woPercent(wo) }}%</span
									>
									{{ __("billed") }} ·
								</template>
								<template v-else>{{ __("Billed") }}</template>
								<span class="tabular-nums">{{
									fmtCompactINR(woBilled(wo.name))
								}}</span>
							</div>
						</li>
					</ul>
					<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
						{{
							wosRes.loading
								? __("Loading work orders…")
								: __("No work orders raised yet.")
						}}
					</div>
				</div>

				<!-- Recent bills -->
				<div class="bg-white border border-ink-200 overflow-hidden rounded-xl">
					<div
						class="px-4 py-3 border-b border-ink-100 bg-gradient-to-r from-warning-50 to-white flex items-center gap-2"
					>
						<svg
							class="w-4 h-4 text-warning-700"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.75"
							stroke-linecap="round"
							stroke-linejoin="round"
							v-html="getWorkspaceIconPath('file-text')"
						/>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("Recent subcontractor bills") }}
						</h2>
						<RouterLink
							to="/subcontractor-bills"
							class="ms-auto text-xs text-brand-700 hover:underline"
							>{{ __("View all →") }}</RouterLink
						>
					</div>
					<ul v-if="recentBills.length" class="divide-y divide-ink-100">
						<li v-for="b in recentBills" :key="b.name" class="px-4 py-3">
							<div class="flex items-baseline justify-between gap-2">
								<RouterLink
									:to="`/subcontractor-bills/${b.name}`"
									class="text-sm text-ink-900 font-medium hover:text-brand-700 truncate"
								>
									{{ __("Subcontractor Bill {0}", [b.ra_no]) }} ·
									{{ b.subcontractor_name || b.name }}
								</RouterLink>
								<span
									v-if="canReadBillMoney"
									class="text-xs tabular-nums text-ink-700"
									>{{ fmtCompactINR(b.gross) }}</span
								>
							</div>
							<div
								class="text-[11px] text-ink-500 mt-0.5 truncate flex items-center gap-1.5 flex-wrap"
							>
								<StatusBadge :status="b.status" size="xs" />
								<span>· {{ projectName(b.project) }}</span>
								<span class="text-ink-400">· {{ fmtDate(b.date) }}</span>
							</div>
							<div
								v-if="canReadBillMoney"
								class="text-[11px] text-ink-500 mt-0.5 tabular-nums"
							>
								{{ __("Retention") }}
								<span class="text-warning-700 font-medium">{{
									fmtINR(b.retention_amount)
								}}</span>
								· {{ __("Net payable") }}
								<span class="text-ink-900 font-medium">{{
									fmtINR(b.net_payable)
								}}</span>
							</div>
						</li>
					</ul>
					<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
						{{ billsRes.loading ? __("Loading bills…") : __("No bills raised yet.") }}
					</div>
				</div>
			</div>

			<!-- Recent measurement books -->
			<div class="bg-white border border-ink-200 overflow-hidden rounded-xl mb-6">
				<div
					class="px-4 py-3 border-b border-ink-100 bg-gradient-to-r from-info-50/40 to-white flex items-center gap-2"
				>
					<svg
						class="w-4 h-4 text-info-700"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.75"
						stroke-linecap="round"
						stroke-linejoin="round"
						v-html="getWorkspaceIconPath('chart-bar')"
					/>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Recent measurement books") }}
					</h2>
					<RouterLink
						to="/measurement-books"
						class="ms-auto text-xs text-brand-700 hover:underline"
						>{{ __("View all →") }}</RouterLink
					>
				</div>
				<ul v-if="recentMBs.length" class="divide-y divide-ink-100">
					<li
						v-for="mb in recentMBs"
						:key="mb.name"
						class="px-4 py-3 flex items-center gap-3"
					>
						<div class="flex-1 min-w-0">
							<div class="flex items-baseline gap-2">
								<RouterLink
									:to="`/measurement-books/${mb.name}`"
									class="text-sm text-ink-900 font-medium hover:text-brand-700 truncate"
									>{{ mb.name }}</RouterLink
								>
								<StatusBadge :status="mb.status" size="xs" />
							</div>
							<div class="text-[11px] text-ink-500 mt-0.5 truncate">
								{{ projectName(mb.project) }} ·
								<RouterLink
									:to="`/subcontractor-work-orders/${encodeURIComponent(
										mb.work_order
									)}`"
									class="text-brand-700 hover:underline"
									>{{ mb.work_order }}</RouterLink
								>
								· {{ fmtDate(mb.date) }}
							</div>
						</div>
						<div
							class="text-sm font-semibold text-info-700 tabular-nums whitespace-nowrap"
						>
							{{
								Number(mb.measured_total || 0).toLocaleString(
									numberLocale("INR"),
									LATN
								)
							}}
						</div>
					</li>
				</ul>
				<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
					{{
						mbsRes.loading
							? __("Loading measurement books…")
							: __("No measurements recorded yet.")
					}}
				</div>
			</div>
		</div>
	</div>
</template>
