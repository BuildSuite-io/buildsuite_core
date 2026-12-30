import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Wrapper over buildsuite_core.api.expense_booking: when a running project books material cost.

async function call(method, args, post = false) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.expense_booking.${method}`,
			method: post ? "POST" : "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// { mode, modes, can_change, to_book: [{item_code, item_name, qty, uom}], to_book_value, blocked_by }
export const getProjectExpenseBooking = (project) =>
	call("get_project_expense_booking", { project });
export const setProjectExpenseBooking = (project, mode) =>
	call("set_project_expense_booking", { project, mode }, true);
