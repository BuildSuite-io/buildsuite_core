<script setup>
// One Review item (prototype V3, S479/S484): what was checked, a material request's lines with
// what is already at site, and the decision. Approve / Send back / Ask come from the item's own
// `actions`, which the server derives from Core's rules (workflow transitions, approver roles,
// write permission), and every decision goes through Core's endpoint for that kind, so a role that
// cannot approve on the record cannot approve here either. A refusal is shown, not hidden.
//
// Installed apps add their own buttons in "review.detail.actions" ({ item } as context), e.g. an
// assistant's "Discuss".
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { askRequester, decideReview, getReviewItem } from "@/data/reviewApi";
import { useDataStore } from "@/stores";
import { useSessionStore } from "@/stores/session";
import { __ } from "@/utils/translate";
import ExtensionSlot from "@/components/ExtensionSlot.vue";

const props = defineProps({
	itemKey: { type: String, required: true }, // "<kind>:<name>"
	showBack: { type: Boolean, default: false },
});
const emit = defineEmits(["back", "decided"]);

const store = useDataStore();
const session = useSessionStore();
const item = ref(null);
const loading = ref(true);
const loadError = ref("");
const notice = ref(null); // { tone, text }
const mode = ref(""); // "" | "send_back" | "ask"
const note = ref("");
const busy = ref(false);
const decided = ref(false);

const kind = computed(() => props.itemKey.split(":")[0]);
const name = computed(() => props.itemKey.slice(kind.value.length + 1));

async function load() {
	loading.value = true;
	loadError.value = "";
	try {
		item.value = await getReviewItem(kind.value, name.value);
	} catch (e) {
		item.value = null;
		loadError.value = e.message;
	} finally {
		loading.value = false;
	}
}
watch(
	() => props.itemKey,
	() => {
		notice.value = null;
		mode.value = "";
		note.value = "";
		decided.value = false;
		load();
	},
	{ immediate: true }
);

const actions = computed(() => item.value?.actions || {});
const actionable = computed(
	() =>
		!decided.value &&
		item.value?.waiting &&
		(actions.value.approve || actions.value.send_back || actions.value.finish_in_core)
);
const canAsk = computed(
	() =>
		!decided.value &&
		item.value?.waiting &&
		item.value?.from_user &&
		item.value?.from_user !== session.user
);
const toDecide = computed(() => (item.value?.checks || []).filter((c) => !c.ok).length);
const firstName = computed(() => String(item.value?.from_name || "").split(" ")[0]);

async function run(fn, done) {
	busy.value = true;
	notice.value = null;
	try {
		const res = await fn();
		notice.value = { tone: "success", text: res?.message || done };
		return res;
	} catch (e) {
		notice.value = {
			tone: "danger",
			text: e.message || __("Core did not accept this. Open it in Core to see why."),
		};
		return null;
	} finally {
		busy.value = false;
	}
}
async function approve() {
	const res = await run(() => decideReview(kind.value, name.value, "approve"), __("Done."));
	if (res) {
		decided.value = true;
		store.loadReviewCount();
		emit("decided", { key: props.itemKey });
	}
}
async function sendBack() {
	const reason = note.value.trim();
	if (!reason) return;
	const res = await run(
		() => decideReview(kind.value, name.value, "send_back", reason),
		__("Sent back.")
	);
	if (res) {
		decided.value = true;
		mode.value = "";
		note.value = "";
		store.loadReviewCount();
		emit("decided", { key: props.itemKey });
	}
}
async function ask() {
	const res = await run(
		() => askRequester(kind.value, name.value, note.value.trim() || null),
		""
	);
	if (res) {
		mode.value = "";
		note.value = "";
	}
}
</script>

<template>
	<div v-if="loading && !item" class="flex-1 p-6 space-y-3" aria-busy="true">
		<div class="h-4 w-1/3 rounded bg-ink-100 animate-pulse"></div>
		<div class="h-6 w-2/3 rounded bg-ink-100 animate-pulse"></div>
		<div class="h-24 rounded bg-ink-100 animate-pulse"></div>
	</div>
	<div
		v-else-if="!item"
		class="flex-1 flex flex-col items-center justify-center gap-3 text-sm text-ink-500 px-6 text-center"
	>
		<span>{{ loadError || __("This item is no longer waiting on you.") }}</span>
		<button
			v-if="showBack"
			type="button"
			class="text-xs text-brand-700 hover:underline"
			@click="emit('back')"
		>
			{{ __("Back to the list") }}
		</button>
	</div>
	<div v-else class="h-full min-h-0 flex flex-col" data-test="review-detail">
		<div class="px-4 sm:px-6 py-3 border-b border-ink-100 flex items-center gap-2 shrink-0">
			<button
				v-if="showBack"
				type="button"
				class="shrink-0 whitespace-nowrap text-xs text-ink-600 hover:text-ink-900 me-1"
				:title="__('Back to the whole list')"
				data-test="review-back"
				@click="emit('back')"
			>
				<span class="bidi-arrow">←</span> {{ __("All items") }}
			</button>
			<span class="text-xs text-ink-500 min-w-0 truncate"
				>{{ item.kind_label }} · {{ item.name }}</span
			>
			<RouterLink
				:to="item.route"
				class="ms-auto shrink-0 text-xs font-medium text-ink-800 hover:underline flex items-center gap-1"
				>{{ __("Open in Core") }}
				<svg
					class="w-3 h-3"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2.2"
					stroke-linecap="round"
					aria-hidden="true"
				>
					<path d="M7 17 17 7M8 7h9v9" />
				</svg>
			</RouterLink>
		</div>

		<div class="flex-1 overflow-y-auto px-4 sm:px-6 py-5">
			<h2 class="text-xl font-semibold text-ink-900" data-test="review-detail-title">
				<bdi>{{ item.title }}</bdi>
			</h2>
			<div class="text-xs text-ink-500 mt-1">
				<template v-if="item.project_name">{{ item.project_name }}</template>
				<template v-if="item.from_name">
					· {{ __("from {0}", [item.from_name]) }}</template
				>
				<template v-if="item.sub"> · {{ item.sub }}</template>
			</div>

			<div
				v-if="notice"
				class="mt-4 rounded-lg px-3 py-2 text-xs border"
				:class="
					notice.tone === 'success'
						? 'bg-success-50 text-success-800 border-success-100'
						: 'bg-danger-50 text-danger-800 border-danger-100'
				"
				role="status"
				data-test="review-notice"
			>
				{{ notice.text }}
			</div>

			<div
				v-if="item.checks.length"
				class="bg-white border border-ink-200 rounded-lg mt-4 p-4"
			>
				<div class="flex items-center mb-2">
					<div class="text-sm font-semibold text-ink-900">
						{{ __("Review checked") }}
					</div>
					<span class="ms-auto text-xs text-ink-500">{{
						toDecide ? __("{0} to decide", [toDecide]) : __("Nothing to decide")
					}}</span>
				</div>
				<ul class="space-y-1.5">
					<li
						v-for="(c, ci) in item.checks"
						:key="ci"
						class="flex items-start gap-2 text-sm"
						:data-test="c.ok ? 'review-check-ok' : 'review-check-flag'"
					>
						<svg
							v-if="c.ok"
							class="w-4 h-4 text-success-600 shrink-0 mt-0.5"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2.4"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<polyline points="20 6 9 17 4 12" />
						</svg>
						<svg
							v-else
							class="w-4 h-4 text-warning-600 shrink-0 mt-0.5"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2.2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<path
								d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"
							/>
							<path d="M12 9v4" />
							<path d="M12 17h.01" />
						</svg>
						<span :class="c.ok ? 'text-ink-700' : 'text-ink-900'">{{ c.text }}</span>
					</li>
				</ul>
			</div>

			<div
				v-if="item.lines?.length"
				class="bg-white border border-ink-200 rounded-lg mt-4 overflow-hidden"
			>
				<div
					class="px-4 py-2.5 text-sm font-semibold text-ink-900 border-b border-ink-100"
				>
					{{ __("Lines") }}
				</div>
				<div class="overflow-x-auto">
					<table class="w-full text-sm">
						<thead>
							<tr
								class="bg-ink-50 text-[11px] uppercase tracking-wider text-ink-500"
							>
								<th class="text-start font-medium px-4 py-1.5">
									{{ __("Item") }}
								</th>
								<th class="text-end font-medium px-3 py-1.5">
									{{ __("Asked") }}
								</th>
								<th class="text-end font-medium px-3 py-1.5">
									{{ __("At site") }}
								</th>
								<th class="text-end font-medium px-4 py-1.5">
									{{ __("Estimate") }}
								</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(l, li) in item.lines"
								:key="li"
								class="border-t border-ink-100"
							>
								<td class="px-4 py-2 text-ink-900">
									{{ l.item_name }}
									<div class="text-[11px] text-ink-500">{{ l.uom }}</div>
								</td>
								<td class="px-3 py-2 text-end tabular-nums">{{ l.qty }}</td>
								<td
									class="px-3 py-2 text-end tabular-nums"
									:class="
										l.at_site > 0
											? 'text-warning-700 font-medium'
											: 'text-ink-500'
									"
								>
									{{ l.at_site }}
								</td>
								<td class="px-4 py-2 text-end tabular-nums text-ink-700">
									{{ l.amount ? l.amount_text : "—" }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div class="px-4 py-2 text-[11px] text-ink-500 border-t border-ink-100">
					{{ __("To change a quantity, open the request in Core.") }}
				</div>
			</div>

			<div v-if="mode" class="mt-4">
				<label class="text-xs text-ink-600" :for="`note-${itemKey}`">{{
					mode === "send_back"
						? __("Why are you sending it back? (required)")
						: __("Your question for {0} (optional)", [
								item.from_name || __("the requester"),
						  ])
				}}</label>
				<textarea
					:id="`note-${itemKey}`"
					v-model="note"
					rows="2"
					class="mt-1 w-full border border-ink-200 rounded-md px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-brand-100 focus:border-brand-500"
					:placeholder="
						mode === 'send_back'
							? __('Say what needs to change')
							: __('e.g. Is the cement for the slab or the plaster?')
					"
					data-test="review-note"
				></textarea>
			</div>
		</div>

		<div
			v-if="actionable || canAsk"
			class="px-4 sm:px-6 py-3 border-t border-ink-100 flex flex-wrap items-center gap-2 shrink-0"
			data-test="review-actions"
		>
			<template v-if="mode === 'send_back'">
				<button
					type="button"
					class="px-3 py-1.5 rounded-md bg-danger-600 text-white text-sm font-medium hover:bg-danger-700 disabled:opacity-40"
					:disabled="!note.trim() || busy"
					data-test="review-send-back-confirm"
					@click="sendBack"
				>
					{{ actions.send_back }}
				</button>
				<button
					type="button"
					class="px-3 py-1.5 rounded-md border border-ink-200 text-sm hover:bg-ink-50"
					@click="mode = ''"
				>
					{{ __("Cancel") }}
				</button>
			</template>
			<template v-else-if="mode === 'ask'">
				<button
					type="button"
					class="px-3 py-1.5 rounded-md bg-brand-700 text-white text-sm font-medium hover:bg-brand-800 disabled:opacity-40"
					:disabled="busy"
					data-test="review-ask-confirm"
					@click="ask"
				>
					{{ __("Ask {0}", [firstName || __("the requester")]) }}
				</button>
				<button
					type="button"
					class="px-3 py-1.5 rounded-md border border-ink-200 text-sm hover:bg-ink-50"
					@click="mode = ''"
				>
					{{ __("Cancel") }}
				</button>
			</template>
			<template v-else>
				<button
					v-if="actionable && actions.approve"
					type="button"
					class="px-3.5 py-1.5 rounded-md bg-brand-700 text-white text-sm font-medium hover:bg-brand-800 flex items-center gap-1.5 disabled:opacity-40"
					:disabled="busy"
					data-test="review-approve"
					@click="approve"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2.6"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<polyline points="20 6 9 17 4 12" />
					</svg>
					{{ actions.approve }}
				</button>
				<RouterLink
					v-else-if="actionable && actions.finish_in_core"
					:to="item.route"
					class="px-3.5 py-1.5 rounded-md bg-brand-700 text-white text-sm font-medium hover:bg-brand-800"
					>{{ __("Finish in Core") }}</RouterLink
				>
				<button
					v-if="actionable && actions.send_back"
					type="button"
					class="px-3 py-1.5 rounded-md border border-ink-200 text-sm hover:bg-ink-50"
					data-test="review-send-back"
					@click="mode = 'send_back'"
				>
					{{ actions.send_back }}
				</button>
				<button
					v-if="canAsk"
					type="button"
					class="px-3 py-1.5 rounded-md border border-ink-200 text-sm hover:bg-ink-50"
					data-test="review-ask"
					@click="mode = 'ask'"
				>
					{{ __("Ask {0}", [firstName || __("the requester")]) }}
				</button>
				<div class="ms-auto flex items-center gap-2">
					<ExtensionSlot name="review.detail.actions" :context="{ item }" />
				</div>
			</template>
		</div>
	</div>
</template>
