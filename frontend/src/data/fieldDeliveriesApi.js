import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.field_deliveries.* — deliveries in BuildSuite Field
// (/field). A delivery is confirmed with confirmFieldDelivery (built as the desk's
// save_purchase_receipt builds a receipt) and posted with procurementApi's submitPurchaseReceipt.

async function call(method, args, httpMethod = "GET") {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_deliveries.${method}`,
			method: httpMethod,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// A page of the project's open orders (the ones the Deliveries tile counts):
// { project, project_name, rows: [{ name, supplier, supplier_name, schedule_date, per_received,
//   status, item_count, first_item }], has_more, total }.
// args: { start, page_length, search (PO id or supplier), status_filter ("" | "overdue" | "week" |
//   "partly"), sort ("latest" | "soonest") }, all applied on the server.
export const getFieldDeliveries = (project, args = {}) =>
	call("get_deliveries", {
		project,
		start: args.start,
		page_length: args.page_length,
		search: args.search || "",
		status_filter: args.status_filter || "",
		sort: args.sort || "latest",
	});

// One order to confirm: { name, supplier, supplier_name, project, project_name, schedule_date,
//   status, per_received, blocked, items: [{ name, item_code, item_name, uom, qty, received_qty,
//   remaining, receivable }] }. receivable: how much more the line takes by ERPNext's rule (the
//   ordered quantity plus the over-receipt allowance, less what is received), null for no limit
//   (a non-stock item, or someone with the over-receive role), 0 once fully received.
export const getFieldDelivery = (purchaseOrder) =>
	call("get_delivery", { purchase_order: purchaseOrder });

// A draft Purchase Receipt against the order: { name, purchase_order, project }.
// items: [{ item_code, received_qty, purchase_order_item }].
export const confirmFieldDelivery = ({ purchase_order, items }) =>
	call("confirm_delivery", { purchase_order, items: JSON.stringify(items || []) }, "POST");

// { rows: [{ value, label }], has_more } — suppliers ("Supplier") or items ("Item") matching txt,
// at most 10; has_more means "keep typing to narrow".
export const searchDeliveryMasters = (doctype, txt) =>
	call("search_delivery_masters", { doctype, txt: txt || "" });

// A draft Purchase Receipt with no purchase order, for the office: { name, items }.
export const captureUnmatchedDelivery = ({ project, supplier, items }) =>
	call(
		"capture_unmatched_delivery",
		{ project, supplier, items: JSON.stringify(items || []) },
		"POST"
	);
