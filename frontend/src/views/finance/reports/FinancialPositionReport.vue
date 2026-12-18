<script setup>
// Financial Position — two columns (what we have / what we owe) + an emphasised
// net position. Matches the prototype layout (full-width, the whole-company
// subtext, coloured net panel); figures come live from the real ledger via
// getFinancialPosition().
import { computed, ref, onMounted } from "vue";

import DeskPage from "@/components/desk/DeskPage.vue";
import { getFinancialPosition } from "@/data/financeReportApi";
import { fmtINR, currencySymbol } from "@/utils/format";
import { __ } from "@/utils/translate";

const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Financial Position") },
];

const fp = ref({ have: {}, owe: {}, net: 0 });
const loading = ref(true);
const error = ref("");

onMounted(async () => {
	try {
		fp.value = await getFinancialPosition();
	} catch (e) {
		error.value = e.message || __("Failed to load.");
	} finally {
		loading.value = false;
	}
});

// The Director, the Accountant and the admins get the whole company; anyone else who may open the
// report (the PM) gets their own projects only, without the company's own money (bank, cash, petty
// cash, advances), which belongs to no project (backend: finance_report.financial_position).
const projectsOnly = computed(() => fp.value.scope === "projects");
const haveRows = computed(() =>
	[
		{ label: __("Bank balance"), value: fp.value.have.bank, company: true },
		{ label: __("Cash in hand"), value: fp.value.have.cash, company: true },
		{ label: __("Customers owe us"), value: fp.value.have.customersOwe },
		{ label: __("Petty cash with holders"), value: fp.value.have.pettyCashOut, company: true },
		{
			label: __("Advances paid to suppliers"),
			value: fp.value.have.advancesPaid,
			company: true,
		},
	].filter((r) => !(projectsOnly.value && r.company))
);
const oweRows = computed(() =>
	[
		{ label: __("Suppliers"), value: fp.value.owe.suppliers },
		{ label: __("Subcontractors"), value: fp.value.owe.subcontractors },
		{ label: __("Retention held"), value: fp.value.owe.retention },
		{
			label: __("Advances received from customers"),
			value: fp.value.owe.advancesReceived,
			company: true,
		},
		{ label: __("To reimburse (own-pocket)"), value: fp.value.owe.toReimburse, company: true },
	].filter((r) => !(projectsOnly.value && r.company))
);
const totalHave = computed(() => haveRows.value.reduce((s, r) => s + (Number(r.value) || 0), 0));
const totalOwe = computed(() => oweRows.value.reduce((s, r) => s + (Number(r.value) || 0), 0));
const net = computed(() => totalHave.value - totalOwe.value);
</script>

<template>
	<DeskPage :title="__('Financial Position')" :breadcrumbs="breadcrumbs" printable>
		<div v-if="loading" class="text-sm text-ink-500 italic py-10 text-center">
			{{ __("Loading…") }}
		</div>
		<div v-else-if="error" class="text-sm text-danger-600 py-10 text-center">{{ error }}</div>
		<div v-else class="space-y-4">
			<!-- Financial Position is a live whole-company snapshot with no project or
			     date dimension, so it deliberately carries no filter row. -->
			<p v-if="projectsOnly" class="text-[11px] text-ink-500 mb-3 print:hidden">
				{{
					__(
						"Your projects only, as they stand right now. Bank, cash and advances are company-wide and not shown."
					)
				}}
			</p>
			<p v-else class="text-[11px] text-ink-500 mb-3 print:hidden">
				{{
					__(
						"Whole company, as it stands right now — this one has no period or project filter."
					)
				}}
			</p>
			<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<!-- Have -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div class="px-4 py-2.5 bg-success-50 border-b border-success-100">
						<h3
							class="text-xs uppercase tracking-wider font-semibold text-success-700"
						>
							{{ __("What we have") }}
						</h3>
					</div>
					<div class="divide-y divide-ink-100">
						<div
							v-for="r in haveRows"
							:key="r.label"
							class="px-4 py-2.5 flex items-center justify-between text-sm"
						>
							<span class="text-ink-600">{{ r.label }}</span>
							<span class="tabular-nums text-ink-900">{{ fmtINR(r.value) }}</span>
						</div>
					</div>
					<div
						class="px-4 py-2.5 bg-ink-50 border-t border-ink-200 flex items-center justify-between text-sm font-semibold"
					>
						<span class="text-ink-700">{{ __("Total assets") }}</span>
						<span class="tabular-nums text-ink-900">{{ fmtINR(totalHave) }}</span>
					</div>
				</section>

				<!-- Owe -->
				<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
					<div class="px-4 py-2.5 bg-danger-50 border-b border-danger-100">
						<h3 class="text-xs uppercase tracking-wider font-semibold text-danger-700">
							{{ __("What we owe") }}
						</h3>
					</div>
					<div class="divide-y divide-ink-100">
						<div
							v-for="r in oweRows"
							:key="r.label"
							class="px-4 py-2.5 flex items-center justify-between text-sm"
						>
							<span class="text-ink-600">{{ r.label }}</span>
							<span class="tabular-nums text-ink-900">{{ fmtINR(r.value) }}</span>
						</div>
					</div>
					<div
						class="px-4 py-2.5 bg-ink-50 border-t border-ink-200 flex items-center justify-between text-sm font-semibold"
					>
						<span class="text-ink-700">{{ __("Total liabilities") }}</span>
						<span class="tabular-nums text-ink-900">{{ fmtINR(totalOwe) }}</span>
					</div>
				</section>
			</div>

			<!-- Net -->
			<section
				class="rounded-lg px-5 py-4 flex items-center justify-between"
				:class="
					net >= 0
						? 'bg-brand-50 border border-brand-200'
						: 'bg-danger-50 border border-danger-200'
				"
			>
				<div>
					<div
						class="text-[11px] uppercase tracking-wider font-medium"
						:class="net >= 0 ? 'text-brand-700' : 'text-danger-700'"
					>
						{{ __("Net position") }}
					</div>
					<div class="text-[11px] text-ink-500">{{ __("Assets − liabilities") }}</div>
				</div>
				<div class="text-2xl font-semibold tabular-nums text-ink-900">
					{{ fmtINR(net) }}
				</div>
			</section>

			<p v-if="!projectsOnly" class="text-[11px] text-ink-400 print:hidden">
				{{
					__(
						"Supplier/customer advances and own-pocket reimbursements aren't broken out yet — shown as {0}0 until modelled.",
						[currencySymbol()]
					)
				}}
			</p>
		</div>
	</DeskPage>
</template>
