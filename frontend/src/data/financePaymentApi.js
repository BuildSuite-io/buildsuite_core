import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Project Finance › Payments — the unified party-payment register over ERPNext Payment Entries
// (buildsuite_core.api.finance_payment.*). Cancel reverses a posted Payment Entry.
async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.finance_payment.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const listFinancePayments = (company) => call("list_payments", company ? { company } : {});
export const cancelFinancePayment = (name) => call("cancel_payment", { name });

// Payment review (utils.payment_review): while the Payment Approval workflow is on, every payment
// waits In Review until a role the workflow names submits (posts) or rejects it.
export const listPaymentReview = (company) => call("list_review", company ? { company } : {});
export const reviewPayments = (names, action, reason) =>
	call("review_payments", { names: JSON.stringify(names), action, reason });
export const withdrawPayment = (name) => call("withdraw_payment", { name });
export const getFinancePayment = (name) => call("get_payment", { name });
