<script setup>
// Subcontractor Bill detail — Desk-styled to match the demo: summary strip, lines,
// Taxes & Charges table, side-by-side Retention/TDS/discount + the live waterfall, and
// Attachments. Real data throughout — company-scoped tax-template / account / expense pickers,
// a generated Purchase Invoice, and (on submit) a Desk Payment Entry link-out. Draft-editable.
// Each section is a component in components/subcontract/Bill*.vue; the page keeps the bill, its
// loads and every write (save, submit, workflow, payment, advances, cancel / amend / delete).

import { computed, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import { useBillAttachments } from "@/composables/useBillAttachments";
import {
	getBill,
	saveBill,
	submitBill,
	cancelBill,
	amendBill,
	deleteBill,
	recordBillPayment,
	listBillPayments,
	listBillPayAccounts,
	listPaymentModes,
	availableBillAdvances,
	linkBillAdvance,
	unlinkBillAdvance,
} from "@/data/subcontractApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import BillManpowerCheck from "@/components/subcontract/BillManpowerCheck.vue";
import BillNotices from "@/components/subcontract/BillNotices.vue";
import BillPaymentsTable from "@/components/subcontract/BillPaymentsTable.vue";
import BillSummaryStrip from "@/components/subcontract/BillSummaryStrip.vue";
import BillInvoiceReference from "@/components/subcontract/BillInvoiceReference.vue";
import BillLinesTable from "@/components/subcontract/BillLinesTable.vue";
import BillTaxesTable from "@/components/subcontract/BillTaxesTable.vue";
import BillBillingPanel from "@/components/subcontract/BillBillingPanel.vue";
import BillWaterfall from "@/components/subcontract/BillWaterfall.vue";
import BillAdvancesTable from "@/components/subcontract/BillAdvancesTable.vue";
import BillAttachments from "@/components/subcontract/BillAttachments.vue";
import BillPaymentModal from "@/components/subcontract/BillPaymentModal.vue";
import BillLinkAdvanceModal from "@/components/subcontract/BillLinkAdvanceModal.vue";
import { useWorkflow } from "@/composables/useWorkflow";
import { usePermissions } from "@/composables/usePermissions";
import { fmtINR } from "@/utils/format";
import { localToday } from "@/utils/pettyCash";
import { __ } from "@/utils/translate";
import { paymentNotice } from "@/composables/usePaymentReview";

const props = defineProps({ id: String });
const router = useRouter();
const confirmDialog = useConfirm();
// Gate the lifecycle actions by the persona's capability, not just docstatus — otherwise a
// read-only viewer (e.g. Director) sees Edit/Submit/Delete that the backend then 403s.
const { canEdit, canDelete, canSubmit, canCreate, canReadLevel } = usePermissions();
// A bill's money (rates, amounts, taxes, the totals and its payments) is permission level 1: the Site
// Engineer reads the bill's quantities, dates and status only (the server sends the money as null).
const canReadMoney = computed(() => canReadLevel("subcontractorBill", 1));

// Defer to an active Frappe Workflow on Subcontractor Bill when configured; the
// transition's submit still runs on_submit (which generates the Purchase Invoice),
// so the side effects are preserved. With no workflow, the plain Submit/Cancel show.
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Subcontractor Bill");

// Collapsible "Subcontractor Invoice reference" — opens by default once a reference is set.
const showRefs = ref(false);

const bill = ref(null);
// The manpower check re-reads after the bill changes (a save re-derives its lines).
const checkVersion = computed(() =>
	bill.value ? `${bill.value.docstatus}:${bill.value.gross}:${bill.value.date}` : ""
);
const busy = ref(false);
const savingBilling = ref(false);
const submitMsg = ref("");

// Discount is stored as two fields (percentage + amount); the UI toggles between them.
const discType = ref("%");
const discValue = ref(0);

async function load() {
	try {
		bill.value = await getBill(props.id);
		if (Number(bill.value.discount_amount) > 0) {
			discType.value = "₹";
			discValue.value = Number(bill.value.discount_amount);
		} else {
			discType.value = "%";
			discValue.value = Number(bill.value.additional_discount_percentage) || 0;
		}
		showRefs.value = !!(bill.value.supplier_invoice_no || bill.value.supplier_invoice_date);
		await refreshWorkflow(props.id);
	} catch (err) {
		showToast(err.message || __("Failed to load bill"), "error");
	}
}
watch(() => props.id, load, { immediate: true });

const isDraft = computed(() => bill.value?.docstatus === 0);
const isSubmitted = computed(() => bill.value?.docstatus === 1);
const isCancelled = computed(() => bill.value?.docstatus === 2);
const editable = computed(() => isDraft.value);
const payment = computed(
	() => bill.value?.payment || { paid: 0, outstanding: 0, invoiced: 0, status: "Unpaid" }
);
const retPct = computed(() => Number(bill.value?.retention_percent) || 0);
const taxRatePct = computed(() =>
	(bill.value?.taxes || []).reduce((a, t) => a + (Number(t.rate) || 0), 0)
);

const lifecycleLabel = computed(() =>
	wfActive.value ? wfState.value || bill.value?.status : bill.value?.status
);
const statusPills = computed(() => {
	if (!bill.value) return [];
	return isSubmitted.value
		? [lifecycleLabel.value, payment.value.status]
		: [lifecycleLabel.value];
});

// --- live waterfall (server is authoritative on save) ---
const wf = computed(() => {
	const b = bill.value;
	if (!b) return {};
	const gross = (b.lines || []).reduce((a, l) => a + (Number(l.this_period_amount) || 0), 0);
	const discBase = (base) =>
		Math.min(
			discType.value === "%"
				? (base * (Number(discValue.value) || 0)) / 100
				: Number(discValue.value) || 0,
			base
		);
	const netDiscount = b.additional_discount_on === "Net Total" ? discBase(gross) : 0;
	const taxable = Math.max(0, gross - netDiscount);
	const taxRows = (b.taxes || []).map((t) => ({
		...t,
		amount: (taxable * (Number(t.rate) || 0)) / 100,
	}));
	const tax = taxRows.reduce((a, t) => a + t.amount, 0);
	const grandTotal = taxable + tax;
	const grandDiscount = b.additional_discount_on === "Grand Total" ? discBase(grandTotal) : 0;
	const invoiceValue = grandTotal - grandDiscount;
	const tds = b.apply_tds ? (taxable * (Number(b.tds_rate) || 0)) / 100 : 0;
	const retention = (taxable * (Number(b.retention_percent) || 0)) / 100;
	const advance = Number(b.advance_recovery) || 0;
	const netPayable = Math.max(0, invoiceValue - tds - retention - advance);
	return {
		gross,
		netDiscount,
		grandDiscount,
		taxable,
		taxRows,
		tax,
		grandTotal,
		invoiceValue,
		tds,
		retention,
		advance,
		netPayable,
	};
});

async function saveBilling() {
	savingBilling.value = true;
	try {
		const b = bill.value;
		const payload = {
			name: b.name,
			is_direct: b.is_direct,
			work_order: b.work_order,
			subcontractor: b.subcontractor,
			project: b.project,
			date: b.date,
			supplier_invoice_no: b.supplier_invoice_no,
			supplier_invoice_date: b.supplier_invoice_date,
			bill_type: b.bill_type,
			retention_percent: b.retention_percent,
			taxes_and_charges: b.taxes_and_charges,
			tax_category: b.tax_category,
			apply_tds: b.apply_tds ? 1 : 0,
			tax_withholding_category: b.tax_withholding_category,
			additional_discount_on: b.additional_discount_on,
			additional_discount_percentage: discType.value === "%" ? discValue.value : 0,
			discount_amount: discType.value === "₹" ? discValue.value : 0,
			advance_recovery: b.advance_recovery,
			expense_account: b.expense_account,
			taxes: (b.taxes || []).map((t) => ({
				charge_type: t.charge_type,
				account_head: t.account_head,
				description: t.description,
				rate: t.rate,
			})),
		};
		if (b.is_direct)
			// The full code, not the label alone: the BOQ Actual joins on the group and item codes.
			payload.lines = (b.lines || []).map((l) => ({
				scope: l.scope,
				cost_code_type: l.cost_code_type,
				cost_code_group: l.cost_code_group,
				cost_code_item: l.cost_code_item,
				cost_code_label: l.cost_code_label,
				amount: l.this_period_amount,
			}));
		const saved = await saveBill(payload);
		bill.value = { ...saved };
		showToast(__("Billing saved."));
	} catch (err) {
		showToast(err.message || __("Failed to save"), "error");
	} finally {
		savingBilling.value = false;
	}
}

// --- actions ---
function onEdit() {
	router.push(`/subcontractor-bills/${bill.value.name}/edit`);
}
async function onSubmit() {
	if (wf.value.gross <= 0) {
		showToast(__("Nothing to bill — add a line with an amount."), "error");
		return;
	}
	const ok = await confirmDialog({
		title: __("Submit Bill {0}?", [bill.value.ra_no]),
		message: __(
			"This posts the bill and generates the Purchase Invoice for {0} net payable. A submitted bill is read-only.",
			[fmtINR(wf.value.netPayable)]
		),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	busy.value = true;
	try {
		bill.value = await submitBill(bill.value.name);
		submitMsg.value = __("Purchase Invoice {0} generated — bill submitted.", [
			bill.value.purchase_invoice,
		]);
	} catch (err) {
		showToast(err.message || __("Submit failed"), "error");
	} finally {
		busy.value = false;
	}
}
// Workflow-driven transition (only rendered when an active workflow governs the doctype).
// The transition that submits the doc runs on_submit, so the Purchase Invoice is still generated.
async function onWorkflowAction(action) {
	busy.value = true;
	try {
		await applyWorkflowAction(bill.value.name, action);
		await load();
		if (bill.value?.purchase_invoice) {
			submitMsg.value = __("Purchase Invoice {0} generated.", [bill.value.purchase_invoice]);
		}
		showToast(__("{0} done.", [action]));
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}
// --- payments: inline, minimalist (no Desk redirect) ---
const MODE_FALLBACK = ["Cash", "Cheque", "Bank Draft", "Wire Transfer"];
const payAccounts = ref([]);
const payModes = ref([]);
const payments = ref([]);

async function loadPayments() {
	if (!isSubmitted.value || !canReadMoney.value) {
		payments.value = [];
		return;
	}
	try {
		payments.value = await listBillPayments(bill.value.name);
	} catch {
		payments.value = [];
	}
}
watch(isSubmitted, loadPayments, { immediate: true });

const pay = ref({
	open: false,
	amount: null,
	account: "",
	date: "",
	mode_of_payment: "",
	reference_no: "",
	saving: false,
});
async function onMakePayment() {
	if (!payAccounts.value.length) {
		try {
			[payAccounts.value, payModes.value] = await Promise.all([
				listBillPayAccounts(),
				listPaymentModes(),
			]);
		} catch {
			/* fall back to the built-in modes; accounts stay empty and the field warns */
		}
	}
	if (!payModes.value.length) payModes.value = MODE_FALLBACK;
	pay.value = {
		open: true,
		amount: Number(payment.value.outstanding) || null,
		account:
			payAccounts.value.find((a) => a.account_type === "Bank")?.name ||
			payAccounts.value[0]?.name ||
			"",
		date: localToday(),
		mode_of_payment: payModes.value[0] || "",
		reference_no: "",
		saving: false,
	};
}
async function savePayment() {
	const amt = Number(pay.value.amount) || 0;
	if (amt <= 0) return showToast(__("Enter an amount greater than zero."), "error");
	if (amt > Number(payment.value.outstanding) + 0.01)
		return showToast(
			__("Can't exceed the outstanding {0}.", [fmtINR(payment.value.outstanding)]),
			"error"
		);
	if (!pay.value.account) return showToast(__("Pick the account to pay from."), "error");
	pay.value.saving = true;
	try {
		const res = await recordBillPayment({
			name: bill.value.name,
			amount: amt,
			date: pay.value.date,
			mode_of_payment: pay.value.mode_of_payment || undefined,
			paid_from: pay.value.account,
			reference_no: pay.value.reference_no || undefined,
		});
		pay.value.open = false;
		await load();
		await loadPayments();
		showToast(paymentNotice(res, __("Payment recorded.")));
	} catch (err) {
		showToast(err.message || __("Payment failed"), "error");
	} finally {
		pay.value.saving = false;
	}
}

// --- advance payments: adjust the subcontractor's on-account advances against this bill.
// The bill has no Purchase Invoice until submit, so advance linking is submitted-only. ---
const availableAdvances = ref([]);
const linkedAdvances = computed(() => bill.value?.advances || []);
const advanceAdjusted = computed(() => Number(bill.value?.advance_adjusted) || 0);
const unlinkedTotal = computed(() =>
	availableAdvances.value.reduce((a, x) => a + Number(x.unallocated || 0), 0)
);
// Linking / unlinking posts against the bill's Purchase Invoice: offered, like Make Payment, to
// whoever may record advances (the Supplier Bill page gates it the same way).
const canLinkAdv = computed(() => isSubmitted.value && canReadMoney.value && canCreate("advance"));
const advAlloc = reactive({});
const adv = ref({ open: false, msg: "", error: "", saving: "" });
async function loadAdvances() {
	if (!isSubmitted.value || !canReadMoney.value) {
		availableAdvances.value = [];
		return;
	}
	try {
		availableAdvances.value = await availableBillAdvances(bill.value.name);
	} catch {
		availableAdvances.value = [];
	}
}
watch(isSubmitted, loadAdvances, { immediate: true });
function suggestAllocations() {
	for (const a of availableAdvances.value)
		advAlloc[a.payment_entry] = Math.min(
			Number(a.unallocated),
			Number(payment.value.outstanding) || 0
		);
}
function openLinkAdvance() {
	adv.value.error = "";
	adv.value.msg = "";
	suggestAllocations();
	adv.value.open = true;
}
async function doLink(a) {
	const amt = Number(advAlloc[a.payment_entry]) || 0;
	if (amt <= 0) {
		adv.value.error = __("Enter an amount greater than zero.");
		return;
	}
	if (amt > Number(a.unallocated) + 0.01) {
		adv.value.error = __("Only {0} is unadjusted on {1}.", [
			fmtINR(a.unallocated),
			a.payment_entry,
		]);
		return;
	}
	adv.value.saving = a.payment_entry;
	adv.value.error = "";
	try {
		await linkBillAdvance({
			name: bill.value.name,
			payment_entry: a.payment_entry,
			amount: amt,
		});
		adv.value.open = false;
		await load();
		await loadPayments();
		await loadAdvances();
		adv.value.msg = __("Linked {0} from {1} — outstanding is now {2}.", [
			fmtINR(amt),
			a.payment_entry,
			fmtINR(payment.value.outstanding),
		]);
		showToast(__("Advance linked."));
	} catch (err) {
		adv.value.error = err.message || __("Could not link the advance.");
	} finally {
		adv.value.saving = "";
	}
}
async function unlinkAdvance(row) {
	const ok = await confirmDialog({
		title: __("Unlink advance?"),
		message: __("Return {0} to {1}'s unallocated balance? The net payable goes back up.", [
			fmtINR(row.allocated),
			row.payment_entry,
		]),
		confirmLabel: __("Unlink"),
	});
	if (!ok) return;
	adv.value.msg = "";
	try {
		await unlinkBillAdvance({ name: bill.value.name, payment_entry: row.payment_entry });
		await load();
		await loadPayments();
		await loadAdvances();
		showToast(__("Advance unlinked."));
	} catch (err) {
		showToast(err.message || __("Unlink failed"), "error");
	}
}
async function onCancel() {
	const ok = await confirmDialog({
		title: __("Cancel Bill {0}?", [bill.value.ra_no]),
		message: __("This cancels the bill and its Purchase Invoice, reversing the postings."),
		confirmLabel: __("Cancel bill"),
		destructive: true,
	});
	if (!ok) return;
	busy.value = true;
	try {
		bill.value = await cancelBill(bill.value.name);
		showToast(__("Bill cancelled."));
	} catch (err) {
		showToast(err.message || __("Cancel failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onAmend() {
	busy.value = true;
	try {
		const res = await amendBill(bill.value.name);
		showToast(__("Amended — a fresh draft was created."));
		router.push(`/subcontractor-bills/${res.name}`);
	} catch (err) {
		showToast(err.message || __("Amend failed"), "error");
	} finally {
		busy.value = false;
	}
}
async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete Bill {0}?", [bill.value.ra_no]),
		message: isCancelled.value
			? __("This cancelled bill will be removed permanently.")
			: __("This draft bill will be removed permanently."),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deleteBill(bill.value.name);
		router.push("/subcontractor-bills");
	} catch (err) {
		showToast(err.message || __("Delete failed"), "error");
	}
}

// --- attachments (real Frappe File on the bill) ---
const { attachments, uploading, onFilesPicked, onDeleteFile } = useBillAttachments(
	props.id,
	confirmDialog
);

const breadcrumbs = computed(() => [
	{ label: "BuildSuite Core", to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Subcontractor Bills"), to: "/subcontractor-bills" },
	{ label: bill.value?.name || props.id },
]);
</script>

<template>
	<DeskPage
		v-if="bill"
		:title="__('Subcontractor Bill {0}', [bill.ra_no])"
		:subtitle="`${bill.name} · ${bill.subcontractor_name || bill.subcontractor} · ${
			bill.project_name || bill.project
		}`"
		:breadcrumbs="breadcrumbs"
		:status="statusPills"
	>
		<template #actions>
			<button
				v-if="isDraft && canEdit('subcontractorBill')"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onEdit"
			>
				{{ __("Edit") }}
			</button>
			<!-- Plain docstatus lifecycle (no workflow configured) -->
			<button
				v-if="!wfActive && isDraft && canSubmit('subcontractorBill')"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onSubmit"
			>
				{{ __("Submit") }}
			</button>
			<button
				v-if="
					isSubmitted &&
					canReadMoney &&
					payment.status !== 'Paid' &&
					canCreate('advance')
				"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				@click="onMakePayment"
			>
				{{ __("Make Payment") }}
			</button>
			<button
				v-if="!wfActive && isSubmitted && canSubmit('subcontractorBill')"
				type="button"
				class="text-xs px-2.5 py-1 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onCancel"
			>
				{{ __("Cancel") }}
			</button>
			<!-- Workflow transitions (active workflow) -->
			<button
				v-for="t in wfActive ? wfTransitions : []"
				:key="t.action"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onWorkflowAction(t.action)"
			>
				{{ __(t.action) }}
			</button>
			<button
				v-if="isCancelled && canCreate('subcontractorBill')"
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
				v-if="!isSubmitted && canDelete('subcontractorBill')"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onDelete"
			>
				{{ __("Delete") }}
			</button>
		</template>

		<BillNotices
			:bill="bill"
			:is-cancelled="isCancelled"
			:is-submitted="isSubmitted"
			:submit-msg="submitMsg"
			:payment="payment"
			:adv="adv"
			:can-link-adv="canLinkAdv"
			:available-advances="availableAdvances"
			:unlinked-total="unlinkedTotal"
			:money="canReadMoney"
			@link-advance="openLinkAdvance"
		/>

		<BillPaymentsTable v-if="canReadMoney" :is-submitted="isSubmitted" :payments="payments" />

		<BillSummaryStrip :bill="bill" :wf="wf" :ret-pct="retPct" :money="canReadMoney" />

		<BillInvoiceReference v-model:show-refs="showRefs" :bill="bill" :editable="editable" />

		<BillLinesTable :bill="bill" :wf="wf" :money="canReadMoney" />

		<!-- Claimed against the daily manpower log -->
		<BillManpowerCheck
			v-if="!bill.is_direct && bill.work_order"
			:bill="bill.name"
			:version="checkVersion"
		/>

		<BillTaxesTable v-if="canReadMoney" :bill="bill" :editable="editable" :wf="wf" />

		<!-- Retention/TDS/discount + waterfall -->
		<section v-if="canReadMoney" class="mt-4 grid grid-cols-1 lg:grid-cols-2 gap-4">
			<BillBillingPanel
				v-model:disc-type="discType"
				v-model:disc-value="discValue"
				:bill="bill"
				:editable="editable"
				:saving-billing="savingBilling"
				@save="saveBilling"
			/>

			<BillWaterfall
				:bill="bill"
				:wf="wf"
				:tax-rate-pct="taxRatePct"
				:advance-adjusted="advanceAdjusted"
				:is-submitted="isSubmitted"
				:payment="payment"
			/>
		</section>

		<BillAdvancesTable
			v-if="canReadMoney"
			:bill="bill"
			:is-submitted="isSubmitted"
			:linked-advances="linkedAdvances"
			:available-advances="availableAdvances"
			:advance-adjusted="advanceAdjusted"
			:unlinked-total="unlinkedTotal"
			:can-link-adv="canLinkAdv"
			@link-advance="openLinkAdvance"
			@unlink="unlinkAdvance"
		/>

		<BillAttachments
			:attachments="attachments"
			:can-attach="canEdit('subcontractorBill')"
			:uploading="uploading"
			@files-picked="onFilesPicked"
			@delete-file="onDeleteFile"
		/>

		<BillPaymentModal
			:pay="pay"
			:bill="bill"
			:payment="payment"
			:pay-accounts="payAccounts"
			:pay-modes="payModes"
			@save="savePayment"
		/>

		<BillLinkAdvanceModal
			:adv="adv"
			:bill="bill"
			:payment="payment"
			:available-advances="availableAdvances"
			:adv-alloc="advAlloc"
			@link="doLink"
		/>
	</DeskPage>
</template>
