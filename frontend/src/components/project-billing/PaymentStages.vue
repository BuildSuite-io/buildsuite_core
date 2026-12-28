<script setup>
// The payment stages agreed with the client and where each one stands. The state is read by the
// server from the stage, the date, the sign-off and the invoice; nothing here sets it. The Director
// and the admins change them, whoever raises invoices bills them, the PM and QS read them.
import { computed, ref, watch } from "vue";
import MonthlyStagesModal from "@/components/project-billing/MonthlyStagesModal.vue";
import PaymentStageModal from "@/components/project-billing/PaymentStageModal.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useConfirm } from "@/composables/useConfirm";
import { listPaymentTermTemplates } from "@/data/paymentTermsApi";
import * as api from "@/data/projectBillingApi";
import { showToast } from "@/utils/appToast";
import { fmtDate, fmtINR, fmtNumber } from "@/utils/format";
import { payableLabel } from "@/utils/projectSetup";
import { RUNNING } from "@/utils/projectBilling";
import { __ } from "@/utils/translate";

const props = defineProps({
	projectId: { type: String, required: true },
	billing: { type: Object, required: true },
});
const emit = defineEmits(["update"]);
const confirmDialog = useConfirm();

const rows = computed(() => props.billing.milestones);
const canEdit = computed(() => props.billing.can.change_terms);
const total = computed(() => rows.value.reduce((a, r) => a + r.percentage, 0));
const sum = (states) =>
	rows.value.filter((r) => states.includes(r.state)).reduce((a, r) => a + r.amount, 0);
const count = (state) => rows.value.filter((r) => r.state === state).length;
const cards = computed(() => [
	{
		label: __("Billed"),
		value: fmtINR(sum(["Invoice Drafted", "Invoiced", "Partly Paid", "Overdue", "Paid"])),
		note: __("{0} of it paid", [fmtINR(sum(["Paid"]))]),
	},
	{
		label: __("Ready to bill"),
		value: fmtINR(sum(["Ready to Bill"])),
		note: __("{0} not yet invoiced", [count("Ready to Bill")]),
	},
	{
		label: __("Awaiting the client"),
		value: count("Awaiting Sign-off"),
		note: __("complete, waiting for sign-off"),
	},
]);
function payable(r) {
	if (r.payable === RUNNING)
		return __("Running bills: {0} of {1} billed", [
			fmtINR(props.billing.claimed),
			fmtINR(r.amount),
		]);
	if (r.payable === "On a date" && r.due_on) return __("On {0}", [fmtDate(r.due_on)]);
	if (r.payable === "Stage completes" && r.stage_planning)
		return __("When {0} completes", [r.stage_label]);
	return payableLabel(r);
}

const busy = ref(false);
async function run(action, done) {
	busy.value = true;
	try {
		emit("update", await action());
		if (done) showToast(done, "success");
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		busy.value = false;
	}
}
const editing = ref(null); // a row, or {} for a new one
const repeating = ref(false);
async function remove(r) {
	const ok = await confirmDialog({
		title: __("Remove payment stage"),
		message: __("Remove {0}?", [r.payment_milestone]),
		confirmLabel: __("Remove"),
		destructive: true,
	});
	if (ok) run(() => api.removePaymentStage(props.projectId, r.name));
}
const invoice = (r) =>
	run(async () => {
		const res = await api.invoicePaymentStage(props.projectId, r.name);
		showToast(__("Invoice {0} drafted", [res.invoice]), "success");
		return api.getProjectBilling(props.projectId);
	});

const templates = ref([]);
watch(
	() => canEdit.value && !rows.value.length,
	async (needed) => {
		if (!needed || templates.value.length) return;
		try {
			const list = await listPaymentTermTemplates(props.billing.project_category);
			templates.value = list.map((t) => ({ value: t.name, label: t.name }));
		} catch {
			templates.value = []; // the stages can still be typed in
		}
	},
	{ immediate: true },
);
const plainBtn =
	"text-xs px-2.5 py-1 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700";
</script>

<template>
	<section data-test="payment-stages">
		<div class="flex flex-wrap items-center justify-between gap-2 mb-2">
			<h3 class="text-sm font-semibold text-ink-900">{{ __("Payment stages") }}</h3>
			<div v-if="canEdit && billing.uses_stages" class="flex flex-wrap items-center gap-2">
				<button
					type="button"
					:class="plainBtn"
					data-test="repeat-monthly"
					@click="repeating = true"
				>
					{{ __("Repeat every month") }}
				</button>
				<button
					type="button"
					class="desk-save-btn"
					data-test="add-payment-stage"
					@click="editing = {}"
				>
					{{ __("+ Add stage") }}
				</button>
			</div>
		</div>

		<div
			v-if="!billing.uses_stages"
			class="bg-warning-50 border border-warning-200 rounded-md px-3 py-2 mb-3 text-xs text-ink-900"
		>
			{{
				__(
					"Not in use: this project is billed by progress claims. Nothing here can be invoiced.",
				)
			}}
		</div>
		<div
			v-else-if="!billing.contract_value"
			class="bg-warning-50 border border-warning-200 rounded-md px-3 py-2 mb-3 text-xs text-ink-900"
		>
			{{ __("Set the contract value: each payment stage is a share of it.") }}
		</div>

		<template v-if="rows.length">
			<div class="grid grid-cols-2 md:grid-cols-3 gap-2 mb-3">
				<div
					v-for="c in cards"
					:key="c.label"
					class="bg-white border border-ink-200 rounded-md px-3 py-2"
				>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ c.label }}
					</div>
					<div class="text-sm font-semibold text-ink-900 tabular-nums">
						{{ c.value }}
					</div>
					<div class="text-[10px] text-ink-500">{{ c.note }}</div>
				</div>
			</div>

			<div class="border border-ink-200 rounded-lg overflow-hidden">
				<!-- One table: on a phone each row stacks, so the amount and the button stay on screen. -->
				<table class="w-full text-sm block md:table">
					<thead class="hidden md:table-header-group bg-ink-50 border-b border-ink-200">
						<tr class="text-[11px] uppercase tracking-wider text-ink-500">
							<th class="px-3 py-2 font-medium text-start">{{ __("Stage") }}</th>
							<th class="px-3 py-2 font-medium text-start">{{ __("Payable") }}</th>
							<th class="px-3 py-2 font-medium text-end">%</th>
							<th class="px-3 py-2 font-medium text-end">{{ __("Amount") }}</th>
							<th class="px-3 py-2 font-medium text-start">{{ __("Status") }}</th>
							<th class="px-3 py-2"></th>
						</tr>
					</thead>
					<tbody class="block md:table-row-group">
						<tr
							v-for="r in rows"
							:key="r.name"
							class="grid grid-cols-2 items-center py-1.5 md:py-0 md:table-row align-top border-b border-ink-100 last:border-b-0"
							data-test="payment-stage"
						>
							<td class="block md:table-cell col-span-2 px-3 py-1 md:py-2.5">
								<div class="font-medium text-ink-900">
									{{ r.payment_milestone }}
								</div>
								<div v-if="r.client_sign_off" class="text-[10px] text-ink-500">
									{{
										r.signed_off_on
											? __("Signed off by the client on {0}", [
													fmtDate(r.signed_off_on),
												])
											: __("Needs the client's sign-off")
									}}
								</div>
							</td>
							<td
								class="block md:table-cell col-span-2 px-3 py-1 md:py-2.5 text-ink-700"
							>
								{{ payable(r) }}
								<div v-if="r.stage_planning" class="flex items-center gap-2 mt-1">
									<div
										class="w-28 h-1.5 bg-ink-100 rounded-full overflow-hidden"
									>
										<div
											class="h-full rounded-full bg-brand-500"
											:style="{
												width: `${Math.min(100, r.stage_pct || 0)}%`,
											}"
										></div>
									</div>
									<span class="text-[11px] tabular-nums text-ink-600">{{
										r.stage_pct == null
											? __("no tasks linked")
											: `${r.stage_pct}%`
									}}</span>
								</div>
							</td>
							<td
								class="hidden md:table-cell px-3 py-2.5 text-end tabular-nums text-ink-900"
							>
								{{ fmtNumber(r.percentage) }}%
							</td>
							<td
								class="block md:table-cell px-3 py-1 md:py-2.5 md:text-end tabular-nums text-ink-900 font-medium md:font-normal whitespace-nowrap"
							>
								{{ fmtINR(r.amount) }}
								<span class="md:hidden text-xs font-normal text-ink-500"
									>{{ fmtNumber(r.percentage) }}%</span
								>
							</td>
							<td
								class="block md:table-cell px-3 py-1 md:py-2.5 text-end md:text-start"
							>
								<StatusBadge :status="r.state" size="xs" />
								<div v-if="r.invoice" class="text-[11px] mt-1">
									<DeskLink :to="`/project-finance/invoices/${r.invoice}`">{{
										r.invoice
									}}</DeskLink>
								</div>
							</td>
							<td class="block md:table-cell col-span-2 px-3 py-1 md:py-2.5">
								<div class="flex flex-wrap items-center justify-end gap-1.5">
									<button
										v-if="canEdit && r.state === 'Awaiting Sign-off'"
										type="button"
										:class="plainBtn"
										:disabled="busy"
										@click="
											run(() =>
												api.signOffPaymentStage(projectId, r.name, true),
											)
										"
									>
										{{ __("Mark signed off") }}
									</button>
									<button
										v-if="billing.can.invoice && r.state === 'Ready to Bill'"
										type="button"
										class="desk-save-btn"
										data-test="invoice-payment-stage"
										:disabled="busy"
										@click="invoice(r)"
									>
										{{ __("Raise invoice") }}
									</button>
									<template v-if="canEdit && !r.invoice">
										<button
											v-if="r.signed_off_on"
											type="button"
											:class="plainBtn"
											:disabled="busy"
											@click="
												run(() =>
													api.signOffPaymentStage(
														projectId,
														r.name,
														false,
													),
												)
											"
										>
											{{ __("Undo sign-off") }}
										</button>
										<button
											type="button"
											:class="plainBtn"
											@click="editing = r"
										>
											{{ __("Edit") }}
										</button>
										<button
											type="button"
											class="text-ink-400 hover:text-danger-700 px-1.5"
											:aria-label="__('Remove {0}', [r.payment_milestone])"
											:disabled="busy"
											@click="remove(r)"
										>
											✕
										</button>
									</template>
								</div>
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			<p v-if="Math.abs(total - 100) > 0.01" class="text-[11px] text-ink-500 mt-1.5">
				{{ __("The stages come to {0}% of the contract.", [fmtNumber(total)]) }}
			</p>
		</template>

		<div
			v-else-if="!billing.terms_to_add.length"
			class="border border-dashed border-ink-200 rounded-lg px-4 py-6 text-center text-sm text-ink-500"
		>
			{{ __("No payment stages yet.") }}
			<div v-if="canEdit && templates.length" class="mt-3 max-w-xs mx-auto text-start">
				<DeskSearchableSelect
					:model-value="null"
					:options="templates"
					:placeholder="__('Start from a template…')"
					:search-placeholder="__('Search templates…')"
					@update:model-value="
						(v) => v && run(() => api.loadPaymentTemplate(projectId, v))
					"
				/>
			</div>
		</div>

		<PaymentStageModal
			v-if="editing"
			:project-id="projectId"
			:billing="billing"
			:row="editing.name ? editing : null"
			@close="editing = null"
			@update="(v) => emit('update', v)"
		/>
		<MonthlyStagesModal
			v-if="repeating"
			:project-id="projectId"
			:billing="billing"
			@close="repeating = false"
			@update="(v) => emit('update', v)"
		/>
	</section>
</template>
