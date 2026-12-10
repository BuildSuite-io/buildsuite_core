<script setup>
// A project's My tasks (prototype SiteTasksFlow, S231/S493): work cards of my tasks on this
// project, grouped by work package (FieldTaskList); a tap opens the task's Update progress screen.
// A page at a time with Load more, searched on the server (subject or work package), so a search
// finds a task anywhere in the list (api.field_tasks.get_project_tasks).
import { computed, onMounted } from "vue";
import FieldTaskList from "../components/FieldTaskList.vue";
import { usePagedList } from "../usePagedList";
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

const list = usePagedList((args) => getFieldProjectTasks(props.projectId, args));
const { rows, total, hasMore, loading, loadingMore, error, search } = list;
onMounted(list.load);

const name = computed(
	() => projectName(props.projectId) || rows.value[0]?.project_name || props.projectId
);

function sub(t) {
	const parts = [];
	if (t.exp_end_date) parts.push(__("Due {0}", [fmtDate(t.exp_end_date)]));
	parts.push(__("{0}% done", [Math.round(t.progress || 0)]));
	return parts.join(" · ");
}
const items = computed(() =>
	rows.value.map((t) => ({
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
		<p v-if="error" class="text-sm text-danger-700 mb-3">
			{{ error }}
			<button type="button" class="underline ml-1" @click="list.load">
				{{ __("Try again") }}
			</button>
		</p>
		<FieldTaskList
			v-model:search="search"
			:items="items"
			:loading="loading"
			:total="total"
			:has-more="hasMore"
			:loading-more="loadingMore"
			:empty-title="__('No tasks assigned to you here')"
			:empty-text="__('Tasks the office assigns you on this project appear here.')"
			@more="list.loadMore"
		/>
	</div>
</template>
