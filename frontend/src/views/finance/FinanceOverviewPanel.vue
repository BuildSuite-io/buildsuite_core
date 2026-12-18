<script setup>
// Project Finance › Financial Overview. Mirrors the prototype's richer overview:
// a clickable KPI strip (cash & bank · receivables · payables · retention · net
// position), cash/bank accounts, a "needs attention" action queue, quick actions,
// receivable/payable chase-lists and the latest money movements.
//
// The KPI totals, the Accounts section and both chase-lists are LIVE and company-scoped —
// they come from finance_report (financial_position + receivables_and_payables) and
// finance_account.list_finance_accounts for the active company. "Recent transactions" are
// the live submitted Payment Entries from finance_payment.list_payments.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { listFinancePayments } from "@/data/financePaymentApi";
import { useDocTypeList } from "@/composables/useDocTypeList";
import DeskPage from "@/components/desk/DeskPage.vue";
import { getFinancialPosition, getReceivablesPayables } from "@/data/financeReportApi";
import { listFinanceAccounts } from "@/data/financeAccountApi";
import { pettyCashCanDisburse } from "@/data/pettyCashApi";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate, fmtINR, fmtCompactINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();
const { canCreate } = usePermissions();
const activeCompany = useActiveCompany();
const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Overview") },
];

function go(section) {
	router.push(`/project-finance/${section}`);
}

// ---- Live, company-scoped finance data ----
const fp = ref({ have: {}, owe: {}, net: 0 });
const rp = ref({ receivables: [], payables: [] });
const financeAccounts = ref([]);
const recentMovements = ref([]);

async function loadFinance() {
	const company = activeCompany.value;
	try {
		const [pos, recvPay, accts, payments] = await Promise.all([
			getFinancialPosition(company),
			getReceivablesPayables(company),
			listFinanceAccounts(company),
			listFinancePayments(company),
		]);
		fp.value = pos || { have: {}, owe: {}, net: 0 };
		rp.value = recvPay || { receivables: [], payables: [] };
		financeAccounts.value = accts || [];
		recentMovements.value = (payments || []).slice(0, 5);
	} catch {
		/* keep whatever we last had; the panel degrades to zeros rather than mock */
	}
}
watch(activeCompany, loadFinance, { immediate: true });

// ---- Live draft counts for "Needs attention" (replacing the finance mock) ----
// Expenses awaiting submit = Draft (docstatus 0) Expense Entries; permission- + company-scoped
// like every other list, so a user sees exactly the queue they can act on.
const expenseDraftsRes = useDocTypeList("Expense Entry", {
	fields: ["name"],
	filters: [["docstatus", "=", 0]],
	pageLength: 0,
	cache: "buildsuite-finance-overview-expense-drafts",
});
const invoiceDraftsRes = useDocTypeList("Sales Invoice", {
	fields: ["name"],
	filters: [["docstatus", "=", 0]],
	pageLength: 0,
	cache: "buildsuite-finance-overview-invoice-drafts",
});
const expensesAwaitingSubmit = computed(() => (expenseDraftsRes.data || []).length);
// Petty cash requests waiting to be paid out: the Petty Cash "To Disburse" queue (status
// Requested). Only a user who can disburse acts on it, so only they get the alert.
const pettyToDisburseRes = useDocTypeList("Petty Cash Request", {
	fields: ["name"],
	filters: [["status", "=", "Requested"]],
	pageLength: 0,
	cache: "buildsuite-finance-overview-petty-to-disburse",
});
const canDisbursePetty = ref(false);
pettyCashCanDisburse()
	.then((r) => (canDisbursePetty.value = !!r?.can_disburse))
	.catch(() => (canDisbursePetty.value = false));
const pettyToDisburse = computed(() =>
	canDisbursePetty.value ? (pettyToDisburseRes.data || []).length : 0
);

// ---- KPIs (live) ----
const accounts = computed(() => financeAccounts.value);
const cashBankAccounts = computed(() => accounts.value.filter((a) => a.type !== "Petty Cash"));
// Petty cash out — the imprest float currently held (sum of the Petty Cash account balances).
const pettyCashAccounts = computed(() => accounts.value.filter((a) => a.type === "Petty Cash"));
const pettyCashOut = computed(() =>
	pettyCashAccounts.value.reduce((s, a) => s + (Number(a.current_balance) || 0), 0)
);
const totalCashBank = computed(
	() => (Number(fp.value.have?.bank) || 0) + (Number(fp.value.have?.cash) || 0)
);
const receivable = computed(() => Number(fp.value.have?.customersOwe) || 0);
const overdueCount = computed(
	() => rp.value.receivables.filter((r) => (r.days_overdue || 0) > 0).length
);
const payable = computed(
	() => (Number(fp.value.owe?.suppliers) || 0) + (Number(fp.value.owe?.subcontractors) || 0)
);
const retention = computed(() => Number(fp.value.owe?.retention) || 0);
// Net matches the Financial Position report exactly (assets − liabilities, incl. petty/advances),
// which is where the KPI links, rather than a looser cash+receivable−payable estimate.
const netPosition = computed(() => Number(fp.value.net) || 0);

// ---- Needs attention (live; each row jumps to its queue) ----
const draftInvoices = computed(() => (invoiceDraftsRes.data || []).length);
const attention = computed(() => {
	const out = [];
	const ex = expensesAwaitingSubmit.value;
	if (ex > 0)
		out.push({
			text:
				ex === 1
					? __("{0} expense awaiting submit", [ex])
					: __("{0} expenses awaiting submit", [ex]),
			// Deep-link to the expenses "To Submit" queue, not just the panel.
			to: "/project-finance/expenses?tab=queue",
			tone: "warning",
		});
	if (pettyToDisburse.value > 0)
		out.push({
			text:
				pettyToDisburse.value === 1
					? __("{0} petty cash request to disburse", [pettyToDisburse.value])
					: __("{0} petty cash requests to disburse", [pettyToDisburse.value]),
			// Opens Petty Cash on its "To Disburse" queue.
			to: "/project-finance/petty-cash?tab=disburse",
			tone: "warning",
		});
	if (draftInvoices.value > 0)
		out.push({
			text:
				draftInvoices.value === 1
					? __("{0} draft invoice not yet posted", [draftInvoices.value])
					: __("{0} draft invoices not yet posted", [draftInvoices.value]),
			// Opens Invoices filtered to drafts.
			to: "/project-finance/invoices?status=Draft",
			tone: "info",
		});
	if (overdueCount.value > 0)
		out.push({
			text:
				overdueCount.value === 1
					? __("{0} invoice overdue — chase receivables", [overdueCount.value])
					: __("{0} invoices overdue — chase receivables", [overdueCount.value]),
			// Opens Invoices filtered to the overdue ones (the same rule as this count).
			to: "/project-finance/invoices?status=Overdue",
			tone: "danger",
		});
	return out;
});

// ---- Chase lists (live, company-scoped) ----
const topOverdue = computed(() =>
	rp.value.receivables
		.filter((r) => (r.days_overdue || 0) > 0)
		.sort((a, b) => b.days_overdue - a.days_overdue)
		.slice(0, 4)
		.map((r) => ({ id: r.id, party: r.party, amount: r.outstanding, days: r.days_overdue }))
);
const topPayables = computed(() =>
	[...rp.value.payables]
		.filter((p) => (p.outstanding || 0) > 0.01)
		.sort((a, b) => (a.due || "").localeCompare(b.due || ""))
		.slice(0, 4)
);

// Recent transactions: the top 5 live payments, loaded in loadFinance().

const quickActions = [
	{
		key: "new-expense",
		section: "expenses",
		icon: "receipt",
		label: __("New Expense"),
		caps: ["expense"],
	},
	{
		key: "req-petty",
		section: "petty-cash",
		icon: "hand-coins",
		label: __("Request Petty Cash"),
		caps: ["pettyCash"],
	},
	{
		key: "new-invoice",
		section: "invoices",
		icon: "file-text",
		label: __("New Invoice"),
		caps: ["salesInvoice"],
	},
	{
		key: "new-bill",
		section: "bills",
		icon: "banknote",
		label: __("New Bill"),
		caps: ["supplierBill", "subcontractorBill"],
	},
];
// Only surface a quick action the persona can actually act on (its create capability).
const visibleQuickActions = computed(() =>
	quickActions.filter((qa) => qa.caps.some((c) => canCreate(c)))
);

const toneDot = {
	danger: "bg-danger-500",
	warning: "bg-warning-500",
	info: "bg-info-500",
};
</script>

<template>
	<DeskPage :title="__('Finance Overview')" :breadcrumbs="breadcrumbs">
		<div class="space-y-5">
			<!-- ===== KPI strip ===== -->
			<div class="grid grid-cols-2 md:grid-cols-5 gap-2">
				<button
					type="button"
					class="bg-white border border-ink-200 hover:border-brand-400 px-3 py-2.5 rounded-lg text-start transition-colors"
					@click="go('payments')"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Cash & bank") }}
					</div>
					<div class="text-lg font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtCompactINR(totalCashBank) }}
					</div>
					<div class="text-[10px] text-ink-500">
						{{
							cashBankAccounts.length === 1
								? __("{0} account", [cashBankAccounts.length])
								: __("{0} accounts", [cashBankAccounts.length])
						}}
					</div>
				</button>
				<button
					type="button"
					class="bg-white border border-ink-200 hover:border-brand-400 px-3 py-2.5 rounded-lg text-start transition-colors"
					@click="go('invoices')"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Receivables") }}
					</div>
					<div class="text-lg font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtCompactINR(receivable) }}
					</div>
					<div
						class="text-[10px]"
						:class="overdueCount > 0 ? 'text-danger-700 font-medium' : 'text-ink-500'"
					>
						{{
							overdueCount > 0
								? __("{0} overdue", [overdueCount])
								: __("none overdue")
						}}
					</div>
				</button>
				<button
					type="button"
					class="bg-white border border-ink-200 hover:border-brand-400 px-3 py-2.5 rounded-lg text-start transition-colors"
					@click="go('bills')"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Payables") }}
					</div>
					<div class="text-lg font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtCompactINR(payable) }}
					</div>
					<div class="text-[10px] text-ink-500">
						{{ __("retention") }} {{ fmtCompactINR(retention) }}
					</div>
				</button>
				<button
					type="button"
					class="bg-white border border-ink-200 hover:border-brand-400 px-3 py-2.5 rounded-lg text-start transition-colors"
					@click="go('petty-cash')"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Petty cash out") }}
					</div>
					<div class="text-lg font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtCompactINR(pettyCashOut) }}
					</div>
					<div class="text-[10px] text-ink-500">
						{{
							pettyCashAccounts.length === 1
								? __("{0} float", [pettyCashAccounts.length])
								: __("{0} floats", [pettyCashAccounts.length])
						}}
					</div>
				</button>
				<button
					type="button"
					class="px-3 py-2.5 rounded-lg text-start transition-colors border"
					:class="
						netPosition >= 0
							? 'bg-brand-50 border-brand-200 hover:border-brand-400'
							: 'bg-danger-50 border-danger-200 hover:border-danger-400'
					"
					@click="router.push('/project-finance/report/position')"
				>
					<div
						class="text-[10px] uppercase tracking-wider font-medium"
						:class="netPosition >= 0 ? 'text-brand-700' : 'text-danger-700'"
					>
						{{ __("Net position") }}
					</div>
					<div class="text-lg font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtCompactINR(netPosition) }}
					</div>
					<div class="text-[10px] text-ink-500">{{ __("have − owe · report →") }}</div>
				</button>
			</div>

			<!-- ===== Accounts + Needs attention + Quick actions ===== -->
			<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
				<!-- Cash & Bank accounts -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div
						class="px-4 py-2.5 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center justify-between"
					>
						<h3
							class="text-xs uppercase tracking-wider font-semibold text-ink-700 flex items-center gap-1.5"
						>
							<svg
								class="w-3.5 h-3.5 text-ink-400"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								v-html="getWorkspaceIconPath('wallet')"
							/>
							{{ __("Accounts") }}
						</h3>
						<RouterLink
							to="/settings/finance-accounts"
							class="text-[11px] text-brand-700 hover:underline"
							>{{ __("Manage") }}</RouterLink
						>
					</div>
					<div class="divide-y divide-ink-100">
						<div
							v-for="acc in accounts"
							:key="acc.id"
							class="px-4 py-2.5 flex items-center justify-between"
						>
							<div class="flex items-center gap-2.5 min-w-0">
								<div
									class="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
									:class="
										acc.type === 'Bank'
											? 'bg-info-50 text-info-700'
											: 'bg-success-50 text-success-700'
									"
								>
									<svg
										class="w-4 h-4"
										viewBox="0 0 24 24"
										fill="none"
										stroke="currentColor"
										stroke-width="1.75"
										stroke-linecap="round"
										stroke-linejoin="round"
										v-html="
											getWorkspaceIconPath(
												acc.type === 'Bank' ? 'building-2' : 'hand-coins'
											)
										"
									/>
								</div>
								<div class="min-w-0">
									<div class="text-xs text-ink-900 font-medium truncate">
										{{ acc.name }}
									</div>
									<div class="text-[10px] text-ink-500">{{ __(acc.type) }}</div>
								</div>
							</div>
							<div class="text-sm font-semibold text-ink-900 tabular-nums">
								{{ fmtINR(acc.current_balance) }}
							</div>
						</div>
						<div
							v-if="!accounts.length"
							class="px-4 py-8 text-center text-xs text-ink-400 italic"
						>
							{{ __("No accounts defined.") }}
						</div>
					</div>
				</section>

				<!-- Needs attention -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div
						class="px-4 py-2.5 bg-ink-50 border-b border-ink-200 flex items-center justify-between"
					>
						<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
							{{ __("Needs attention") }}
						</h3>
					</div>
					<div v-if="attention.length" class="divide-y divide-ink-100">
						<button
							v-for="(a, i) in attention"
							:key="i"
							type="button"
							class="w-full text-start px-4 py-2.5 flex items-center gap-2 hover:bg-brand-50/40 transition-colors"
							@click="a.to ? router.push(a.to) : go(a.section)"
						>
							<span
								class="w-1.5 h-1.5 rounded-full flex-shrink-0"
								:class="toneDot[a.tone]"
							></span>
							<span class="text-xs text-ink-800 flex-1">{{ a.text }}</span>
							<span class="bidi-arrow text-ink-400 text-xs">→</span>
						</button>
					</div>
					<div
						v-else
						class="px-4 py-8 text-center text-xs text-success-700 flex items-center justify-center gap-1.5"
					>
						<svg
							class="w-3.5 h-3.5"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="1.75"
							stroke-linecap="round"
							stroke-linejoin="round"
							v-html="getWorkspaceIconPath('check-circle')"
						/>
						{{ __("All clear — nothing pending.") }}
					</div>
				</section>

				<!-- Quick actions -->
				<section
					v-if="visibleQuickActions.length"
					class="bg-white border border-ink-200 rounded-lg overflow-hidden"
				>
					<div class="px-4 py-2.5 bg-ink-50 border-b border-ink-200">
						<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
							{{ __("Quick actions") }}
						</h3>
					</div>
					<div class="p-3 grid grid-cols-2 gap-2">
						<button
							v-for="qa in visibleQuickActions"
							:key="qa.key"
							type="button"
							class="border border-ink-200 hover:border-brand-400 hover:shadow-sm p-2.5 rounded-lg text-start transition-all group flex items-center gap-2"
							@click="go(qa.section)"
						>
							<div
								class="w-8 h-8 rounded-lg bg-ink-50 text-ink-600 group-hover:bg-brand-50 group-hover:text-brand-700 flex items-center justify-center flex-shrink-0 transition-colors"
							>
								<svg
									class="w-4 h-4"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="1.75"
									stroke-linecap="round"
									stroke-linejoin="round"
									v-html="getWorkspaceIconPath(qa.icon)"
								/>
							</div>
							<span class="text-xs font-medium text-ink-900 leading-tight">{{
								qa.label
							}}</span>
						</button>
					</div>
				</section>
			</div>

			<!-- ===== Chase lists ===== -->
			<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
				<!-- Overdue receivables -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div
						class="px-4 py-2.5 bg-ink-50 border-b border-ink-200 flex items-center justify-between"
					>
						<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
							{{ __("Overdue receivables") }}
						</h3>
						<button
							type="button"
							class="text-[11px] text-brand-700 hover:underline"
							@click="go('invoices')"
						>
							{{ __("All invoices →") }}
						</button>
					</div>
					<div v-if="topOverdue.length" class="divide-y divide-ink-100">
						<div
							v-for="r in topOverdue"
							:key="r.id"
							class="px-4 py-2.5 flex items-center justify-between gap-2"
						>
							<div class="min-w-0">
								<div class="text-xs text-ink-900 font-medium truncate">
									{{ r.party }}
								</div>
								<div class="text-[10px] text-ink-400 font-mono">{{ r.id }}</div>
							</div>
							<div class="text-end flex-shrink-0">
								<div class="text-xs font-semibold text-ink-900 tabular-nums">
									{{ fmtINR(r.amount) }}
								</div>
								<div class="text-[10px] text-danger-700 font-medium">
									{{ __("{0}d overdue", [r.days]) }}
								</div>
							</div>
						</div>
					</div>
					<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
						{{ __("Nothing overdue.") }}
					</div>
				</section>

				<!-- Payables due -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div
						class="px-4 py-2.5 bg-ink-50 border-b border-ink-200 flex items-center justify-between"
					>
						<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
							{{ __("Payables due") }}
						</h3>
						<button
							type="button"
							class="text-[11px] text-brand-700 hover:underline"
							@click="go('bills')"
						>
							{{ __("All bills →") }}
						</button>
					</div>
					<div v-if="topPayables.length" class="divide-y divide-ink-100">
						<div
							v-for="p in topPayables"
							:key="p.kind + p.id"
							class="px-4 py-2.5 flex items-center justify-between gap-2"
						>
							<div class="min-w-0">
								<div class="flex items-center gap-1.5">
									<div class="text-xs text-ink-900 font-medium truncate">
										{{ p.party }}
									</div>
									<span
										v-if="p.kind === 'subcontractor'"
										class="text-[9px] px-1.5 py-0.5 bg-info-50 text-info-700 rounded-full uppercase tracking-wider flex-shrink-0"
										>{{ __("Sub") }}</span
									>
								</div>
								<div class="text-[10px] text-ink-400">
									{{ __("due") }} {{ fmtDate(p.due) }}
								</div>
							</div>
							<div
								class="text-xs font-semibold text-ink-900 tabular-nums flex-shrink-0"
							>
								{{ fmtINR(p.outstanding) }}
							</div>
						</div>
					</div>
					<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
						{{ __("Nothing payable.") }}
					</div>
				</section>
			</div>

			<!-- ===== Recent movements ===== -->
			<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
				<div
					class="px-4 py-2.5 bg-ink-50 border-b border-ink-200 flex items-center justify-between"
				>
					<h3
						class="text-xs uppercase tracking-wider font-semibold text-ink-700 flex items-center gap-2"
					>
						{{ __("Recent transactions") }}
					</h3>
					<button
						type="button"
						class="text-[11px] text-brand-700 hover:underline"
						@click="go('payments')"
					>
						{{ __("All payments →") }}
					</button>
				</div>
				<div v-if="recentMovements.length" class="divide-y divide-ink-100">
					<div
						v-for="m in recentMovements"
						:key="m.name"
						class="px-4 py-2.5 flex items-center gap-3"
					>
						<span
							class="text-[10px] px-1.5 py-0.5 rounded-full whitespace-nowrap flex-shrink-0"
							:class="
								m.dir === 'in'
									? 'bg-success-50 text-success-700'
									: 'bg-warning-50 text-warning-700'
							"
							>{{ __(m.type) }}</span
						>
						<span class="text-xs text-ink-900 flex-1 truncate">{{ m.party }}</span>
						<span class="text-[10px] text-ink-400 flex-shrink-0">{{
							fmtDate(m.date)
						}}</span>
						<span
							class="text-xs font-semibold tabular-nums w-24 text-end flex-shrink-0"
							:class="m.dir === 'in' ? 'text-success-700' : 'text-danger-700'"
							>{{ m.dir === "in" ? "+" : "−" }}{{ fmtINR(m.amount) }}</span
						>
					</div>
				</div>
				<div v-else class="px-4 py-8 text-center text-xs text-ink-400 italic">
					{{ __("No transactions yet.") }}
				</div>
			</section>
		</div>
	</DeskPage>
</template>
