<script setup>
// One thing to review, on a phone (prototype SiteReviewView, S493): any kind the Review inbox
// holds (material request, stage plan, scope change, estimate, measurement book, expense, petty
// cash). The facts the approver needs, what Review checked, a material request's lines, then the
// decision. Send back (or Reject) asks for the reason, required, in a bottom sheet.
//
// The item and its decisions are the Review inbox's own (api.review.get_review_item / decide):
// the buttons are exactly the item's `actions`, which the server derives from Core's rules, and
// each decision goes through Core's endpoint for that kind. Petty cash is paid here with the Pay
// sheet (the account, the day and a reference; the full app's disburse endpoint) by whoever may
// pay it. A record no longer waiting says so.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldSheet from "../components/FieldSheet.vue";
import FieldPettyCashPaySheet from "../components/FieldPettyCashPaySheet.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { decideReview, getReviewItem } from "@/data/reviewApi";
import { appUrl } from "@/utils/appRoute";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { getFrappeHost } from "@/utils/session";
import { __ } from "@/utils/translate";

const props = defineProps({
	kind: { type: String, required: true },
	id: { type: String, required: true },
});
const router = useRouter();

const item = ref(null);
const loading = ref(true);
const error = ref("");
const busy = ref(false);

async function load() {
	loading.value = true;
	error.value = "";
	try {
		item.value = await getReviewItem(props.kind, props.id);
	} catch {
		item.value = null;
	} finally {
		loading.value = false;
	}
}
watch(() => [props.kind, props.id], load, { immediate: true });

const actions = computed(() => item.value?.actions || {});
const waiting = computed(() => !!item.value?.waiting);
const canAct = computed(
	() =>
		waiting.value && !!(actions.value.approve || actions.value.send_back || actions.value.pay)
);
const paying = ref(false);
function onPaid() {
	paying.value = false;
	router.push("/review");
}
const facts = computed(() => {
	const r = item.value;
	if (!r) return [];
	return [
		[__("Project"), r.project_name || ""],
		[__("From"), r.from_name || ""],
		[__("Waiting since"), r.at ? fmtDate(String(r.at).slice(0, 10)) : ""],
	].filter(([, v]) => v);
});
const toDecide = computed(() => (item.value?.checks || []).filter((c) => !c.ok).length);
const fullAppUrl = computed(() =>
	item.value ? `${getFrappeHost()}${appUrl(item.value.route)}` : ""
);

async function decide(decision, reason = null) {
	busy.value = true;
	error.value = "";
	try {
		const res = await decideReview(props.kind, props.id, decision, reason);
		showToast(res?.message || __("Done."));
		router.push("/review");
	} catch (err) {
		error.value =
			err.message || __("This could not be done. It may have changed since you opened it.");
	} finally {
		busy.value = false;
	}
}
const approve = () => decide("approve");

const sendBackOpen = ref(false);
const reason = ref("");
function openSendBack() {
	reason.value = "";
	sendBackOpen.value = true;
}
function sendBack() {
	const why = reason.value.trim();
	if (!why) return;
	sendBackOpen.value = false;
	decide("send_back", why);
}
</script>

<template>
	<div class="px-4 pt-4 field-page-pad">
		<p v-if="loading && !item" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<div v-else-if="!item" class="bg-ink-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-ink-900">{{ __("Not found") }}</p>
			<p class="mt-1 text-sm text-ink-600">
				{{ __("It may have been deleted, or it belongs to someone else.") }}
			</p>
		</div>
		<template v-else>
			<p class="text-xs uppercase tracking-wider text-ink-500">{{ item.kind_label }}</p>
			<div class="flex items-start gap-2 mt-1">
				<h2 class="flex-1 min-w-0 text-xl font-semibold text-ink-900 leading-snug">
					{{ item.title }}
				</h2>
				<StatusBadge v-if="item.state" :status="item.state" />
			</div>
			<p v-if="item.sub" class="mt-1 text-sm text-ink-600">{{ item.sub }}</p>

			<p
				v-if="error"
				class="mt-3 bg-danger-50 rounded-2xl px-4 py-3 text-sm text-danger-700"
			>
				{{ error }}
			</p>
			<p v-if="!waiting" class="mt-3 bg-ink-50 rounded-2xl px-4 py-3 text-sm text-ink-700">
				{{ __("This is no longer waiting for approval.") }}
			</p>

			<dl v-if="facts.length" class="mt-4 bg-ink-50 rounded-2xl px-4 py-3 space-y-2">
				<div v-for="[k, v] in facts" :key="k" class="flex gap-3 text-sm">
					<dt class="w-28 flex-shrink-0 text-ink-500">{{ k }}</dt>
					<dd class="flex-1 min-w-0 text-ink-900 font-medium break-words">{{ v }}</dd>
				</div>
			</dl>

			<!-- what Review checked -->
			<template v-if="item.checks?.length">
				<div class="flex items-baseline mt-5 mb-2">
					<p class="text-sm font-medium text-ink-700">{{ __("Review checked") }}</p>
					<span class="ml-auto text-xs text-ink-500">{{
						toDecide ? __("{0} to decide", [toDecide]) : __("Nothing to decide")
					}}</span>
				</div>
				<ul
					class="border border-ink-200 rounded-2xl px-4 py-3 space-y-2"
					data-review-checks
				>
					<li
						v-for="(c, ci) in item.checks"
						:key="ci"
						class="flex items-start gap-2 text-sm"
					>
						<span
							class="flex-shrink-0 mt-0.5 font-semibold"
							:class="c.ok ? 'text-success-600' : 'text-warning-600'"
							aria-hidden="true"
							>{{ c.ok ? "✓" : "!" }}</span
						>
						<span :class="c.ok ? 'text-ink-700' : 'text-ink-900'">{{ c.text }}</span>
					</li>
				</ul>
			</template>

			<!-- a material request's lines -->
			<template v-if="item.lines?.length">
				<p class="text-sm font-medium text-ink-700 mt-5 mb-2">
					{{ __("Items ({0})", [item.lines.length]) }}
				</p>
				<div class="border border-ink-200 rounded-2xl overflow-hidden">
					<div
						v-for="(it, i) in item.lines"
						:key="i"
						class="px-4 py-3 border-b border-ink-100 last:border-0"
					>
						<div class="flex items-baseline gap-2">
							<p class="flex-1 min-w-0 text-base text-ink-900">{{ it.item_name }}</p>
							<p
								class="text-base font-semibold text-ink-900 tabular-nums whitespace-nowrap"
							>
								{{ it.qty }} {{ it.uom }}
							</p>
						</div>
						<p v-if="it.cost_code" class="text-xs text-ink-500 mt-0.5">
							{{ __("Cost code {0}", [it.cost_code]) }}
						</p>
					</div>
				</div>
			</template>

			<!-- petty cash: paid here (Pay), else in the full app -->
			<div
				v-if="waiting && actions.finish_in_core && !actions.pay"
				class="mt-5 bg-ink-50 rounded-2xl px-4 py-3 text-sm text-ink-700"
			>
				{{ __("Pay this in the full app: paying needs an account.") }}
				<a :href="fullAppUrl" class="block mt-2 font-medium text-brand-700">{{
					__("Open full app")
				}}</a>
			</div>
		</template>

		<!-- actions: exactly what the server allows -->
		<div v-if="item && canAct" class="fixed bottom-0 inset-x-0 z-40">
			<div
				class="field-col bg-white border-t border-ink-200 field-action-bar grid gap-2"
				:class="actions.approve && actions.send_back ? 'grid-cols-2' : 'grid-cols-1'"
			>
				<button
					v-if="actions.send_back"
					type="button"
					class="h-12 rounded-xl border border-danger-200 text-danger-700 text-base font-semibold active:bg-danger-50 disabled:opacity-40"
					:disabled="busy"
					data-review-reject
					@click="openSendBack"
				>
					{{ actions.send_back }}
				</button>
				<button
					v-if="actions.approve"
					type="button"
					class="h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700 disabled:opacity-40"
					:disabled="busy"
					data-review-approve
					@click="approve"
				>
					{{ busy ? __("Saving…") : actions.approve }}
				</button>
				<button
					v-if="actions.pay"
					type="button"
					class="h-12 rounded-xl bg-brand-600 text-white text-base font-semibold active:bg-brand-700 disabled:opacity-40"
					:disabled="busy"
					data-review-pay
					@click="paying = true"
				>
					{{ actions.pay }}
				</button>
			</div>
		</div>

		<FieldPettyCashPaySheet
			v-if="paying && item"
			:name="item.name"
			@paid="onPaid"
			@close="paying = false"
		/>

		<FieldSheet
			v-if="sendBackOpen"
			:title="actions.send_back"
			:sub="__('The reason is sent back with it.')"
			@close="sendBackOpen = false"
		>
			<div class="px-4 py-4">
				<label class="block text-sm text-ink-700 mb-1.5" for="review-reason">{{
					__("Reason")
				}}</label>
				<textarea
					id="review-reason"
					v-model="reason"
					rows="4"
					class="w-full px-3 py-2.5 text-base border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
					:placeholder="__('What needs to change')"
				></textarea>
			</div>
			<template #footer>
				<button
					type="button"
					class="w-full h-12 rounded-xl bg-danger-600 text-white text-base font-semibold disabled:opacity-40"
					:disabled="!reason.trim()"
					@click="sendBack"
				>
					{{ actions.send_back }}
				</button>
			</template>
		</FieldSheet>
	</div>
</template>
