import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.quotation.* — a quotation's lifecycle: send it (submit),
// then the client accepts (a lead converts) or turns it down (with a reason).

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.quotation.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const sendQuotation = (name) => call("send_quotation", { name });
// { name, customer, linked } — customer is null when the user may not create customers (the lead waits)
export const acceptQuotation = (name) => call("accept_quotation", { name });
export const rejectQuotation = (
	name,
	{ lostReasons = [], competitors = [], detailedReason = "" }
) =>
	call("reject_quotation", {
		name,
		lost_reasons: JSON.stringify(lostReasons),
		competitors: JSON.stringify(competitors),
		detailed_reason: detailedReason,
	});
// The Quotations list's figures: { awaiting_value, won_value, win_rate (null when nothing is
// decided), past_validity }
export const getQuotationKpis = () => call("quotation_kpis");
// Why quotations are lost: [{ reason, count, value }], most frequent first, over the rejected
// quotations the user can read.
export const getQuotationLostReasonStats = () => call("quotation_lost_reason_stats");
// The lost reasons of the rows on screen: { name: [reason] }
export const getQuotationLostReasons = (names) =>
	call("quotation_lost_reasons", { names: JSON.stringify(names) });
