<script setup>
// Project Finance workspace landing — standard workspace pattern (like Site
// Execution / Subcontract): a prominent Overview CTA + grouped WorkspaceShortcut
// tiles that open each function in its own page. Role-gated via the session roles
// (site roles see only Petty Cash + Expenses), mirroring the prototype's
// store.visibleFinanceTabs. Every section is client-side dummy data except Petty
// Cash, which is live. The Cash & bank figure on the Overview CTA is live and
// company-scoped (finance_report.financial_position), not the finance mock.
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { useSessionStore } from "@/stores/session";
import { getFinancialPosition } from "@/data/financeReportApi";
import { useActiveCompany } from "@/composables/useActiveCompany";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import WorkspaceRecordsSection from "@/components/workspaces/WorkspaceRecordsSection.vue";
import WorkspaceReportsSection from "@/components/workspaces/WorkspaceReportsSection.vue";
import WorkspaceShortcutsSection from "@/components/workspaces/WorkspaceShortcutsSection.vue";
import WorkspaceSlot from "@/components/workspaces/WorkspaceSlot.vue";
import { fmtINR, LATN_DATE } from "@/utils/format";
import { __, currentLang } from "@/utils/translate";

const session = useSessionStore();
const activeCompany = useActiveCompany();

const today = new Date().toLocaleDateString(currentLang(), {
	...LATN_DATE,
	weekday: "long",
	month: "short",
	day: "numeric",
});

// The record tiles (Petty Cash, Expenses, Invoices, Bills, Payments, Customers, Suppliers) are the
// workspace's shortcut records, shown as its "Records" group. The server returns only the ones
// the user may read (the DocType behind each route), as every other workspace does. Per the
// prototype's Site Execution rule (S50), they render WITHOUT a description.
const shortcutCount = ref(null); // null until the shortcuts have loaded
// The Financial Overview (company-wide cash & bank, receivables, payables) is for the Director,
// the Accountant and the admins (backend: finance_report.reads_finance_overview). Everyone else
// still gets their permitted tiles, but not the company-wide money.
const showOverview = computed(() => session.access?.financeOverview === true);

// The Reports group follows the per-report backend permission (report_access anchors →
// session.access.reportRoutes), NOT the coarse ledger-finance caps: a persona granted an
// individual report (e.g. HR Manager on Profit & Loss) must see it even without invoice /
// bill / payment access. Any permitted Project Finance report route enables the group; the
// section itself renders only the tiles the backend returns.
const hasReports = computed(() =>
	(session.access?.reportRoutes || []).some((r) => r.startsWith("/project-finance/report/"))
);

// Cash & bank on the Overview CTA — live GL balances for the active company (bank + cash),
// the same source the Financial Position report uses. Fetched only when the tile is shown,
// and re-fetched when the working company changes.
const cashBank = ref(0);
async function loadCashBank() {
	if (!showOverview.value) return;
	try {
		const fp = await getFinancialPosition(activeCompany.value);
		cashBank.value = (Number(fp?.have?.bank) || 0) + (Number(fp?.have?.cash) || 0);
	} catch {
		cashBank.value = 0;
	}
}
watch([activeCompany, showOverview], loadCashBank, { immediate: true });
// A persona with only a permitted report (no transaction / master tiles, no ledger overview)
// still has access to the workspace — its Reports group.
const noAccess = computed(
	() => shortcutCount.value === 0 && !showOverview.value && !hasReports.value
);
</script>

<template>
	<div class="bg-white min-h-full">
		<div class="max-w-6xl mx-auto px-6 py-8">
			<!-- Title strip -->
			<div class="mb-5">
				<div class="text-xs text-ink-500 mb-1">{{ today }}</div>
				<h1 class="text-2xl font-semibold text-ink-900">{{ __("Project Finance") }}</h1>
			</div>

			<!-- Extension SDK slots: workspaces.top, workspace.project-finance.top -->
			<WorkspaceSlot workspace="project-finance" position="top" />

			<div
				v-if="noAccess"
				class="bg-warning-50 border border-warning-200 rounded-lg px-4 py-6 text-sm text-warning-700"
			>
				{{ __("You don't have access to Project Finance.") }}
			</div>

			<template v-if="!noAccess">
				<!-- Overview CTA -->
				<RouterLink
					v-if="showOverview"
					to="/project-finance/overview"
					class="mb-6 block bg-brand-50 border border-brand-200 hover:border-brand-400 hover:shadow-sm p-4 transition-all group rounded-lg"
				>
					<div class="flex items-center gap-4">
						<div
							class="w-11 h-11 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0"
						>
							<svg
								class="w-[22px] h-[22px]"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="1.75"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
								v-html="getWorkspaceIconPath('wallet')"
							/>
						</div>
						<div class="flex-1 min-w-0">
							<div
								class="text-base font-semibold text-ink-900 group-hover:text-brand-700 transition-colors"
							>
								{{ __("Financial Overview") }}
							</div>
							<div class="text-xs text-ink-600 mt-0.5">
								{{ __("Cash & bank balances, quick actions and alerts.") }}
							</div>
						</div>
						<div class="text-end me-2">
							<div
								class="text-[10px] uppercase tracking-wider text-ink-500 font-medium"
							>
								{{ __("Cash & bank") }}
							</div>
							<div
								class="text-lg font-semibold text-ink-900 tabular-nums leading-none"
							>
								{{ fmtINR(cashBank) }}
							</div>
						</div>
						<div
							class="text-brand-400 group-hover:text-brand-600 transition-colors text-xl"
						>
							<span class="bidi-arrow">→</span>
						</div>
					</div>
				</RouterLink>

				<!-- Records — the transaction and master shortcuts, then admin-curated DocTypes -->
				<WorkspaceShortcutsSection
					workspace="project-finance"
					:heading="__('Records')"
					:skeleton-count="4"
					class="mb-8"
					@loaded="(tiles) => (shortcutCount = tiles.length)"
				/>
				<WorkspaceRecordsSection workspace="project-finance" />

				<!-- Reports — per-report backend permission, not the ledger caps; shared section
				     owns fetch + skeleton and renders only the tiles the backend returns -->
				<WorkspaceReportsSection
					workspace="project-finance"
					:enabled="hasReports"
					spacing="mb-4"
				/>
			</template>

			<WorkspaceSlot workspace="project-finance" position="bottom" />
		</div>
	</div>
</template>
