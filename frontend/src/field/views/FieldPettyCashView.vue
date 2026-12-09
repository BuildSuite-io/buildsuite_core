<script setup>
// /money/petty-cash (prototype SitePettyCashView, S231/S493). Money follows the PERSON, not the
// site: the cash in hand spans every project, and is the same figure as the home's Money card.
// The screen opens on my requests; ?new=1 is the request form (amount + reason).
//
// A request is saved through the full app's endpoint (api.petty_cash.save_request): the requester
// is the holder, and only someone linked to an Employee may hold petty cash.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import { usePagedList } from "../usePagedList";
import { getFieldPettyCash, listFieldPettyCashRequests } from "@/data/fieldMoneyApi";
import { savePettyCash } from "@/data/pettyCashApi";
import { showToast } from "@/utils/appToast";
import { currencySymbol, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const route = useRoute();
const router = useRouter();
const creating = computed(() => route.query.new === "1");

const data = ref(null);
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		data.value = await getFieldPettyCash();
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		loading.value = false;
	}
}
// My requests, a page at a time.
const requests = usePagedList((args) => listFieldPettyCashRequests(args));
onMounted(() => {
	load();
	requests.load();
});
watch(requests.error, (msg) => msg && showToast(msg, "error"));

const NO_EMPLOYEE = __(
	"Your user account isn't linked to an Employee, so you cannot hold petty cash. Ask an administrator to set the Employee's User ID."
);
const canRequest = computed(() => !!data.value?.can_request);
const blockNote = computed(() => (data.value && !canRequest.value ? NO_EMPLOYEE : ""));
const symbol = computed(() => currencySymbol(data.value?.currency || undefined));

const amount = ref(null);
const reason = ref("");
const saving = ref(false);
const canSubmit = computed(
	() => canRequest.value && Number(amount.value) > 0 && reason.value.trim()
);

async function submit() {
	if (!canSubmit.value) return;
	saving.value = true;
	try {
		const rec = await savePettyCash({
			amount: Number(amount.value),
			purpose: reason.value.trim(),
		});
		await Promise.all([load(), requests.load()]);
		const row = requests.rows.value.find((r) => r.name === rec?.name);
		showToast(__("Requested {0}", [row?.amount || amount.value]));
		amount.value = null;
		reason.value = "";
		router.replace({ path: route.path }); // back to my requests, the new one on top
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		saving.value = false;
	}
}

const STATE_PILL = {
	Requested: "bg-warning-50 text-warning-700",
	Disbursed: "bg-success-50 text-success-700",
	Cancelled: "bg-danger-50 text-danger-700",
};

const pastRows = computed(() =>
	requests.rows.value.map((r) => ({
		key: r.name,
		headline: r.amount,
		subs: [
			r.purpose,
			r.paid_on
				? __("Asked {0} · paid {1}", [fmtDate(r.request_date), fmtDate(r.paid_on)])
				: __("Asked {0}", [fmtDate(r.request_date)]),
		],
		pill: __(r.status),
		pillClass: STATE_PILL[r.status] || "bg-ink-100 text-ink-700",
	}))
);
</script>

<template>
	<FieldRecordList
		v-if="!creating"
		:title="__('My petty cash requests')"
		:rows="pastRows"
		:loading="loading || requests.loading.value"
		:total="requests.total.value"
		:has-more="requests.hasMore.value"
		:loading-more="requests.loadingMore.value"
		:new-label="__('+ Request petty cash')"
		:can-create="canRequest"
		:block-note="blockNote"
		:empty-title="__('No requests from you yet')"
		@more="requests.loadMore()"
	>
		<template #top>
			<div
				class="bg-brand-50 rounded-2xl px-4 py-5 text-center mb-5"
				data-field-cash-in-hand
			>
				<p class="text-sm text-ink-600">{{ __("Cash in hand") }}</p>
				<p class="text-3xl font-semibold text-ink-900 tabular-nums mt-1">
					{{ data?.balance || "" }}
				</p>
				<p v-if="data?.has_ledger" class="text-sm text-ink-600 mt-1 tabular-nums">
					{{ __("{0} received · {1} spent", [data.received, data.spent]) }}
				</p>
			</div>
		</template>
	</FieldRecordList>
	<FieldForm
		v-else
		:context="[{ label: __('Holder'), value: data?.holder || '' }]"
		:primary-label="__('Submit request')"
		:disabled="!canSubmit"
		:busy="saving"
		:block-note="blockNote"
		@submit="submit"
	>
		<!-- held balance across ALL projects -->
		<div class="bg-brand-50 rounded-2xl px-4 py-5 text-center">
			<p class="text-sm text-ink-600">{{ __("Cash in hand") }}</p>
			<p class="text-3xl font-semibold text-ink-900 tabular-nums mt-1">
				{{ data?.balance || "" }}
			</p>
			<p v-if="data?.has_ledger" class="text-sm text-ink-600 mt-1 tabular-nums">
				{{ __("{0} received · {1} spent", [data.received, data.spent]) }}
			</p>
		</div>

		<div>
			<label for="field-pc-amount" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Amount needed ({0})", [symbol])
			}}</label>
			<input
				id="field-pc-amount"
				v-model.number="amount"
				type="number"
				inputmode="decimal"
				min="0"
				placeholder="0"
				class="w-full h-12 px-4 text-base border border-ink-200 rounded-xl tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-pc-amount
			/>
		</div>
		<div>
			<label for="field-pc-reason" class="block text-sm font-medium text-ink-700 mb-2">{{
				__("Reason")
			}}</label>
			<textarea
				id="field-pc-reason"
				v-model="reason"
				rows="2"
				:placeholder="__('What is it for?')"
				class="w-full px-4 py-3 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				data-field-pc-reason
			></textarea>
		</div>
	</FieldForm>
</template>
