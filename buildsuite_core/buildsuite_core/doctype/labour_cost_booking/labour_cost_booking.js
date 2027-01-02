// Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
// For license information, please see license.txt

frappe.ui.form.on("Labour Cost Booking", {
	setup(frm) {
		frm.set_query("project", () => ({ filters: { custom_book_labour_cost: 1 } }));
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.to_date) {
			frm.set_value("to_date", frappe.datetime.get_today());
		}
	},

	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(
				__("Pick the project and the date, then save: the labour to book is filled in.")
			);
		} else if (frm.doc.docstatus === 0) {
			frm.set_intro(
				frm.doc.rows?.length
					? __(
							"Check the labour below, then submit to post it to the project's accounts."
					  )
					: __("There is no labour to book up to this date.")
			);
		}
		if (frm.doc.journal_entry) {
			frm.add_custom_button(
				__("Journal Entry"),
				() => frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry),
				__("View")
			);
		}
	},
});
