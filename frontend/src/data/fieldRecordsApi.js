import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// BuildSuite Field's record action bar (api.field_records): what the signed-in person may do with
// one record, and doing it. Every action is the document's own, so the desktop's rules apply.

async function call(url, params) {
	try {
		return await frappeRequest({ url, params: params || {} });
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// { doctype, name, docstatus, workflow, state, transitions: [{ action, next_state }],
//   can_edit, can_submit, can_cancel, can_delete }
export const getRecordActions = (doctype, name) =>
	call("buildsuite_core.api.field_records.get_record_actions", { doctype, name });

// action: "submit" | "cancel" | "delete" | a workflow action ("Approve", "Reject", ...).
// Returns the record's new actions, or { deleted: true }.
export const runRecordAction = (doctype, name, action, reason) =>
	call("buildsuite_core.api.field_records.run_record_action", {
		doctype,
		name,
		action,
		reason: reason || undefined,
	});
