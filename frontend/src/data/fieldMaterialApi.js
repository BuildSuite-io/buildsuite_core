import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";

// BuildSuite Field's material screens. The request itself is filed through the desktop's
// procurementApi.saveMaterialRequest and the consumption through materialConsumptionApi, so the
// same validations and workflow apply; this only adds what the phone's screens read.

async function call(url, params) {
	try {
		return await frappeRequest({ url, params: params || {} });
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// One page of my Material Requests on a project, newest first ({ project, start, page_length }):
// { rows: [{ name, transaction_date, schedule_date, status, docstatus, workflow_state,
//   first_item, item_count, rejection_reason }], has_more, total }
export const listMyMaterialRequests = ({ project, start, page_length }) =>
	call("buildsuite_core.api.field_material.list_my_material_requests", {
		project,
		start,
		page_length,
	});

// Items from the Item master matching what was typed (name or code), as the desktop line picker
// reads them: enabled, not fixed assets.
export const searchItems = (text, limit = 8) =>
	call("frappe.client.get_list", {
		doctype: "Item",
		fields: ["name", "item_code", "item_name", "stock_uom", "standard_rate"],
		filters: [
			["disabled", "=", 0],
			["is_fixed_asset", "=", 0],
		],
		or_filters: [
			["item_name", "like", `%${text}%`],
			["item_code", "like", `%${text}%`],
		],
		order_by: "item_name asc",
		limit_page_length: limit,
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
