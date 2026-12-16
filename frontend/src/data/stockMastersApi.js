import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.stock_masters.* — the Warehouse and Item Group masters
// of the Stock workspace. Errors come back as an Error carrying the server's message.

async function call(method, args, post = false) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.stock_masters.${method}`,
			method: post ? "POST" : "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// { warehouse: number of items it holds } for the given warehouses (the rows on screen).
export const getItemsInStock = (warehouses) =>
	call("get_items_in_stock", { warehouses: JSON.stringify(warehouses) });
export const createWarehouse = (warehouse_name, company) =>
	call("create_warehouse", { warehouse_name, company }, true);
export const renameWarehouse = (name, warehouse_name) =>
	call("rename_warehouse", { name, warehouse_name }, true);
export const deleteWarehouse = (name) => call("delete_warehouse", { name }, true);

// [{ name, item_group_name, parent_item_group, is_group, lft, rgt, items, standard }] in tree order.
export const getItemGroups = () => call("get_item_groups");
export const createItemGroup = ({ item_group_name, parent_item_group, is_group }) =>
	call(
		"create_item_group",
		{ item_group_name, parent_item_group, is_group: is_group ? 1 : 0 },
		true
	);
export const updateItemGroup = (name, { item_group_name, parent_item_group, is_group }) =>
	call(
		"update_item_group",
		{ name, item_group_name, parent_item_group, is_group: is_group ? 1 : 0 },
		true
	);
export const deleteItemGroup = (name) => call("delete_item_group", { name }, true);
