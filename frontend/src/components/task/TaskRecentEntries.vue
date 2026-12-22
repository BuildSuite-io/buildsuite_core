<script setup>
// The Task page's "Recent entries" card: the three newest progress entries, with a link to the
// full list when there are more.
import UserAvatar from "@/components/UserAvatar.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtDate } from "@/utils/format";
import { fmtQty } from "@/utils/progressMeasure";
import { __ } from "@/utils/translate";

defineProps({
	task: { type: Object, required: true },
	recentEntries: { type: Array, default: () => [] },
	entryCount: { type: Number, default: 0 },
	measure: { type: Object, default: () => ({ byQty: false }) }, // taskMeasure(task)
});
</script>

<template>
	<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
		<div class="flex items-center justify-between mb-1.5">
			<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Recent entries") }}
			</div>
			<DeskLink
				v-if="entryCount > 3"
				:to="{ path: '/progress-entries', query: { task: task.id } }"
				class="text-[10px]"
				>{{ __("View all {0}", [entryCount]) }} <span class="bidi-arrow">→</span></DeskLink
			>
		</div>
		<ul v-if="recentEntries.length" class="space-y-1.5">
			<li
				v-for="e in recentEntries"
				:key="e.id"
				class="flex items-center justify-between gap-2 text-xs"
			>
				<DeskLink :to="`/progress-entries/${e.id}`" class="font-medium tabular-nums">{{
					measure.byQty ? `${fmtQty(e.progressQty)} ${measure.uom}` : `${e.progressPct}%`
				}}</DeskLink>
				<span class="text-ink-500 flex-1 truncate">{{ fmtDate(e.entryDate) }}</span>
				<span
					v-if="e.blockerFlag"
					class="text-danger-700 flex-shrink-0"
					:title="__('Blocker flagged')"
					>🚩</span
				>
				<UserAvatar :user-id="e.enteredBy" size="xs" />
			</li>
		</ul>
		<div v-else class="text-xs text-ink-400 italic">{{ __("None yet") }}</div>
	</div>
</template>
