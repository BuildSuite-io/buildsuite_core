// Project names for the Field app's screens and top bar. Filled from My projects and each
// project's home; a name not seen yet (a deep link, the installed app reopening on a form) is
// fetched once, read as the person, and the screens update when it arrives.
import { reactive } from "vue";
import { frappeRequest } from "frappe-ui-frappe-request";

const names = reactive({});
const asked = new Set();

export function rememberProject(name, projectName) {
	if (name) names[name] = projectName || name;
}

async function fetchName(name) {
	asked.add(name);
	try {
		const row = await frappeRequest({
			url: "frappe.client.get_value",
			method: "GET",
			params: { doctype: "Project", filters: name, fieldname: "project_name" },
		});
		if (row?.project_name) names[name] = row.project_name;
	} catch {
		/* not readable: the screens show the project's ID */
	}
}

export function projectName(name) {
	if (!name) return "";
	if (!names[name] && !asked.has(name)) fetchName(name);
	return names[name] || "";
}
