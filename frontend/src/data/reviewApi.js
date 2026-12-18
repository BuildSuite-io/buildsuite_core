import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.review.* — Review, the decisions waiting on the user.
// Items carry their own `actions` from the server (who may approve / send back is never decided
// here), and `checks` for the ones on the page.

async function call(method, args, post = false) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.review.${method}`,
			method: post ? "POST" : "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// How many decisions wait on me (the side panel's Review badge; cached a minute on the server).
export const getReviewCount = () => call("get_review_count");
// { scope, items, total, kinds: [{kind, label, count}], counts: {mine} } — scope mine | others |
// done. kind and search narrow the whole scope on the server; items holds at most a page of them and
// total says how many matched.
export const getReviewQueue = (scope = "mine", { kind = null, search = "" } = {}) =>
	call("get_review_queue", {
		scope,
		...(kind ? { kind } : {}),
		...(search ? { search } : {}),
	});
// One item with its checks (and a material request's lines with what is already at site).
export const getReviewItem = (kind, name) => call("get_review_item", { kind, name });
// decision: approve | send_back (send_back needs a reason).
export const decideReview = (kind, name, decision, reason = null) =>
	call("decide", { kind, name, decision, reason }, true);
// A question on the requester's to-do list; the item stays waiting.
export const askRequester = (kind, name, note = null) =>
	call("ask_requester", { kind, name, note }, true);
// Approve the picked items whose checks are still clean: { done: [key], refused: [{key, message}] }.
export const approveClean = (items) =>
	call("approve_clean", { items: JSON.stringify(items) }, true);
