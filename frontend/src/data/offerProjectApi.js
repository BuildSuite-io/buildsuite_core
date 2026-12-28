import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// A project from a won quotation or tender (server: buildsuite_core.api.offer_project).
async function call(method, params) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.offer_project.${method}`,
			params,
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("That did not work."));
	}
}

// { mode: "create" | "link" | "linked" | "blocked", reason, project, price, milestones, estimate }
export const offerProjectPlan = (doctype, name) => call("offer_project_plan", { doctype, name });
export const createProjectFromOffer = (doctype, name, values) =>
	call("create_project_from_offer", {
		doctype,
		name,
		...values,
		...(values.group_ids && { group_ids: JSON.stringify(values.group_ids) }),
	});
export const linkOfferToProject = (doctype, name, withPaymentTerms) =>
	call("link_offer_to_project", {
		doctype,
		name,
		with_payment_terms: withPaymentTerms ? 1 : 0,
	});
