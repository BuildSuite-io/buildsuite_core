<script setup>
// To review (prototype SiteReviewListView, S493): everything waiting on the person's decision, the
// Review inbox's "mine" (api.review.get_review_queue), oldest first, each opening its review
// screen. Every kind the inbox has is listed. Empty, it says so and points home.
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import FieldWorkCard from "../components/FieldWorkCard.vue";
import { getReviewQueue } from "@/data/reviewApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const router = useRouter();

const queue = ref(null);
const error = ref("");

async function load() {
	error.value = "";
	try {
		queue.value = await getReviewQueue("mine");
	} catch (err) {
		error.value = err.message;
	}
}
onMounted(load);

const REVIEW_PILL = {
	mr: "bg-info-50 text-info-700",
	stage: "bg-brand-50 text-brand-700",
	sco: "bg-warning-50 text-warning-700",
	boq: "bg-success-50 text-success-700",
	mb: "bg-ink-100 text-ink-700",
	expense: "bg-danger-50 text-danger-700",
	petty: "bg-warning-50 text-warning-700",
};

// The oldest waits longest, so it comes first.
const reviews = computed(() =>
	[...(queue.value?.items || [])].sort((a, b) => String(a.at).localeCompare(String(b.at)))
);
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
		<p v-if="error" class="text-sm text-danger-700">
			{{ error }}
			<button type="button" class="underline ml-1" @click="load">
				{{ __("Try again") }}
			</button>
		</p>
		<p v-else-if="!queue" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<div v-else-if="reviews.length" class="grid gap-2 md:grid-cols-2" data-review-list>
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
		<div v-else class="bg-success-50 rounded-2xl px-4 py-10 text-center">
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
