import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Desk overview — one aggregate read backing DashboardView (/dashboard): the persona's snapshot,
// call to action and alerts, then app-wide KPIs, active projects, pending SCOs and in-progress
// tasks (buildsuite_core.api.home.get_home_dashboard).
export async function getHomeDashboard() {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.home.get_home_dashboard",
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Failed to load the dashboard."));
	}
}
