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

// Paged lists: ({ start, page_length }) -> { rows, has_more, total } (utils/field_paging).
const paged = ({ start = 0, page_length = 20, search = "" } = {}) => ({
	start,
	page_length,
	...(search ? { search } : {}),
});

// { employee, holder, can_request, currency, balance, received, spent, has_ledger }
// (amounts formatted)
export const getFieldPettyCash = () => call("get_petty_cash");
// rows: [{ name, amount, purpose, status, request_date, paid_on }]
export const listFieldPettyCashRequests = (args) => call("list_petty_cash_requests", paged(args));

// { employee, holder, can_log, currency,
//   default_project: null | { name, project_name, company } }
export const getFieldExpenses = () => call("get_expenses");
// rows: [{ name, amount, description, date, project, project_name, status }]
export const listFieldExpenses = (args) => call("list_my_expenses", paged(args));
// Projects an expense can be filed against, searched on the server.
// rows: [{ name, project_name, customer, company }]
export const searchFieldExpenseProjects = (args) => call("search_projects", paged(args));
