<script setup>
// A payment at a glance, as a popup, from either tab of Project Finance › Payments. Read only: the
// actions of a payment in review are emitted and run by the In review tab, through the same
// handlers as its row buttons.
//
// `name` is the Payment Entry to show; its details come from finance_payment.get_payment: who, how
// much, the account, the invoice or bill it pays with what is outstanding now (and after it, while
// in review), what an advance has left, and the review history.
import { ref, computed, watch, onMounted, onUnmounted } from "vue";
import { useSessionStore } from "@/stores/session";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { getFinancePayment } from "@/data/financePaymentApi";
import { approverLabel } from "@/composables/usePaymentReview";
import { fmtINR, fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({
	name: { type: String, default: "" },
	// Bumped by the parent after a step, so an open popup reloads.
	version: { type: Number, default: 0 },
});
const emit = defineEmits(["close", "submit", "reject", "withdraw"]);
const session = useSessionStore();

const p = ref(null);
const error = ref("");
async function load() {
	p.value = null;
	error.value = "";
	if (!props.name) return;
	try {
		p.value = await getFinancePayment(props.name);
	} catch (err) {
		error.value = err.message;
	}
}
watch(() => [props.name, props.version], load, { immediate: true });

const inReview = computed(() => p.value?.status === "In Review");
const doc = computed(() => p.value?.target || null);
const approvers = computed(() => approverLabel(p.value?.approvers || []));
const facts = computed(() =>
	[
		[__("Date"), fmtDate(p.value.date)],
		[p.value.dir === "in" ? __("Received into") : __("Paid from"), p.value.account],
		[__("Mode"), p.value.mode_of_payment],
		[__("Reference no"), p.value.reference_no],
		[__("Project"), p.value.project || doc.value?.project],
		[__("Company"), p.value.company],
		[__("To be submitted by"), inReview.value ? approvers.value : ""],
	].filter(([, v]) => v && v !== "—")
);
const ACTIONS = { Raised: __("Raised"), Submitted: __("Submitted"), Rejected: __("Rejected") };

function onKey(e) {
	if (e.key === "Escape" && props.name) emit("close");
}
onMounted(() => window.addEventListener("keydown", onKey));
onUnmounted(() => window.removeEventListener("keydown", onKey));
</script>

<template>
	<Teleport to="body">
		<div
			v-if="name"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-end sm:items-center justify-center sm:p-4"
			@click="emit('close')"
		>
			<div
				data-payment-preview
				class="bg-white w-full sm:max-w-lg max-h-[92vh] flex flex-col rounded-t-2xl sm:rounded-xl border border-ink-200 shadow-fp-lg"
				role="dialog"
				aria-modal="true"
				aria-labelledby="payment-preview-title"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between gap-3 shrink-0"
				>
					<div>
						<h2 id="payment-preview-title" class="text-sm font-semibold text-ink-900">
							{{ p ? __(p.type) : __("Payment") }}
						</h2>
						<p class="text-[11px] font-mono text-ink-500">{{ name }}</p>
					</div>
					<div class="flex items-center gap-2">
						<StatusBadge v-if="p" :status="p.status" />
						<button
							type="button"
							class="w-9 h-9 -me-1.5 flex items-center justify-center text-ink-500 hover:text-ink-900 hover:bg-ink-50 rounded-lg"
							:aria-label="__('Close')"
							@click="emit('close')"
						>
							<svg
								class="w-4 h-4"
								fill="none"
								stroke="currentColor"
								viewBox="0 0 24 24"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M6 18L18 6M6 6l12 12"
								/>
							</svg>
						</button>
					</div>
				</header>

				<div class="px-5 py-4 overflow-y-auto flex-1 space-y-4 text-xs">
					<p v-if="error" class="text-danger-700">{{ error }}</p>
					<p v-else-if="!p" class="text-ink-400 italic">{{ __("Loading…") }}</p>
					<template v-else>
						<div class="flex items-end justify-between gap-3">
							<div>
								<div class="text-[11px] text-ink-500">
									{{ p.dir === "in" ? __("Received from") : __("Paid to") }}
								</div>
								<div class="text-sm font-medium text-ink-900">{{ p.party }}</div>
							</div>
							<div
								class="text-xl font-semibold tabular-nums whitespace-nowrap"
								:class="p.dir === 'in' ? 'text-success-700' : 'text-danger-700'"
							>
								{{ fmtINR(p.amount) }}
							</div>
						</div>

						<dl class="grid grid-cols-2 gap-x-4 gap-y-3">
							<div v-for="[label, value] in facts" :key="label">
								<dt class="text-[11px] text-ink-500">{{ label }}</dt>
								<dd class="text-ink-900">{{ value }}</dd>
							</div>
						</dl>

						<div
							v-if="p.status === 'Rejected' && p.reject_reason"
							class="px-3 py-2 border border-danger-200 bg-danger-50 text-danger-700 rounded-lg"
						>
							{{ __("Rejected: {0}", [p.reject_reason]) }}
						</div>

						<div
							v-if="doc"
							class="border border-ink-200 rounded-lg"
							data-payment-preview-doc
						>
							<div
								class="px-3 py-2 border-b border-ink-100 flex items-center justify-between gap-2"
							>
								<span class="text-ink-500"
									>{{ __(doc.label) }}
									<DeskLink v-if="doc.route" :to="doc.route">{{
										doc.name
									}}</DeskLink
									><span v-else class="text-ink-900">{{ doc.name }}</span>
									<template v-if="doc.supplier_no">
										· {{ __("their no. {0}", [doc.supplier_no]) }}</template
									></span
								>
								<span v-if="doc.due_date" class="text-ink-500">{{
									__("Due {0}", [fmtDate(doc.due_date)])
								}}</span>
							</div>
							<template v-if="doc.route">
								<div class="px-3 py-1.5 flex text-ink-600">
									<span class="flex-1">{{
										doc.label === "Subcontractor bill"
											? __("Net payable")
											: __("Total")
									}}</span
									><span class="tabular-nums">{{ fmtINR(doc.total) }}</span>
								</div>
								<div class="px-3 py-1.5 flex text-ink-600">
									<span class="flex-1">{{ __("Outstanding now") }}</span
									><span class="tabular-nums">{{
										fmtINR(doc.outstanding)
									}}</span>
								</div>
								<div
									v-if="inReview"
									class="px-3 py-1.5 flex text-ink-900 font-medium border-t border-ink-100"
								>
									<span class="flex-1">{{ __("After this payment") }}</span
									><span class="tabular-nums">{{
										fmtINR(Math.max(0, doc.outstanding - p.amount))
									}}</span>
								</div>
							</template>
						</div>
						<div
							v-else-if="p.allocated != null"
							class="border border-ink-200 rounded-lg"
						>
							<div class="px-3 py-1.5 flex text-ink-600">
								<span class="flex-1">{{
									p.dir === "in"
										? __("Set against invoices")
										: __("Set against bills")
								}}</span
								><span class="tabular-nums">{{ fmtINR(p.allocated) }}</span>
							</div>
							<div
								class="px-3 py-1.5 flex text-ink-900 font-medium border-t border-ink-100"
							>
								<span class="flex-1">{{ __("Still unused") }}</span
								><span class="tabular-nums">{{
									fmtINR(Math.max(0, p.amount - p.allocated))
								}}</span>
							</div>
						</div>

						<div v-if="p.history?.length">
							<div class="text-[11px] text-ink-500 mb-1.5">
								{{ __("Review history") }}
							</div>
							<div
								v-for="(a, i) in p.history"
								:key="i"
								class="flex items-center gap-2 py-1 flex-wrap"
							>
								<span class="w-16 text-ink-900">{{
									ACTIONS[a.action] || __(a.action)
								}}</span>
								<UserAvatar v-if="a.by" :user-id="a.by" size="xs" show-name />
								<span class="text-ink-500">{{
									fmtDate((a.at || "").slice(0, 10))
								}}</span>
								<span v-if="a.comment" class="text-ink-600">{{ a.comment }}</span>
							</div>
						</div>
					</template>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 shrink-0"
				>
					<button
						type="button"
						class="text-xs px-3 h-9 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="emit('close')"
					>
						{{ __("Close") }}
					</button>
					<template v-if="p && inReview && (p.can_submit || p.can_reject)">
						<button
							v-if="p.can_reject"
							type="button"
							data-preview-reject
							class="text-xs px-3 h-9 border border-danger-200 text-danger-700 bg-white hover:bg-danger-50 rounded-md"
							@click="emit('reject', p)"
						>
							{{ __("Reject") }}
						</button>
						<button
							v-if="p.can_submit"
							type="button"
							data-preview-submit
							class="desk-save-btn !h-9"
							@click="emit('submit', p)"
						>
							{{ __("Submit") }}
						</button>
					</template>
					<button
						v-else-if="p && inReview && p.raised_by === session.user"
						type="button"
						class="text-xs px-3 h-9 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="emit('withdraw', p)"
					>
						{{ __("Withdraw") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
