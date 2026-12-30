import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.core_settings.* — the server-persisted
// BuildSuite Core Settings (Single doctype). Admin only.

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.core_settings.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const getCoreSettings = () => call("get_core_settings");
// Company-awareness master switch (BuildSuite Core Settings). Admin only. Send 1/0.
export const setMultiCompanyEnabled = (enabled) =>
	call("set_multi_company_enabled", { enabled: enabled ? 1 : 0 });
// Petty Cash Account — the configurable Cash/Bank float petty cash and expenses post to/from.
export const setPettyCashAccount = (account) => call("set_petty_cash_account", { account });
// What a claim to the client is called: Progress Claim, RA Bill or Payment Application.
export const setClientClaimLabel = (label) => call("set_client_claim_label", { label });
// When a new project books material cost: "On Consumption" or "On Purchase Invoice".
export const setExpenseBooking = (mode) => call("set_expense_booking", { mode });
// Review thresholds (%): { review_rate_tolerance, review_scope_change_share }. Empty or 0 = 5%.
export const setReviewThresholds = (thresholds) => call("set_review_thresholds", thresholds);
export const setProjectNaming = (projectNaming) =>
	call("set_project_naming", { project_naming: projectNaming });
// Naming mode + series options for the New Project form (available to any user).
export const getProjectNaming = () => call("get_project_naming");
