import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// A project's Billing tab (server: buildsuite_core.api.project_billing). Every write except
// invoicePaymentStage returns the tab as getProjectBilling does.
async function call(method, params) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.project_billing.${method}`,
			params,
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("That did not work."));
	}
}

export const getProjectBilling = (project) => call("get_project_billing", { project });
export const setBillingMethod = (project, method) =>
	call("set_billing_method", { project, method });
export const setContractValue = (project, value) =>
	call("set_contract_value", { project, contract_value: value });
export const addOfferTermsToProject = (project) => call("add_offer_terms_to_project", { project });
export const loadPaymentTemplate = (project, template) =>
	call("load_payment_template", { project, template });
// Without a name, a new payment stage.
export const savePaymentStage = (project, values, name) =>
	call("save_payment_stage", { project, values: JSON.stringify(values), ...(name && { name }) });
export const addMonthlyStages = (project, values) =>
	call("add_monthly_stages", { project, ...values });
export const removePaymentStage = (project, name) =>
	call("remove_payment_stage", { project, name });
export const signOffPaymentStage = (project, name, signedOff) =>
	call("sign_off_payment_stage", { project, name, signed_off: signedOff ? 1 : 0 });
export const invoicePaymentStage = (project, name) =>
	call("invoice_payment_stage", { project, name });
