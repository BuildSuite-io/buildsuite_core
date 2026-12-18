<script setup>
// Purchase Order detail — summary strip, read-only item lines (ordered vs received),
// and the native submittable lifecycle: Draft → Edit / Submit / Delete; Submitted →
// Create Receipt / Cancel; Cancelled → Amend / Delete. A submitted order is put on hold (with a
// reason), resumed, closed and re-opened through ERPNext's own status actions; while it is on hold
// or closed its receive / bill actions stay, greyed with the reason, until it is resumed / re-opened.
import { computed, defineAsyncComponent, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import {
	getPurchaseOrder,
	submitPurchaseOrder,
	cancelPurchaseOrder,
	amendPurchaseOrder,
	deletePurchaseOrder,
	setPurchaseOrderStatus,
} from "@/data/procurementApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import ProcurementStatusPill from "@/components/procurement/ProcurementStatusPill.vue";
import PoHoldReasonModal from "@/components/procurement/PoHoldReasonModal.vue";
import PoRateUpdateModal from "@/components/procurement/PoRateUpdateModal.vue";
import { getPoRateUpdates, updateRatesFromPo } from "@/data/rateMasterApi";
import { usePermissions } from "@/composables/usePermissions";
import { useWorkflow } from "@/composables/useWorkflow";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";
import { usePageTitle } from "@/composables/usePageTitle";
import { useUserNames } from "@/composables/useUserNames";

const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

const props = defineProps({ id: String });
const router = useRouter();
const confirmDialog = useConfirm();
const { canEdit, canSubmit, canCreate, canDelete, canRead } = usePermissions();
const { userName } = useUserNames();

// Defer to an active Frappe Workflow on Purchase Order when one is configured — the
// transition that submits still runs the doc's on_submit, so PO submit side effects are
// preserved. With no workflow configured, the plain Submit / Cancel lifecycle shows.
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Purchase Order");

const po = ref(null);
usePageTitle(() => po.value?.name);
const loading = ref(true);
const busy = ref(false);

async function load() {
	loading.value = true;
	try {
		po.value = await getPurchaseOrder(props.id);
		await refreshWorkflow(props.id);
		fetchRateOffer();
	} catch (err) {
		showToast(err.message || __("Failed to load order"), "error");
	} finally {
		loading.value = false;
	}
}
watch(() => props.id, load, { immediate: true });

const isDraft = computed(() => po.value?.state === "Draft");
const isSubmitted = computed(() => po.value?.state === "Submitted");
const isCancelled = computed(() => po.value?.state === "Cancelled");
const isOnHold = computed(() => po.value?.status === "On Hold");
const isClosed = computed(() => po.value?.status === "Closed");
// Nothing is received or billed against an order on hold or closed (ERPNext refuses it too).
const isHeldOrClosed = computed(() => isOnHold.value || isClosed.value);
const blockedReason = computed(() =>
	isOnHold.value
		? __("On hold — resume the order first.")
		: __("Closed — re-open the order first.")
);
const canReceive = computed(() => isSubmitted.value && (po.value?.per_received || 0) < 100);
// A supplier bill straight from the order: on any submitted PO with something left to bill,
// received or not. With nothing received it bills the ordered quantity not yet billed, as
// ERPNext's PO -> Purchase Invoice does; once goods are in, what was received and not yet billed.
// `billable` counts draft bills too, so the button goes once everything is on a bill.
const canBill = computed(() => isSubmitted.value && !!po.value?.billable);

function onEdit() {
	router.push(`/procurement/purchase-orders/${po.value.name}/edit`);
}

// ERPNext's Hold / Resume / Close / Re-open — offered (can_*) by the backend to whoever ERPNext's
// own endpoints let change the order's status.
const holdOpen = ref(false);
async function changeStatus(action, done, reason) {
	busy.value = true;
	try {
		po.value = await setPurchaseOrderStatus(po.value.name, action, reason);
		showToast(done);
		return true;
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
		return false;
	} finally {
		busy.value = false;
	}
}
// The workflow's Hold step (its next state is On Hold) asks for the reason the same way.
const pendingHoldAction = ref(null);
async function onHoldConfirm(reason) {
	if (pendingHoldAction.value) {
		if (await runWorkflowAction(pendingHoldAction.value, reason)) holdOpen.value = false;
		return;
	}
	if (await changeStatus("Hold", __("Order put on hold."), reason)) holdOpen.value = false;
}
function onHoldClose() {
	holdOpen.value = false;
	pendingHoldAction.value = null;
}
function onResumeHold() {
	return changeStatus("Resume", __("Order resumed."));
}
function confirmClose() {
	return confirmDialog({
		title: __("Close {0}?", [po.value.name]),
		message: __(
			"Close {0}? Nothing more will be received or billed against it. You can re-open it later.",
			[po.value.name]
		),
		confirmLabel: __("Close order"),
		cancelLabel: __("Cancel"),
		destructive: true,
	});
}
async function onClose() {
	if (!(await confirmClose())) return;
	await changeStatus("Close", __("Order closed."));
}
function onReopen() {
	return changeStatus("Re-open", __("Order re-opened."));
}
function onPrint() {
	// In-app print view (mirrors the Work Order workflow) — no new tab. The Vue
	// page is the visual twin of the seeded Frappe "Purchase Order" Print Format.
	router.push(`/procurement/purchase-orders/${po.value.name}/print`);
}
function onCreateReceipt() {
	router.push(`/procurement/receipts/new?po=${po.value.name}`);
}
function onCreateBill() {
	router.push(`/project-finance/supplier-bills/new?po=${encodeURIComponent(po.value.name)}`);
}

// "Update rate master?" after the order is submitted (plain Submit or a workflow step that
// submits), and on demand from a submitted order (the PM / QS, who don't submit orders). The
// server decides who sees it: get_po_rate_updates returns no rows to users who may not update
// Rate Masters, and the step / button only appear when there is something to offer.
const rateUpdate = ref({ open: false, rows: [], threshold: 5, busy: false });
const rateOffer = ref(null);
const canOfferRates = computed(
	() => isSubmitted.value && !!rateOffer.value?.can_update && !!rateOffer.value.rows?.length
);
async function fetchRateOffer() {
	rateOffer.value = null;
	if (!isSubmitted.value) return;
	try {
		rateOffer.value = await getPoRateUpdates(po.value.name);
	} catch {
		/* optional: no offer, no button */
	}
}
function openRateUpdates() {
	if (!canOfferRates.value) return;
	rateUpdate.value = {
		open: true,
		rows: rateOffer.value.rows,
		threshold: rateOffer.value.threshold,
		busy: false,
	};
}
async function offerRateUpdates() {
	await fetchRateOffer();
	openRateUpdates();
}
async function onRateUpdateConfirm(updates) {
	rateUpdate.value.busy = true;
	try {
		const changed = await updateRatesFromPo(po.value.name, updates);
		rateUpdate.value.open = false;
		showToast(__("Updated {0} Rate Master(s).", [(changed || []).length]));
		await fetchRateOffer();
	} catch (err) {
		showToast(err.message || __("Could not update the rates."), "error");
	} finally {
		rateUpdate.value.busy = false;
	}
}

async function onSubmit() {
	const ok = await confirmDialog({
		title: __("Submit {0}?", [po.value.name]),
		message: __(
			"Submit this order to {0} ({1})? It posts the order and locks the lines; a submitted order is amended, not edited.",
			[po.value.supplier_name || po.value.supplier, fmtINR(po.value.grand_total)]
		),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	busy.value = true;
	try {
		po.value = await submitPurchaseOrder(po.value.name);
		showToast(__("Order submitted."));
		await offerRateUpdates();
	} catch (err) {
		showToast(err.message || __("Submit failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onCancel() {
	const ok = await confirmDialog({
		title: __("Cancel {0}?", [po.value.name]),
		message: __("This cancels the order. It's blocked if receipts or bills exist against it."),
		confirmLabel: __("Cancel order"),
		cancelLabel: __("Keep"),
		destructive: true,
	});
	if (!ok) return;
	busy.value = true;
	try {
		po.value = await cancelPurchaseOrder(po.value.name);
		showToast(__("Order cancelled."));
	} catch (err) {
		showToast(err.message || __("Cancel failed"), "error");
	} finally {
		busy.value = false;
	}
}
// Workflow-driven transition (only rendered when an active workflow governs Purchase Order).
// The transition that submits the doc runs on_submit, so any PO submit-time logic still fires.
// Hold asks for the reason and Close for a confirmation, as the buttons without a workflow do.
async function onWorkflowAction(t) {
	if (t.next_state === "On Hold") {
		pendingHoldAction.value = t.action;
		holdOpen.value = true;
		return;
	}
	if (t.next_state === "Closed" && !(await confirmClose())) return;
	await runWorkflowAction(t.action);
}
async function runWorkflowAction(action, reason) {
	busy.value = true;
	try {
		const wasDraft = isDraft.value;
		await applyWorkflowAction(po.value.name, action, reason);
		pendingHoldAction.value = null;
		await load();
		if (wasDraft && isSubmitted.value) await offerRateUpdates();
		showToast(__("{0} done.", [__(action)]));
		return true;
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
		return false;
	} finally {
		busy.value = false;
	}
}
async function onAmend() {
	busy.value = true;
	try {
		const res = await amendPurchaseOrder(po.value.name);
		showToast(__("Amended — a fresh draft was created."));
		router.push(`/procurement/purchase-orders/${res.name}`);
	} catch (err) {
		showToast(err.message || __("Amend failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete {0}?", [po.value.name]),
		message: __("This order and its items will be removed permanently."),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deletePurchaseOrder(po.value.name);
		router.push("/procurement/purchase-orders");
	} catch (err) {
		showToast(err.message || __("Failed to delete order"), "error");
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Procurement"), to: "/procurement" },
	{ label: __("Purchase Orders"), to: "/procurement/purchase-orders" },
	{ label: po.value?.name || props.id },
]);
</script>

<template>
	<DeskPage
		v-if="po"
		:title="po.name"
		:subtitle="`${po.supplier_name || po.supplier} · ${po.project_name || po.project}`"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<ProcurementStatusPill :status="po.status" class="self-center me-1" />
			<span
				v-if="wfActive && wfState && wfState !== po.status"
				class="self-center me-1 text-[11px] px-2 py-0.5 rounded-full bg-brand-50 text-brand-700 border border-brand-200"
				>{{ __(wfState) }}</span
			>
			<button
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 flex items-center gap-1.5"
				style="border-radius: 6px"
				:title="
					__('Open the printable purchase order (Save as PDF from the print dialog)')
				"
				@click="onPrint"
			>
				<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="1.75"
						d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"
					/>
				</svg>
				{{ __("Print / PDF") }}
			</button>
			<button
				v-if="isDraft && canEdit('purchaseOrder')"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="onEdit"
			>
				{{ __("Edit") }}
			</button>
			<!-- Plain docstatus lifecycle (no workflow configured) -->
			<button
				v-if="!wfActive && isDraft && canSubmit('purchaseOrder')"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onSubmit"
			>
				{{ __("Submit") }}
			</button>
			<button
				v-if="canReceive && canCreate('purchaseReceipt')"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium disabled:opacity-50 disabled:cursor-not-allowed"
				style="border-radius: 6px"
				:disabled="isHeldOrClosed"
				:title="
					isHeldOrClosed
						? blockedReason
						: __('Record a goods receipt against this order')
				"
				data-test="po-create-receipt"
				@click="onCreateReceipt"
			>
				+ {{ __("Create Receipt") }}
			</button>
			<button
				v-if="canBill && canCreate('supplierBill')"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium disabled:opacity-50 disabled:cursor-not-allowed"
				style="border-radius: 6px"
				data-test="po-create-supplier-bill"
				:disabled="isHeldOrClosed"
				:title="
					isHeldOrClosed
						? blockedReason
						: (po.per_received || 0) > 0
						? __('Bills what was received and not yet billed')
						: __('Nothing received yet: bills the ordered quantity not yet billed')
				"
				@click="onCreateBill"
			>
				+ {{ __("Create supplier bill") }}
			</button>
			<!-- ERPNext's Hold / Resume / Close / Re-open -->
			<button
				v-if="po.can_hold"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				:disabled="busy"
				:title="__('Stop receipts, bills and payments until the order is resumed')"
				data-test="po-hold"
				@click="holdOpen = true"
			>
				{{ __("Hold") }}
			</button>
			<button
				v-if="po.can_resume"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				data-test="po-resume"
				@click="onResumeHold"
			>
				{{ __("Resume") }}
			</button>
			<button
				v-if="po.can_close"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				:disabled="busy"
				:title="__('Nothing more will be received or billed against it')"
				data-test="po-close"
				@click="onClose"
			>
				{{ __("Close") }}
			</button>
			<button
				v-if="po.can_reopen"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				data-test="po-reopen"
				@click="onReopen"
			>
				{{ __("Re-open") }}
			</button>
			<button
				v-if="canOfferRates"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				:disabled="busy"
				:title="__('Update the Rate Master from the rates on this order')"
				data-test="po-update-rate-master"
				@click="openRateUpdates"
			>
				{{ __("Update rate master") }}
			</button>
			<button
				v-if="!wfActive && isSubmitted && canSubmit('purchaseOrder')"
				type="button"
				class="text-xs px-2.5 py-1 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onCancel"
			>
				{{ __("Cancel") }}
			</button>
			<!-- Workflow transitions (active workflow) — role- and state-filtered by the backend -->
			<button
				v-for="t in wfActive ? wfTransitions : []"
				:key="t.action"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onWorkflowAction(t)"
			>
				{{ __(t.action) }}
			</button>
			<button
				v-if="isCancelled && canCreate('purchaseOrder')"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				:title="__('Create a fresh editable draft copy (the original stays cancelled)')"
				@click="onAmend"
			>
				{{ __("Amend") }}
			</button>
			<button
				v-if="!isSubmitted && canDelete('purchaseOrder')"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				@click="onDelete"
			>
				{{ __("Delete") }}
			</button>
		</template>

		<div
			v-if="isDraft"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
		>
			{{ __("Draft — not sent to the supplier yet. Submit it to post the order.") }}
		</div>
		<!-- The hold reason, who and when -->
		<div
			v-if="isOnHold"
			class="mb-4 px-4 py-2.5 rounded-md text-xs border bg-warning-50 border-warning-200 text-ink-700"
			data-test="po-hold-banner"
		>
			<span class="font-semibold text-warning-700">{{ __("On hold") }}</span
			><template v-if="po.hold_reason"> — {{ po.hold_reason }}</template
			><template v-if="po.held_by">
				({{
					po.held_at
						? __("by {0}, {1}", [
								userName(po.held_by),
								fmtDate(po.held_at.slice(0, 10)),
						  ])
						: __("by {0}", [userName(po.held_by)])
				}})</template
			>.
			{{ __("Receipts, bills and payments are blocked until it is resumed.") }}
		</div>
		<div
			v-if="isClosed"
			class="mb-4 px-4 py-2.5 rounded-md text-xs border bg-ink-100 border-ink-200 text-ink-600"
			data-test="po-closed-banner"
		>
			<span class="font-semibold">{{ __("Closed") }}</span> —
			{{ __("nothing more will be received or billed. Re-open to continue.") }}
		</div>

		<!-- Summary strip -->
		<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
			<div class="bg-white border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Supplier") }}
				</div>
				<div class="text-sm text-ink-900 mt-0.5 truncate">
					{{ po.supplier_name || po.supplier }}
				</div>
				<!-- The supplier quotation the order was raised from. -->
				<div v-if="po.supplier_quotation" class="text-[10px] text-ink-500">
					{{ __("From quotation") }}
					<DeskLink
						v-if="canRead('supplierQuotation')"
						:to="`/procurement/supplier-quotations/${po.supplier_quotation}`"
						>{{ po.supplier_quotation }}</DeskLink
					>
					<span v-else class="font-mono">{{ po.supplier_quotation }}</span>
				</div>
			</div>
			<div class="bg-white border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Project") }}
				</div>
				<DeskLink :to="`/projects/${po.project}`" class="text-sm">{{
					po.project_name || po.project
				}}</DeskLink>
				<div class="text-[10px] text-ink-500">
					{{ __("Ordered {0}", [fmtDate(po.transaction_date)])
					}}<template v-if="po.schedule_date">
						· {{ __("required by {0}", [fmtDate(po.schedule_date)]) }}</template
					>
				</div>
				<div v-if="po.site_contact" class="text-[11px] text-ink-500 mt-0.5">
					{{ __("Site contact: {0}", [po.site_contact.full_name])
					}}<span v-if="po.site_contact.mobile_no">
						· {{ po.site_contact.mobile_no }}</span
					>
				</div>
			</div>
			<div class="bg-white border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Value") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ fmtINR(po.grand_total) }}
				</div>
				<div
					v-if="po.total_taxes_and_charges"
					class="text-[10px] text-ink-500 tabular-nums"
				>
					{{ __("incl. {0} tax", [fmtINR(po.total_taxes_and_charges)]) }}
				</div>
			</div>
			<div class="bg-white border border-ink-200 rounded-lg p-3">
				<div class="text-[10px] uppercase tracking-wider text-ink-500">
					{{ __("Received") }}
				</div>
				<div class="text-base font-semibold text-ink-900 tabular-nums mt-0.5">
					{{ Math.round(po.per_received || 0) }}%
				</div>
				<div class="text-[10px] text-ink-500">
					{{ __("Billed {0}%", [Math.round(po.per_billed || 0)]) }}
				</div>
			</div>
		</div>

		<!-- Item lines -->
		<section class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
			<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
				<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
					{{ __("Items") }}
				</h3>
			</div>
			<table class="w-full text-xs" style="min-width: 700px">
				<thead class="bg-white text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="text-start px-3 py-2">{{ __("Item") }}</th>
						<th class="text-end px-3 py-2">{{ __("Qty") }}</th>
						<th class="text-start px-3 py-2">{{ __("UOM") }}</th>
						<th class="text-end px-3 py-2">{{ __("Rate") }}</th>
						<th class="text-end px-3 py-2">{{ __("Amount") }}</th>
						<th class="text-end px-3 py-2">{{ __("Received") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="(it, i) in po.items"
						:key="i"
						class="border-t border-ink-100 align-top"
					>
						<td class="px-3 py-2">
							<span class="text-ink-900">{{ it.item_name || it.item_code }}</span>
							<span
								v-if="it.item_name && it.item_code !== it.item_name"
								class="text-[10px] font-mono text-ink-400 ms-1.5"
								>{{ it.item_code }}</span
							>
							<span
								v-if="it.description"
								class="block text-[11px] text-ink-500 mt-0.5"
								>{{ it.description }}</span
							>
							<span
								v-if="it.cost_code && it.cost_code.label"
								class="inline-block mt-1 text-[10px] font-medium px-1.5 py-0.5 rounded bg-brand-50 text-brand-700 border border-brand-100"
								:title="__('Committed against this BOQ cost code')"
								>{{ it.cost_code.label }}</span
							>
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-700">
							{{ it.qty }}
						</td>
						<td class="px-3 py-2 text-ink-500">{{ it.uom || "—" }}</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-700">
							{{ fmtINR(it.rate) }}
						</td>
						<td class="px-3 py-2 text-end tabular-nums text-ink-900 font-medium">
							{{ fmtINR(it.amount) }}
						</td>
						<td
							class="px-3 py-2 text-end tabular-nums font-medium"
							:class="
								(it.received_qty || 0) >= (it.qty || 0)
									? 'text-success-700'
									: 'text-ink-700'
							"
						>
							{{ it.received_qty || 0 }} / {{ it.qty }}
						</td>
					</tr>
				</tbody>
				<tfoot>
					<!-- An order with taxes: show the net and the tax, so the total below adds up. -->
					<template v-if="po.total_taxes_and_charges">
						<tr class="border-t-2 border-ink-200 bg-ink-50">
							<td colspan="4" class="px-3 py-1.5 text-end text-xs text-ink-600">
								{{ __("Net total") }}
							</td>
							<td class="px-3 py-1.5 text-end tabular-nums text-ink-700">
								{{ fmtINR(po.total) }}
							</td>
							<td></td>
						</tr>
						<tr class="bg-ink-50">
							<td colspan="4" class="px-3 py-1.5 text-end text-xs text-ink-600">
								{{ __("Taxes and charges") }}
							</td>
							<td class="px-3 py-1.5 text-end tabular-nums text-ink-700">
								{{ fmtINR(po.total_taxes_and_charges) }}
							</td>
							<td></td>
						</tr>
					</template>
					<tr class="border-t-2 border-ink-200 bg-ink-50">
						<td
							colspan="4"
							class="px-3 py-2 text-end text-xs font-semibold text-ink-700 uppercase tracking-wider"
						>
							{{ __("Total") }}
						</td>
						<td
							class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
						>
							{{ fmtINR(po.grand_total) }}
						</td>
						<td></td>
					</tr>
				</tfoot>
			</table>
		</section>

		<!-- Taxes and Charges (ERPNext's Purchase Taxes and Charges): set on the order's form while
		     it is a Draft. -->
		<section
			v-if="po.taxes?.length"
			class="bg-white border border-ink-200 rounded-lg overflow-hidden mt-4"
			data-po-taxes
		>
			<div
				class="px-4 py-2 bg-ink-50 border-b border-ink-200 flex items-center justify-between gap-3"
			>
				<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
					{{ __("Taxes and charges") }}
				</h3>
				<span class="text-[11px] text-ink-500">{{
					po.taxes_and_charges || __("No template")
				}}</span>
			</div>
			<div class="overflow-x-auto">
				<table class="w-full text-xs">
					<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
						<tr>
							<th class="text-start px-3 py-2 w-10">#</th>
							<th class="text-start px-3 py-2">{{ __("Type") }}</th>
							<th class="text-start px-3 py-2">{{ __("Account head") }}</th>
							<th class="text-end px-3 py-2">{{ __("Tax rate") }}</th>
							<th class="text-end px-3 py-2">{{ __("Amount") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="(t, i) in po.taxes" :key="i" class="border-t border-ink-100">
							<td class="px-3 py-2 text-ink-500">{{ i + 1 }}</td>
							<td class="px-3 py-2 text-ink-700">{{ __(t.charge_type) }}</td>
							<td class="px-3 py-2 text-ink-900">{{ t.account_head }}</td>
							<td class="px-3 py-2 text-end tabular-nums text-ink-700">
								{{ t.charge_type === "Actual" ? "—" : `${t.rate}%` }}
							</td>
							<td class="px-3 py-2 text-end tabular-nums text-ink-900">
								{{ fmtINR(t.tax_amount) }}
							</td>
						</tr>
					</tbody>
				</table>
			</div>
		</section>

		<section
			class="bg-white border border-ink-200 rounded-lg overflow-hidden mt-4"
			data-po-terms
		>
			<header
				class="flex items-center justify-between px-4 py-2 bg-ink-50 border-b border-ink-200"
			>
				<div class="text-[11px] uppercase tracking-wider text-ink-600 font-medium">
					{{ __("Terms & conditions") }}
				</div>
				<span
					v-if="po.terms"
					class="text-[10px] px-1.5 py-0.5 bg-ink-100 text-ink-600"
					style="border-radius: 9999px"
				>
					{{ po.tc_name ? __("Template") : __("Manual") }}
				</span>
			</header>
			<div class="p-4">
				<RichTextEditor
					v-if="po.terms"
					:model-value="po.terms"
					:editable="false"
					min-height="auto"
				/>
				<p v-else class="text-sm text-ink-400">
					{{
						__(
							"No terms recorded. Edit the draft to add them; until then the standard delivery terms print."
						)
					}}
				</p>
			</div>
		</section>
		<PoHoldReasonModal
			:open="holdOpen"
			:po-id="po.name"
			:busy="busy"
			@close="onHoldClose"
			@confirm="onHoldConfirm"
		/>
		<PoRateUpdateModal
			:open="rateUpdate.open"
			:po-id="po.name"
			:rows="rateUpdate.rows"
			:threshold="rateUpdate.threshold"
			:busy="rateUpdate.busy"
			@close="rateUpdate.open = false"
			@confirm="onRateUpdateConfirm"
		/>
	</DeskPage>

	<div v-else class="px-3 py-2 text-sm text-ink-500">
		{{ loading ? __("Loading order…") : __("Purchase order not found.") }}
	</div>
</template>
