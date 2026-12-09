import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";

// Thin wrappers over buildsuite_core.api.field_tasks.* — the person's tasks in BuildSuite Field.
// Filing progress is Frappe's insert of a Task Progress Entry (insertRecord), as in the full app.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_tasks.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// Each task: { name, subject, project, project_name, task_status, progress, exp_start_date,
//   exp_end_date, work_package, work_package_name, work_package_order }
// The lists are paged and searched on the server (utils/field_paging): args { start, page_length,
// search } and { rows, has_more, total } back.

// My tasks on one project, by work package, then due date.
export const getFieldProjectTasks = (project, args = {}) =>
	call("get_project_tasks", { project, ...args });
// My tasks today across my projects (the home card's set), overdue first; each row also carries
// { overdue, due_today }.
export const getFieldMyTasksToday = (args = {}) => call("get_my_tasks_today", args);
// One task for Update progress: { name, subject, project, project_name, task_status, progress,
//   completed, can_file }
export const getFieldTask = (task) => call("get_task", { task });

// To review in BuildSuite Field: the Review inbox's "mine" (api.review.get_review_queue), a page at
// a time in the inbox's own order, as { rows, has_more, total } for usePagedList.
// order: "urgent" (urgent first, then newest) or "oldest" (what has waited longest first).
export async function getFieldReviewPage({ start = 0, page_length = 20, order = "urgent" } = {}) {
	let res;
	try {
		res = await frappeRequest({
			url: "buildsuite_core.api.review.get_review_queue",
			method: "GET",
			params: { scope: "mine", start, page_length, order },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
	return { rows: res?.items || [], has_more: Boolean(res?.has_more), total: res?.total || 0 };
}
