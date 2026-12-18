// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

const SCOPE_SETTINGS =
	"buildsuite_core.buildsuite_core.doctype.project_scope_settings.project_scope_settings";

frappe.ui.form.on("Project Scope Settings", {
	setup(frm) {
		// Only document types whose own Project field links to Project and that can be a rule.
		frm.set_query("document_type", "rules", () => ({
			query: `${SCOPE_SETTINGS}.search_doctypes`,
		}));
	},

	refresh(frm) {
		frappe.call(`${SCOPE_SETTINGS}.built_in_scoped_doctypes`).then(({ message }) => {
			const rows = (message || [])
				.map(
					(r) =>
						`<tr><td>${frappe.utils.escape_html(r.label)}</td>` +
						`<td class="text-muted">${frappe.utils.escape_html(r.reason)}</td></tr>`
				)
				.join("");
			frm.fields_dict.built_in_html.$wrapper.html(
				`<p class="text-muted small">${__(
					"These document types are scoped in code and can't be changed here."
				)}</p>` +
					`<table class="table table-bordered table-sm"><thead><tr><th>${__(
						"Document Type"
					)}</th><th>${__(
						"Why it is built in"
					)}</th></tr></thead><tbody>${rows}</tbody></table>`
			);
		});
	},
});
