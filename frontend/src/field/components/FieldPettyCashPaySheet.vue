<script setup>
// Pay a petty cash request from the phone (the full app's Disburse, FinancePettyCashPanel): the
// cash or bank account it is paid from (the same list the full app offers: the request's company's
// Bank and Cash ledgers, not the Petty Cash account itself), the day it was paid (today unless
// changed, never in the future nor before the request) and an optional cheque or transfer number.
// It calls the full app's endpoint (api.petty_cash.disburse), which checks who may pay and posts
// the Journal Entry; the request is then Disbursed. Emits "paid" with the request, "close".
import { computed, onMounted, reactive } from "vue";
import FieldSheet from "./FieldSheet.vue";
import { disbursePettyCash, getPettyCash, listCashBankAccounts } from "@/data/pettyCashApi";
import { showToast } from "@/utils/appToast";
import { fmtCurrency } from "@/utils/format";
import { disbursementDateIssue, localToday } from "@/utils/pettyCash";
import { __ } from "@/utils/translate";

const props = defineProps({
	name: { type: String, required: true }, // the Petty Cash Request
});
const emit = defineEmits(["paid", "close"]);

const pay = reactive({
	request: null,
	accounts: [],
	paidFrom: "",
	paidOn: localToday(),
	reference: "",
	loading: true,
	saving: false,
	error: "",
});

onMounted(async () => {
	try {
		pay.request = await getPettyCash(props.name);
		pay.accounts = (await listCashBankAccounts(pay.request.company)) || [];
		if (pay.accounts.length === 1) pay.paidFrom = pay.accounts[0].name;
	} catch (err) {
		pay.error = err.message;
	} finally {
		pay.loading = false;
	}
});

const amountText = computed(() => (pay.request ? fmtCurrency(pay.request.amount || 0) : ""));
const dateIssue = computed(() =>
	disbursementDateIssue(pay.paidOn, { requestDate: pay.request?.request_date })
);
const ready = computed(() => !!pay.request && !!pay.paidFrom && !dateIssue.value && !pay.saving);

async function submit() {
	if (!ready.value) return;
	pay.saving = true;
	pay.error = "";
	try {
		const done = await disbursePettyCash(
			props.name,
			pay.paidFrom,
			pay.paidOn,
			pay.reference.trim()
		);
		showToast(__("{0} paid", [props.name]));
		emit("paid", done);
	} catch (err) {
		pay.error = err.message;
	} finally {
		pay.saving = false;
	}
}
</script>

<template>
	<FieldSheet
		:title="pay.request ? __('Pay {0}', [amountText]) : __('Pay')"
		:sub="pay.request?.purpose || name"
		@close="$emit('close')"
	>
		<div class="px-4 py-4 space-y-4" data-field-petty-pay>
			<p v-if="pay.loading" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
			<template v-else-if="pay.request">
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="field-pay-from">{{
						__("Pay from")
					}}</label>
					<select
						id="field-pay-from"
						v-model="pay.paidFrom"
						class="w-full h-12 px-3 text-base border border-ink-200 rounded-xl bg-white"
						data-field-pay-account
					>
						<option value="" disabled>{{ __("Pick a cash or bank account") }}</option>
						<option v-for="a in pay.accounts" :key="a.name" :value="a.name">
							{{ a.name }}
						</option>
					</select>
					<p v-if="!pay.accounts.length" class="mt-1 text-sm text-ink-500">
						{{ __("No cash or bank account is set up for this company.") }}
					</p>
				</div>
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="field-pay-date">{{
						__("Paid on")
					}}</label>
					<input
						id="field-pay-date"
						v-model="pay.paidOn"
						type="date"
						:max="localToday()"
						:min="pay.request.request_date || undefined"
						class="w-full h-12 px-3 text-base border border-ink-200 rounded-xl bg-white"
					/>
					<p v-if="dateIssue" class="mt-1 text-sm text-danger-700">{{ dateIssue }}</p>
				</div>
				<div>
					<label class="block text-sm text-ink-700 mb-1.5" for="field-pay-ref">{{
						__("Reference (optional)")
					}}</label>
					<input
						id="field-pay-ref"
						v-model="pay.reference"
						type="text"
						maxlength="140"
						autocomplete="off"
						:placeholder="__('Cheque or transfer number')"
						class="w-full h-12 px-3 text-base border border-ink-200 rounded-xl bg-white"
					/>
				</div>
			</template>
			<p v-if="pay.error" class="text-sm text-danger-700">{{ pay.error }}</p>
		</div>
		<template #footer>
			<button
				type="button"
				class="w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold disabled:opacity-40"
				:disabled="!ready"
				data-field-pay-confirm
				@click="submit"
			>
				{{ pay.saving ? __("Working…") : __("Pay") }}
			</button>
		</template>
	</FieldSheet>
</template>
