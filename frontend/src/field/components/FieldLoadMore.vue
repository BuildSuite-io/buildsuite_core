<script setup>
// The foot of a paged Field list: "Showing 20 of 134" and a full-width "Load more" button while
// there is more. A button rather than loading on scroll: on a weak site connection the person
// sees what is happening and decides when to spend data, and it works the same in a webview.
defineProps({
	shown: { type: Number, required: true },
	total: { type: Number, default: 0 },
	hasMore: { type: Boolean, default: false },
	loading: { type: Boolean, default: false },
});
defineEmits(["more"]);
</script>

<template>
	<div v-if="hasMore || (total && shown < total)" class="mt-3 space-y-2" data-field-load-more>
		<p class="text-xs text-ink-500 text-center">
			{{ __("Showing {0} of {1}", [shown, total]) }}
		</p>
		<button
			v-if="hasMore"
			type="button"
			class="w-full h-12 rounded-xl border border-ink-200 bg-white text-base font-medium text-ink-700 active:bg-ink-50 disabled:opacity-50"
			:disabled="loading"
			@click="$emit('more')"
		>
			{{ loading ? __("Loading…") : __("Load more") }}
		</button>
	</div>
</template>
