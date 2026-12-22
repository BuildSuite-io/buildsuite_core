<script setup>
// Pay a submitted supplier bill: a real Payment Entry from a Bank/Cash account. Starts at the
// outstanding amount, from the first Bank account. Emits "paid" once the payment is recorded (the
// page closes this and reloads the bill), "close" to dismiss.
import { ref } from "vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import { recordSupplierBillPayment } from "@/data/supplierBillApi";
import { showToast } from "@/utils/appToast";
import { fmtCurrency } from "@/utils/format";
import { localToday } from "@/utils/pettyCash";
import { __ } from "@/utils/translate";

const props = defineProps({
	bill: { type: Object, required: true },
	payment: { type: Object, required: true },
	// Bank/Cash accounts to pay from ({name, account_type}) and the Modes of Payment.
	payAccounts: { type: Array, default: () => [] },
	payModes: { type: Array, default: () => [] },
});
const emit = defineEmits(["close", "paid"]);
// Every figure on a bill is in that bill's own currency.
const fmtDoc = (v) => fmtCurrency(v, props.bill?.currency);

const pay = ref({
	amount: Number(props.payment.outstanding) || null,
	pay_from:
		props.payAccounts.find((a) => a.account_type === "Bank")?.name ||
		props.payAccounts[0]?.name ||
		"",
	// Today in the user's time zone: the UTC date is still yesterday just after local midnight
	// east of UTC (or already tomorrow just before it west of UTC).
	date: localToday(),
	mode_of_payment: props.payModes[0] || "",
	reference_no: "",
	saving: false,
});
const close = () => emit("close");

async function savePay() {
	const amt = Number(pay.value.amount) || 0;
	if (amt <= 0) return showToast(__("Enter an amount greater than zero."), "error");
	if (amt > Number(props.payment.outstanding) + 0.01)
		return showToast(
			__("Can't exceed the outstanding {0}.", [fmtDoc(props.payment.outstanding)]),
			"error"
		);
	if (!pay.value.pay_from) return showToast(__("Pick the account to pay from."), "error");
	pay.value.saving = true;
	try {
		const res = await recordSupplierBillPayment({
			name: props.bill.name,
			amount: amt,
			date: pay.value.date,
			mode_of_payment: pay.value.mode_of_payment || undefined,
			pay_from: pay.value.pay_from,
			reference_no: pay.value.reference_no || undefined,
		});
		emit("paid", res);
	} catch (err) {
		showToast(err.message || __("Payment failed"), "error");
	} finally {
		pay.value.saving = false;
	}
}
</script>

<template>
	<!-- Pay modal -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6 overflow-y-auto"
		@click.self="close()"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-md shadow-xl rounded-xl"
			@click.stop
		>
			<header class="px-4 py-3 border-b border-ink-200 flex items-center justify-between">
				<h2 class="text-sm font-semibold text-ink-900">{{ __("Pay bill") }}</h2>
				<button type="button" class="text-ink-400 hover:text-ink-900" @click="close()">
					✕
				</button>
			</header>
			<div class="px-4 py-4 space-y-3">
				<div class="text-sm text-ink-700">
					{{ __("Pay") }} <span class="font-medium">{{ bill.supplier_name }}</span>
					{{ __("against") }} <span class="font-mono text-xs">{{ bill.name }}</span
					>{{ __(". Outstanding") }}
					<span class="font-semibold text-ink-900 tabular-nums">{{
						fmtDoc(payment.outstanding)
					}}</span
					>.
				</div>
				<div class="grid grid-cols-2 gap-3">
					<DeskField :label="__('Amount')" required
						><DeskInput v-model.number="pay.amount" type="number" min="0"
					/></DeskField>
					<DeskField :label="__('Date')"
						><DeskInput v-model="pay.date" type="date"
					/></DeskField>
				</div>
				<DeskField :label="__('Pay from')" required>
					<DeskSelect v-model="pay.pay_from"
						><option value="" disabled>{{ __("Bank / Cash account…") }}</option>
						<option v-for="a in payAccounts" :key="a.name" :value="a.name">
							{{ a.name }} ({{ a.account_type }})
						</option></DeskSelect
					>
				</DeskField>
				<div class="grid grid-cols-2 gap-3">
					<DeskField :label="__('Mode of payment')"
						><DeskSelect v-model="pay.mode_of_payment"
							><option value="">—</option>
							<option v-for="m in payModes" :key="m" :value="m">
								{{ m }}
							</option></DeskSelect
						></DeskField
					>
					<DeskField :label="__('Reference no.')"
						><DeskInput
							v-model="pay.reference_no"
							:placeholder="__('UTR / cheque no.')"
					/></DeskField>
				</div>
			</div>
			<footer class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2">
				<button
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
					@click="close()"
				>
					{{ __("Cancel") }}
				</button>
				<button
					type="button"
					class="text-xs desk-save-btn"
					:disabled="pay.saving"
					@click="savePay"
				>
					{{ pay.saving ? __("Paying…") : __("Record payment") }}
				</button>
			</footer>
		</div>
	</div>
</template>
