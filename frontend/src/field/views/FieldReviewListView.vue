<script setup>
// To review (prototype SiteReviewListView, S493): everything waiting on the person's decision, the
// Review inbox's "mine" (api.review.get_review_queue), each opening its review screen. Every kind
// the inbox has is listed, a page at a time with Load more. No search, as in the prototype. Empty,
// it says so and points home.
//
// Order, the person's choice (kept on this device): "Urgent first" (the inbox's own order: urgent,
// then newest) or "Oldest first" (what has waited longest, the prototype's order). The server sorts
// the whole queue either way before cutting a page, so pages loaded later read on in order.
import { onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldLoadMore from "../components/FieldLoadMore.vue";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { usePagedList } from "../usePagedList";
import { getFieldReviewPage } from "@/data/fieldTasksApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();

const ORDER_KEY = "buildsuite:field:review-order";
const ORDERS = ["urgent", "oldest"];
function savedOrder() {
	try {
		const v = localStorage.getItem(ORDER_KEY);
		return ORDERS.includes(v) ? v : "urgent";
	} catch {
		return "urgent";
	}
}
const order = ref(savedOrder());

const list = usePagedList((args) => getFieldReviewPage({ ...args, order: order.value }));
const { rows: reviews, total, hasMore, loading, loadingMore, loaded, error } = list;
onMounted(list.load);

watch(order, (v) => {
	try {
		localStorage.setItem(ORDER_KEY, v);
	} catch {
		/* storage blocked: the choice lasts this visit */
	}
	list.load();
});

const REVIEW_PILL = {
	mr: "bg-info-50 text-info-700",
	stage: "bg-brand-50 text-brand-700",
	sco: "bg-warning-50 text-warning-700",
	boq: "bg-success-50 text-success-700",
	mb: "bg-ink-100 text-ink-700",
	expense: "bg-danger-50 text-danger-700",
	petty: "bg-warning-50 text-warning-700",
};

function subs(r) {
	return [
		[r.project_name, r.from_name].filter(Boolean).join(" · ") || r.sub,
		r.at ? __("Waiting since {0}", [fmtDate(String(r.at).slice(0, 10))]) : "",
	].filter(Boolean);
}
function open(r) {
	router.push(`/review/${encodeURIComponent(r.kind)}/${encodeURIComponent(r.name)}`);
}
</script>

<template>
	<div class="px-4 py-5">
		<p v-if="error" class="text-sm text-danger-700 mb-3">
			{{ error }}
			<button type="button" class="underline ml-1" @click="list.load">
				{{ __("Try again") }}
			</button>
		</p>
		<div v-if="total > 1" class="flex items-center justify-end gap-2 mb-3" data-review-order>
			<label for="field-review-order" class="text-sm text-ink-500">{{ __("Sort") }}</label>
			<select
				id="field-review-order"
				v-model="order"
				class="h-11 pl-3 pr-8 text-base bg-white border border-ink-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
			>
				<option value="urgent">{{ __("Urgent first") }}</option>
				<option value="oldest">{{ __("Oldest first") }}</option>
			</select>
		</div>
		<p v-if="!loaded && loading" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<template v-else-if="reviews.length">
			<div class="grid gap-2 md:grid-cols-2" data-review-list>
				<FieldWorkCard
					v-for="r in reviews"
					:key="r.key"
					:headline="r.title"
					:subs="subs(r)"
					:pill="r.kind_label"
					:pill-class="REVIEW_PILL[r.kind] || 'bg-ink-100 text-ink-700'"
					@click="open(r)"
				/>
			</div>
			<FieldLoadMore
				:shown="reviews.length"
				:total="total"
				:has-more="hasMore"
				:loading="loadingMore"
				@more="list.loadMore"
			/>
		</template>
		<div v-else-if="loaded" class="bg-success-50 rounded-2xl px-4 py-10 text-center">
			<p class="text-base font-medium text-success-700">{{ __("Nothing to review") }}</p>
			<button
				type="button"
				class="mt-3 min-h-[44px] px-4 text-sm text-brand-700"
				@click="router.push('/')"
			>
				{{ __("Back to home") }}
			</button>
		</div>
	</div>
</template>
