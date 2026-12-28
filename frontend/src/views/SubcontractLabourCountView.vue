<script setup>
// Subcontractor Labour Count — the daily manpower count in money. One row per subcontractor:
// man-days in the period, and to date what the man-day work is worth, what is billed, not yet
// billed, paid and still payable. A row opens the subcontractor's drill-down (work orders, trades,
// bills and payments); "Create bill" bills a Man-day work order straight from the count.
// Everything is worked out on the server (api.subcontractor_manpower.labour_count).

import { computed, onMounted, reactive, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import ReportFilters from "@/components/reports/ReportFilters.vue";
import ManpowerBillModal from "@/components/subcontract/ManpowerBillModal.vue";
import SubcontractorLabourDrawer from "@/components/subcontract/SubcontractorLabourDrawer.vue";
import { usePermissions } from "@/composables/usePermissions";
import { getLabourCount, getLabourCountFilters } from "@/data/subcontractorManpowerApi";
import { fmtCurrency } from "@/utils/format";
import { fmtQty } from "@/utils/subconManpower";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const route = useRoute();
const { canRead, canReadLevel } = usePermissions();
// "Not yet billed" is the man-days at the work orders' rates, permission level 1: the site team
// read the count without it (the server sends it as null).
const canReadRates = computed(() => canReadLevel("subcontractorWorkOrder", 1));
// Billed, paid and still payable are the bills' money, level 1 on the bill: the Site Engineer reads
// the count without them (the server sends them as null).
const canReadBillMoney = computed(() => canReadLevel("subcontractorBill", 1));

const search = ref("");
const BLANK = { project: "", subcontractor: "", from: "", to: "" };
const f = reactive({
	...BLANK,
	project: route.query.project || "",
	subcontractor: route.query.subcontractor || "",
});
const anyFilter = computed(
	() => Object.keys(BLANK).some((k) => f[k] !== BLANK[k]) || !!search.value
);
function clearFilters() {
	Object.assign(f, BLANK);
	search.value = "";
}
// A period that starts after it ends is empty, so the screen says so and does not ask for it.
const periodInvalid = computed(() => !!f.from && !!f.to && f.from > f.to);

const options = ref({ projects: [], subcontractors: [] });
const data = ref({ rows: [], can_bill: false });
const loading = ref(true);

async function load() {
	if (periodInvalid.value) {
		data.value = { ...data.value, rows: [] };
		loading.value = false;
		return;
	}
	loading.value = true;
	try {
		data.value = await getLabourCount(f);
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		loading.value = false;
	}
}
onMounted(async () => {
	getLabourCountFilters()
		.then((o) => (options.value = o))
		.catch(() => {});
	await load();
});
watch(() => ({ ...f }), load);

const rows = computed(() => {
	const t = search.value.trim().toLowerCase();
	return data.value.rows.filter(
		(r) =>
			!t ||
			(r.name || "").toLowerCase().includes(t) ||
			(r.trade || "").toLowerCase().includes(t) ||
			r.work_orders.some((w) => w.work_order.toLowerCase().includes(t))
	);
});
const total = (k) => rows.value.reduce((a, r) => a + (Number(r[k]) || 0), 0);

const columns = computed(() => [
	{ key: "name", label: __("Subcontractor") },
	{ key: "period_man_days", label: __("Man-days"), align: "right" },
	...(canReadRates.value
		? [{ key: "not_billed", label: __("Not yet billed"), align: "right" }]
		: []),
	...(canReadBillMoney.value
		? [
				{ key: "billed", label: __("Billed"), align: "right" },
				{ key: "paid", label: __("Paid"), align: "right" },
				{ key: "outstanding", label: __("Still payable"), align: "right" },
		  ]
		: []),
]);

// Drill-down and Create bill.
const openSub = ref(null);
const drawerRow = computed(() =>
	openSub.value ? rows.value.find((r) => r.subcontractor === openSub.value) || null : null
);
const modal = reactive({ open: false, project: "", subcontractor: "", workOrder: "" });
function createBill(w = null) {
	Object.assign(modal, {
		open: true,
		project: w ? w.project : f.project,
		subcontractor: w ? w.subcontractor : f.subcontractor,
		workOrder: w ? w.work_order : "",
	});
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Subcontractor Labour Count") },
];
</script>

<template>
	<DeskPage
		:title="__('Subcontractor Labour Count')"
		:subtitle="
			__('Man-days on site, and what is billed, paid and still due, by subcontractor')
		"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<RouterLink
				v-if="canRead('subcontractorManpower')"
				to="/subcontractor-manpower"
				class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 font-medium"
				style="border-radius: 6px"
				>{{ __("Daily entries") }}</RouterLink
			>
			<button
				v-if="data.can_bill"
				type="button"
				class="desk-save-btn !text-xs"
				@click="createBill()"
			>
				{{ __("Create bill") }}
			</button>
		</template>

		<ReportFilters
			:active="anyFilter"
			:shown="rows.length"
			:total="data.rows.length"
			:noun="__('subcontractors')"
			@clear="clearFilters"
		>
			<label class="flex items-center gap-1.5">
				<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
					__("Project")
				}}</span>
				<span class="w-64 inline-block">
					<DeskSearchableSelect
						v-model="f.project"
						:options="options.projects"
						allow-clear
						:placeholder="__('All projects')"
						:search-placeholder="__('Project or sub-project…')"
					/>
				</span>
			</label>
			<label class="flex items-center gap-1.5">
				<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
					__("Subcontractor")
				}}</span>
				<span class="w-52 inline-block">
					<DeskSearchableSelect
						v-model="f.subcontractor"
						:options="options.subcontractors"
						allow-clear
						:placeholder="__('All')"
						:search-placeholder="__('Search…')"
					/>
				</span>
			</label>
			<label class="flex items-center gap-1.5">
				<span class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">{{
					__("Period")
				}}</span>
				<DeskInput v-model="f.from" type="date" class="!w-40" />
				<span class="text-[11px] text-ink-400">{{ __("to") }}</span>
				<DeskInput v-model="f.to" type="date" class="!w-40" />
				<span
					v-if="periodInvalid"
					class="text-xs text-danger-700"
					role="alert"
					data-test="period-error"
				>
					{{ __("The From date is after the To date.") }}
				</span>
			</label>
		</ReportFilters>

		<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
			<div class="card p-4">
				<div class="text-[11px] text-ink-500 uppercase tracking-wider font-medium">
					{{ __("Man-days") }}
				</div>
				<div class="text-2xl font-semibold text-ink-900 mt-1 tabular-nums">
					{{ fmtQty(total("period_man_days")) }}
				</div>
			</div>
			<div v-if="canReadRates" class="card p-4">
				<div class="text-[11px] text-ink-500 uppercase tracking-wider font-medium">
					{{ __("Not yet billed") }}
				</div>
				<div
					class="text-2xl font-semibold mt-1 tabular-nums"
					:class="total('not_billed') > 0 ? 'text-warning-700' : 'text-ink-900'"
				>
					{{ fmtCurrency(total("not_billed")) }}
				</div>
			</div>
			<div v-if="canReadBillMoney" class="card p-4">
				<div class="text-[11px] text-ink-500 uppercase tracking-wider font-medium">
					{{ __("Paid") }}
				</div>
				<div class="text-2xl font-semibold text-ink-900 mt-1 tabular-nums">
					{{ fmtCurrency(total("paid")) }}
				</div>
			</div>
			<div v-if="canReadBillMoney" class="card p-4">
				<div class="text-[11px] text-ink-500 uppercase tracking-wider font-medium">
					{{ __("Still payable") }}
				</div>
				<div
					class="text-2xl font-semibold mt-1 tabular-nums"
					:class="total('outstanding') > 0 ? 'text-warning-700' : 'text-ink-900'"
				>
					{{ fmtCurrency(total("outstanding")) }}
				</div>
			</div>
		</div>

		<DeskList
			v-model="search"
			:rows="rows"
			:columns="columns"
			row-key="subcontractor"
			:search-placeholder="__('Search subcontractor, trade, work order…')"
			:show-sort="false"
			:show-columns="false"
			:show-add-filter="false"
			:paginated="false"
			:loading="loading"
			@row-click="(r) => (openSub = r.subcontractor)"
		>
			<template #cell-name="{ row }">
				<div class="text-sm text-ink-900 font-medium">{{ row.name }}</div>
				<div class="text-[11px] text-ink-500">
					<span v-if="row.trade">{{ row.trade }} · </span>
					{{
						row.work_orders.length === 1
							? __("1 work order")
							: __("{0} work orders", [row.work_orders.length])
					}}
					<span v-if="row.unbilled_days" class="text-warning-700">
						· {{ __("{0} days to bill", [row.unbilled_days]) }}</span
					>
				</div>
			</template>
			<template #cell-period_man_days="{ row }">
				<span class="text-sm tabular-nums text-ink-900">{{
					fmtQty(row.period_man_days)
				}}</span>
			</template>
			<template #cell-not_billed="{ row }">
				<span v-if="row.not_billed == null" class="text-ink-300">—</span>
				<span
					v-else
					class="text-sm tabular-nums"
					:class="
						row.not_billed > 0
							? 'text-warning-700 font-medium'
							: row.not_billed < 0
							? 'text-danger-700'
							: 'text-ink-400'
					"
					>{{ fmtCurrency(row.not_billed) }}</span
				>
			</template>
			<template #cell-billed="{ row }">
				<span class="text-sm tabular-nums text-ink-700">{{
					fmtCurrency(row.billed)
				}}</span>
			</template>
			<template #cell-paid="{ row }">
				<span class="text-sm tabular-nums text-ink-700">{{ fmtCurrency(row.paid) }}</span>
			</template>
			<template #cell-outstanding="{ row }">
				<span
					class="text-sm tabular-nums"
					:class="row.outstanding > 0 ? 'text-ink-900 font-medium' : 'text-ink-400'"
					>{{ fmtCurrency(row.outstanding) }}</span
				>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{ __("No subcontractor manpower in this selection.") }}
				</div>
			</template>
		</DeskList>
		<p class="text-[11px] text-ink-500 mt-2">
			{{
				__(
					"Click a subcontractor for their work orders, trades, bills and payments. Not yet billed counts man-day work orders only."
				)
			}}
		</p>

		<SubcontractorLabourDrawer
			:row="drawerRow"
			:can-bill="data.can_bill"
			:money="canReadBillMoney"
			@close="openSub = null"
			@create-bill="
				(w) => {
					openSub = null;
					createBill(w);
				}
			"
		/>
		<ManpowerBillModal
			:open="modal.open"
			:project="modal.project"
			:subcontractor="modal.subcontractor"
			:work-order="modal.workOrder"
			:projects="options.projects"
			@close="modal.open = false"
		/>
	</DeskPage>
</template>
