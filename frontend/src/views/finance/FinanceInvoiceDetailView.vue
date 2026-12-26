<script setup>
// Project Finance › Invoice detail — a full page over one ERPNext Sales Invoice. Summary
// strip, item lines, taxes, receipts, and the docstatus lifecycle: Submit/Delete (Draft),
// Receive/Cancel (Submitted). Payment is a real Payment Entry into a Bank/Cash account.
import { computed, defineAsyncComponent, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import {
	getInvoice,
	submitInvoice,
	cancelInvoice,
	deleteInvoice,
	recordInvoiceReceipt,
	listInvoiceReceipts,
	listDepositAccounts,
	listInvoicePaymentModes,
	availableInvoiceAdvances,
	linkInvoiceAdvance,
	unlinkInvoiceAdvance,
} from "@/data/invoiceApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useWorkflow } from "@/composables/useWorkflow";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate, fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";
import { paymentNotice } from "@/composables/usePaymentReview";
import { usePageTitle } from "@/composables/usePageTitle";
// Heavy (TipTap) — loaded only when the invoice has terms to show.
const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const confirmDialog = useConfirm();
const { canEdit, canDelete, canSubmit, canCreate } = usePermissions();

// If a site configures an active Frappe Workflow for Sales Invoice, the lifecycle
// buttons below defer to it: Submit/Cancel are replaced by the workflow's allowed
// transitions for this user + state. With no workflow, `wfActive` stays false and
// the plain docstatus buttons render as before.
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Sales Invoice");

const inv = ref(null);
usePageTitle(() => inv.value?.name);
const receipts = ref([]);
const availableAdvances = ref([]);
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		inv.value = await getInvoice(props.id);
		receipts.value = inv.value.docstatus === 1 ? await listInvoiceReceipts(props.id) : [];
		// On-account advances from this customer that can still be adjusted (draft or submitted).
		availableAdvances.value =
			inv.value.docstatus === 2 ? [] : await availableInvoiceAdvances(props.id);
		// Probe for a workflow + refresh the available transitions for this state/user.
		await refreshWorkflow(props.id);
	} catch (err) {
		showToast(err.message || __("Failed to load invoice"), "error");
	} finally {
		loading.value = false;
	}
}
watch(() => props.id, load, { immediate: true });

const isDraft = computed(() => inv.value?.docstatus === 0);
const isSubmitted = computed(() => inv.value?.docstatus === 1);
const isCancelled = computed(() => inv.value?.docstatus === 2);
const state = computed(() => {
	if (!inv.value) return "";
	if (inv.value.docstatus === 2) return "Cancelled";
	if (inv.value.docstatus === 1) return "Submitted";
	return "Draft";
});
const payment = computed(
	() => inv.value?.payment || { invoiced: 0, received: 0, outstanding: 0, status: "Draft" }
);
// Lifecycle label: the workflow state when a workflow governs the doc, else the
// docstatus-derived label. The payment pill is independent of the workflow.
const lifecycleLabel = computed(() =>
	wfActive.value ? wfState.value || state.value : state.value
);
const statusPills = computed(() => {
	if (!inv.value) return [];
	return isSubmitted.value
		? [lifecycleLabel.value, payment.value.status]
		: [lifecycleLabel.value];
});

const breadcrumbs = [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Invoices"), to: "/project-finance/invoices" },
	{ label: props.id },
];

// --- lifecycle ---
const busy = ref(false);
async function onSubmit() {
	const ok = await confirmDialog({
		title: __("Submit invoice?"),
		message: __("Submit {0} ({1})? It posts the receivable and counts as income.", [
			inv.value.name,
			fmtINR(payment.value.invoiced || inv.value.grand_total),
		]),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	busy.value = true;
	try {
		await submitInvoice(inv.value.name);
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
		title: __("Cancel invoice?"),
		message: __("Cancel {0}? Its receivable and any allocations are reversed.", [
			inv.value.name,
		]),
		confirmLabel: __("Cancel invoice"),
		cancelLabel: __("Keep"),
		destructive: true,
	});
	if (!ok) return;
	busy.value = true;
	try {
		await cancelInvoice(inv.value.name);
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
		await applyWorkflowAction(inv.value.name, action);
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
		title: __("Delete invoice?"),
		message: __("Permanently delete {0}?", [inv.value.name]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await deleteInvoice(inv.value.name);
		showToast(__("Deleted."));
		router.push("/project-finance/invoices");
	} catch (err) {
		showToast(err.message || __("Delete failed"), "error");
	}
}
function onPrint() {
	// Route to the in-app print view (a formatted invoice preview inside the SPA, like the
	// Work Order print) — the user reviews it, then Export PDF runs window.print(). Cancelled
	// invoices aren't printable (button disabled); guard the direct call too.
	if (isCancelled.value) return;
	router.push(`/project-finance/invoices/${inv.value.name}/print`);
}

// --- receive ---
const rec = ref({
	open: false,
	amount: null,
	deposit_to: "",
	date: "",
	mode_of_payment: "",
	reference_no: "",
	saving: false,
});
const depositAccounts = ref([]);
const payModes = ref([]);
async function openReceive() {
	if (!depositAccounts.value.length) {
		try {
			[depositAccounts.value, payModes.value] = await Promise.all([
				listDepositAccounts(),
				listInvoicePaymentModes(),
			]);
		} catch {
			/* fall through */
		}
	}
	rec.value = {
		open: true,
		amount: Number(payment.value.outstanding) || null,
		deposit_to:
			depositAccounts.value.find((a) => a.account_type === "Bank")?.name ||
			depositAccounts.value[0]?.name ||
			"",
		date: new Date().toISOString().slice(0, 10),
		mode_of_payment: payModes.value[0] || "",
		reference_no: "",
		saving: false,
	};
}
async function saveReceive() {
	const amt = Number(rec.value.amount) || 0;
	if (amt <= 0) return showToast(__("Enter an amount greater than zero."), "error");
	if (amt > Number(payment.value.outstanding) + 0.01)
		return showToast(
			__("Can't exceed the outstanding {0}.", [fmtINR(payment.value.outstanding)]),
			"error"
		);
	if (!rec.value.deposit_to) return showToast(__("Pick the account to deposit into."), "error");
	rec.value.saving = true;
	try {
		const res = await recordInvoiceReceipt({
			name: inv.value.name,
			amount: amt,
			date: rec.value.date,
			mode_of_payment: rec.value.mode_of_payment || undefined,
			deposit_to: rec.value.deposit_to,
			reference_no: rec.value.reference_no || undefined,
		});
		rec.value.open = false;
		await load();
		showToast(paymentNotice(res, __("Payment received.")));
	} catch (err) {
		showToast(err.message || __("Receipt failed"), "error");
	} finally {
		rec.value.saving = false;
	}
}

// --- advance payments (ERPNext-native adjustment) ---
// Draft adjusts via the Sales Invoice `advances` table; Submitted via Payment Reconciliation.
const linkedAdvances = computed(() => inv.value?.advances || []);
const advanceAdjusted = computed(() => Number(inv.value?.advance_adjusted) || 0);
const unlinkedTotal = computed(() =>
	availableAdvances.value.reduce((a, x) => a + Number(x.unallocated || 0), 0)
);
const canLink = computed(() => inv.value && inv.value.docstatus !== 2);
// Amount still owed the advance can settle: outstanding (submitted) or grand − advances (draft).
const remainingOutstanding = computed(() => {
	if (!inv.value) return 0;
	if (isSubmitted.value) return Number(payment.value.outstanding) || 0;
	return Math.max(Number(inv.value.grand_total) - advanceAdjusted.value, 0);
});

const adv = ref({ open: false, msg: "", error: "", saving: "" });
const advAlloc = reactive({});
function suggestAllocations() {
	for (const a of availableAdvances.value)
		advAlloc[a.payment_entry] = Math.min(Number(a.unallocated), remainingOutstanding.value);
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
		await linkInvoiceAdvance({
			name: inv.value.name,
			payment_entry: a.payment_entry,
			amount: amt,
		});
		adv.value.open = false;
		await load();
		adv.value.msg = __("Adjusted {0} from {1} — outstanding is now {2}.", [
			fmtINR(amt),
			a.payment_entry,
			fmtINR(remainingOutstanding.value),
		]);
		showToast(__("Advance adjusted."));
	} catch (err) {
		adv.value.error = err.message || __("Could not link the advance.");
	} finally {
		adv.value.saving = "";
	}
}
async function unlinkAdvance(row) {
	const ok = await confirmDialog({
		title: __("Unlink advance?"),
		message: __(
			"Return {0} to {1}'s unallocated balance? The invoice's outstanding goes back up.",
			[fmtINR(row.allocated), row.payment_entry]
		),
		confirmLabel: __("Unlink"),
	});
	if (!ok) return;
	adv.value.msg = "";
	try {
		await unlinkInvoiceAdvance({ name: inv.value.name, payment_entry: row.payment_entry });
		await load();
		showToast(__("Advance unlinked."));
	} catch (err) {
		showToast(err.message || __("Unlink failed"), "error");
	}
}
</script>

<template>
	<DeskPage
		:title="inv ? inv.name : id"
		:subtitle="
			inv ? __('Invoiced {0} · due {1}', [fmtDate(inv.date), fmtDate(inv.due_date)]) : ''
		"
		:breadcrumbs="breadcrumbs"
	>
		<template v-if="inv" #actions>
			<div class="flex items-center gap-2">
				<StatusBadge v-for="s in statusPills" :key="s" :status="s" size="xs" />
				<button
					type="button"
					class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-white"
					:disabled="isCancelled"
					:title="
						isCancelled
							? __('A cancelled invoice can\'t be printed')
							: __('Preview and print the invoice')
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
					v-if="(isDraft || isCancelled) && canDelete('salesInvoice')"
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-danger-600 rounded-md"
					:disabled="busy"
					@click="onDelete"
				>
					{{ __("Delete") }}
				</button>
				<button
					v-if="isDraft && canEdit('salesInvoice')"
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
					@click="router.push(`/project-finance/invoices/${inv.name}/edit`)"
				>
					{{ __("Edit") }}
				</button>
				<!-- Plain docstatus lifecycle (no workflow configured) -->
				<button
					v-if="!wfActive && isDraft && canSubmit('salesInvoice')"
					type="button"
					class="text-xs desk-save-btn"
					:disabled="busy"
					@click="onSubmit"
				>
					{{ __("Submit") }}
				</button>
				<button
					v-if="isSubmitted && payment.outstanding > 0.01 && canCreate('advance')"
					type="button"
					class="text-xs desk-save-btn"
					:disabled="busy"
					@click="openReceive"
				>
					{{ __("Receive payment") }}
				</button>
				<button
					v-if="!wfActive && isSubmitted && canSubmit('salesInvoice')"
					type="button"
					class="text-xs px-3 py-1.5 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium rounded-md"
					:disabled="busy"
					@click="onCancel"
				>
					{{ __("Cancel") }}
				</button>
				<!-- Workflow transitions (active workflow) — one button per action the
				     signed-in user may take from the current state -->
				<button
					v-for="t in wfActive ? wfTransitions : []"
					:key="t.action"
					type="button"
					class="text-xs desk-save-btn"
					:disabled="busy"
					@click="onWorkflowAction(t.action)"
				>
					{{ __(t.action) }}
				</button>
			</div>
		</template>

		<div v-if="!inv" class="py-16 text-center text-sm text-ink-400">
			{{ loading ? __("Loading…") : __("Invoice not found.") }}
		</div>
		<div v-else class="space-y-4">
			<!-- draft / cancelled notice -->
			<div
				v-if="state === 'Draft'"
				class="px-4 py-2.5 bg-warning-50 border border-warning-200 rounded-lg text-sm text-warning-700"
			>
				{{
					__(
						"Draft — not posted yet. Submit it to make it a receivable and enable payment receipt."
					)
				}}
			</div>
			<div
				v-if="state === 'Cancelled'"
				class="px-4 py-2.5 bg-danger-50 border border-danger-200 rounded-lg text-sm text-danger-700"
			>
				{{ __("Cancelled — no longer a receivable and excluded from income.") }}
			</div>

			<!-- advance adjusted confirmation -->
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
							? __("{0} has {1} in unadjusted advance payment", [
									inv.customer_name,
									fmtINR(unlinkedTotal),
							  ])
							: __("{0} has {1} in unadjusted advance payments", [
									inv.customer_name,
									fmtINR(unlinkedTotal),
							  ])
					}}</span>
					{{
						availableAdvances.length === 1
							? __("— adjust it against this invoice to reduce the outstanding.")
							: __("— adjust them against this invoice to reduce the outstanding.")
					}}
				</span>
				<button
					type="button"
					class="text-xs px-2.5 py-1 border border-info-200 bg-white hover:bg-info-50 text-info-700 font-medium flex-shrink-0 rounded-md"
					@click="openLinkAdvance"
				>
					{{ __("Link advance") }} <span class="bidi-arrow">→</span>
				</button>
			</div>

			<!-- summary strip -->
			<div class="grid grid-cols-2 md:grid-cols-4 gap-3">
				<div class="border border-ink-200 rounded-lg p-3">
					<div class="text-[10px] uppercase tracking-wider text-ink-500">
						{{ __("Customer") }}
					</div>
					<div class="text-sm font-medium text-ink-900 mt-0.5">
						{{ inv.customer_name }}
					</div>
					<div
						v-if="inv.customer_gstin"
						class="text-[10px] font-mono text-ink-400 mt-0.5"
					>
						{{ inv.customer_gstin }}
					</div>
				</div>
				<div class="border border-ink-200 rounded-lg p-3">
					<div class="text-[10px] uppercase tracking-wider text-ink-500">
						{{ __("Project") }}
					</div>
					<DeskLink
						v-if="inv.project"
						:to="`/projects/${inv.project}`"
						class="text-sm"
						>{{ inv.project_name || inv.project }}</DeskLink
					>
					<div v-else class="text-sm text-ink-500 mt-0.5">—</div>
				</div>
				<div class="border border-ink-200 rounded-lg p-3">
					<div class="text-[10px] uppercase tracking-wider text-ink-500">
						{{ __("Invoice total") }}
					</div>
					<div class="text-sm font-semibold text-ink-900 tabular-nums mt-0.5">
						{{ fmtINR(inv.grand_total) }}
					</div>
				</div>
				<div class="border border-ink-200 rounded-lg p-3">
					<div class="text-[10px] uppercase tracking-wider text-ink-500">
						{{ isSubmitted ? __("Outstanding") : __("Status") }}
					</div>
					<div
						v-if="isSubmitted"
						class="text-sm font-semibold tabular-nums mt-0.5"
						:class="
							payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'
						"
					>
						{{ fmtINR(payment.outstanding) }}
					</div>
					<div v-else class="text-sm text-ink-700 mt-0.5">{{ __(state) }}</div>
				</div>
			</div>

			<!-- line items -->
			<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
				<div class="bg-ink-50 px-4 py-2 border-b border-ink-200">
					<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
						{{ __("Items") }}
					</h3>
				</div>
				<table class="w-full text-xs">
					<thead class="text-ink-500 uppercase tracking-wider text-[10px]">
						<tr>
							<th class="text-start px-4 py-2">{{ __("Description") }}</th>
							<th class="text-end px-4 py-2">{{ __("Qty") }}</th>
							<th class="text-end px-4 py-2">{{ __("Rate") }}</th>
							<th class="text-end px-4 py-2">{{ __("Amount") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="(l, idx) in inv.items"
							:key="idx"
							class="border-t border-ink-100"
						>
							<td class="px-4 py-2 text-ink-900">{{ l.description }}</td>
							<td class="px-4 py-2 text-end tabular-nums text-ink-600">
								{{ l.qty }}
							</td>
							<td class="px-4 py-2 text-end tabular-nums text-ink-600">
								{{ fmtINR(l.rate) }}
							</td>
							<td class="px-4 py-2 text-end tabular-nums font-medium text-ink-900">
								{{ fmtINR(l.amount) }}
							</td>
						</tr>
					</tbody>
				</table>
			</section>

			<!-- receipts + advances (left) · totals waterfall (right) -->
			<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
				<section class="space-y-4">
					<!-- receipts -->
					<div
						v-if="receipts.length"
						class="bg-white border border-ink-200 rounded-lg overflow-hidden"
					>
						<div
							class="bg-ink-50 px-4 py-2 border-b border-ink-200 text-[11px] uppercase tracking-wider font-semibold text-ink-700"
						>
							{{ __("Receipts ({0})", [receipts.length]) }}
						</div>
						<div
							v-for="p in receipts"
							:key="p.payment_entry"
							class="flex items-center justify-between px-4 py-2.5 border-t border-ink-100 text-sm gap-2"
						>
							<span class="text-ink-600 min-w-0 truncate"
								>{{ fmtDate(p.date)
								}}<span v-if="p.mode_of_payment">
									· {{ p.mode_of_payment }}</span
								></span
							>
							<span class="flex items-center gap-2 flex-shrink-0">
								<DeskLink
									:to="`/app/payment-entry/${p.payment_entry}`"
									class="font-mono text-[11px] text-ink-500"
									>{{ p.payment_entry }}</DeskLink
								>
								<span class="tabular-nums text-success-700 font-medium">{{
									fmtINR(p.amount)
								}}</span>
							</span>
						</div>
					</div>

					<!-- Advance Payments (ERPNext SI "Advance Payments") -->
					<div
						v-if="linkedAdvances.length || (canLink && availableAdvances.length)"
						class="bg-white border border-ink-200 rounded-lg overflow-hidden"
					>
						<div
							class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
						>
							<span
								class="text-[11px] uppercase tracking-wider font-semibold text-ink-700"
								>{{ __("Advance Payments") }}</span
							>
							<button
								v-if="canLink && availableAdvances.length && canCreate('advance')"
								type="button"
								class="text-xs text-brand-700 hover:underline"
								@click="openLinkAdvance"
							>
								{{ __("+ Link advance") }}
							</button>
						</div>
						<template v-if="linkedAdvances.length">
							<div
								v-for="row in linkedAdvances"
								:key="row.payment_entry"
								class="flex items-center justify-between px-4 py-2.5 border-t border-ink-100 text-sm gap-2"
							>
								<DeskLink
									:to="`/app/payment-entry/${row.payment_entry}`"
									class="font-mono text-xs text-ink-900 min-w-0 truncate"
									>{{ row.payment_entry }}</DeskLink
								>
								<span class="flex items-center gap-2 flex-shrink-0">
									<span class="tabular-nums text-info-700 font-medium">{{
										fmtINR(row.allocated)
									}}</span>
									<button
										v-if="canLink && canCreate('advance')"
										type="button"
										class="text-ink-400 hover:text-danger-600 text-xs"
										:title="__('Unlink {0}', [row.payment_entry])"
										@click="unlinkAdvance(row)"
									>
										✕
									</button>
								</span>
							</div>
							<div
								class="px-4 py-2 border-t border-ink-100 flex items-center justify-between text-[11px]"
							>
								<span class="uppercase tracking-wider text-ink-500 font-medium">{{
									__("Total advance adjusted")
								}}</span>
								<span class="tabular-nums font-semibold text-ink-900">{{
									fmtINR(advanceAdjusted)
								}}</span>
							</div>
						</template>
						<div
							v-else
							class="px-4 py-3 text-xs text-ink-400 italic border-t border-ink-100"
						>
							{{
								__("No advances adjusted yet — {0} has {1} unallocated.", [
									inv.customer_name,
									fmtINR(unlinkedTotal),
								])
							}}
						</div>
					</div>
				</section>

				<!-- totals waterfall -->
				<section class="bg-ink-50 rounded-lg px-4 py-3 text-sm space-y-1 self-start">
					<!-- What came off the lines. On an invoice raised from a claim it is the
					     retention, spelled out in the terms. -->
					<div
						v-if="
							Number(inv.discount_amount) > 0 &&
							inv.additional_discount_on === 'Net Total'
						"
						class="flex justify-between text-ink-600"
					>
						<span
							>{{ inv.client_bill ? __("Less retention") : __("Discount") }}
							<DeskLink
								v-if="inv.client_bill"
								:to="`/client-bills/${inv.client_bill}`"
								>{{ inv.client_bill }}</DeskLink
							></span
						><span class="tabular-nums">− {{ fmtINR(inv.discount_amount) }}</span>
					</div>
					<div class="flex justify-between text-ink-600">
						<span>{{ __("Net total") }}</span
						><span class="tabular-nums">{{ fmtINR(inv.net_total) }}</span>
					</div>
					<div
						v-for="(t, idx) in inv.taxes"
						:key="'t' + idx"
						class="flex justify-between text-ink-600"
					>
						<span>{{ t.description }} ({{ t.rate }}%)</span
						><span class="tabular-nums">{{ fmtINR(t.tax_amount) }}</span>
					</div>
					<div
						class="flex justify-between font-semibold text-ink-900 border-t border-ink-200 pt-1.5"
					>
						<span>{{ __("Invoice total") }}</span
						><span class="tabular-nums">{{ fmtINR(inv.grand_total) }}</span>
					</div>
					<div v-if="advanceAdjusted > 0" class="flex justify-between text-ink-600">
						<span>{{ __("Advance adjusted") }}</span
						><span class="tabular-nums text-info-700"
							>− {{ fmtINR(advanceAdjusted) }}</span
						>
					</div>
					<template v-if="isSubmitted">
						<div class="flex justify-between text-ink-600">
							<span>{{ __("Received") }}</span
							><span class="tabular-nums">{{ fmtINR(payment.received) }}</span>
						</div>
						<div
							class="flex justify-between font-semibold"
							:class="
								payment.outstanding > 0.01 ? 'text-danger-700' : 'text-success-700'
							"
						>
							<span>{{ __("Outstanding") }}</span
							><span class="tabular-nums">{{ fmtINR(payment.outstanding) }}</span>
						</div>
					</template>
					<div v-else-if="advanceAdjusted > 0" class="text-[10px] text-ink-400">
						{{ __("Settles against the receivable when the invoice is submitted.") }}
					</div>
				</section>
			</div>

			<!-- Terms & conditions: shown here too, not only while editing the draft. -->
			<section
				class="bg-white border border-ink-200 rounded-lg overflow-hidden"
				data-invoice-terms
			>
				<header
					class="flex items-center justify-between px-4 py-2 bg-ink-50 border-b border-ink-200"
				>
					<div class="text-[11px] uppercase tracking-wider text-ink-600 font-medium">
						{{ __("Terms & conditions") }}
					</div>
					<span
						v-if="inv.terms"
						class="text-[10px] px-1.5 py-0.5 bg-ink-100 text-ink-600"
						style="border-radius: 9999px"
					>
						{{ inv.tc_name ? __("Template") : __("Manual") }}
					</span>
				</header>
				<div class="p-4">
					<RichTextEditor
						v-if="inv.terms"
						:model-value="inv.terms"
						:editable="false"
						min-height="auto"
					/>
					<p v-else class="text-sm text-ink-400">
						{{ __("No terms on this invoice.") }}
					</p>
				</div>
			</section>
		</div>

		<!-- Receive payment modal -->
		<div
			v-if="rec.open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
			@click.self="rec.open = false"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-md shadow-xl rounded-xl"
				@click.stop
			>
				<header
					class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-sm font-semibold text-ink-900">{{ __("Receive payment") }}</h2>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900"
						@click="rec.open = false"
					>
						✕
					</button>
				</header>
				<div class="px-4 py-4 space-y-3">
					<div class="text-sm text-ink-700">
						{{ __("From") }} <span class="font-medium">{{ inv.customer_name }}</span>
						{{ __("against") }} <span class="font-mono text-xs">{{ inv.name }}</span
						>{{ __(". Outstanding") }}
						<span class="font-semibold text-ink-900 tabular-nums">{{
							fmtINR(payment.outstanding)
						}}</span
						>.
					</div>
					<div class="grid grid-cols-2 gap-3">
						<DeskField :label="__('Amount')" required
							><DeskInput v-model.number="rec.amount" type="number" min="0"
						/></DeskField>
						<DeskField :label="__('Date')"
							><DeskInput v-model="rec.date" type="date"
						/></DeskField>
					</div>
					<DeskField :label="__('Deposit into')" required>
						<DeskSelect v-model="rec.deposit_to"
							><option value="" disabled>{{ __("Bank / Cash account…") }}</option>
							<option v-for="a in depositAccounts" :key="a.name" :value="a.name">
								{{ a.name }} ({{ a.account_type }})
							</option></DeskSelect
						>
					</DeskField>
					<div class="grid grid-cols-2 gap-3">
						<DeskField :label="__('Mode of payment')"
							><DeskSelect v-model="rec.mode_of_payment"
								><option value="">—</option>
								<option v-for="m in payModes" :key="m" :value="m">
									{{ m }}
								</option></DeskSelect
							></DeskField
						>
						<DeskField :label="__('Reference no.')"
							><DeskInput
								v-model="rec.reference_no"
								:placeholder="__('UTR / cheque no.')"
						/></DeskField>
					</div>
				</div>
				<footer
					class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="rec.open = false"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="text-xs desk-save-btn"
						:disabled="rec.saving"
						@click="saveReceive"
					>
						{{ rec.saving ? __("Receiving…") : __("Record receipt") }}
					</button>
				</footer>
			</div>
		</div>

		<!-- Link advance modal -->
		<div
			v-if="adv.open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
			@click.self="adv.open = false"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-lg shadow-xl rounded-xl flex flex-col max-h-[85vh]"
				@click.stop
			>
				<header
					class="px-4 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0"
				>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Link advance payment") }}
					</h2>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900"
						@click="adv.open = false"
					>
						✕
					</button>
				</header>
				<div class="px-4 py-4 overflow-y-auto flex-1 space-y-3">
					<div class="text-xs text-ink-600">
						{{ __("Unadjusted advances received from") }}
						<span class="font-medium text-ink-900">{{ inv.customer_name }}</span
						>{{ __(". Current outstanding") }}
						<span class="font-semibold text-ink-900 tabular-nums">{{
							fmtINR(remainingOutstanding)
						}}</span>
						{{
							__(
								"— the suggested allocation settles as much of it as each advance allows."
							)
						}}
					</div>
					<div v-if="availableAdvances.length" class="space-y-2">
						<div
							v-for="a in availableAdvances"
							:key="a.payment_entry"
							class="border border-ink-200 rounded-lg px-3 py-2.5"
						>
							<div class="flex items-center justify-between gap-2">
								<div class="min-w-0">
									<div class="font-mono text-xs text-ink-900 truncate">
										{{ a.payment_entry }}
									</div>
									<div class="text-[11px] text-ink-500">
										{{ fmtDate(a.date)
										}}<span v-if="a.mode_of_payment">
											· {{ a.mode_of_payment }}</span
										>
									</div>
								</div>
								<div class="text-end flex-shrink-0">
									<div class="text-xs text-ink-500">{{ __("Unallocated") }}</div>
									<div class="text-sm font-semibold text-ink-900 tabular-nums">
										{{ fmtINR(a.unallocated) }}
									</div>
								</div>
							</div>
							<div class="flex items-center gap-2 mt-2">
								<label
									class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex-shrink-0"
									>{{ __("Adjust") }}</label
								>
								<input
									v-model.number="advAlloc[a.payment_entry]"
									type="number"
									min="0"
									:max="a.unallocated"
									class="flex-1 text-sm px-2.5 py-1.5 border border-ink-200 rounded-md text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
								/>
								<button
									v-if="canCreate('advance')"
									type="button"
									class="text-xs px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white font-medium rounded-md flex-shrink-0 disabled:opacity-60"
									:disabled="adv.saving === a.payment_entry"
									@click="doLink(a)"
								>
									{{
										adv.saving === a.payment_entry
											? __("Linking…")
											: __("Link")
									}}
								</button>
							</div>
						</div>
					</div>
					<div v-else class="text-xs text-ink-400 italic py-2">
						{{ __("No unadjusted advances left for this customer.") }}
					</div>
					<div v-if="adv.error" class="text-[11px] text-danger-600">{{ adv.error }}</div>
				</div>
			</div>
		</div>
	</DeskPage>
</template>
