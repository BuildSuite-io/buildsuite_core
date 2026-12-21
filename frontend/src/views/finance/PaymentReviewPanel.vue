<script setup>
// The In review tab of Project Finance › Payments: the payments waiting for the payment approval
// flow (utils.payment_review), with the same filters as the Payments tab plus a status filter (In
// review or Rejected). A submitted payment is on the Payments tab, so it is not listed here.
// Tick several to submit or reject them together; each is taken on its own and any that can't be
// are listed with why.
import { ref, computed, watch } from "vue";
import { useConfirm } from "@/composables/useConfirm";
import { usePaymentReview } from "@/composables/usePaymentReview";
import { usePaymentFilters } from "@/composables/usePaymentFilters";
import PaymentPreviewModal from "@/components/finance/PaymentPreviewModal.vue";
import PaymentFilterBar from "@/components/finance/PaymentFilterBar.vue";
import DeskList from "@/components/desk/DeskList.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { useSessionStore } from "@/stores/session";
import { fmtINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	// finance_payment.list_review: { approvers, rows }
	review: { type: Object, required: true },
	// Reloads both tabs after a step (the Payments page owns the lists).
	reload: { type: Function, default: null },
});
const session = useSessionStore();

const previewVersion = ref(0);
async function changed() {
	await props.reload?.();
	previewVersion.value += 1;
}
const {
	notice,
	rejecting,
	rejectReason,
	busy,
	run,
	submit,
	startReject,
	confirmReject,
	withdraw,
	ageDays,
} = usePaymentReview(changed);

const approvers = computed(() => (props.review.approvers || []).map((r) => __(r)).join(", "));

const statusFilter = ref("In Review");
const { f, filtered, totalIn, totalOut, hasFilters, clearFilters, accountOptions, partyOptions } =
	usePaymentFilters(() =>
		(props.review.rows || [])
			.filter((r) => !statusFilter.value || r.status === statusFilter.value)
			.map((r) => ({ ...r, extra: `${r.name} ${r.project || ""}` }))
	);
// Oldest first: what has waited longest is what to clear first.
const rows = computed(() =>
	[...filtered.value].sort((a, b) => (a.raised_at || "").localeCompare(b.raised_at || ""))
);

// ---- tick several, then Submit selected / Reject selected ----------------------------
// Only payments you may submit can stay ticked (Select all skips the rest).
const confirmDialog = useConfirm();
const selected = ref([]);
const selectable = computed(
	() =>
		new Set(
			rows.value.filter((r) => r.status === "In Review" && r.can_submit).map((r) => r.name)
		)
);
watch([selected, selectable], () => {
	const keep = selected.value.filter((n) => selectable.value.has(n));
	if (keep.length !== selected.value.length) selected.value = keep;
});
const selectedRows = computed(() => rows.value.filter((r) => selected.value.includes(r.name)));
const selectedIn = computed(() =>
	selectedRows.value.filter((r) => r.dir === "in").reduce((a, r) => a + r.amount, 0)
);
const selectedOut = computed(() =>
	selectedRows.value.filter((r) => r.dir === "out").reduce((a, r) => a + r.amount, 0)
);
const bulkResult = ref(null);
const bulkRejecting = ref(false);
const bulkReason = ref("");
function report(res, verb) {
	bulkResult.value = { verb, done: res.done.length, failed: res.failed };
	selected.value = res.failed.map((x) => x.name).filter((n) => selectable.value.has(n));
}
async function bulkSubmit() {
	const n = selected.value.length;
	const ok = await confirmDialog({
		title: n === 1 ? __("Submit 1 payment?") : __("Submit {0} payments?", [n]),
		message: `${__("In {0}, out {1}.", [
			fmtINR(selectedIn.value),
			fmtINR(selectedOut.value),
		])}\n\n${__(
			"Each is posted: balances and outstandings move. Any that cannot be posted are listed and left in review."
		)}`,
		confirmLabel: __("Submit {0}", [n]),
	});
	if (!ok) return;
	report(await run([...selected.value], "submit"), "submitted");
}
async function bulkReject() {
	if (!bulkReason.value.trim()) {
		bulkResult.value = {
			verb: "rejected",
			done: 0,
			failed: [{ name: "", reason: __("Give a reason for rejecting the payments.") }],
		};
		return;
	}
	const res = await run([...selected.value], "reject", bulkReason.value.trim());
	bulkRejecting.value = false;
	bulkReason.value = "";
	report(res, "rejected");
}
// Whole sentences, so each language words them its own way.
const DONE = {
	submitted: (n) => __("{0} submitted.", [n]),
	rejected: (n) => __("{0} rejected.", [n]),
};
const NOT_DONE = { submitted: __("Not submitted:"), rejected: __("Not rejected:") };

// Click a payment to preview it. It stays open after Submit, showing the new status; Reject goes
// back to the list for the reason.
const previewName = ref("");
async function previewSubmit(p) {
	if (await submit(p)) previewName.value = "";
}
function previewReject(p) {
	previewName.value = "";
	startReject(p);
}
async function previewWithdraw(p) {
	if (await withdraw(p)) previewName.value = "";
}

const columns = [
	{ key: "name", label: __("Payment") },
	{ key: "party", label: __("Party") },
	{ key: "raised_by", label: __("Raised by") },
	{ key: "approver", label: __("Submitted by") },
	{ key: "amount", label: __("Amount"), align: "right" },
	{ key: "actions", label: "" },
];
</script>

<template>
	<div data-payments-review>
		<PaymentFilterBar
			class="mb-3"
			:f="f"
			:account-options="accountOptions"
			:party-options="partyOptions"
			:has-filters="hasFilters"
			:total-in="totalIn"
			:total-out="totalOut"
			:count="rows.length"
			@clear="clearFilters"
		>
			<template #status>
				<select
					v-model="statusFilter"
					data-review-status-filter
					:aria-label="__('Status')"
					class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
				>
					<option value="In Review">{{ __("In review") }}</option>
					<option value="Rejected">{{ __("Rejected") }}</option>
					<option value="">{{ __("In review & rejected") }}</option>
				</select>
			</template>
		</PaymentFilterBar>
		<p class="text-[11px] text-ink-500 mb-3">
			{{
				__(
					"Not posted yet. Submitting posts the payment and moves balances. Submitted by: {0}.",
					[approvers]
				)
			}}
		</p>
		<p v-if="notice" class="text-xs text-danger-700 mb-3">{{ notice }}</p>
		<div
			v-if="rejecting"
			class="mb-3 px-3 py-2.5 border border-ink-200 bg-ink-50 flex items-center gap-2 flex-wrap"
			style="border-radius: 6px"
		>
			<span class="text-xs text-ink-700">{{
				__("Reject {0} ({1}, {2}):", [
					rejecting.name,
					rejecting.party,
					fmtINR(rejecting.amount),
				])
			}}</span>
			<input
				v-model="rejectReason"
				data-review-reason
				type="text"
				:placeholder="__('Why? (required)')"
				class="text-xs px-2.5 py-1.5 border border-ink-200 rounded-md flex-1 min-w-[200px] focus:outline-none focus:ring-2 focus:ring-brand-200"
			/>
			<button
				type="button"
				class="text-[11px] px-2 py-1 border border-ink-200 bg-white rounded-md"
				@click="rejecting = null"
			>
				{{ __("Back") }}
			</button>
			<button
				type="button"
				class="text-[11px] px-2 py-1 bg-danger-600 text-white rounded-md disabled:opacity-50"
				:disabled="busy"
				@click="confirmReject"
			>
				{{ __("Reject") }}
			</button>
		</div>

		<!-- Bulk actions for the ticked payments -->
		<div
			v-if="selected.length"
			data-review-bulk
			class="mb-3 px-3 py-2.5 border border-brand-200 bg-brand-50 flex items-center gap-3 flex-wrap"
			style="border-radius: 6px"
		>
			<span class="text-xs text-ink-900 font-medium">{{
				__("{0} selected", [selected.length])
			}}</span>
			<span class="text-xs text-ink-600"
				>{{ __("In") }}
				<span class="tabular-nums text-success-700">{{ fmtINR(selectedIn) }}</span> ·
				{{ __("Out") }}
				<span class="tabular-nums text-danger-700">{{ fmtINR(selectedOut) }}</span></span
			>
			<span class="flex-1"></span>
			<template v-if="!bulkRejecting">
				<button
					type="button"
					class="text-[11px] text-ink-600 hover:underline"
					@click="selected = []"
				>
					{{ __("Clear") }}
				</button>
				<button
					type="button"
					data-review-bulk-reject
					class="text-[11px] px-2 py-1 border border-danger-200 text-danger-700 bg-white hover:bg-danger-50 rounded-md"
					@click="
						bulkRejecting = true;
						bulkReason = '';
					"
				>
					{{ __("Reject selected") }}
				</button>
				<button
					type="button"
					data-review-bulk-submit
					class="text-[11px] px-2 py-1 bg-ink-900 hover:bg-ink-800 text-white rounded-md disabled:opacity-50"
					:disabled="busy"
					@click="bulkSubmit"
				>
					{{ __("Submit selected") }}
				</button>
			</template>
			<template v-else>
				<input
					v-model="bulkReason"
					data-review-bulk-reason
					type="text"
					:placeholder="__('One reason for all (required)')"
					class="text-xs px-2.5 py-1.5 border border-ink-200 rounded-md flex-1 min-w-[220px] focus:outline-none focus:ring-2 focus:ring-brand-200"
				/>
				<button
					type="button"
					class="text-[11px] px-2 py-1 border border-ink-200 bg-white rounded-md"
					@click="bulkRejecting = false"
				>
					{{ __("Back") }}
				</button>
				<button
					type="button"
					class="text-[11px] px-2 py-1 bg-danger-600 text-white rounded-md disabled:opacity-50"
					:disabled="busy"
					@click="bulkReject"
				>
					{{ __("Reject {0}", [selected.length]) }}
				</button>
			</template>
		</div>
		<div
			v-if="bulkResult"
			data-review-bulk-result
			class="mb-3 px-3 py-2 border text-xs"
			style="border-radius: 6px"
			:class="
				bulkResult.failed.length
					? 'border-warning-300 bg-warning-50'
					: 'border-success-200 bg-success-50'
			"
		>
			<span v-if="bulkResult.done">{{ DONE[bulkResult.verb](bulkResult.done) }}</span>
			<template v-if="bulkResult.failed.length">
				<span> {{ NOT_DONE[bulkResult.verb] }}</span>
				<ul class="mt-1 list-disc ps-5">
					<li v-for="x in bulkResult.failed" :key="x.name || x.reason">
						<span v-if="x.name" class="font-mono">{{ x.name }}</span> {{ x.reason }}
					</li>
				</ul>
			</template>
			<button
				type="button"
				class="ms-2 text-ink-500 hover:underline"
				@click="bulkResult = null"
			>
				{{ __("Dismiss") }}
			</button>
		</div>

		<DeskList
			v-model:selected="selected"
			bulk-select
			:rows="rows"
			:columns="columns"
			row-key="name"
			:page-size="20"
			:show-toolbar="false"
			@row-click="(r) => (previewName = r.name)"
		>
			<template #cell-name="{ row }">
				<div class="font-mono text-[11px] text-ink-700">{{ row.name }}</div>
				<div class="text-[11px] text-ink-500">
					{{ __(row.type) }}<template v-if="row.ref"> · {{ row.ref }}</template> ·
					{{ fmtDate(row.date) }}
				</div>
			</template>
			<template #cell-party="{ row }">
				<div class="text-sm text-ink-900">{{ row.party }}</div>
				<div v-if="row.project" class="text-[11px] text-ink-500">{{ row.project }}</div>
			</template>
			<template #cell-raised_by="{ row }">
				<UserAvatar v-if="row.raised_by" :user-id="row.raised_by" size="xs" show-name />
				<div
					v-if="row.status === 'In Review'"
					class="text-[11px] mt-0.5"
					:class="ageDays(row) >= 3 ? 'text-warning-700' : 'text-ink-500'"
				>
					{{
						ageDays(row) === 1
							? __("1 day in review")
							: __("{0} days in review", [ageDays(row)])
					}}
				</div>
			</template>
			<template #cell-approver="{ row }">
				<span v-if="row.status === 'In Review'" class="text-xs text-ink-600">{{
					approvers
				}}</span>
				<template v-else>
					<StatusBadge :status="row.status" />
					<div v-if="row.status === 'Rejected'" class="text-[11px] text-ink-500 mt-0.5">
						{{ row.reject_reason }}
					</div>
				</template>
			</template>
			<template #cell-amount="{ row }">
				<span
					class="text-sm tabular-nums font-medium"
					:class="row.dir === 'in' ? 'text-success-700' : 'text-danger-700'"
					>{{ fmtINR(row.amount) }}</span
				>
			</template>
			<template #cell-actions="{ row }">
				<div
					v-if="row.status === 'In Review'"
					class="text-end whitespace-nowrap"
					@click.stop
				>
					<template v-if="row.can_submit || row.can_reject">
						<button
							v-if="row.can_reject"
							type="button"
							class="text-[11px] text-danger-600 hover:underline me-3"
							@click="startReject(row)"
						>
							{{ __("Reject") }}
						</button>
						<button
							v-if="row.can_submit"
							type="button"
							data-review-submit
							class="text-[11px] px-2 py-1 bg-ink-900 hover:bg-ink-800 text-white rounded-md disabled:opacity-50"
							:disabled="busy"
							@click="submit(row)"
						>
							{{ __("Submit") }}
						</button>
					</template>
					<button
						v-else-if="row.raised_by === session.user"
						type="button"
						class="text-[11px] text-ink-600 hover:underline"
						@click="withdraw(row)"
					>
						{{ __("Withdraw") }}
					</button>
					<span v-else class="text-[11px] text-ink-400">{{ __("Waiting") }}</span>
				</div>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{
						hasFilters
							? __("No payments match the filters.")
							: statusFilter === "In Review"
							? __("Nothing waiting in review.")
							: __("Nothing here.")
					}}
				</div>
			</template>
		</DeskList>
		<PaymentPreviewModal
			:name="previewName"
			:version="previewVersion"
			@close="previewName = ''"
			@submit="previewSubmit"
			@reject="previewReject"
			@withdraw="previewWithdraw"
		/>
	</div>
</template>
