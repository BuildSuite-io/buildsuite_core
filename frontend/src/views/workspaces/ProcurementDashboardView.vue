<script setup>
import { computed, ref, onMounted, watch } from "vue";
import { RouterLink } from "vue-router";
import { fmtCompactINR, fmtDate, LATN_DATE } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { getProcurementDashboard } from "@/data/procurementApi";
import { useProjectNames } from "@/composables/useProjectNames";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { dayjs } from "frappe-ui";
import { __, currentLang } from "@/utils/translate";

const today = computed(() =>
	new Date().toLocaleDateString(currentLang(), {
		...LATN_DATE,
		weekday: "long",
		month: "short",
		day: "numeric",
	})
);

const { projectName } = useProjectNames();
const loading = ref(true);
const error = ref("");
const kpis = ref(null);

onMounted(loadDashboard);
// Reload when the switcher changes — the dashboard is scoped to the working company.
const dashActiveCompany = useActiveCompany();
watch(dashActiveCompany, loadDashboard);

async function loadDashboard() {
	loading.value = true;
	error.value = "";
	try {
		kpis.value = await getProcurementDashboard();
	} catch (e) {
		error.value = e.message || __("Could not load the dashboard.");
	} finally {
		loading.value = false;
	}
}

// Frappe Desk list URL with filters, e.g. per_received=["<",100].
// The SPA list route for each procurement doctype (not the Desk /app/ list).
const LIST_ROUTE = {
	"material-request": "/procurement/material-requests",
	"purchase-order": "/procurement/purchase-orders",
	"purchase-receipt": "/procurement/receipts",
};
// A Frappe-style filters dict -> the [[field, op, value], …] array the list reads from ?filters.
// Handles a plain value, a single [op, value], and nested [[op,v],[op,v]] conditions on one field.
function toFilterArray(filters) {
	const out = [];
	for (const [field, v] of Object.entries(filters || {})) {
		if (Array.isArray(v) && v.length && Array.isArray(v[0])) {
			for (const cond of v)
				if (Array.isArray(cond) && cond.length === 2) out.push([field, cond[0], cond[1]]);
		} else if (Array.isArray(v) && v.length === 2 && typeof v[0] === "string") {
			out.push([field, v[0], v[1]]);
		} else {
			out.push([field, "=", v]);
		}
	}
	return out;
}
// A link to the SPA list with the filters pre-applied (replaces the old Desk /app/ URL).
function listUrl(doctype, filters = {}) {
	const route = LIST_ROUTE[doctype];
	if (!route) return "/";
	const arr = toFilterArray(filters);
	return arr.length ? `${route}?filters=${encodeURIComponent(JSON.stringify(arr))}` : route;
}

// Needs-action rows, composed from the API's needs_action block.
const actionRows = computed(() => {
	const na = kpis.value?.needs_action;
	if (!na) return [];
	const overdue = na.deliveries_overdue;
	let overdueSub = "—";
	if (overdue.count && overdue.first) {
		const f = overdue.first;
		overdueSub = __("{0} from {1} · req. {2}", [
			f.item || __("material"),
			f.supplier,
			fmtDate(f.required_by),
		]);
	}
	return [
		{
			key: "approved",
			tone: "info",
			icon: "check-circle",
			label: __("Approved requests to order"),
			sub: na.approved_to_order.count
				? na.approved_to_order.oldest_days === 1
					? __("Oldest waiting {0} day", [na.approved_to_order.oldest_days])
					: __("Oldest waiting {0} days", [na.approved_to_order.oldest_days])
				: __("All caught up"),
			count: na.approved_to_order.count,
			href: listUrl("material-request", {
				docstatus: 1,
				material_request_type: "Purchase",
				per_ordered: ["<", 100],
			}),
		},
		{
			key: "overdue",
			tone: "danger",
			icon: "refresh-ccw",
			label: __("Deliveries overdue"),
			sub: overdueSub,
			count: overdue.count,
			href: listUrl("purchase-order", {
				docstatus: 1,
				per_received: ["<", 100],
				schedule_date: ["<", dayjs().format("YYYY-MM-DD")],
			}),
		},
		{
			key: "partial",
			tone: "warning",
			icon: "chart-bar",
			label: __("Partial deliveries"),
			sub: na.partial_deliveries.count
				? na.partial_deliveries.count === 1
					? __("{0} PO between 1–99% received", [na.partial_deliveries.count])
					: __("{0} POs between 1–99% received", [na.partial_deliveries.count])
				: __("No partial deliveries pending"),
			count: na.partial_deliveries.count,
			href: listUrl("purchase-order", {
				docstatus: 1,
				per_received: [
					[">", 0],
					["<", 100],
				],
			}),
		},
		{
			key: "unbilled",
			tone: "ink",
			icon: "file-text",
			label: __("Received, not billed"),
			sub: na.received_not_billed.count
				? na.received_not_billed.count === 1
					? __("{0} GRN awaiting supplier invoice", [na.received_not_billed.count])
					: __("{0} GRNs awaiting supplier invoice", [na.received_not_billed.count])
				: __("All receipts billed"),
			count: na.received_not_billed.count,
			href: listUrl("purchase-receipt", { docstatus: 1, per_billed: ["<", 100] }),
		},
	];
});

// "Above estimated rate" is intentionally left unlinked (added later).
const kpiLinks = {
	open_material_requests: listUrl("material-request", {
		docstatus: 1,
		material_request_type: "Purchase",
		per_ordered: ["<", 100],
	}),
	on_order: listUrl("purchase-order", { docstatus: 1, per_received: ["<", 100] }),
	received_this_week: listUrl("purchase-receipt", {
		docstatus: 1,
		posting_date: [">=", dayjs().subtract(7, "day").format("YYYY-MM-DD")],
	}),
};

function toneClasses(tone) {
	switch (tone) {
		case "danger":
			return { chip: "bg-danger-50 text-danger-700", count: "text-danger-700" };
		case "warning":
			return { chip: "bg-warning-50 text-warning-700", count: "text-warning-700" };
		case "info":
			return { chip: "bg-info-50 text-info-700", count: "text-info-700" };
		default:
			return { chip: "bg-ink-100 text-ink-700", count: "text-ink-700" };
	}
}

function grnTone(status) {
	if (status === "Full") return "bg-success-50 text-success-700";
	if (status === "Partial") return "bg-warning-50 text-warning-700";
	if (status === "Short") return "bg-danger-50 text-danger-700";
	return "bg-ink-100 text-ink-700";
}
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<!-- Header strip — breadcrumb + date eyebrow + title -->
			<div class="mb-6">
				<div class="text-xs text-ink-500 mb-1 flex items-center gap-2">
					<RouterLink to="/procurement" class="hover:text-brand-700">{{
						__("Procurement")
					}}</RouterLink>
					<span class="text-ink-300">/</span>
					<span>{{ __("Dashboard") }}</span>
					<span class="text-ink-300 mx-2">·</span>
					<span>{{ today }}</span>
				</div>
				<h1 class="text-2xl font-semibold text-ink-900">
					{{ __("Procurement Dashboard") }}
				</h1>
				<p class="text-xs text-ink-500 mt-1">
					{{
						__(
							"Open material requests, on-order value, site receipts and rate variances at a glance."
						)
					}}
				</p>
			</div>

			<!-- Loading / error states -->
			<div v-if="loading" class="text-sm text-ink-500 py-8">{{ __("Loading…") }}</div>
			<div v-else-if="error" class="text-sm text-danger-700 py-8">{{ error }}</div>

			<template v-else-if="kpis">
				<!-- ===== KPI strip ===== -->
				<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
					<!-- 1 — Open material requests -->
					<RouterLink
						:to="kpiLinks.open_material_requests"
						class="card p-4 bg-white border border-ink-200 block hover:border-brand-400 hover:bg-brand-50 cursor-pointer transition-colors"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Open material requests") }}
						</div>
						<div class="flex items-baseline gap-2 mt-1.5">
							<div class="text-2xl font-semibold text-ink-900 tabular-nums">
								{{ kpis.open_material_requests.count }}
							</div>
							<div class="text-xs text-ink-500 tabular-nums">
								{{ fmtCompactINR(kpis.open_material_requests.value) }}
							</div>
						</div>
						<div class="text-[10px] text-ink-400 mt-1">
							{{ __("Pending + Approved + Partially Ordered") }}
						</div>
					</RouterLink>

					<!-- 2 — On order · awaiting delivery -->
					<RouterLink
						:to="kpiLinks.on_order"
						class="card p-4 bg-white border border-ink-200 block hover:border-brand-400 hover:bg-brand-50 cursor-pointer transition-colors"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("On order · awaiting delivery") }}
						</div>
						<div class="flex items-baseline gap-2 mt-1.5">
							<div class="text-2xl font-semibold text-ink-900 tabular-nums">
								{{ kpis.on_order.count }}
							</div>
							<div class="text-xs text-ink-500 tabular-nums">
								{{ fmtCompactINR(kpis.on_order.value) }}
							</div>
						</div>
						<div class="text-[10px] text-ink-400 mt-1">
							{{ __("POs not yet fully received") }}
						</div>
					</RouterLink>

					<!-- 3 — Received this week -->
					<RouterLink
						:to="kpiLinks.received_this_week"
						class="card p-4 bg-white border border-ink-200 block hover:border-brand-400 hover:bg-brand-50 cursor-pointer transition-colors"
					>
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Received this week") }}
						</div>
						<div class="text-2xl font-semibold text-success-700 tabular-nums mt-1.5">
							{{ kpis.received_this_week.count }}
						</div>
						<div class="text-[10px] text-ink-400 mt-1">
							{{ __("Goods receipts in last 7 days") }}
						</div>
					</RouterLink>

					<!-- 4 — Above estimated rate -->
					<div class="card p-4 bg-white border border-ink-200">
						<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
							{{ __("Above estimated rate") }}
						</div>
						<div
							class="text-2xl font-semibold tabular-nums mt-1.5"
							:class="
								kpis.above_estimated_rate.count > 0
									? 'text-warning-700'
									: 'text-ink-900'
							"
						>
							{{ kpis.above_estimated_rate.count }}
						</div>
						<div class="text-[10px] text-ink-400 mt-1">
							{{ __("PO line items priced above Rate Master") }}
						</div>
					</div>
				</div>

				<!-- ===== Needs action + Recent receipts band ===== -->
				<div class="grid grid-cols-1 lg:grid-cols-[1.35fr_1fr] gap-4 mb-6">
					<!-- Left — Needs action -->
					<div
						class="card p-0 bg-white border border-ink-200 overflow-hidden rounded-xl"
					>
						<div
							class="px-4 py-3 border-b border-ink-100 flex items-center gap-2 bg-gradient-to-r from-success-50 to-white"
						>
							<svg
								class="w-4 h-4 text-success-700"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								v-html="getWorkspaceIconPath('check-circle')"
							/>
							<h2 class="text-sm font-semibold text-ink-900">
								{{ __("Needs action") }}
							</h2>
							<span class="ms-auto text-[11px] text-ink-500">{{ __("Today") }}</span>
						</div>
						<ul class="divide-y divide-ink-100">
							<li v-for="row in actionRows" :key="row.key">
								<RouterLink
									:to="row.href"
									class="px-4 py-3 flex items-center gap-3 hover:bg-ink-50 transition-colors"
								>
									<span
										:class="[
											'w-9 h-9 rounded-lg flex items-center justify-center flex-shrink-0',
											toneClasses(row.tone).chip,
										]"
									>
										<svg
											class="w-4 h-4"
											viewBox="0 0 24 24"
											fill="none"
											stroke="currentColor"
											stroke-width="1.75"
											stroke-linecap="round"
											stroke-linejoin="round"
											aria-hidden="true"
											v-html="getWorkspaceIconPath(row.icon)"
										/>
									</span>
									<div class="flex-1 min-w-0">
										<div class="text-sm font-medium text-ink-900 truncate">
											{{ row.label }}
										</div>
										<div class="text-[11px] text-ink-500 truncate mt-0.5">
											{{ row.sub }}
										</div>
									</div>
									<span
										:class="[
											'text-base font-semibold tabular-nums flex-shrink-0',
											toneClasses(row.tone).count,
										]"
										>{{ row.count }}</span
									>
									<span class="text-ink-300">›</span>
								</RouterLink>
							</li>
						</ul>
					</div>

					<!-- Right — Recent site receipts -->
					<div
						class="card p-0 bg-white border border-ink-200 overflow-hidden rounded-xl"
					>
						<div class="px-4 py-3 border-b border-ink-100 flex items-center gap-2">
							<svg
								class="w-4 h-4 text-ink-500"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								v-html="getWorkspaceIconPath('paperclip')"
							/>
							<h2 class="text-sm font-semibold text-ink-900">
								{{ __("Recent site receipts") }}
							</h2>
							<RouterLink
								to="/procurement/receipts"
								class="ms-auto text-xs text-brand-700 hover:underline"
								>{{ __("View all") }} <span class="bidi-arrow">→</span></RouterLink
							>
						</div>
						<ul v-if="kpis.recent_receipts.length" class="divide-y divide-ink-100">
							<li
								v-for="grn in kpis.recent_receipts"
								:key="grn.name"
								class="px-4 py-3 flex items-center gap-3"
							>
								<div class="flex-1 min-w-0">
									<div
										class="text-sm font-medium flex items-center gap-1.5 min-w-0"
									>
										<span class="text-ink-900 truncate">
											{{ grn.items[0]?.item || "—" }}
											<span class="text-ink-500 font-normal">·</span>
											<span class="text-ink-500 font-normal tabular-nums"
												>{{ grn.items[0]?.qty }}
												{{ grn.items[0]?.uom }}</span
											>
										</span>
										<span
											v-if="grn.item_count > 1"
											class="flex-shrink-0 text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-ink-100 text-ink-700 whitespace-nowrap"
											>+{{ grn.item_count - 1 }} {{ __("more") }}</span
										>
									</div>
									<div class="text-[11px] text-ink-500 mt-0.5 truncate">
										{{ projectName(grn.project) }} · {{ grn.supplier }} ·
										{{ fmtDate(grn.posting_date) }} · {{ grn.name }}
									</div>
								</div>
								<span
									:class="[
										'text-[10px] px-2 py-0.5 rounded-full font-medium flex-shrink-0',
										grnTone(grn.status),
									]"
									>{{ grn.status }}</span
								>
							</li>
						</ul>
						<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
							{{ __("No goods receipts recorded yet.") }}
						</div>
					</div>
				</div>
			</template>
		</div>
	</div>
</template>
