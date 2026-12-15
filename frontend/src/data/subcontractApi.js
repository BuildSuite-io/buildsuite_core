import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.subcontract.* — Subcontractor Work Order
// read/save (its SOV child table can't go through the generic adapter), the approval
// workflow actions, and the BOQ cost-code picker. Subcontractor CRUD uses the
// generic data adapter (no child table).

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.subcontract.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const getWorkOrder = (name) => call("get_work_order", { name });
export const getWoPrintData = (name) => call("get_wo_print_data", { name });
export const saveWorkOrder = (payload) =>
	call("save_work_order", {
		...payload,
		lines: JSON.stringify(payload.lines || []),
		// The whitelisted function takes it as a JSON string (type-checked), like `lines`.
		custom_fields: JSON.stringify(payload.custom_fields || {}),
	});
// Native submittable lifecycle (docstatus): Draft → Submit → Cancelled, plus Amend.
export const submitWorkOrder = (name) => call("submit_work_order", { name });
export const cancelWorkOrder = (name) => call("cancel_work_order", { name });
export const amendWorkOrder = (name) => call("amend_work_order", { name });
export const getProjectCostCodes = (project) => call("get_project_cost_codes", { project });

// Subcontractor master CRUD — a Supplier tagged supplier_type="Subcontractor", with its
// contact person / phone / email joined from the native Contact server-side.
export const listSubcontractors = () => call("list_subcontractors");
export const getMeasurementBookEntryCounts = () => call("measurement_book_entry_counts");
export const getSubcontractor = (name) => call("get_subcontractor", { name });
export const createSubcontractor = (payload) =>
	call("create_subcontractor", {
		...payload,
		custom_fields: JSON.stringify(payload.custom_fields || {}),
	});
export const updateSubcontractor = (name, payload) =>
	call("update_subcontractor", { name, ...payload });
export const getCommittedByCostCode = (project) => call("committed_by_cost_code", { project });
// The submitted PO + Subcontractor WO lines behind one cost-code group's Committed figure — the
// BOQ "Committed" drill-down. Returns { entries:[{source_doctype, source_name, party, description,
// cost_code_label, amount}], total }.
export const getCommittedForCode = (project, groupCode) =>
	call("committed_for_code", { project, group_code: groupCode });
// Submitted commitment per BOQ item code (lines coded to an item): { item_code: amount }.
export const getCommittedByCostItem = (project) => call("committed_by_cost_item", { project });
// The submitted PO + Subcontractor WO lines coded to one BOQ item: the item row's drill-down.
export const getCommittedForItem = (project, itemCode) =>
	call("committed_for_code", { project, item_code: itemCode });
// Subcontract actual (submitted bill this-period amounts) by cost-code group — added to the
// BOQ's task-progress actuals.
export const getSubcontractActualByCostCode = (project) =>
	call("subcontract_actual_by_cost_code", { project });

// Measurement Book — site measurements against a Work Order's SOV lines.
export const getWorkOrderLines = (workOrder) =>
	call("get_work_order_lines", { work_order: workOrder });
export const getMeasurementBook = (name) => call("get_measurement_book", { name });
export const saveMeasurementBook = (payload) =>
	call("save_measurement_book", {
		...payload,
		entries: JSON.stringify(payload.entries || []),
		custom_fields: JSON.stringify(payload.custom_fields || {}),
	});
export const certifyMeasurementBook = (name) => call("certify_measurement_book", { name });
export const revertMeasurementBook = (name) => call("revert_measurement_book", { name });
export const getWoMeasurements = (workOrder) =>
	call("get_wo_measurements", { work_order: workOrder });
export const getWoBilledByLine = (workOrder) =>
	call("get_wo_billed_by_line", { work_order: workOrder });

// --- Subcontractor Bill -------------------------------------------------
// The bill is the front-end instrument; Submit generates a linked Purchase
// Invoice. Taxes are country-agnostic (any Purchase Taxes and Charges Template).
async function billCall(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.subcontractor_bill.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

export const getBill = (name) => billCall("get_bill", { name });
export const listBills = (project) => billCall("list_bills", project ? { project } : {});
export const getWoBillContext = (workOrder) =>
	billCall("get_wo_bill_context", { work_order: workOrder });
export const saveBill = (payload) => billCall("save_bill", { payload: JSON.stringify(payload) });
export const submitBill = (name) => billCall("submit_bill", { name });
export const cancelBill = (name) => billCall("cancel_bill", { name });
export const amendBill = (name) => billCall("amend_bill", { name });
export const deleteBill = (name) => billCall("delete_bill", { name });
export const listTaxTemplates = (company) => billCall("list_tax_templates", { company });
export const getTaxTemplateRows = (template) => billCall("get_tax_template_rows", { template });
export const listWithholdingCategories = () => billCall("list_withholding_categories", {});
export const recordBillPayment = (args) => billCall("record_payment", args);
export const listBillPayments = (name) => billCall("list_payments", { name });
export const makeBillPaymentEntry = (name) => billCall("make_payment_entry", { name });
// Bank/Cash accounts a bill is paid FROM (default company); Modes of Payment for the modal.
export const listBillPayAccounts = () => billCall("list_pay_accounts", {});
export const listPaymentModes = () => billCall("list_payment_modes", {});
export const availableBillAdvances = (name) => billCall("available_advances", { name });
export const linkBillAdvance = (args) => billCall("link_advance", args);
export const unlinkBillAdvance = (args) => billCall("unlink_advance", args);
