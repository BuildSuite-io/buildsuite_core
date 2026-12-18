<script setup>
// The Gantt's left pane: the task search (column header), Expand / Collapse all, the group
// header rows and the task rows with their inline start / due date inputs.
import { computed } from "vue";
import { RouterLink } from "vue-router";
import {
	LEFT_PANE_WIDTH,
	HEADER_HEIGHT,
	ROW_HEIGHT,
	fmtShort,
} from "@/composables/useScheduleTimeline";
import { __ } from "@/utils/translate";

const props = defineProps({
	layoutRows: { type: Array, default: () => [] },
	groupBy: { type: String, required: true },
	search: { type: String, default: "" },
	canEditTask: { type: Function, required: true },
});
const emit = defineEmits([
	"update:search",
	"toggle-group",
	"expand-all",
	"collapse-all",
	"schedule-input",
]);

const search = computed({
	get: () => props.search,
	set: (v) => emit("update:search", v),
});
function toggleGroup(key) {
	emit("toggle-group", key);
}
function expandAllGroups() {
	emit("expand-all");
}
function collapseAllGroups() {
	emit("collapse-all");
}
function onScheduleInput(task, field, evt) {
	emit("schedule-input", task, field, evt);
}
</script>

<template>
	<div
		class="flex-shrink-0 border-e border-ink-200 overflow-hidden"
		:style="{ width: LEFT_PANE_WIDTH + 'px' }"
	>
		<div
			class="bg-ink-50 border-b border-ink-200 flex items-center justify-between gap-2 px-2"
			:style="{ height: HEADER_HEIGHT + 'px' }"
		>
			<!-- S162 — task search is the left-pane column header (icon + clear). -->
			<div class="relative flex-1 min-w-0">
				<svg
					class="absolute start-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-400 pointer-events-none"
					fill="none"
					stroke="currentColor"
					viewBox="0 0 24 24"
				>
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="2"
						d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
					/>
				</svg>
				<input
					v-model="search"
					type="text"
					:placeholder="__('Search tasks…')"
					class="w-full text-xs ps-7 pe-7 py-1 border border-ink-200 rounded bg-white text-ink-800 focus:outline-none focus:ring-2 focus:ring-brand-200 focus:border-brand-400"
				/>
				<button
					v-if="search"
					type="button"
					class="absolute end-1.5 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-400 hover:text-ink-700"
					:title="__('Clear search')"
					:aria-label="__('Clear search')"
					@click="search = ''"
				>
					<svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M6 18L18 6M6 6l12 12"
						/>
					</svg>
				</button>
			</div>
			<div v-if="groupBy !== 'none'" class="flex items-center gap-1.5 flex-shrink-0">
				<button
					class="text-[10px] text-brand-700 hover:underline"
					:title="__('Expand all groups')"
					@click="expandAllGroups"
				>
					{{ __("Expand") }}
				</button>
				<span class="text-ink-300 text-[10px]">·</span>
				<button
					class="text-[10px] text-brand-700 hover:underline"
					:title="__('Collapse all groups')"
					@click="collapseAllGroups"
				>
					{{ __("Collapse") }}
				</button>
			</div>
		</div>
		<div>
			<template
				v-for="(r, idx) in layoutRows"
				:key="r.kind + '-' + (r.task?.id || r.key) + '-' + idx"
			>
				<!-- Group header -->
				<div
					v-if="r.kind === 'group'"
					:style="{ height: ROW_HEIGHT + 'px' }"
					class="flex items-center px-2 border-b border-ink-200 bg-ink-50/60 cursor-pointer hover:bg-brand-50/40"
					@click="toggleGroup(r.key)"
				>
					<span class="text-[10px] text-ink-500 w-4 flex-shrink-0">{{
						r.collapsed ? "▸" : "▾"
					}}</span>
					<div class="flex-1 min-w-0">
						<div class="flex items-center gap-1.5">
							<span class="text-xs text-ink-900 truncate font-semibold">{{
								r.name
							}}</span>
							<span class="text-[10px] text-ink-500 flex-shrink-0"
								>· {{ r.memberCount }}</span
							>
						</div>
						<div class="flex items-center gap-1.5 mt-0.5">
							<span class="text-[10px] text-ink-500 tabular-nums">
								{{
									r.computedFinish
										? __("finish {0}", [fmtShort(r.computedFinish)])
										: __("no dates")
								}}
							</span>
							<span class="text-[10px] text-ink-500 tabular-nums"
								>· {{ r.pct }}%</span
							>
							<span
								v-if="r.axis === 'stage' && r.slipDays > 0"
								class="text-[9px] px-1.5 py-0 bg-warning-50 text-warning-700 rounded-full font-medium tabular-nums"
								>{{ __("+{0}d LATE", [r.slipDays]) }}</span
							>
						</div>
					</div>
				</div>

				<!-- Task row -->
				<RouterLink
					v-else
					:to="`/tasks/${r.task.id}`"
					:style="{ height: ROW_HEIGHT + 'px' }"
					class="flex items-center px-3 border-b border-ink-100 hover:bg-brand-50"
					:class="idx % 2 ? 'bg-ink-50/20' : ''"
				>
					<div class="flex-1 min-w-0">
						<div class="text-xs text-ink-900 truncate font-medium">
							{{ r.task.name }}
						</div>
						<div class="flex items-center gap-1 mt-0.5" @click.stop @mousedown.stop>
							<template v-if="r.task.task_type === 'Milestone'">
								<input
									type="date"
									class="schedule-date-input"
									:value="r.task.endDate || ''"
									:disabled="!canEditTask(r.task)"
									:title="__('Milestone date (due)')"
									@click.stop
									@mousedown.stop
									@change="onScheduleInput(r.task, 'endDate', $event)"
								/>
								<span class="text-[9px] text-ink-400 ms-1">{{
									__("milestone")
								}}</span>
							</template>
							<template v-else>
								<input
									type="date"
									class="schedule-date-input"
									:value="r.task.startDate || ''"
									:disabled="!canEditTask(r.task)"
									:title="__('Start date')"
									@click.stop
									@mousedown.stop
									@change="onScheduleInput(r.task, 'startDate', $event)"
								/>
								<span class="bidi-arrow text-[10px] text-ink-400">→</span>
								<input
									type="date"
									class="schedule-date-input"
									:value="r.task.endDate || ''"
									:disabled="!canEditTask(r.task)"
									:title="__('Due date')"
									@click.stop
									@mousedown.stop
									@change="onScheduleInput(r.task, 'endDate', $event)"
								/>
							</template>
						</div>
					</div>
					<div
						v-if="r.task.schedule_conflict"
						class="ms-1 text-[10px] px-1.5 py-0.5 bg-danger-50 text-danger-700 rounded-full whitespace-nowrap"
						:title="r.task.conflict_reason"
					>
						!
					</div>
				</RouterLink>
			</template>
		</div>
	</div>
</template>
