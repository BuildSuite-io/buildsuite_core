<script setup>
// Work that is blocked, past its planned finish or with no recent update. The Overview tab shows
// the first few side by side, the Progress tab all of it.
import { RouterLink } from "vue-router";
import { ago, countDays } from "@/utils/siteDiary";
import { __ } from "@/utils/translate";

const props = defineProps({
	items: { type: Array, required: true },
	asOf: { type: String, required: true },
	columns: { type: Boolean, default: false },
});

function reason(a) {
	const parts = [];
	if (a.days_late) parts.push(__("{0} past its planned finish", [countDays(a.days_late)]));
	if (!a.last_update) parts.push(__("not started"));
	else if (a.quiet_days >= 14 || !a.days_late)
		parts.push(__("last update {0}", [ago(a.last_update, props.asOf)]));
	const text = parts.join(", ");
	return text.charAt(0).toUpperCase() + text.slice(1);
}
</script>

<template>
	<p v-if="!items.length" class="text-sm text-ink-600">
		{{ __("No work is late, blocked or without a recent update.") }}
	</p>
	<ul v-else :class="columns ? 'grid gap-3 lg:grid-cols-3' : 'divide-y divide-ink-100'">
		<li
			v-for="a in items"
			:key="a.task"
			:class="
				columns ? 'bg-white border border-ink-200 rounded-lg p-3.5' : 'py-2.5 first:pt-0'
			"
		>
			<div class="flex items-start justify-between gap-3">
				<RouterLink
					:to="`/tasks/${a.task}`"
					class="text-sm font-medium text-ink-900 hover:underline"
					>{{ a.subject }}</RouterLink
				>
				<span class="text-sm tabular-nums text-ink-700 shrink-0"
					>{{ Math.round(a.progress) }}%</span
				>
			</div>
			<div class="text-xs mt-0.5 leading-relaxed text-ink-600">
				<div v-if="a.blocked" class="font-medium text-danger-700">
					{{ __("Blocked") }}<template v-if="a.note">: {{ a.note }}</template>
				</div>
				<div>{{ reason(a) }}</div>
			</div>
		</li>
	</ul>
</template>
