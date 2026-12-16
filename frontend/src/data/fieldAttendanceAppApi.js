import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.field_attendance_app: what the Field app's Attendance
// and Subcontractors screens read in one call. They save through the full app's clients
// (fieldAttendanceApi, subcontractorManpowerApi), so the rules stay in one place.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_attendance_app.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Paged lists take { start, page_length, search? } and resolve to { rows, has_more, total }.

// What the attendance form starts from: the roster, the crews with members and the last sheet
// before `date` (today by default).
export const getAttendanceContext = (project, date) =>
	call("get_attendance_context", { project, date: date || null });
// One page of the project's sheets, newest first (by creation), with their counts by status;
// `search` (sheet id or a worker) and `status` ("draft" | "submitted" | "cancelled") on the server.
export const listAttendanceSheets = (project, { status, ...page } = {}) =>
	call("list_attendance_sheets", { project, status: status || null, ...page });
// Active labour workers, searched on the server, the project's roster first; `exclude` leaves out
// the workers already on the sheet.
export const searchWorkers = (project, { exclude = [], ...page } = {}) =>
	call("search_workers", { project, exclude: JSON.stringify(exclude), ...page });
// One page of today's subcontractors on a project (who is recorded, today's entries, the shifts
// still free, their work orders), plus `count` / `recorded` over all of them and the trade
// suggestions. `subcontractor` narrows to one.
export const getSubcontractorDay = (project, { subcontractor, ...page } = {}) =>
	call("get_subcontractor_day", { project, subcontractor: subcontractor || null, ...page });
// One page of the project's manpower entries, newest day first; `search`, `subcontractor`, `date`
// and `status` on the server. The first page also has `subcontractors` for the filter.
export const listManpowerEntries = (project, { subcontractor, date, status, ...page } = {}) =>
	call("list_manpower_entries", {
		project,
		subcontractor: subcontractor || null,
		date: date || null,
		status: status || null,
		...page,
	});
