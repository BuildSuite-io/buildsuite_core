<script setup>
// One Stock Entry of purpose Material Transfer or Material Receipt (prototype S480/S481). A
// Material Issue opens the Material Issue page instead.
//
// Draft: Edit · Delete · Submit.  Submitted: Cancel.  Cancelled: Delete · Amend.
// Only a submitted entry moves stock; every refusal (not enough at the source, the date) comes
// from the server with its reason. When a site runs a Frappe Workflow on Stock Entry, its
// transitions replace Submit / Cancel.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import AccessDenied from "@/components/AccessDenied.vue";
import FrappeUserBadge from "@/components/FrappeUserBadge.vue";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { useReportAccess } from "@/composables/useReportAccess";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { useWorkflow } from "@/composables/useWorkflow";
import { createDataAdapter } from "@/data/adapters";
import {
	amendStockEntry,
	cancelStockEntry,
	getStockEntry,
	getWarehouseStock,
	submitStockEntry,
} from "@/data/stockEntryApi";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { isPermissionDenied } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const confirmDialog = useConfirm();
const adapter = createDataAdapter();
const { canEdit, canDelete, canSubmit, canCreate } = usePermissions();
const { canCreatePurpose } = useStockEntryPurposes();
const { canOpenReport } = useReportAccess();
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Stock Entry");

const DOCSTATUS_LABELS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };
const LEDGER_ROUTE = "/stock/report/stock-ledger";

const rec = ref(null);
const loading = ref(true);
const loadError = ref(null);
const busy = ref(false);

const accessDenied = computed(() => isPermissionDenied(loadError.value));
const isDraft = computed(() => rec.value?.docstatus === 0);
const isSubmitted = computed(() => rec.value?.docstatus === 1);
const isCancelled = computed(() => rec.value?.docstatus === 2);
const isTransfer = computed(() => rec.value?.purpose === "Material Transfer");
const stateLabel = computed(() =>
	wfActive.value
		? wfState.value || DOCSTATUS_LABELS[rec.value?.docstatus]
		: DOCSTATUS_LABELS[rec.value?.docstatus] || "Draft"
);
// Made by a bill or another entry: it is cancelled with that one, never alone.
const madeBy = computed(() => rec.value?.source_bill || rec.value?.source_entry || "");
// Managing an entry needs both the Stock Entry permission and this purpose's.
const mayManage = computed(
	() => !!rec.value && !madeBy.value && canCreatePurpose(rec.value.purpose)
);
const fromName = computed(
	() => rec.value?.from_place?.warehouse_name || __("the source warehouse")
);
const toName = computed(() => rec.value?.to_place?.warehouse_name || __("the warehouse"));

// While it is a Draft, say now whether the source can cover it.
const sourceStock = ref(new Map());
async function loadSourceStock() {
	sourceStock.value = new Map();
	if (!isDraft.value || !isTransfer.value || !mayManage.value) return;
	try {
		const rows = await getWarehouseStock(rec.value.from_warehouse, !!rec.value.move_booked);
		sourceStock.value = new Map((rows || []).map((r) => [r.item_code, r.available]));
	} catch {
		/* the warning is a courtesy; submit still refuses with its reason */
	}
}
const shortBy = (it) =>
	isDraft.value && isTransfer.value && mayManage.value
		? (Number(it.qty) || 0) > (sourceStock.value.get(it.item_code) ?? 0)
		: false;

async function load() {
	loading.value = true;
	loadError.value = null;
	try {
		const doc = await getStockEntry(props.id);
		if (doc.purpose === "Material Issue") {
			router.replace(`/stock/material-issue/${props.id}`);
			return;
		}
		rec.value = doc;
		await refreshWorkflow(props.id);
		loadSourceStock();
	} catch (err) {
		rec.value = null;
		loadError.value = err;
	} finally {
		loading.value = false;
	}
}
// Not onMounted: the router reuses this component when only :id changes.
watch(() => props.id, load, { immediate: true });

async function run(fn, okMsg) {
	busy.value = true;
	try {
		await fn();
		await load();
		showToast(okMsg);
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}

async function onSubmit() {
	const ok = await confirmDialog({
		title: __("Submit {0}?", [__(rec.value.purpose).toLowerCase()]),
		message: isTransfer.value
			? __(
					"The quantities leave {0} and arrive at {1}. A submitted entry is cancelled, not edited.",
					[fromName.value, toName.value]
			  )
			: __(
					"The quantities are added to the stock in {0}. A submitted entry is cancelled, not edited.",
					[toName.value]
			  ),
		confirmLabel: __("Submit"),
	});
	if (ok) await run(() => submitStockEntry(props.id), __("Stock entry submitted"));
}
async function onCancel() {
	const ok = await confirmDialog({
		title: __("Cancel this stock entry?"),
		message: isTransfer.value
			? __(
					"Cancelling reverses it: the quantities go back to the source warehouse. Amend afterwards to raise a corrected copy."
			  )
			: __(
					"Cancelling reverses it: the quantities come back out of the warehouse. Amend afterwards to raise a corrected copy."
			  ),
		confirmLabel: __("Cancel entry"),
		destructive: true,
	});
	if (ok) await run(() => cancelStockEntry(props.id), __("Stock entry cancelled"));
}
async function onAmend() {
	busy.value = true;
	try {
		const copy = await amendStockEntry(props.id);
		router.push(`/stock/stock-entries/${copy.name}`);
	} catch (err) {
		showToast(err.message || __("Could not amend"), "error");
	} finally {
		busy.value = false;
	}
}
async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete stock entry?"),
		message: __("Permanently delete {0}?", [props.id]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("Stock Entry", props.id);
		showToast(__("Stock entry deleted"));
		router.push("/stock/stock-entries");
	} catch (err) {
		showToast(err.message || __("Failed to delete"), "error");
	}
}
async function onWorkflowAction(action) {
	busy.value = true;
	try {
		await applyWorkflowAction(props.id, action);
		await load();
		showToast(__("{0} done.", [action]));
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Stock Entry"), to: "/stock/stock-entries" },
	{ label: props.id },
]);
const ghost = "text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700";
const dangerBtn =
	"text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700";
</script>

<template>
	<DeskPage
		v-if="rec"
		:title="rec.name"
		:status="stateLabel"
		:breadcrumbs="breadcrumbs"
		:subtitle="
			__('Stock Entry · {0} · {1}', [__(rec.purpose), fmtDate(rec.posting_date) || '—'])
		"
	>
		<template #actions>
			<template v-if="mayManage">
				<template v-if="isDraft">
					<button
						v-if="canEdit('stockEntry')"
						type="button"
						:class="ghost"
						style="border-radius: 6px"
						@click="router.push(`/stock/stock-entries/${rec.name}/edit`)"
					>
						{{ __("Edit") }}
					</button>
					<button
						v-if="canDelete('stockEntry')"
						type="button"
						:class="dangerBtn"
						style="border-radius: 6px"
						@click="onDelete"
					>
						{{ __("Delete") }}
					</button>
					<button
						v-if="!wfActive && canSubmit('stockEntry')"
						type="button"
						class="desk-save-btn !text-xs"
						:disabled="busy"
						@click="onSubmit"
					>
						{{ __("Submit") }}
					</button>
				</template>
				<button
					v-else-if="isSubmitted && !wfActive && canSubmit('stockEntry')"
					type="button"
					class="text-xs px-2.5 py-1 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium"
					style="border-radius: 6px"
					:disabled="busy"
					@click="onCancel"
				>
					{{ __("Cancel") }}
				</button>
				<template v-else-if="isCancelled">
					<button
						v-if="canDelete('stockEntry')"
						type="button"
						:class="dangerBtn"
						style="border-radius: 6px"
						@click="onDelete"
					>
						{{ __("Delete") }}
					</button>
					<button
						v-if="!wfActive && canCreate('stockEntry')"
						type="button"
						:class="ghost"
						style="border-radius: 6px"
						:disabled="busy"
						@click="onAmend"
					>
						{{ __("Amend") }}
					</button>
				</template>
				<button
					v-for="t in wfActive ? wfTransitions : []"
					:key="t.action"
					type="button"
					class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
					style="border-radius: 6px"
					:disabled="busy"
					@click="onWorkflowAction(t.action)"
				>
					{{ t.action }}
				</button>
			</template>
		</template>

		<div
			v-if="isDraft"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
		>
			{{ __("Draft. Nothing has moved yet. Submit to post it.") }}
		</div>
		<div
			v-if="isCancelled"
			class="mb-4 px-4 py-2.5 bg-ink-100 border border-ink-200 rounded-md text-xs text-ink-600"
		>
			{{ __("This entry is cancelled: the stock is as it was before it.") }}
			<template v-if="mayManage">{{
				__("Click Amend to create a corrected Draft.")
			}}</template>
		</div>
		<div
			v-if="madeBy"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
			data-test="made-by"
		>
			{{ __("Made automatically by") }}
			<DeskLink
				:to="
					rec.source_bill
						? `/project-finance/supplier-bills/${rec.source_bill}`
						: `/stock/stock-entries/${rec.source_entry}`
				"
				class="font-mono"
				>{{ madeBy }}</DeskLink
			>{{ __(", and cancelled with it.") }}
		</div>
		<div
			v-if="rec.move_booked"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
		>
			{{
				__(
					"This material was already booked to the source project. Its cost moves with it when this is submitted."
				)
			}}
			<template v-if="rec.cost_code_label"
				>{{ __("Cost code at the destination:") }} {{ rec.cost_code_label }}</template
			>
		</div>
		<div v-if="rec.amended_from" class="mb-4 text-xs text-ink-500">
			{{ __("Amended from") }}
			<DeskLink :to="`/stock/stock-entries/${rec.amended_from}`" class="font-mono">{{
				rec.amended_from
			}}</DeskLink>
		</div>

		<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
			<div v-if="isTransfer" class="border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("From warehouse") }}
				</div>
				<div class="text-sm text-ink-900 mt-0.5">
					{{ rec.from_place?.warehouse_name || rec.from_warehouse }}
				</div>
				<DeskLink
					v-if="rec.from_place?.project"
					:to="`/projects/${rec.from_place.project}`"
					class="text-[11px]"
					>{{ rec.from_place.project_name || rec.from_place.project }}</DeskLink
				>
				<div v-else class="text-[11px] text-ink-500">{{ __("Company warehouse") }}</div>
			</div>
			<div class="border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ isTransfer ? __("To warehouse") : __("Warehouse") }}
				</div>
				<div class="text-sm text-ink-900 mt-0.5">
					{{ rec.to_place?.warehouse_name || rec.to_warehouse }}
				</div>
				<DeskLink
					v-if="rec.to_place?.project"
					:to="`/projects/${rec.to_place.project}`"
					class="text-[11px]"
					>{{ rec.to_place.project_name || rec.to_place.project }}</DeskLink
				>
				<div v-else class="text-[11px] text-ink-500">{{ __("Company warehouse") }}</div>
			</div>
			<div class="border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Date") }}
				</div>
				<div class="text-sm text-ink-900 mt-0.5">
					{{ fmtDate(rec.posting_date) || "—" }}
				</div>
			</div>
			<div class="border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Recorded by") }}
				</div>
				<div class="mt-0.5">
					<FrappeUserBadge v-if="rec.owner" :user-id="rec.owner" size="xs" />
					<span v-else class="text-sm text-ink-500">—</span>
				</div>
			</div>
		</div>

		<p v-if="rec.remarks" class="mb-4 text-sm text-ink-700">
			<span class="text-[10px] uppercase tracking-wider text-ink-500 me-2">{{
				__("Remarks")
			}}</span
			>{{ rec.remarks }}
		</p>

		<section class="border border-ink-200 rounded-lg overflow-hidden">
			<div
				class="grid grid-cols-[1fr_140px_120px] gap-2 bg-ink-50 border-b border-ink-200 px-4 py-2 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
			>
				<span>{{ __("Item") }}</span>
				<span class="text-end">{{ __("Quantity") }}</span>
				<span>{{ __("UOM") }}</span>
			</div>
			<div
				v-for="(it, i) in rec.items"
				:key="i"
				class="grid grid-cols-[1fr_140px_120px] gap-2 px-4 py-2.5 border-b border-ink-100 last:border-0 text-sm"
			>
				<span class="text-ink-900">
					{{ it.item_name || it.item_code }}
					<span v-if="shortBy(it)" class="block text-[11px] text-danger-700">{{
						__(
							"Only {0} in stock at the source now. It cannot be submitted as it stands.",
							[sourceStock.get(it.item_code) ?? 0]
						)
					}}</span>
				</span>
				<span class="text-end tabular-nums font-medium text-ink-900">{{ it.qty }}</span>
				<span class="text-ink-500 text-xs pt-0.5">{{ it.uom || "—" }}</span>
			</div>
		</section>

		<p v-if="canOpenReport(LEDGER_ROUTE)" class="text-[11px] text-ink-500 mt-3">
			<DeskLink :to="{ path: LEDGER_ROUTE, query: { warehouse: rec.to_warehouse } }">{{
				__("Stock Ledger for {0} →", [toName])
			}}</DeskLink>
		</p>
	</DeskPage>

	<AccessDenied v-else-if="accessDenied" />

	<div v-else-if="!loading" class="desk-page">
		<p class="text-sm text-ink-500">
			{{ __("Stock entry not found.") }}
			<DeskLink to="/stock/stock-entries">{{ __("Back to Stock Entry →") }}</DeskLink>
		</p>
	</div>
</template>
