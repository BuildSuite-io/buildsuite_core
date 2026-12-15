<script setup>
// The Field app's list row (prototype SiteWorkCard): headline, one or two sub-lines, an optional
// count pill and a chevron. Used in place of tables everywhere on the phone; never columns.
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";

defineProps({
	headline: { type: String, required: true },
	subs: { type: Array, default: () => [] }, // up to 2 strings
	pill: { type: String, default: "" },
	pillClass: { type: String, default: "bg-ink-100 text-ink-700" },
	chevron: { type: Boolean, default: true },
	icon: { type: String, default: "" }, // a WorkspaceIcon slug
});
defineEmits(["click"]);
</script>

<template>
	<button
		type="button"
		class="w-full min-w-0 text-start bg-white border border-ink-200 rounded-2xl px-4 py-3.5 min-h-[64px] flex items-center gap-3 active:bg-ink-50"
		@click="$emit('click')"
	>
		<span
			v-if="icon"
			class="w-10 h-10 rounded-xl bg-ink-50 text-ink-600 flex items-center justify-center flex-shrink-0"
		>
			<WorkspaceIcon :slug="icon" :size="20" />
		</span>
		<span class="flex-1 min-w-0">
			<span class="block text-base font-medium text-ink-900 leading-snug"
				><bdi>{{ headline }}</bdi></span
			>
			<span
				v-for="(s, i) in subs.slice(0, 2)"
				:key="i"
				class="block text-sm text-ink-500 truncate mt-0.5"
				>{{ s }}</span
			>
			<slot />
		</span>
		<span
			v-if="pill"
			class="text-xs px-2.5 py-1 rounded-full whitespace-nowrap flex-shrink-0"
			:class="pillClass"
			>{{ pill }}</span
		>
		<svg
			v-if="chevron"
			width="18"
			height="18"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="2"
			stroke-linecap="round"
			stroke-linejoin="round"
			class="text-ink-300 flex-shrink-0 rtl:-scale-x-100"
			aria-hidden="true"
		>
			<path d="M9 18l6-6-6-6" />
		</svg>
	</button>
</template>
