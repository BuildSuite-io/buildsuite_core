import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

async function call(method) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.procurement.${method}`,
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const getProcurementDashboard = () => call("get_dashboard");

// --- In-app procurement documents (Material Request / Purchase Order / Purchase
// Receipt) — read/save their child `items` tables + the native submittable
// lifecycle (Draft → Submit → Cancel → Amend). Backed by api.procurement_docs.*.
async function docCall(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.procurement_docs.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Material Request
export const getMaterialRequest = (name) => docCall("get_material_request", { name });
export const saveMaterialRequest = (payload) =>
	docCall("save_material_request", { ...payload, items: JSON.stringify(payload.items || []) });
export const submitMaterialRequest = (name) => docCall("submit_material_request", { name });
export const cancelMaterialRequest = (name) => docCall("cancel_material_request", { name });
export const amendMaterialRequest = (name) => docCall("amend_material_request", { name });
export const deleteMaterialRequest = (name) => docCall("delete_material_request", { name });
// Stop / Resume a submitted request (ERPNext's material_request.update_status, which checks write).
export const setMaterialRequestStatus = (name, action) =>
	docCall("set_material_request_status", { name, action });
// {request: {count, first_item}} for the requests a list page is showing.
export const getMaterialRequestItemsSummary = (names) =>
	docCall("material_request_items_summary", { names: JSON.stringify(names || []) });

// Purchase Order
export const getPurchaseOrder = (name) => docCall("get_purchase_order", { name });
// Submitted PO money on a project with no cost code (so in no BOQ group's Committed).
export const getPoUncodedCommitted = (project) => docCall("po_uncoded_committed", { project });
export const getPoPrintData = (name) => docCall("get_po_print_data", { name });
export const getMrForPo = (materialRequest) =>
	docCall("get_mr_for_po", { material_request: materialRequest });
export const savePurchaseOrder = (payload) =>
	docCall("save_purchase_order", {
		...payload,
		items: JSON.stringify(payload.items || []),
		...(payload.taxes ? { taxes: JSON.stringify(payload.taxes) } : {}),
	});
// The taxes a new order starts with: the template's rows, else the company's default template.
export const getPoTaxDefaults = (project, template) =>
	docCall("po_tax_defaults", { project: project || undefined, template: template || undefined });
export const submitPurchaseOrder = (name) => docCall("submit_purchase_order", { name });
export const cancelPurchaseOrder = (name) => docCall("cancel_purchase_order", { name });
export const amendPurchaseOrder = (name) => docCall("amend_purchase_order", { name });
export const deletePurchaseOrder = (name) => docCall("delete_purchase_order", { name });
// Hold (with a reason) / Resume / Close / Re-open a submitted order, through ERPNext's own
// purchase_order.update_status and close_or_unclose_purchase_orders.
export const setPurchaseOrderStatus = (name, action, reason) =>
	docCall("set_purchase_order_status", { name, action, ...(reason ? { reason } : {}) });

// Purchase Receipt (derived from a submitted PO)
export const getOpenPurchaseOrders = () => docCall("get_open_purchase_orders");
export const getReceiptDraft = (purchaseOrder) =>
	docCall("get_receipt_draft", { purchase_order: purchaseOrder });
export const getPurchaseReceipt = (name) => docCall("get_purchase_receipt", { name });
// The receipt's photos from site (image Files attached to it), oldest first.
export const getPurchaseReceiptPhotos = (name) => docCall("get_purchase_receipt_photos", { name });
// {receipt: [purchase orders]} for the receipts a list is showing (the PO lives on the lines).
export const getReceiptPurchaseOrders = (names) =>
	docCall("receipt_purchase_orders", { names: JSON.stringify(names || []) });
export const savePurchaseReceipt = (payload) =>
	docCall("save_purchase_receipt", { ...payload, items: JSON.stringify(payload.items || []) });
export const submitPurchaseReceipt = (name) => docCall("submit_purchase_receipt", { name });
export const cancelPurchaseReceipt = (name) => docCall("cancel_purchase_receipt", { name });
export const amendPurchaseReceipt = (name) => docCall("amend_purchase_receipt", { name });
export const deletePurchaseReceipt = (name) => docCall("delete_purchase_receipt", { name });
