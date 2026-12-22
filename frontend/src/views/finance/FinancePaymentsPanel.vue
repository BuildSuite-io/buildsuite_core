<script setup>
// S229 — Project Finance › Payments. Unified register of party payments
// (invoice receipts, customer/supplier/subcontractor advances, bill payments,
// subcontractor payment entries) with a Cancel action per row. Petty-cash
// disbursements are NOT payments (internal float transfer); they're managed
// under Petty Cash. Backed by real ERPNext Payment Entries
// (buildsuite_core.api.finance_payment.*).
// ERPNext discipline: posted transactions are CANCELLED (reversed), never
// edited — cancel the wrong entry and record a fresh one. Because all balances
// are derived, cancelling recomputes accounts / outstandings / floats cleanly.
import { ref, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useDataStore } from "@/stores";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskPaginationFooter from "@/components/desk/DeskPaginationFooter.vue";
import DeskListCount from "@/components/desk/DeskListCount.vue";
import PaymentFilterBar from "@/components/finance/PaymentFilterBar.vue";
import PaymentPreviewModal from "@/components/finance/PaymentPreviewModal.vue";
import PaymentReviewPanel from "@/views/finance/PaymentReviewPanel.vue";
import { usePagination } from "@/composables/usePagination";
import { usePaymentFilters } from "@/composables/usePaymentFilters";
import { fmtINR, fmtDate } from "@/utils/format";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import {
	listFinancePayments,
	listPaymentReview,
	cancelFinancePayment,
} from "@/data/financePaymentApi";
import { __ } from "@/utils/translate";

const store = useDataStore();
const confirmDialog = useConfirm();

// Per M3, the Accountant cancels payments alongside the admin tier — mirror the
// Payment Entry cancel permission the backend enforces (cancel_payment →
// check_permission("cancel")), so the UI doesn't hide an action the user is allowed.
const canManage = computed(() => store.isAdmin || store.hasRole("BuildSuite Accountant"));

const movements = ref([]);
// The payment approval flow (utils.payment_review): off → { active: false } and no In review tab.
const review = ref({ active: false, approvers: [], rows: [] });
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		const [posted, waiting] = await Promise.all([listFinancePayments(), listPaymentReview()]);
		movements.value = posted;
		review.value = waiting;
	} catch (err) {
		showToast(err.message || __("Failed to load payments"), "error");
	} finally {
		loading.value = false;
	}
}
onMounted(load);

// ---- two tabs: posted payments, and those in review --------------------------------------------
// The tab is in the address (?tab=review), so a link opens it directly. In review shows only while
// the flow is on.
const route = useRoute();
const router = useRouter();
const inReviewCount = computed(
	() => review.value.rows.filter((r) => r.status === "In Review").length
);
const TABS = computed(() => [
	{ key: "payments", label: __("Payments"), count: movements.value.length },
	...(review.value.active
		? [{ key: "review", label: __("In review"), count: inReviewCount.value }]
		: []),
]);
const tab = computed(() =>
	route.query.tab === "review" && review.value.active ? "review" : "payments"
);
function showTab(key) {
	router.replace({ query: { ...route.query, tab: key === "review" ? "review" : undefined } });
}

// ---- filters (shared with the In review tab) ----
const { f, filtered, totalIn, totalOut, hasFilters, clearFilters, accountOptions, partyOptions } =
	usePaymentFilters(movements);
// Page the filtered register (the In / Out totals above still cover every filtered row); a new
// filter starts again from page 1.
const pager = usePagination(filtered);
watch(
	() => ({ ...f }),
	() => (pager.page = 1)
);

// Click a payment to preview it.
const previewName = ref("");

const CANCEL_NOTE = {
	in: __("The invoice's outstanding goes back up (or the customer advance is removed)."),
	out: __("The bill's outstanding goes back up (or the advance paid is removed)."),
};
async function onCancel(m) {
	const ok = await confirmDialog({
		title: __("Cancel this {0}?", [__(m.type).toLowerCase()]),
		message: `${__("{0} of {1} — {2} ({3}).", [
			__(m.type),
			fmtINR(m.amount),
			m.party,
			fmtDate(m.date),
		])}\n\n${CANCEL_NOTE[m.dir]} ${__(
			"Record a fresh transaction if it was entered wrongly — posted entries are cancelled, not edited."
		)}`,
		confirmLabel: __("Cancel transaction"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await cancelFinancePayment(m.name);
		await load();
		showToast(__("Transaction cancelled."));
	} catch (err) {
		showToast(err.message || __("Cancel failed"), "error");
	}
}

const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Payments") },
];
</script>

<template>
	<DeskPage :title="__('Payments')" :breadcrumbs="breadcrumbs">
		<div class="space-y-4">
			<div
				v-if="TABS.length > 1"
				class="flex flex-wrap gap-x-1 border-b border-ink-200"
				role="tablist"
				data-payments-tabs
			>
				<button
					v-for="t in TABS"
					:key="t.key"
					type="button"
					role="tab"
					:aria-selected="tab === t.key ? 'true' : 'false'"
					class="px-3 py-2 text-sm whitespace-nowrap border-b-2 -mb-px"
					:class="
						tab === t.key
							? 'border-brand-600 text-brand-700 font-medium'
							: 'border-transparent text-ink-600 hover:text-ink-900'
					"
					:data-payments-tab="t.key"
					@click="showTab(t.key)"
				>
					{{ t.label }}
					<span
						class="text-[11px]"
						:class="
							t.key === 'review' && t.count ? 'text-warning-700' : 'text-ink-400'
						"
						>· {{ t.count }}</span
					>
				</button>
			</div>

			<PaymentReviewPanel v-if="tab === 'review'" :review="review" :reload="load" />
			<template v-else>
				<PaymentFilterBar
					:f="f"
					:account-options="accountOptions"
					:party-options="partyOptions"
					:has-filters="hasFilters"
					:total-in="totalIn"
					:total-out="totalOut"
					:count="filtered.length"
					transactions
					@clear="clearFilters"
				/>

				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<table v-if="filtered.length" class="w-full text-xs">
						<thead
							class="text-ink-500 uppercase tracking-wider text-[10px] border-b border-ink-200 bg-ink-50"
						>
							<tr>
								<th class="text-start px-4 py-2">{{ __("Date") }}</th>
								<th class="text-start px-4 py-2">{{ __("Type") }}</th>
								<th class="text-start px-4 py-2">{{ __("Party") }}</th>
								<th class="text-start px-4 py-2">{{ __("Account") }}</th>
								<th class="text-start px-4 py-2">{{ __("Ref") }}</th>
								<th class="text-end px-4 py-2">{{ __("In") }}</th>
								<th class="text-end px-4 py-2">{{ __("Out") }}</th>
								<th class="px-4 py-2"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="m in pager.pagedRows"
								:key="m.name"
								class="border-b border-ink-100 last:border-0 hover:bg-brand-50/30 cursor-pointer"
								:data-payment-row="m.name"
								:title="__('Preview this payment')"
								@click="previewName = m.name"
							>
								<td class="px-4 py-2.5 text-ink-500 whitespace-nowrap">
									{{ fmtDate(m.date) }}
								</td>
								<td class="px-4 py-2.5">
									<span
										class="text-[10px] px-1.5 py-0.5 rounded-full"
										:class="
											m.dir === 'in'
												? 'bg-success-50 text-success-700'
												: 'bg-warning-50 text-warning-700'
										"
										>{{ __(m.type) }}</span
									>
								</td>
								<td class="px-4 py-2.5 text-ink-900">{{ m.party }}</td>
								<td class="px-4 py-2.5 text-ink-500">{{ m.account || "—" }}</td>
								<td class="px-4 py-2.5 font-mono text-ink-400 text-[10px]">
									{{ m.ref || "—" }}
								</td>
								<td class="px-4 py-2.5 text-end tabular-nums text-success-700">
									{{ m.dir === "in" ? fmtINR(m.amount) : "" }}
								</td>
								<td class="px-4 py-2.5 text-end tabular-nums text-danger-700">
									{{ m.dir === "out" ? fmtINR(m.amount) : "" }}
								</td>
								<td class="px-4 py-2.5 text-end">
									<button
										v-if="canManage"
										type="button"
										class="text-[11px] text-danger-600 hover:underline"
										@click.stop="onCancel(m)"
									>
										{{ __("Cancel") }}
									</button>
								</td>
							</tr>
						</tbody>
					</table>
					<DeskPaginationFooter v-if="filtered.length" :pager="pager" />
					<div v-else class="px-4 py-12 text-center text-xs text-ink-400 italic">
						{{
							loading
								? __("Loading payments…")
								: hasFilters
								? __("No transactions match the filters.")
								: __("No transactions recorded yet.")
						}}
					</div>
				</section>
				<DeskListCount :pager="pager" />
				<p class="text-[11px] text-ink-400">
					{{
						__(
							"Posted transactions are cancelled, not edited — cancel the wrong entry and record a fresh one. All balances and outstandings recompute automatically."
						)
					}}
				</p>
				<PaymentPreviewModal :name="previewName" @close="previewName = ''" />
			</template>
		</div>
	</DeskPage>
</template>
