import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Wrapper over buildsuite_core.api.stock_entry: the Stock workspace's list of every movement and
// the Material Transfer / Material Receipt form. The Material Issue form is materialConsumptionApi.

async function call(method, args, post = false) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.stock_entry.${method}`,
			method: post ? "POST" : "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// { rows, total_count }; each row has items [{label, qty, uom}] and from_place / to_place
// ({warehouse_name, project, project_name}).
export const listStockEntries = (params) => call("list_stock_entries", params);
export const getStockEntry = (name) => call("get_stock_entry", { name });
// Leaf warehouses with company, project, project_name, project_status and books_on_invoice (its
// project books material cost on the supplier's bill).
export const getWarehouseOptions = () => call("warehouse_options");
// [{ item_code, item_name, available, uom }] on hand in one warehouse; `booked`: what its project has
// already booked on the supplier's bill, and can still move to another project with its cost.
export const getWarehouseStock = (warehouse, booked = false) =>
	call("get_warehouse_stock", { warehouse, booked: booked ? 1 : 0 });

export const saveStockEntry = (payload) =>
	call(
		"save_stock_entry",
		{
			...payload,
			items: JSON.stringify(payload.items || []),
			move_booked: payload.move_booked ? 1 : 0,
			cost_code: payload.cost_code ? JSON.stringify(payload.cost_code) : null,
		},
		true
	);
// These refuse while a workflow governs Stock Entry: its transitions take over.
export const submitStockEntry = (name) => call("submit_stock_entry", { name }, true);
export const cancelStockEntry = (name) => call("cancel_stock_entry", { name }, true);
export const amendStockEntry = (name) => call("amend_stock_entry", { name }, true);
