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

// My tasks on one project, open ones first.
export const getFieldProjectTasks = (project) => call("get_project_tasks", { project });
// My tasks today across my projects (the home card's set), overdue first; each also carries
// { overdue, due_today }.
export const getFieldMyTasksToday = () => call("get_my_tasks_today");
// One task for Update progress: { name, subject, project, project_name, task_status, progress,
//   completed, can_file }
export const getFieldTask = (task) => call("get_task", { task });
