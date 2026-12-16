import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// buildsuite_core.api.my_work.get_my_work — one tab of My Work (today | week | month) for the
// signed-in person's role: { horizon, role, headline, counts, windows, needs?, watch?, ahead?, close? }.
// Each row: { key, title, sub, tone, primary, date, action: { label, to } }.
export async function getMyWork(horizon = "today") {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.my_work.get_my_work",
			params: { horizon },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}
