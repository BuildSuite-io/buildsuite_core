import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Claims to the client (server: buildsuite_core.api.client_bill). Every write returns the claim as
// getClientBill does: { doc, label, state, invoice, project_name, addable, can }.
async function call(method, params) {
	try {
		return await frappeRequest({ url: `buildsuite_core.api.client_bill.${method}`, params });
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("That did not work."));
	}
}
const json = (values) =>
	Object.fromEntries(
		Object.entries(values).map(([k, v]) => [k, typeof v === "string" ? v : JSON.stringify(v)])
	);

export const getClaimLabel = () => call("get_claim_label");
export const newClaimDefaults = (project) => call("new_claim_defaults", { project });
export const getClientBill = (name) => call("get_client_bill", { name });
export const getClaimStates = (names) => call("claim_states", { names: JSON.stringify(names) });
export const getProjectClaims = (project) => call("get_project_claims", { project });
export const createClientBill = (values) => call("create_client_bill", values);
// { header, line, add, remove, sheet }
export const updateClientBill = (name, change) =>
	call("update_client_bill", { name, ...json(change) });
export const submitClientBill = (name) => call("submit_client_bill", { name });
export const withdrawClientBill = (name) => call("withdraw_client_bill", { name });
export const certifyClientBill = (name, { lines, ...values }) =>
	call("certify_client_bill", { name, lines: JSON.stringify(lines), ...values });
export const reopenClientBill = (name) => call("reopen_client_bill", { name });
export const createInvoiceFromClientBill = (name) =>
	call("create_invoice_from_client_bill", { name });
