import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Live Expense Entry endpoints (buildsuite_core.api.expense_entry.*). The signed-in
// holder spends against their petty-cash float; a finance approver submits to post
// the Journal Entry. Balances + ledger come from the employee petty-cash ledger.
async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.expense_entry.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const expenseContext = () => call("context", {});
export const listExpenses = () => call("list_expenses", {});
export const getExpense = (name) => call("get_expense", { name });
export const expenseLedger = (filters = {}) => call("ledger", filters);
export const saveExpense = (payload) => call("save_expense", { payload: JSON.stringify(payload) });
export const submitExpense = (name) => call("submit_expense", { name });
export const cancelExpense = (name) => call("cancel_expense", { name });
export const listExpenseAccounts = (company) => call("list_expense_accounts", { company });
// Bank/Cash accounts a Company-paid expense can draw from — the active (default) company,
// excluding Petty Cash. See the single-company seam.
export const listExpensePayAccounts = (company) =>
	call("list_cash_bank_accounts", company ? { company } : {});
