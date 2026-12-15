// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

frappe.ui.form.on("BuildSuite Core Settings", {
	setup(frm) {
		// "Email by Doctype": only accounts that can send are offered (Enable Outgoing ticked).
		frm.set_query("email_account", "email_account_by_doctype", () => ({
			filters: { enable_outgoing: 1 },
		}));
	},
});
