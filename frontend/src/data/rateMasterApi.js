import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// One page of rate masters + counts. See buildsuite_core.api.rate_master.
export async function listRateMasters(params) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.rate_master.list_rate_masters",
			params: params || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Could not load rates."));
	}
}

// The "Update rate master?" step after a PO is submitted: { can_update, threshold, rows: [{
// rate_master, rate_code, rate_name, uom, items, current_rate, new_rate, change_pct, selected }] }.
// rows is empty when the user may not update Rate Masters. See get_po_rate_updates.
export async function getPoRateUpdates(purchaseOrder) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.rate_master.get_po_rate_updates",
			params: { purchase_order: purchaseOrder },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Could not read the rate changes.");
	}
}

// Set the ticked Rate Masters to their PO line rates; returns the names changed.
export async function updateRatesFromPo(purchaseOrder, updates) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.rate_master.update_rates_from_po",
			params: { purchase_order: purchaseOrder, updates: JSON.stringify(updates) },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Could not update the rates.");
	}
}
