<script setup>
// My tasks today (prototype SiteMyTasksView, S493): my tasks on my projects that are on for today,
// overdue first. Reached from the one card on the home screen; each opens the task's Update
// progress screen. The same set the home card counts (api.field_tasks.get_my_tasks_today).
import { computed, onMounted } from "vue";
import { onBeforeRouteLeave } from "vue-router";
import FieldTaskList from "../components/FieldTaskList.vue";
import { usePagedList } from "../usePagedList";
import { getFieldMyTasksToday } from "@/data/fieldTasksApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

// A page at a time with Load more, searched on the server (task, work package or project).
const list = usePagedList((args) => getFieldMyTasksToday(args));
const { rows, total, hasMore, loading, loadingMore, error, search } = list;
onMounted(list.load);

// A task opened from here says so (?from=today), so the shell's Back returns here rather than to
// the task's project. FieldTaskList opens tasks without it.
onBeforeRouteLeave((to) => {
	if (to.name === "field-task-progress" && to.query.from !== "today") {
		return { path: to.path, query: { ...to.query, from: "today" } };
	}
});

function sub(t) {
	const due = t.overdue
		? __("Overdue since {0}", [fmtDate(t.exp_end_date)])
		: t.due_today
		? __("Due today")
		: t.exp_end_date
		? __("Due {0}", [fmtDate(t.exp_end_date)])
		: __("No due date");
	return [t.project_name, `${due} · ${__("{0}% done", [Math.round(t.progress || 0)])}`];
}
const items = computed(() =>
	rows.value.map((t) => ({
		task: t,
		subs: sub(t),
		pill: t.overdue ? __("Overdue") : t.due_today ? __("Due today") : "",
		pillClass: t.overdue ? "bg-danger-50 text-danger-700" : "bg-warning-50 text-warning-700",
	}))
);
</script>

<template>
	<div class="px-4 py-5" data-my-tasks>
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
			:empty-title="__('Nothing assigned to you for today')"
			:empty-text="__('Tasks the office assigns you appear here once they start.')"
			@more="list.loadMore"
		/>
	</div>
</template>
