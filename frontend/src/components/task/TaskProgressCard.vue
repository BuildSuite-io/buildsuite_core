<script setup>
// The Task page's Progress card: the headline % bar, the latest entry and the "+ File Progress
// Entry" button (the page opens its progress-entry dialog on `file`).
import { computed } from "vue";
import { usePermissions } from "@/composables/usePermissions";
import UserAvatar from "@/components/UserAvatar.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { fmtDate } from "@/utils/format";
import { fmtQty, qtyOfTotal } from "@/utils/progressMeasure";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

const props = defineProps({
	task: { type: Object, required: true },
	latestEntry: { type: Object, default: null },
	entryCount: { type: Number, default: 0 },
	// taskMeasure(task) and, on a task measured in a quantity, the quantity done so far.
	measure: { type: Object, default: () => ({ byQty: false }) },
	qtyNow: { type: Number, default: null },
});
const emit = defineEmits(["file"]);
const { canCreate } = usePermissions();

function fileProgressEntry() {
	emit("file");
}

const progressColor = computed(() => {
	if (!props.task) return "bg-ink-300";
	if (props.task.progress === 100) return "bg-success-500";
	if (props.task.progress > 0) return "bg-brand-500";
	return "bg-ink-300";
});
</script>

<template>
	<section class="bg-white border border-ink-200 overflow-hidden" style="border-radius: 10px">
		<header
			class="px-5 py-3 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center justify-between"
		>
			<div class="flex items-center gap-2">
				<svg
					class="w-4 h-4 text-brand-700"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('chart-bar')"
				/>
				<h3 class="text-sm font-semibold text-ink-900">
					{{ __("Progress") }}
				</h3>
			</div>
			<button
				v-if="
					canCreate('taskProgressEntry') &&
					task.progress < 100 &&
					task.status !== 'Completed'
				"
				type="button"
				data-test="file-progress-entry"
				class="desk-save-btn text-xs"
				@click="fileProgressEntry"
			>
				+ {{ __("File Progress Entry") }}
			</button>
		</header>
		<div class="p-5">
			<div class="flex items-center gap-4">
				<div class="flex-1 h-2.5 bg-ink-100 overflow-hidden" style="border-radius: 999px">
					<div
						class="h-full transition-all"
						:class="progressColor"
						:style="{ width: `${task.progress}%` }"
					/>
				</div>
				<span class="text-2xl font-semibold text-ink-900 tabular-nums w-16 text-end"
					>{{ task.progress }}%</span
				>
			</div>
			<div
				v-if="measure.byQty"
				data-test="task-progress-qty"
				class="text-sm text-ink-700 mt-2 tabular-nums"
			>
				{{
					__("{0} of {1} {2} done", [fmtQty(qtyNow), fmtQty(measure.total), measure.uom])
				}}
			</div>
			<div class="text-[11px] text-ink-500 mt-3">
				<template v-if="latestEntry">
					{{ __("Latest:") }}
					<DeskLink :to="`/progress-entries/${latestEntry.id}`">{{
						measure.byQty
							? __("{0} on {1}", [
									qtyOfTotal(latestEntry.progressQty, measure),
									fmtDate(latestEntry.entryDate),
							  ])
							: __("{0}% on {1}", [
									latestEntry.progressPct,
									fmtDate(latestEntry.entryDate),
							  ])
					}}</DeskLink>
					{{ __("by") }}
					<UserAvatar :user-id="latestEntry.enteredBy" size="xs" />
					{{
						entryCount === 1
							? __("· {0} entry total", [entryCount])
							: __("· {0} entries total", [entryCount])
					}}
				</template>
				<template v-else>
					{{
						__(
							"No progress entries filed yet — progress derives from the latest entry."
						)
					}}
				</template>
			</div>
		</div>
	</section>
</template>
