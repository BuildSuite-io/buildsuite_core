<script setup>
// A thin bar across the top of the app while a page change is under way (utils/routeProgress).
// It appears only when the change takes longer than a blink (SHOW_AFTER), so quick moves
// between pages already loaded never flicker.
import { onBeforeUnmount, ref, watch } from "vue";
import { navigating } from "@/utils/routeProgress";

const SHOW_AFTER = 150; // ms
const shown = ref(false);
let timer = null;

watch(navigating, (on) => {
	clearTimeout(timer);
	if (on) timer = setTimeout(() => (shown.value = true), SHOW_AFTER);
	else shown.value = false;
});
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
	<div
		v-if="shown"
		class="route-progress fixed top-0 inset-x-0 z-[10000] h-0.5 overflow-hidden pointer-events-none"
		role="progressbar"
		:aria-label="__('Loading page')"
		data-route-progress
	>
		<div class="route-progress-bar h-full bg-brand-600"></div>
	</div>
</template>

<style scoped>
.route-progress-bar {
	width: 40%;
	animation: route-progress 1.1s ease-in-out infinite;
}
@keyframes route-progress {
	from {
		transform: translateX(-100%);
	}
	to {
		transform: translateX(250%);
	}
}
/* RTL: the bar sweeps from the right edge to the left. */
.route-progress-bar:dir(rtl) {
	animation-name: route-progress-rtl;
}
@keyframes route-progress-rtl {
	from {
		transform: translateX(100%);
	}
	to {
		transform: translateX(-250%);
	}
}
@media (prefers-reduced-motion: reduce) {
	.route-progress-bar {
		width: 100%;
		animation: none;
		opacity: 0.6;
	}
}
</style>
