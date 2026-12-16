<script setup>
// Maps /project-finance/:section to its panel (petty-cash has its own explicit live route).
import { computed, defineAsyncComponent } from "vue";
import { useSessionStore } from "@/stores/session";
import { __ } from "@/utils/translate";

const props = defineProps({ section: String });

const panels = {
	overview: defineAsyncComponent(() => import("@/views/finance/FinanceOverviewPanel.vue")),
	expenses: defineAsyncComponent(() => import("@/views/finance/FinanceExpensesPanel.vue")),
	invoices: defineAsyncComponent(() => import("@/views/finance/FinanceInvoicesPanel.vue")),
	bills: defineAsyncComponent(() => import("@/views/finance/FinanceBillsPanel.vue")),
	payments: defineAsyncComponent(() => import("@/views/finance/FinancePaymentsPanel.vue")),
	customers: defineAsyncComponent(() => import("@/views/finance/FinanceCustomersPanel.vue")),
	suppliers: defineAsyncComponent(() => import("@/views/finance/FinanceSuppliersPanel.vue")),
};
// The Overview's company-wide money is for the Director, the Accountant and the admins; the server
// refuses its figures to anyone else (api/finance_report.reads_finance_overview).
const session = useSessionStore();
const overviewDenied = computed(
	() => props.section === "overview" && session.access?.financeOverview !== true
);
const comp = computed(() => (overviewDenied.value ? null : panels[props.section] || null));
</script>

<template>
	<component :is="comp" v-if="comp" />
	<div v-else-if="overviewDenied" class="max-w-3xl mx-auto px-6 py-16 text-center text-ink-500">
		{{ __("The Finance Overview is for the Director, the Accountant and the admins.") }}
	</div>
	<div v-else class="max-w-3xl mx-auto px-6 py-16 text-center text-ink-500">
		{{ __("Unknown finance section.") }}
	</div>
</template>
