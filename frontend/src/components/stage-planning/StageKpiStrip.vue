<script setup>
// The KPI strip under the Stage Planning header: window, duration, tasks (done / in progress)
// and dependencies.
import { computed } from "vue";
import { __ } from "@/utils/translate";
import { fmtDate } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";

const props = defineProps({
	stage: { type: Object, required: true },
	// { task id: { progress, status, ... } } — the project's tasks, loaded by the page.
	tasksById: { type: Object, default: () => ({}) },
});

const stageDurationDays = computed(() => {
	const s = props.stage;
	if (!s?.plannedStart || !s?.plannedEnd) return null;
	const days = Math.ceil((new Date(s.plannedEnd) - new Date(s.plannedStart)) / 86400000) + 1;
	return Math.max(0, days);
});

const stageTaskStats = computed(() => {
	const rows = props.stage?.stagePlanningTasks || [];
	let completed = 0;
	let inProgress = 0;
	for (const r of rows) {
		const t = props.tasksById[r.task];
		if (!t) continue;
		const progress = Number(t.progress) || 0;
		// Done at 100% OR when Completed, as the list's done / total chip counts it (a
		// Completed task whose progress was never synced to 100 is still done).
		if (progress >= 100 || t.status === "Completed") completed++;
		else if (progress > 0) inProgress++;
	}
	return { total: rows.length, completed, inProgress };
});

const dependencyCount = computed(() => (props.stage?.dependencies || []).length);
</script>

<template>
	<!-- KPI strip -->
	<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
		<div
			class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
			style="border-radius: 8px"
		>
			<div
				class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
			>
				<svg
					class="w-3 h-3 text-ink-400"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('calendar')"
				/>
				{{ __("Window") }}
			</div>
			<div class="text-sm font-semibold text-ink-900 mt-1.5 dark:text-[#F5F5F5]">
				{{ fmtDate(stage.plannedStart) || "—" }}
			</div>
			<div class="text-[11px] text-ink-500 mt-0.5">
				{{ __("to") }} {{ fmtDate(stage.plannedEnd) || "—" }}
			</div>
		</div>
		<div
			class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
			style="border-radius: 8px"
		>
			<div
				class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
			>
				<svg
					class="w-3 h-3 text-ink-400"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('chart-line')"
				/>
				{{ __("Duration") }}
			</div>
			<div class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]">
				{{ stageDurationDays !== null ? stageDurationDays : "—" }}
				<span v-if="stageDurationDays !== null" class="text-xs text-ink-500 font-normal">{{
					stageDurationDays === 1 ? __("day") : __("days")
				}}</span>
			</div>
		</div>
		<div
			class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
			style="border-radius: 8px"
		>
			<div
				class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
			>
				<svg
					class="w-3 h-3 text-ink-400"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('clipboard-list')"
				/>
				{{ __("Tasks") }}
			</div>
			<div class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]">
				{{ stageTaskStats.total }}
			</div>
			<div class="text-[11px] text-ink-500 mt-0.5">
				<span class="text-success-700 font-medium">{{ stageTaskStats.completed }}</span>
				{{ __("done ·") }}
				<span class="text-info-700 font-medium">{{ stageTaskStats.inProgress }}</span>
				{{ __("in progress") }}
			</div>
		</div>
		<div
			class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
			style="border-radius: 8px"
		>
			<div
				class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
			>
				<svg
					class="w-3 h-3 text-ink-400"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('refresh-ccw')"
				/>
				{{ __("Dependencies") }}
			</div>
			<div class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]">
				{{ dependencyCount }}
			</div>
			<div class="text-[11px] text-ink-500 mt-0.5">
				{{
					dependencyCount === 0
						? __("starts independently")
						: dependencyCount === 1
						? __("stage must complete first")
						: __("stages must complete first")
				}}
			</div>
		</div>
	</div>
</template>
