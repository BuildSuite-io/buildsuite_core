<script setup>
// Trial banner (near the end of the trial) and trial tag (bottom corner) for the BuildSuite shell.
// Same rules as the Desk tag in BuildSuite Pro: drawn only when the access answer says so.
import { computed, onMounted } from "vue";
import { useSiteAccess } from "@/composables/useSiteAccess";
import { __ } from "@/utils/translate";

const { access, load } = useSiteAccess();
onMounted(load);

const showBanner = computed(() => !!access.value?.show_banner);
const showTag = computed(() => !!access.value?.show_tag);
const days = computed(() => access.value?.days_left ?? 0);
</script>

<template>
	<div
		v-if="showBanner"
		class="bg-amber-50 text-amber-800 text-center text-xs px-3 py-1.5 border-b border-amber-200"
	>
		{{ __("Your trial ends in {0} day(s). Contact us to keep your workspace open.", [days]) }}
	</div>
	<div
		v-if="showTag"
		class="fixed bottom-3 right-3 z-50 bg-ink-800 text-white text-xs px-2.5 py-1 rounded-full opacity-90 pointer-events-none"
	>
		{{ __("Trial: {0} day(s) left", [days]) }}
	</div>
</template>
