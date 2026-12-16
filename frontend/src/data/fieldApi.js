import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.field.* — BuildSuite Field, the phone app at /field.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// { me: {user, full_name, first_name, image, persona},
//   review: {count, kinds: [{kind, count, label}]},
//   tasks: {count, overdue, due_today},
//   projects: {count, only, signal},
//   money: null | {petty_cash, expenses, balance, draft_expenses} }
export const getFieldHome = () => call("get_home");

// My projects, a page at a time and searched on the server:
// ({ start, page_length, search }) => { rows: [{ name, project_name, customer, signal }], has_more, total }
export const getFieldProjects = ({ start = 0, page_length = 20, search = "" } = {}) =>
	call("get_projects", { start, page_length, ...(search ? { search } : {}) });
// One project's home: { name, project_name, customer, tiles: { tasks, attendance_done,
//   material_requests, deliveries, consumption, documents,
//   subcontractors: null | {total, left, can_record} } } (a tile's key only when it is readable)
export const getFieldProject = (project) => call("get_project", { project });
