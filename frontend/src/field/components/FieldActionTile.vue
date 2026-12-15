<script setup>
// The project home's tile (prototype SiteActionTile): icon, label and an optional live count.
// Two per row on a phone; at least a 48px tap target.
import { RouterLink } from "vue-router";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";

defineProps({
	to: { type: String, required: true },
	icon: { type: String, required: true }, // WorkspaceIcon slug
	label: { type: String, required: true },
	count: { type: [Number, String], default: null },
	countTone: { type: String, default: "neutral" }, // neutral | warn | ok
	caption: { type: String, default: "" }, // what the count counts ("3 not approved yet")
});
</script>

<template>
	<RouterLink
		:to="to"
		class="flex flex-col gap-3 bg-white border border-ink-200 rounded-2xl p-4 min-h-[104px] active:bg-ink-50"
		data-field-tile
	>
		<div class="flex items-start justify-between">
			<span
				class="w-11 h-11 rounded-xl bg-brand-50 text-brand-700 flex items-center justify-center"
			>
				<WorkspaceIcon :slug="icon" :size="22" />
			</span>
			<span
				v-if="count !== null && count !== ''"
				class="text-sm font-semibold px-2.5 py-1 rounded-full tabular-nums"
				:class="
					countTone === 'warn'
						? 'bg-warning-50 text-warning-700'
						: countTone === 'ok'
						? 'bg-success-50 text-success-700'
						: 'bg-ink-100 text-ink-700'
				"
				>{{ count }}</span
			>
		</div>
		<div class="text-base font-medium text-ink-900 leading-snug">
			{{ label }}
			<span
				v-if="caption"
				class="block text-xs font-normal text-ink-500"
				data-field-tile-caption
				>{{ caption }}</span
			>
		</div>
	</RouterLink>
</template>
