import { frappeRequest } from "frappe-ui-frappe-request";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

// Thin wrappers over buildsuite_core.api.workspace_setting.* — the per-workspace
// report-style shortcut tiles (Workspace Setting Single).

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.workspace_setting.${method}`,
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Ordered, renderable report tiles for a workspace (any signed-in user).
export const getWorkspaceReports = (workspace) => call("get_workspace_reports", { workspace });

// Admin config for the settings screen: { workspaces: [{slug,label}], reports: {slug:[…]},
// doctypes: {slug:[…]}, show_erpnext_nav }.
export const getWorkspaceSettings = () => call("get_workspace_settings");

// Whether the ERPNext sidebar nav section is shown (site-wide, default off). Any signed-in user.
export const getErpnextNavEnabled = () => call("get_erpnext_nav_enabled");
// Toggle the ERPNext sidebar nav section site-wide. Admin only.
export const setErpnextNavEnabled = (enabled) =>
	call("set_erpnext_nav_enabled", { enabled: enabled ? 1 : 0 });

// Replace one workspace's rows (order preserved). Admin only.
export const setWorkspaceReports = (workspace, reports) =>
	call("set_workspace_reports", { workspace, reports: JSON.stringify(reports || []) });

// --- DocType shortcut tiles (the generic /records list + form) ---

// Ordered, renderable DocType tiles for a workspace (any signed-in user).
export const getWorkspaceDoctypes = (workspace) => call("get_workspace_doctypes", { workspace });

// Replace one workspace's DocType rows (order preserved). Admin only.
export const setWorkspaceDoctypes = (workspace, doctypes) =>
	call("set_workspace_doctypes", { workspace, doctypes: JSON.stringify(doctypes || []) });

// DocTypeListView props derived from a DocType's Frappe meta (allow-listed only).
export const getDoctypeListConfig = (doctype) => call("get_doctype_list_config", { doctype });

// The current user's action permissions on a DocType, for gating New / Save / Delete.
export const getDoctypePermissions = (doctype) => call("get_doctype_permissions", { doctype });

// The SPA sidebar workspaces the current user may see — role-filtered + ordered by the
// backend registry ({slug, label, icon, route, group, order, access}). Replaces the old
// client-side WORKSPACE_VISIBILITY / WORKSPACE_ORDER matrices.
export const getVisibleWorkspaces = () => call("get_visible_workspaces");

// Role-filtered quick-nav shortcut tiles for a workspace (any signed-in user who can see it).
export const getWorkspaceShortcuts = (workspace) => call("get_workspace_shortcuts", { workspace });
// Admin: every workspace + its shortcuts (incl. restrict-to roles) for the Workspace Structure editor.
export const getWorkspaceShortcutsConfig = () => call("get_workspace_shortcuts_config");
// Admin: replace one workspace's shortcut rows.
export const setWorkspaceShortcuts = (workspace, shortcuts) =>
	call("set_workspace_shortcuts", { workspace, shortcuts: JSON.stringify(shortcuts || []) });
