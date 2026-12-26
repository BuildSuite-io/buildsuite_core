import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// One project's dashboard (prototype S535, S536; server: buildsuite_core.api.site_dashboard).
// `part` narrows it to one sub-project.
async function read(method, params) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.site_dashboard.${method}`,
			params: Object.fromEntries(
				Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined)
			),
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Failed to load the dashboard."));
	}
}

export const getSiteDashboard = (project, part) => read("get_site_dashboard", { project, part });
export const getSiteDiary = (project, part, kind, start, pageLength) =>
	read("get_site_diary", { project, part, kind, start, page_length: pageLength });
export const getSiteCalendar = (project, part, month) =>
	read("get_site_calendar", { project, part, month });
export const getSitePhotos = (project, part, start, pageLength) =>
	read("get_site_photos", { project, part, start, page_length: pageLength });
