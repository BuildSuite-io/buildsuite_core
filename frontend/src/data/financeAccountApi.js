import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Settings › Bank & Cash Accounts (S229). The finance-account master backed by ERPNext
// Account (Bank / Cash, company-scoped) — see buildsuite_core.api.finance_account.
// Balances are derived server-side: current = opening ± recorded movements.

export async function listFinanceAccounts(company) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.finance_account.list_finance_accounts",
			params: company ? { company } : {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Failed to load accounts."));
	}
}

export async function saveFinanceAccount(payload) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.finance_account.save_finance_account",
			method: "POST",
			params: payload,
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Failed to save the account."));
	}
}

export async function deleteFinanceAccount(account) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.finance_account.delete_finance_account",
			method: "POST",
			params: { account },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Failed to delete the account."));
	}
}
