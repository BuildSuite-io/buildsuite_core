<script setup>
// "Tasks in this stage": the stage's task rows with their planned dates, an inline planned
// progress (%) input and the task's current status, plus the Add/Remove Tasks button.
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { __ } from "@/utils/translate";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate } from "@/utils/format";

const props = defineProps({
	stage: { type: Object, required: true },
	// { task id: { name, status, progress } } — the project's tasks, loaded by the page.
	tasksById: { type: Object, default: () => ({}) },
	// SAW-011 — an Approved, Rejected or Cancelled stage's task list and planned
	// quantities are read-only.
	tasksLocked: { type: Boolean, default: false },
	// The server lets this user change the stage (get_stage_access): the site team may
	// change only their own stages.
	canChangeTasks: { type: Boolean, default: false },
	saving: { type: Boolean, default: false },
	// { row id: qty } typed but not yet reloaded (the page saves them debounced).
	pendingQty: { type: Object, default: () => ({}) },
});
// qty-change(row, value): a planned progress input changed.
const emit = defineEmits(["open-picker", "qty-change"]);

// DocPerm capability gate (separate from the workflow/role gate) — ANDed into the
// task-list controls.
const { canEdit: canEditPerm } = usePermissions();

// Why the task list is read-only, named after the stage's state.
const lockedLabel = computed(() => {
	const state = props.stage.workflowState;
	if (state === "Rejected") return __("Locked — stage is rejected");
	if (state === "Cancelled") return __("Locked — stage is cancelled");
	return __("Locked — stage is approved");
});

function taskName(id) {
	return props.tasksById[id]?.name || id;
}
function taskStatus(id) {
	return props.tasksById[id]?.status || "—";
}
</script>

<template>
	<!-- Tasks in this stage -->
	<section class="mb-6">
		<div class="flex items-center justify-between mb-2">
			<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
				{{ __("Tasks in this stage") }}
			</div>
			<div class="flex items-center gap-3">
				<span class="text-[11px] text-ink-500 tabular-nums">
					{{ (stage.stagePlanningTasks || []).length }}
					{{ (stage.stagePlanningTasks || []).length === 1 ? __("task") : __("tasks") }}
				</span>
				<span v-if="tasksLocked" class="text-[11px] text-ink-400 italic">{{
					lockedLabel
				}}</span>
				<button
					v-else-if="canChangeTasks && canEditPerm('stagePlanning')"
					type="button"
					class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
					style="border-radius: 6px"
					:disabled="saving"
					@click="emit('open-picker')"
				>
					{{ __("Add/Remove Tasks") }}
				</button>
			</div>
		</div>
		<div class="md:col-span-2">
			<div
				v-if="(stage.stagePlanningTasks || []).length"
				class="border border-ink-200 dark:border-ink-700"
				style="border-radius: 6px"
			>
				<div
					class="grid bg-ink-50 border-b border-ink-200 text-[10px] uppercase tracking-wider text-ink-500 font-medium dark:bg-ink-800 dark:border-ink-700"
					style="grid-template-columns: minmax(220px, 1fr) 110px 110px 110px 110px"
				>
					<div class="px-3 py-1.5">{{ __("Task") }}</div>
					<div class="px-3 py-1.5">{{ __("Planned Start") }}</div>
					<div class="px-3 py-1.5">{{ __("Planned End") }}</div>
					<div class="px-3 py-1.5 text-end">{{ __("Planned Progress (%)") }}</div>
					<div class="px-3 py-1.5">{{ __("Status") }}</div>
				</div>
				<div
					v-for="row in stage.stagePlanningTasks"
					:key="row.id"
					class="grid desk-row-stripe hover:bg-brand-50 border-b border-ink-100 last:border-b-0 text-sm text-ink-800 items-center dark:border-ink-800 dark:hover:bg-brand-950/20"
					style="grid-template-columns: minmax(220px, 1fr) 110px 110px 110px 110px"
				>
					<div class="px-3 py-1.5">
						<RouterLink
							v-if="row.task"
							:to="`/tasks/${row.task}`"
							class="text-ink-900 font-medium hover:underline dark:text-[#F5F5F5]"
							>{{ taskName(row.task) }}</RouterLink
						>
						<span v-else class="text-ink-400 italic">{{ __("No task linked") }}</span>
					</div>
					<div class="px-3 py-1.5 text-xs text-ink-700 dark:text-ink-300">
						{{ fmtDate(row.plannedStart) || "—" }}
					</div>
					<div class="px-3 py-1.5 text-xs text-ink-700 dark:text-ink-300">
						{{ fmtDate(row.plannedEnd) || "—" }}
					</div>
					<div class="px-2 py-1">
						<div class="flex items-center gap-1 justify-end">
							<DeskInput
								:model-value="pendingQty[row.id] ?? row.plannedQty ?? 100"
								type="number"
								min="0"
								max="100"
								step="1"
								class="!text-xs !text-end !py-1"
								:disabled="
									tasksLocked || !canChangeTasks || !canEditPerm('stagePlanning')
								"
								@update:model-value="emit('qty-change', row, $event)"
							/>
							<span class="text-[11px] text-ink-500">%</span>
						</div>
					</div>
					<div class="px-3 py-1.5 whitespace-nowrap">
						<StatusBadge v-if="row.task" :status="taskStatus(row.task)" size="xs" />
						<span v-else class="text-[10px] text-ink-400">—</span>
					</div>
				</div>
			</div>
			<div v-else class="text-xs text-ink-400 italic">
				{{
					__(
						'No task rows yet · click "Add/Remove Tasks" above to pick tasks for this stage.'
					)
				}}
			</div>
		</div>
	</section>
</template>
