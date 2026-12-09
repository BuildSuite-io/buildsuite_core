<script setup>
// A project's My tasks (prototype SiteTasksFlow, S231/S493): work cards of my tasks on this
// project, open ones first; a tap opens the task's Update progress screen. Search and the work
// package groups come from FieldTaskList. Read as the person (api.field_tasks.get_project_tasks).
import { computed, ref, watch } from "vue";
import FieldTaskList from "../components/FieldTaskList.vue";
import { projectName } from "../useProjectName";
import { getFieldProjectTasks } from "@/data/fieldTasksApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

const props = defineProps({ projectId: { type: String, required: true } });

const STATUS_PILL = {
	"Yet To Start": "bg-ink-100 text-ink-700",
	"In Progress": "bg-info-50 text-info-700",
	"In Delay": "bg-warning-50 text-warning-700",
	Blocked: "bg-danger-50 text-danger-700",
	Completed: "bg-success-50 text-success-700",
};

const tasks = ref(null);
const error = ref("");

async function load() {
	error.value = "";
	try {
		tasks.value = await getFieldProjectTasks(props.projectId);
	} catch (err) {
		error.value = err.message;
	}
}
watch(() => props.projectId, load, { immediate: true });

const name = computed(
	() => projectName(props.projectId) || tasks.value?.[0]?.project_name || props.projectId
);

function sub(t) {
	const parts = [];
	if (t.exp_end_date) parts.push(__("Due {0}", [fmtDate(t.exp_end_date)]));
	parts.push(__("{0}% done", [Math.round(t.progress || 0)]));
	return parts.join(" · ");
}
const items = computed(() =>
	(tasks.value || []).map((t) => ({
		task: t,
		subs: [sub(t)],
		pill: t.task_status ? __(t.task_status) : "",
		pillClass: STATUS_PILL[t.task_status] || "bg-ink-100 text-ink-700",
	}))
);
</script>

<template>
	<div class="px-4 py-5">
		<p class="text-sm text-ink-500 mb-3">{{ name }}</p>
		<p v-if="error" class="text-sm text-danger-700">
			{{ error }}
			<button type="button" class="underline ml-1" @click="load">
				{{ __("Try again") }}
			</button>
		</p>
		<p v-else-if="!tasks" class="text-sm text-ink-500">{{ __("Loading…") }}</p>
		<FieldTaskList
			v-else
			:items="items"
			:empty-title="__('No tasks assigned to you here')"
			:empty-text="__('Tasks the office assigns you on this project appear here.')"
		/>
	</div>
</template>
