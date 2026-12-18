<script setup>
// The project page's Tasks tab: the project's tasks with the project / status / type / priority
// filters.
import { useRouter, RouterLink } from "vue-router";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import { usePermissions } from "@/composables/usePermissions";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";
import { TASK_COLS } from "@/views/project-detail/projectDetailConfig";

defineProps({
	project: { type: Object, required: true },
	taskStats: { type: Object, required: true },
	tasksFiltered: { type: Array, default: () => [] },
	taskProjectFilterOptions: { type: Array, default: () => [] },
	taskProjectNameById: { type: Map, required: true },
});
const taskSearch = defineModel("taskSearch", { type: String, default: "" });
const taskProjectFilter = defineModel("taskProjectFilter", { type: String, default: "" });
const taskStatusFilter = defineModel("taskStatusFilter", { type: String, default: "" });
const taskTypeFilter = defineModel("taskTypeFilter", { type: String, default: "" });
const taskPriorityFilter = defineModel("taskPriorityFilter", { type: String, default: "" });

const router = useRouter();
const { canCreate } = usePermissions();
const taskCols = TASK_COLS;

function onTaskRowClick(row) {
	router.push(`/tasks/${row.id}`);
}
</script>

<template>
	<div class="pt-4">
		<div class="flex items-center gap-2 mb-2">
			<span class="text-xs text-ink-500">
				<span class="text-ink-900 font-medium"
					>{{ taskStats.total }} {{ __("tasks") }}</span
				>
				· {{ taskStats.completed }} {{ __("completed") }} · {{ taskStats.inProgress }}
				{{ __("in progress") }} · {{ taskStats.yetToStart }} {{ __("yet to start") }}
			</span>
			<RouterLink
				v-if="canCreate('task')"
				:to="{ name: 'task-new', query: { projectId: project.id } }"
				class="desk-save-btn ms-auto"
				>{{ __("+ Add Task") }}</RouterLink
			>
		</div>
		<DeskList
			v-model="taskSearch"
			:rows="tasksFiltered"
			:columns="taskCols"
			row-key="id"
			ext-doctype="Task"
			:search-placeholder="__('Search tasks…')"
			@row-click="onTaskRowClick"
		>
			<template #filter-chips>
				<DeskSelect v-model="taskProjectFilter" class="!w-52">
					<option value="">{{ __("Project: Any") }}</option>
					<option v-for="p in taskProjectFilterOptions" :key="p.id" :value="p.id">
						{{ p.name }}
					</option>
				</DeskSelect>
				<DeskSelect v-model="taskStatusFilter" class="!w-40">
					<option value="">{{ __("Status: Any") }}</option>
					<option value="Yet To Start">{{ __("Yet To Start") }}</option>
					<option value="In Progress">{{ __("In Progress") }}</option>
					<option value="In Delay">{{ __("In Delay") }}</option>
					<option value="Completed">{{ __("Completed") }}</option>
					<option value="Blocked">{{ __("Blocked") }}</option>
				</DeskSelect>
				<DeskSelect v-model="taskTypeFilter" class="!w-40">
					<option value="">{{ __("Task Type: Any") }}</option>
					<option value="Activity">{{ __("Activity") }}</option>
					<option value="Milestone">{{ __("Milestone") }}</option>
					<option value="Inspection">{{ __("Inspection") }}</option>
				</DeskSelect>
				<DeskSelect v-model="taskPriorityFilter" class="!w-36">
					<option value="">{{ __("Priority: Any") }}</option>
					<option value="Low">{{ __("Low") }}</option>
					<option value="Medium">{{ __("Medium") }}</option>
					<option value="High">{{ __("High") }}</option>
				</DeskSelect>
			</template>
			<template #cell-name="{ row }">
				<DeskLink
					:to="`/tasks/${row.id}`"
					@click.stop
					class="text-ink-900 hover:text-ink-900"
					>{{ row.name }}</DeskLink
				>
			</template>
			<template #cell-project="{ row }">
				<DeskLink
					v-if="row.projectId"
					:to="`/projects/${row.projectId}`"
					@click.stop
					class="text-xs text-ink-900 hover:text-ink-900"
					>{{ taskProjectNameById.get(row.projectId) || row.projectId }}</DeskLink
				>
				<span v-else class="text-xs text-ink-500">—</span>
			</template>
			<template #cell-status="{ row }">
				<StatusBadge :status="row.status" />
			</template>
			<template #cell-priority="{ row }">
				<StatusBadge :status="row.priority" size="xs" />
			</template>
			<template #cell-task_type="{ row }">
				<StatusBadge :status="row.task_type || 'Activity'" size="xs" />
			</template>
			<template #cell-assignee="{ row }">
				<UserAvatar :user-id="row.assignee" size="xs" />
			</template>
			<template #cell-endDate="{ row }">
				<span class="text-xs text-ink-500">{{ fmtDate(row.endDate) }}</span>
			</template>
			<template #cell-progress="{ row }">
				<div class="flex items-center justify-end gap-2">
					<div class="w-14 h-1.5 bg-ink-100 overflow-hidden" style="border-radius: 2px">
						<div
							class="h-full"
							:class="row.progress === 100 ? 'bg-success-500' : 'bg-info-500'"
							:style="`width:${row.progress}%`"
						></div>
					</div>
					<span class="text-xs tabular-nums w-8 text-end">{{ row.progress }}%</span>
				</div>
			</template>
			<template #empty>
				<div class="text-sm text-ink-500">
					{{ __("No tasks yet ·") }}
					<RouterLink
						:to="{ name: 'task-new', query: { projectId: project.id } }"
						class="desk-link"
						>{{ __("Create the first task →") }}</RouterLink
					>
				</div>
			</template>
		</DeskList>
	</div>
</template>
