import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";

// BuildSuite Field's money screens (buildsuite_core.api.field_money.*). Saving goes through the
// full app's clients: savePettyCash (pettyCashApi.js) and saveExpense (expenseEntryApi.js).

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_money.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// { employee, holder, can_request, currency, balance, received, spent, has_ledger,
//   requests: [{ name, amount, purpose, status, request_date, paid_on }] } (amounts formatted)
export const getFieldPettyCash = () => call("get_petty_cash");

// { employee, holder, can_log, currency, default_project,
//   projects: [{ name, project_name, customer, company }],
//   expenses: [{ name, amount, description, date, project, project_name, status }] }
export const getFieldExpenses = () => call("get_expenses");
