// What "Set up the work" adds for the choices made, counted the same way in the estimate's window
// and the won quotation's or tender's. `groups` are the server's rows (api.boq.work_groups);
// `form` is { work: "tasks" | "packages" | "none", groupIds, withQuantities }.
import { __ } from "@/utils/translate";

export function workToAdd(groups, form) {
	if (!form || form.work === "none") return { packages: 0, tasks: 0, measured: 0 };
	const picked = (groups || []).filter((g) => (form.groupIds || []).includes(g.name));
	const sum = (key) => (form.work === "tasks" ? picked.reduce((a, g) => a + g[key], 0) : 0);
	return {
		packages: picked.filter((g) => !g.has_work_package).length,
		tasks: sum("new_tasks"),
		measured: sum("new_measured"),
	};
}

export function workToAddLabel(adds) {
	return adds.packages || adds.tasks
		? __("Adds {0} work package(s) and {1} task(s).", [adds.packages, adds.tasks])
		: "";
}

/** When a milestone falls due, in words. */
export function payableLabel(m) {
	if (m.payable === "On signing") return __("On signing");
	if (m.payable === "Running bills") return __("Running bills");
	if (m.payable === "On a date")
		return m.days_after_project_start
			? __("{0} days after the start", [m.days_after_project_start])
			: __("On a date");
	return m.stage ? __("When {0} completes", [__(m.stage)]) : __("When its stage completes");
}
