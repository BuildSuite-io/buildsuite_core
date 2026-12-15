import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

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
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Paged lists: ({ start, page_length, search?, status? }) -> { rows, has_more, total }
// (utils/field_paging). `status` filters on the server ("" is all).
const paged = ({ start = 0, page_length = 20, search = "", status = "" } = {}) => ({
	start,
	page_length,
	...(search ? { search } : {}),
	...(status ? { status } : {}),
});

// { employee, holder, can_request, currency, balance, received, spent, has_ledger }
// (amounts formatted)
export const getFieldPettyCash = () => call("get_petty_cash");
// rows: [{ name, amount, purpose, status, request_date, paid_on }]; status: Requested | Disbursed |
// Cancelled
export const listFieldPettyCashRequests = (args) => call("list_petty_cash_requests", paged(args));
// One request (api.petty_cash.get_request's shape) + { amount (formatted), amount_value, holder,
// paid_on, disbursed_by_name, attachments, sent_back: null | { reason, by_name, on } }
export const getFieldPettyCashRequest = (name) => call("get_petty_cash_request", { name });

// { employee, holder, can_log, currency,
//   default_project: null | { name, project_name, company } }
export const getFieldExpenses = () => call("get_expenses");
// rows: [{ name, amount, description, date, project, project_name, status, sent_back }];
// status: Draft (awaiting verification) | Submitted (verified) | Cancelled
export const listFieldExpenses = (args) => call("list_my_expenses", paged(args));
// One expense (api.expense_entry.get_expense's shape: rows, attachments...) + { total (formatted),
// project_name, status, sent_back: null | { reason, by_name, on } }
export const getFieldExpense = (name) => call("get_my_expense", { name });
// Projects an expense can be filed against, searched on the server.
// rows: [{ name, project_name, customer, company }]
export const searchFieldExpenseProjects = (args) => call("search_projects", paged(args));
