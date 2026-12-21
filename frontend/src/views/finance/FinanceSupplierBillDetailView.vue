<script setup>
// Project Finance › Bills › Supplier bill detail — a full page over one ERPNext Purchase
// Invoice. Summary strip, item lines, payments, supplier-advance adjustment, and the docstatus
// lifecycle: Submit/Delete/Edit (Draft), Pay/Cancel (Submitted). Pay = a real Payment Entry
// from a Bank/Cash account. Mirrors the customer-invoice detail (payable side).
// The sections and dialogs live in components/finance/SupplierBill*.vue; the page keeps the bill,
// its load (and the attachment list, which loads with it), the lifecycle actions and the dialogs'
// open state.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import { useDocTypeList } from "@/composables/useDocTypeList";
import {
	getSupplierBill,
	submitSupplierBill,
	cancelSupplierBill,
	deleteSupplierBill,
	listSupplierBillPayments,
	listBillPayAccounts,
	listSupplierBillPaymentModes,
	availableSupplierBillAdvances,
	unlinkSupplierBillAdvance,
} from "@/data/supplierBillApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import SupplierBillActions from "@/components/finance/SupplierBillActions.vue";
import SupplierBillSummary from "@/components/finance/SupplierBillSummary.vue";
import SupplierBillItems from "@/components/finance/SupplierBillItems.vue";
import SupplierBillTaxes from "@/components/finance/SupplierBillTaxes.vue";
import SupplierBillTotals from "@/components/finance/SupplierBillTotals.vue";
import SupplierBillPayments from "@/components/finance/SupplierBillPayments.vue";
import SupplierBillTerms from "@/components/finance/SupplierBillTerms.vue";
import SupplierBillAttachments from "@/components/finance/SupplierBillAttachments.vue";
import SupplierBillFilePreview from "@/components/finance/SupplierBillFilePreview.vue";
import SupplierBillPayModal from "@/components/finance/SupplierBillPayModal.vue";
import SupplierBillLinkAdvanceModal from "@/components/finance/SupplierBillLinkAdvanceModal.vue";
import { useWorkflow } from "@/composables/useWorkflow";
import { usePermissions } from "@/composables/usePermissions";
import { useSupplierBillTotals } from "@/composables/useSupplierBillTotals";
import { fmtDate, fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";
import { paymentNotice } from "@/composables/usePaymentReview";
import { usePageTitle } from "@/composables/usePageTitle";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const confirmDialog = useConfirm();
const { canCreate } = usePermissions();

// Defer to an active Frappe Workflow on Purchase Invoice when one is configured;
// otherwise the plain docstatus Submit/Cancel buttons render as before.
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Purchase Invoice");

const bill = ref(null);
usePageTitle(() => bill.value?.name);
const payments = ref([]);
const availableAdvances = ref([]);
const loading = ref(true);
// Every figure on a bill is in that bill's own currency — format them all with it (identical to
// the company currency for a domestic bill).
const fmtDoc = (v) => fmtCurrency(v, bill.value?.currency);
async function load() {
	loading.value = true;
	try {
		bill.value = await getSupplierBill(props.id);
		payments.value =
			bill.value.docstatus === 1 ? await listSupplierBillPayments(props.id) : [];
		// On-account advances to this supplier that can still be adjusted (draft or submitted).
		availableAdvances.value =
			bill.value.docstatus === 2 ? [] : await availableSupplierBillAdvances(props.id);
		await refreshWorkflow(props.id);
	} catch (err) {
		showToast(err.message || __("Failed to load bill"), "error");
	} finally {
		loading.value = false;
	}
}
watch(() => props.id, load, { immediate: true });

const isDraft = computed(() => bill.value?.docstatus === 0);
const isSubmitted = computed(() => bill.value?.docstatus === 1);
const state = computed(() => {
	if (!bill.value) return "";
	if (bill.value.docstatus === 2) return "Cancelled";
	if (bill.value.docstatus === 1) return "Submitted";
	return "Draft";
});
const payment = computed(
	() => bill.value?.payment || { invoiced: 0, paid: 0, outstanding: 0, status: "Draft" }
);
const lifecycleLabel = computed(() =>
	wfActive.value ? wfState.value || state.value : state.value
);
const statusPills = computed(() => {
	if (!bill.value) return [];
	return isSubmitted.value
		? [lifecycleLabel.value, payment.value.status]
		: [lifecycleLabel.value];
});

const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Bills"), to: "/project-finance/bills" },
	{ label: props.id },
];

// --- lifecycle ---
const busy = ref(false);
async function onSubmit() {
	const ok = await confirmDialog({
		title: __("Submit bill?"),
		message: __("Submit {0} ({1})? It posts the payable and can then be paid.", [
			bill.value.name,
			fmtDoc(bill.value.grand_total),
		]),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	busy.value = true;
	try {
		await submitSupplierBill(bill.value.name);
		await load();
		showToast(__("Submitted."));
	} catch (err) {
		showToast(err.message || __("Submit failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onCancel() {
	const ok = await confirmDialog({
		title: __("Cancel bill?"),
		message: __("Cancel {0}? Its payable and any allocations are reversed.", [
			bill.value.name,
		]),
		confirmLabel: __("Cancel bill"),
		cancelLabel: __("Keep"),
		destructive: true,
	});
	if (!ok) return;
	busy.value = true;
	try {
		await cancelSupplierBill(bill.value.name);
		await load();
		showToast(__("Cancelled."));
	} catch (err) {
		showToast(err.message || __("Cancel failed"), "error");
	} finally {
		busy.value = false;
	}
}
// Workflow-driven transition (only rendered when an active workflow governs the doctype).
async function onWorkflowAction(action) {
	busy.value = true;
	try {
		await applyWorkflowAction(bill.value.name, action);
		await load();
		showToast(__("{0} done.", [action]));
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete draft?"),
		message: __("Permanently delete {0}?", [bill.value.name]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deleteSupplierBill(bill.value.name);
		showToast(__("Deleted."));
		router.push("/project-finance/bills");
	} catch (err) {
		showToast(err.message || __("Delete failed"), "error");
	}
}
function onPrint() {
	// Opens ERPNext's native Purchase Invoice print view in a new tab.
	window.open(
		`/printview?doctype=Purchase%20Invoice&name=${encodeURIComponent(
			bill.value.name
		)}&trigger_print=1`,
		"_blank"
	);
}

// --- pay ---
// The dialog (SupplierBillPayModal) opens once the pay-from accounts and modes are loaded, so it
// starts with the bill's outstanding, the first Bank account and the first mode.
const payOpen = ref(false);
const payAccounts = ref([]);
const payModes = ref([]);
async function openPay() {
	if (!payAccounts.value.length) {
		try {
			// The bill's own company's accounts: it follows the bill's project, not the
			// user's default, and the payment must come from an account of that company.
			[payAccounts.value, payModes.value] = await Promise.all([
				listBillPayAccounts(bill.value.company),
				listSupplierBillPaymentModes(),
			]);
		} catch {
			/* fall through */
		}
	}
	payOpen.value = true;
}
async function onPaid(res) {
	payOpen.value = false;
	await load();
	showToast(paymentNotice(res, __("Payment made.")));
}

// --- advance payments (ERPNext-native adjustment) ---
// Draft adjusts via the Purchase Invoice `advances` table; Submitted via Payment Reconciliation.
const linkedAdvances = computed(() => bill.value?.advances || []);
const advanceAdjusted = computed(() => Number(bill.value?.advance_adjusted) || 0);

const { tds, waterfall } = useSupplierBillTotals(bill);
const unlinkedTotal = computed(() =>
	availableAdvances.value.reduce((a, x) => a + Number(x.unallocated || 0), 0)
);
const canLink = computed(() => bill.value && bill.value.docstatus !== 2);
// Amount still owed the advance can settle: outstanding (submitted) or grand − advances (draft).
const remainingOutstanding = computed(() => {
	if (!bill.value) return 0;
	if (isSubmitted.value) return Number(payment.value.outstanding) || 0;
	return Math.max(Number(bill.value.grand_total) - advanceAdjusted.value, 0);
});

const adv = ref({ open: false, msg: "" });
function openLinkAdvance() {
	adv.value.msg = "";
	adv.value.open = true;
}
async function onAdvanceLinked({ payment_entry, amount }) {
	adv.value.open = false;
	await load();
	adv.value.msg = __("Linked {0} from {1} — outstanding is now {2}.", [
		fmtDoc(amount),
		payment_entry,
		fmtDoc(remainingOutstanding.value),
	]);
	showToast(__("Advance linked."));
}
async function unlinkAdvance(row) {
	const ok = await confirmDialog({
		title: __("Unlink advance?"),
		message: __("Return {0} to {1}'s unallocated balance? The net payable goes back up.", [
			fmtDoc(row.allocated),
			row.payment_entry,
		]),
		confirmLabel: __("Unlink"),
	});
	if (!ok) return;
	adv.value.msg = "";
	try {
		await unlinkSupplierBillAdvance({
			name: bill.value.name,
			payment_entry: row.payment_entry,
		});
		await load();
		showToast(__("Advance unlinked."));
	} catch (err) {
		showToast(err.message || __("Unlink failed"), "error");
	}
}

// --- attachments (native Frappe File on the underlying Purchase Invoice) ---
// props.id is the Purchase Invoice name, so files attach to it directly — the
// same native model the Desk uses, visible from both the SPA and the Desk sidebar.
const filesRes = useDocTypeList("File", {
	fields: ["name", "file_name", "file_url", "file_size", "creation", "owner"],
	filters: [
		["attached_to_doctype", "=", "Purchase Invoice"],
		["attached_to_name", "=", props.id],
	],
	orderBy: "creation desc",
	pageLength: 0,
	cache: `buildsuite-supplier-bill-files-${props.id}`,
});
const attachments = computed(() => filesRes.data || []);
// Image / PDF preview (SupplierBillFilePreview), opened from the attachments section.
const preview = ref(null);
</script>

<template>
	<DeskPage
		:title="bill ? bill.name : id"
		:subtitle="
			bill ? __('Billed {0} · due {1}', [fmtDate(bill.date), fmtDate(bill.due_date)]) : ''
		"
		:breadcrumbs="breadcrumbs"
	>
		<template v-if="bill" #actions>
			<SupplierBillActions
				:bill="bill"
				:status-pills="statusPills"
				:payment="payment"
				:is-draft="isDraft"
				:is-submitted="isSubmitted"
				:busy="busy"
				:wf-active="wfActive"
				:wf-transitions="wfTransitions"
				@print="onPrint"
				@delete="onDelete"
				@submit="onSubmit"
				@pay="openPay"
				@cancel="onCancel"
				@workflow-action="onWorkflowAction"
			/>
		</template>

		<div v-if="!bill" class="py-16 text-center text-sm text-ink-400">
			{{ loading ? __("Loading…") : __("Bill not found.") }}
		</div>
		<div v-else class="space-y-4">
			<!-- draft / cancelled notice -->
			<div
				v-if="state === 'Draft'"
				class="px-4 py-2.5 bg-warning-50 border border-warning-200 rounded-lg text-sm text-warning-700"
			>
				{{
					__(
						"Draft — not posted yet. Submit it to make it a payable and enable payment."
					)
				}}
			</div>
			<div
				v-if="state === 'Cancelled'"
				class="px-4 py-2.5 bg-danger-50 border border-danger-200 rounded-lg text-sm text-danger-700"
			>
				{{ __("Cancelled — no longer a payable and excluded from costs.") }}
			</div>

			<!-- advance linked confirmation -->
			<div
				v-if="adv.msg"
				class="px-4 py-2.5 bg-success-50 border border-success-200 rounded-md text-xs text-success-700 flex items-center gap-2"
			>
				<span class="text-sm">✓</span><span class="font-medium">{{ adv.msg }}</span>
			</div>

			<!-- unlinked-advance suggestion -->
			<div
				v-if="
					canLink &&
					availableAdvances.length &&
					remainingOutstanding > 0.01 &&
					canCreate('advance')
				"
				class="px-4 py-2.5 bg-info-50 border border-info-200 rounded-md text-xs text-ink-700 flex items-center justify-between gap-3 flex-wrap"
			>
				<span>
					<span class="font-medium text-ink-900">{{
						availableAdvances.length === 1
							? __("{0} has {1} in unlinked advance payment", [
									bill.supplier_name,
									fmtDoc(unlinkedTotal),
							  ])
							: __("{0} has {1} in unlinked advance payments", [
									bill.supplier_name,
									fmtDoc(unlinkedTotal),
							  ])
					}}</span>
					{{
						availableAdvances.length === 1
							? __("— link it to this bill to settle the payable.")
							: __("— link them to this bill to settle the payable.")
					}}
				</span>
				<button
					type="button"
					class="text-xs px-2.5 py-1 border border-info-200 bg-white hover:bg-info-50 text-info-700 font-medium flex-shrink-0 rounded-md"
					@click="openLinkAdvance"
				>
					{{ __("Link advance →") }}
				</button>
			</div>

			<SupplierBillSummary
				:bill="bill"
				:payment="payment"
				:state="state"
				:is-submitted="isSubmitted"
			/>
			<SupplierBillItems :bill="bill" />
			<SupplierBillTaxes :bill="bill" :waterfall="waterfall" />
			<SupplierBillTotals
				:bill="bill"
				:payment="payment"
				:tds="tds"
				:waterfall="waterfall"
				:advance-adjusted="advanceAdjusted"
				:is-submitted="isSubmitted"
			/>
			<SupplierBillPayments
				:bill="bill"
				:payments="payments"
				:linked-advances="linkedAdvances"
				:available-advances="availableAdvances"
				:can-link="canLink"
				:advance-adjusted="advanceAdjusted"
				:unlinked-total="unlinkedTotal"
				@link-advance="openLinkAdvance"
				@unlink="unlinkAdvance"
			/>
			<SupplierBillTerms :bill="bill" />
			<SupplierBillAttachments
				:bill-id="id"
				:attachments="attachments"
				@reload="filesRes.reload?.()"
				@preview="preview = $event"
			/>
		</div>

		<SupplierBillFilePreview v-if="preview" :preview="preview" @close="preview = null" />

		<SupplierBillPayModal
			v-if="payOpen"
			:bill="bill"
			:payment="payment"
			:pay-accounts="payAccounts"
			:pay-modes="payModes"
			@close="payOpen = false"
			@paid="onPaid"
		/>

		<SupplierBillLinkAdvanceModal
			v-if="adv.open"
			:bill="bill"
			:available-advances="availableAdvances"
			:remaining-outstanding="remainingOutstanding"
			@close="adv.open = false"
			@linked="onAdvanceLinked"
		/>
	</DeskPage>
</template>
