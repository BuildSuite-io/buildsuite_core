<script setup>
// /money/petty-cash (prototype SitePettyCashView, S231/S493). Money follows the PERSON, not the
// site: the cash in hand spans every project, and is the same figure as the home's Money card.
//
//   /money/petty-cash               my requests: search and status chips, applied on the server
//   /money/petty-cash?new=1         the request form (amount + reason)
//   /money/petty-cash/<name>        one request, read-only, with the action bar (FieldRecordActions)
//   /money/petty-cash/<name>?edit=1 the form again, pre-filled, while it is still Requested
//
// A request has no draft state: saved, it is Requested (waiting for finance to pay it), and the
// action bar then offers Edit, Cancel (withdraw) and Delete, each per the person's permission.
// Someone who may pay petty cash (the full app's Disburse) also has Pay on a Requested one.
// It is saved through the full app's endpoint (api.petty_cash.save_request): the requester is
// the holder, and only someone linked to an Employee may hold petty cash. Spending more than the
// cash in hand is allowed (the difference is owed to the holder), so nothing here caps it.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import FieldForm from "../components/FieldForm.vue";
import FieldMoneyRecord from "../components/FieldMoneyRecord.vue";
import FieldPettyCashPaySheet from "../components/FieldPettyCashPaySheet.vue";
import FieldRecordActions from "../components/FieldRecordActions.vue";
import FieldRecordList from "../components/FieldRecordList.vue";
import { usePagedList } from "../usePagedList";
import {
	getFieldPettyCash,
	getFieldPettyCashRequest,
	listFieldPettyCashRequests,
} from "@/data/fieldMoneyApi";
import { savePettyCash } from "@/data/pettyCashApi";
import { showToast } from "@/utils/appToast";
import { currencySymbol, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	recordId: { type: String, default: "" }, // /money/petty-cash/:recordId opens one request
});
const route = useRoute();
const router = useRouter();
const LIST = "/money/petty-cash";
const creating = computed(() => !props.recordId && route.query.new === "1");
const editing = computed(() => !!props.recordId && route.query.edit === "1");
const viewing = computed(() => !!props.recordId && !editing.value);
const recordPath = (name) => `${LIST}/${encodeURIComponent(name)}`;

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

// My requests, a page at a time; the status chip and the search go to the server.
const STATUSES = ["Requested", "Disbursed", "Cancelled"];
const filters = computed(() => [
	{ value: "", label: __("All") },
	...STATUSES.map((s) => ({ value: s, label: __(s) })),
]);
const status = ref("");
const requests = usePagedList((args) =>
	listFieldPettyCashRequests({ ...args, status: status.value })
);
watch(status, () => requests.load());
watch(requests.error, (msg) => msg && showToast(msg, "error"));

onMounted(load);
// The list loads when it is shown (and again on coming back to it from a record).
watch(
	() => props.recordId,
	(id) => !id && requests.load(),
	{ immediate: true }
);

const NO_EMPLOYEE = __(
	"Your user account isn't linked to an Employee, so you cannot hold petty cash. Ask an administrator to set the Employee's User ID."
);
const canRequest = computed(() => !!data.value?.can_request);
const blockNote = computed(() => (data.value && !canRequest.value ? NO_EMPLOYEE : ""));
const symbol = computed(() => currencySymbol(data.value?.currency || undefined));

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
		to: recordPath(r.name),
	}))
);

// ---- one request (view, edit) ------------------------------------------------------------
const record = ref(null);
const recordLoading = ref(false);
// Pay (the full app's Disburse) for those who may pay petty cash, while it is Requested.
const paying = ref(false);
const mayPay = computed(
	() => !!record.value?.can_disburse && record.value?.status === "Requested"
);
function onPaid() {
	paying.value = false;
	loadRecord();
}
async function loadRecord() {
	if (!props.recordId) return;
	recordLoading.value = true;
	try {
		record.value = await getFieldPettyCashRequest(props.recordId);
	} catch (err) {
		record.value = null;
		showToast(err.message, "error");
	} finally {
		recordLoading.value = false;
	}
}

const recordFacts = computed(() => {
	const r = record.value;
	if (!r) return [];
	return [
		[__("Holder"), r.holder || ""],
		[__("Project"), r.project_name || r.project || ""],
		[__("Asked on"), r.request_date ? fmtDate(r.request_date) : ""],
		[__("Paid on"), r.paid_on ? fmtDate(r.paid_on) : ""],
		[__("Paid by"), r.disbursed_by_name || ""],
		[__("Raised by"), r.raised_for_me ? r.raised_by_name : ""],
	];
});
const recordNote = computed(() => {
	const s = record.value?.status;
	if (s === "Requested") return __("Waiting for finance to pay it.");
	if (s === "Cancelled") return __("Withdrawn: it will not be paid.");
	return "";
});

// ---- the form (create, edit) -------------------------------------------------------------
const amount = ref(null);
const reason = ref("");
const saving = ref(false);
const canSubmit = computed(
	() => (editing.value || canRequest.value) && Number(amount.value) > 0 && !!reason.value.trim()
);

function resetForm() {
	amount.value = null;
	reason.value = "";
}

// Open the right screen for the route: the record for view / edit, a clean form for new.
watch(
	() => [props.recordId, editing.value, creating.value],
	async ([id, edit, isNew]) => {
		if (isNew) {
			resetForm();
			return;
		}
		if (!id) return;
		await loadRecord();
		if (!edit || !record.value || record.value.name !== props.recordId) return;
		// Only a request still waiting to be paid opens in edit; anything else shows read-only.
		if (record.value.status !== "Requested") {
			router.replace(recordPath(id));
			return;
		}
		amount.value = record.value.amount_value;
		reason.value = record.value.purpose || "";
	},
	{ immediate: true }
);

async function save() {
	if (!canSubmit.value) return;
	saving.value = true;
	try {
		const payload = { amount: Number(amount.value), purpose: reason.value.trim() };
		if (editing.value && record.value) {
			// save_request sets every field it is given: keep the ones this form does not show.
			Object.assign(payload, {
				name: record.value.name,
				project: record.value.project || null,
				request_date: record.value.request_date,
			});
		}
		const rec = await savePettyCash(payload);
		showToast(editing.value ? __("{0} saved", [rec.name]) : __("{0} requested", [rec.name]));
		load(); // the cash in hand
		resetForm();
		router.replace(recordPath(rec.name));
	} catch (err) {
		showToast(err.message, "error");
	} finally {
		saving.value = false;
	}
}

function onDeleted() {
	load();
	router.replace(LIST);
}
function onChanged() {
	load();
	loadRecord();
}
</script>

<template>
	<template v-if="viewing">
		<FieldMoneyRecord
			:loading="recordLoading"
			:found="!!record"
			:name="record?.name || recordId"
			:amount="record?.amount || ''"
			:pill="record ? __(record.status) : ''"
			:pill-class="STATE_PILL[record?.status] || ''"
			:note="recordNote"
			:description="record?.purpose || ''"
			:sent-back="record?.status === 'Requested' ? record?.sent_back : null"
			:facts="recordFacts"
			:attachments="record?.attachments || []"
		>
			<button
				v-if="mayPay"
				type="button"
				class="mt-4 w-full h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700"
				data-field-petty-pay-open
				@click="paying = true"
			>
				{{ __("Pay") }}
			</button>
		</FieldMoneyRecord>
		<FieldPettyCashPaySheet
			v-if="paying && record"
			:name="record.name"
			@paid="onPaid"
			@close="paying = false"
		/>
		<FieldRecordActions
			v-if="record"
			doctype="Petty Cash Request"
			:name="record.name"
			:noun="__('petty cash request')"
			@edit="router.push({ path: recordPath(record.name), query: { edit: '1' } })"
			@changed="onChanged"
			@deleted="onDeleted"
		/>
	</template>
	<FieldRecordList
		v-else-if="!creating && !editing"
		v-model:search="requests.search.value"
		v-model:filter="status"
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
		searchable
		:search-placeholder="__('Search reason or ID')"
		:filters="filters"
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
		:context="[
			...(editing && record ? [{ label: __('Request'), value: record.name }] : []),
			{ label: __('Holder'), value: data?.holder || '' },
		]"
		:primary-label="editing ? __('Save changes') : __('Submit request')"
		:disabled="!canSubmit"
		:busy="saving"
		:block-note="editing ? '' : blockNote"
		@submit="save"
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
