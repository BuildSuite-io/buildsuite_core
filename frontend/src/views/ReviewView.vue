<script setup>
// Review (/review): every decision waiting on me, checked before I decide (prototype V3, S479/S484).
// A composite inbox, list + detail, not a Desk list. Three scopes: Waiting on me, With others
// (what I raised and who has it now), Done today. Kind chips and search narrow the scope on the
// server, which orders the whole scope before sending one page. Clean items I may approve can be approved together; anything with a check to decide is
// opened one by one. ?item=<kind>:<name> opens one (My Work's "Review" links here).
//
// Who may decide is the server's: each item carries its actions (api.review), and the decision
// goes through Core's own endpoint for that kind.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { approveClean, getReviewQueue } from "@/data/reviewApi";
import { useDataStore } from "@/stores";
import { __, currentLang } from "@/utils/translate";
import ReviewDetail from "@/components/review/ReviewDetail.vue";
import ReviewList from "@/components/review/ReviewList.vue";
import { LATN_DATE } from "@/utils/format";

const store = useDataStore();
const route = useRoute();
const router = useRouter();

const SCOPES = [
	{ key: "mine", label: "Waiting on me" },
	{ key: "others", label: "With others" },
	{ key: "done", label: "Done today" },
];
const scope = ref("mine");
const kind = ref("all");
const search = ref("");

const lists = ref({ mine: null, others: null, done: null }); // scope -> payload
const loading = ref(true);
const error = ref("");
// The open scope is loaded with the kind and search; the others only for their counts.
const filtersFor = (s) =>
	s === scope.value
		? { kind: kind.value === "all" ? null : kind.value, search: search.value.trim() }
		: {};
const seq = { mine: 0, others: 0, done: 0 }; // per scope: only its latest load lands
async function load(which = ["mine", "others", "done"]) {
	const ticket = which.map((s) => ++seq[s]);
	try {
		const asked = which.map(filtersFor);
		const res = await Promise.all(which.map((s, i) => getReviewQueue(s, asked[i])));
		const next = { ...lists.value };
		which.forEach((s, i) => {
			if (ticket[i] === seq[s]) next[s] = { ...res[i], asked: JSON.stringify(asked[i]) };
		});
		lists.value = next;
		error.value = "";
	} catch (e) {
		error.value = e.message;
	} finally {
		loading.value = false;
	}
}
onMounted(() => load());
const reloadOpen = () => load([scope.value]);
let searchTimer;
watch(search, () => {
	clearTimeout(searchTimer);
	searchTimer = setTimeout(reloadOpen, 300);
});
watch(kind, reloadOpen);

const current = computed(() => lists.value[scope.value]?.items || []);
const kinds = computed(() => lists.value[scope.value]?.kinds || []);
// Narrowed here too, so a chip or a keystroke answers before the server does.
const items = computed(() => {
	const q = search.value.trim().toLowerCase();
	return current.value.filter(
		(it) =>
			(kind.value === "all" || it.kind === kind.value) &&
			(!q || `${it.title} ${it.name} ${it.project_name || ""}`.toLowerCase().includes(q))
	);
});
// A scope's count is all of it (the kind chips' sum), not the page and not the search.
const count = (s) => {
	const ks = lists.value[s]?.kinds;
	return ks ? ks.reduce((n, k) => n + k.count, 0) : "";
};
// More match than the page shows: say so, and how to narrow it.
const more = computed(() => {
	const total = lists.value[scope.value]?.total || 0;
	return total > current.value.length ? total : 0;
});
function setScope(s) {
	scope.value = s;
	kind.value = "all";
	picked.value = new Set();
	// Loaded under another kind or search: load it again as it is asked for now.
	if (lists.value[s] && lists.value[s].asked !== JSON.stringify(filtersFor(s))) reloadOpen();
}

// ---- the open item -----------------------------------------------------------------------------
const selectedKey = ref(typeof route.query.item === "string" ? route.query.item : null);
watch(
	() => route.query.item,
	(v) => (selectedKey.value = typeof v === "string" ? v : null)
);
function select(it) {
	router.replace({ query: { ...route.query, item: it.key } });
}
function back() {
	const { item: _item, ...rest } = route.query;
	router.replace({ query: rest });
}
function onDecided() {
	// The decided item leaves "Waiting on me" and lands in "Done today"; the detail keeps showing
	// what was decided until another item is opened.
	load();
}

// ---- approve the clean ones together ----------------------------------------------------------
const cleanItems = computed(() =>
	scope.value === "mine" ? items.value.filter((i) => i.clean && i.actions?.approve) : []
);
const picked = ref(new Set());
const allPicked = computed(
	() => cleanItems.value.length > 0 && cleanItems.value.every((i) => picked.value.has(i.key))
);
function togglePick(it) {
	const s = new Set(picked.value);
	if (s.has(it.key)) s.delete(it.key);
	else s.add(it.key);
	picked.value = s;
}
function toggleAll() {
	picked.value = allPicked.value ? new Set() : new Set(cleanItems.value.map((i) => i.key));
}
const banner = ref("");
const approving = ref(false);
async function approvePicked() {
	const chosen = cleanItems.value.filter((i) => picked.value.has(i.key));
	const target = chosen.length ? chosen : cleanItems.value;
	approving.value = true;
	try {
		const res = await approveClean(target.map((i) => ({ kind: i.kind, name: i.name })));
		const done = res?.done?.length || 0;
		banner.value =
			done === target.length
				? done === 1
					? __("Approved 1 clean item.")
					: __("Approved {0} clean items.", [done])
				: __(
						"Approved {0} of {1}. The rest changed or are not yours to approve; open them one by one.",
						[done, target.length]
				  );
	} catch (e) {
		banner.value = e.message;
	} finally {
		approving.value = false;
		picked.value = new Set();
		store.loadReviewCount();
		load();
	}
}

const today = new Date().toLocaleDateString(currentLang() || undefined, {
	...LATN_DATE,
	day: "numeric",
	month: "short",
	year: "numeric",
});
const emptyText = computed(
	() =>
		({
			mine: __("Nothing is waiting on you."),
			others: __("Nothing you sent is waiting on anyone."),
			done: __("Nothing decided yet today."),
		}[scope.value])
);
</script>

<template>
	<div class="h-[calc(100vh-3rem)] min-h-0 flex flex-col bg-white" data-test="review">
		<div class="px-4 sm:px-6 pt-4 pb-3 border-b border-ink-100 shrink-0">
			<div class="flex items-baseline gap-2">
				<h1 class="text-lg font-semibold text-ink-900">{{ __("Review") }}</h1>
				<span class="text-xs text-ink-500" data-test="review-summary">{{
					__("{0} waiting on you · {1}", [
						count("mine") === "" ? "…" : count("mine"),
						today,
					])
				}}</span>
			</div>
			<div class="mt-3 flex gap-1.5 overflow-x-auto pb-1">
				<button
					type="button"
					class="px-2.5 py-1 rounded-full text-xs whitespace-nowrap"
					:class="
						kind === 'all'
							? 'bg-brand-700 text-white'
							: 'border border-ink-200 text-ink-700 hover:bg-ink-50'
					"
					@click="kind = 'all'"
				>
					{{ __("All {0}", [count(scope)]) }}
				</button>
				<button
					v-for="k in kinds"
					:key="k.kind"
					type="button"
					class="px-2.5 py-1 rounded-full text-xs whitespace-nowrap"
					:class="
						kind === k.kind
							? 'bg-brand-700 text-white'
							: 'border border-ink-200 text-ink-700 hover:bg-ink-50'
					"
					:data-test="`review-kind-${k.kind}`"
					@click="kind = k.kind"
				>
					{{ k.label }} {{ k.count }}
				</button>
			</div>
		</div>

		<div class="flex-1 min-h-0 flex">
			<div
				class="flex flex-col min-h-0"
				:class="
					selectedKey
						? 'hidden lg:flex lg:w-[440px] lg:shrink-0 lg:border-e border-ink-100'
						: 'w-full'
				"
			>
				<div
					class="px-4 sm:px-6 py-2 flex items-center gap-4 border-b border-ink-100"
					role="tablist"
				>
					<button
						v-for="s in SCOPES"
						:key="s.key"
						type="button"
						role="tab"
						:aria-selected="scope === s.key"
						class="text-xs pt-1 pb-2 -mb-[9px] border-b-2"
						:class="
							scope === s.key
								? 'border-brand-700 text-ink-900 font-medium'
								: 'border-transparent text-ink-500 hover:text-ink-800'
						"
						:data-test="`review-scope-${s.key}`"
						@click="setScope(s.key)"
					>
						{{ __(s.label) }}
						<span class="tabular-nums text-ink-400">{{ count(s.key) }}</span>
					</button>
				</div>
				<div class="px-4 sm:px-6 py-2">
					<input
						v-model="search"
						type="search"
						:placeholder="__('Search')"
						class="w-full bg-ink-50 rounded-md px-3 py-1.5 text-sm border border-transparent focus:outline-none focus:ring-2 focus:ring-brand-100 focus:bg-white focus:border-ink-200"
					/>
				</div>

				<div
					v-if="cleanItems.length"
					class="mx-4 sm:mx-6 mb-2 rounded-lg bg-success-50 border border-success-100 px-3 py-2 flex items-center gap-2"
					data-test="review-clean-banner"
				>
					<input
						type="checkbox"
						class="w-4 h-4 accent-brand-600"
						:checked="allPicked"
						:aria-label="__('Pick every clean item')"
						@change="toggleAll"
					/>
					<span class="text-xs text-ink-800 flex-1">{{
						__("{0} clean, nothing to decide", [cleanItems.length])
					}}</span>
					<button
						type="button"
						class="px-2.5 py-1 rounded-md bg-white border border-success-200 text-xs font-medium text-ink-900 hover:bg-success-50 disabled:opacity-40"
						:disabled="approving"
						data-test="review-approve-clean"
						@click="approvePicked"
					>
						{{ __("Approve {0}", [picked.size || cleanItems.length]) }}
					</button>
				</div>
				<div
					v-if="banner"
					class="mx-4 sm:mx-6 mb-2 text-xs text-ink-700 flex items-center gap-2"
					role="status"
				>
					<span class="flex-1">{{ banner }}</span>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-700"
						@click="banner = ''"
					>
						{{ __("Dismiss") }}
					</button>
				</div>
				<div v-if="error" class="mx-4 sm:mx-6 mb-2 text-xs text-danger-700">
					{{ error }}
				</div>

				<div class="flex-1 overflow-y-auto">
					<div v-if="loading" class="px-6 py-6 space-y-3" aria-busy="true">
						<div
							v-for="n in 3"
							:key="n"
							class="h-12 rounded bg-ink-100 animate-pulse"
						></div>
					</div>
					<div
						v-else-if="!items.length"
						class="px-6 py-12 text-center"
						data-test="review-empty"
					>
						<div class="text-sm text-ink-700">{{ emptyText }}</div>
						<div class="text-xs text-ink-500 mt-1">
							{{
								__(
									"Requests, plans, changes and claims for your role arrive here."
								)
							}}
						</div>
					</div>
					<ReviewList
						v-else
						:items="items"
						:scope="scope"
						:selected-key="selectedKey"
						:compact="!!selectedKey"
						:picked="picked"
						@select="select"
						@pick="togglePick"
					/>
					<div
						v-if="!loading && more"
						class="px-4 sm:px-6 py-3 text-xs text-ink-500 border-t border-ink-100"
						data-test="review-more"
					>
						{{
							__("Showing {0} of {1}. Pick a kind or search to find the rest.", [
								current.length,
								more,
							])
						}}
					</div>
				</div>
			</div>

			<div v-if="selectedKey" class="flex-1 min-w-0 flex flex-col">
				<ReviewDetail
					:key="selectedKey"
					:item-key="selectedKey"
					show-back
					@back="back"
					@decided="onDecided"
				/>
			</div>
		</div>
	</div>
</template>
