import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// BuildSuite Field's material screens. The request itself is filed through the desktop's
// procurementApi.saveMaterialRequest and the consumption through materialConsumptionApi, so the
// same validations and workflow apply; this only adds what the phone's screens read.

async function call(url, params) {
	try {
		return await frappeRequest({ url, params: params || {} });
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// One page of the Material Requests on a project the person may read ({ project, start,
// page_length, search, status_filter, sort, mine }), searched (request id, item code or name),
// filtered ("" | "open" | "draft" | "pending" | "approved" | "rejected" | "ordered"; mine: only the
// ones I raised) and sorted ("newest" | "oldest") on the server:
// { rows: [{ name, transaction_date, schedule_date, status, docstatus, owner, owner_name,
//   workflow_state,
//   first_item, item_count, rejection_reason }], has_more, total }
export const listMyMaterialRequests = ({
	project,
	start,
	page_length,
	search,
	status_filter,
	sort,
	mine,
}) =>
	call("buildsuite_core.api.field_material.list_my_material_requests", {
		project,
		start,
		page_length,
		search: search || "",
		status_filter: status_filter || "",
		sort: sort || "newest",
		mine: !!mine,
	});

// One request for the record view, with the reader's own permission: the desktop's
// get_material_request (items: [{ item_code, item_name, qty, uom, description, rate, cost_code }],
// transaction_date, schedule_date, status, docstatus, requested_by...) plus workflow_state and
// rejection_reason.
export const getMyMaterialRequest = (name) =>
	call("buildsuite_core.api.field_material.get_my_material_request", { name });

// One page of the Item master, A to Z, as the desktop line picker reads it (enabled, not fixed
// assets), narrowed on the server by name or code: { rows: [{ name, item_code, item_name,
// stock_uom, standard_rate, whole_number }], has_more } (whole_number: the unit takes whole
// numbers only).
export const listItems = ({ search = "", start = 0, page_length = 20 } = {}) =>
	call("buildsuite_core.api.field_material.list_items", {
		search: (search || "").trim(),
		start,
		page_length,
	});

// The enabled units, for a new item's unit.
export const listUoms = () =>
	call("frappe.client.get_list", {
		doctype: "UOM",
		fields: ["name"],
		filters: { enabled: 1 },
		order_by: "name asc",
		limit_page_length: 500,
	});

// A new Item, as the desktop's item form creates it (a physical stock item).
export const createItem = ({ item_code, item_name, stock_uom, item_group }) =>
	call("frappe.client.insert", {
		doc: JSON.stringify({
			doctype: "Item",
			item_code,
			item_name,
			stock_uom,
			item_group,
			is_stock_item: 1,
		}),
	});
