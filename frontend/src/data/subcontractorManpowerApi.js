import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.subcontractor_manpower.* — the daily subcontractor
// manpower count (entry screens), the work order's Manpower tab, the bill's manpower check, the
// Subcontractor Labour Count report and billing a Man-day work order straight from the count.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.subcontractor_manpower.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Entry screens
export const getManpowerFormContext = () => call("form_context");
export const getManpowerEntry = (name) => call("get_entry", { name });
export const saveManpowerEntry = (payload) =>
	call("save_entry", { payload: JSON.stringify(payload) });
export const submitManpowerEntry = (name) => call("submit_entry", { name });
export const cancelManpowerEntry = (name) => call("cancel_entry", { name });
export const amendManpowerEntry = (name) => call("amend_entry", { name });
export const deleteManpowerEntry = (name) => call("delete_entry", { name });
export const getLastManpowerEntry = (project, subcontractor, beforeDate) =>
	call("last_entry", { project, subcontractor, before_date: beforeDate || null });
export const getTradeSuggestions = () => call("trade_suggestions");

// Work order and bill
export const getWorkOrderManpower = (workOrder, fromDate, toDate) =>
	call("work_order_manpower", {
		work_order: workOrder,
		from_date: fromDate || null,
		to_date: toDate || null,
	});
export const measureFromManpower = (workOrder, fromDate, toDate) =>
	call("measure_from_manpower", {
		work_order: workOrder,
		from_date: fromDate || null,
		to_date: toDate || null,
	});
export const getBillManpowerCheck = (bill) => call("bill_manpower_check", { bill });

// Subcontractor Labour Count
export const getLabourCount = (filters) =>
	call("labour_count", {
		project: filters.project || null,
		subcontractor: filters.subcontractor || null,
		from_date: filters.from || null,
		to_date: filters.to || null,
	});
export const getLabourCountFilters = () => call("labour_count_filters");
export const getBillDialogContext = (project, subcontractor) =>
	call("bill_dialog_context", {
		project: project || null,
		subcontractor: subcontractor || null,
	});
export const getBillDays = (workOrder, entries) =>
	call("bill_days", {
		work_order: workOrder,
		entries: entries ? JSON.stringify(entries) : null,
	});
export const createBillFromManpower = (workOrder, entries, date) =>
	call("create_bill_from_manpower", {
		work_order: workOrder,
		entries: JSON.stringify(entries || []),
		date: date || null,
	});
