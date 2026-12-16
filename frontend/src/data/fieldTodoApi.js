import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// BuildSuite Field's to-dos (buildsuite_core.api.field_todo.*). Closing one goes through the full
// app's endpoint: setTodoStatus (todoApi.js).

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_todo.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// The home's To-do card: { count, overdue, due_today } of my open to-dos.
export const getFieldTodoSummary = () => call("get_todo_summary");

// My open to-dos, a page at a time: ({ start, page_length, search }) -> { rows, has_more, total }
// rows: [{ name, description, status, priority, date, overdue, due_today, assigned_by_name,
//          reference_type, reference_name, reference_label, field_route }]
export const listFieldTodos = ({ start = 0, page_length = 20, search = "" } = {}) =>
	call("list_my_todos", { start, page_length, ...(search ? { search } : {}) });
