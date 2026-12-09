import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";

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
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// A project's latest sheets with their counts, the roster, the crews and the last sheet before today.
export const getAttendanceContext = (project) => call("get_attendance_context", { project });
// Active labour workers matching `txt`, the project's roster first (bounded on the server).
export const searchWorkers = (project, txt) => call("search_workers", { project, txt: txt || "" });
// Today's subcontractors on a project, who is already recorded, their work orders and the trades.
export const getSubcontractorDay = (project) => call("get_subcontractor_day", { project });
