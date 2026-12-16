frappe.ui.form.on("Purchase Order", {
	onload: function (frm) {
		frappe.call({
			method: "buildsuite_core.api.rate_master.get_rate_update_context",
			callback(r) {
				const ctx = r.message || {};
				rm_threshold_pct = flt(ctx.threshold);
				rm_can_update = !!ctx.can_update;
				render_banner(frm);
			},
		});
		["schedule_date"].forEach((field) => {
			frappe.ui.form.on("Purchase Order", {
				[field]: function (frm) {
					if (!frm.doc.items) return;
					frm.doc.items.forEach((row) => {
						row[field] = frm.doc[field];
					});

					frm.refresh_field("items");
				},
			});
		});
	},
	schedule_date: function (frm) {
		["schedule_date"].forEach((field) => {
			frappe.ui.form.on("Purchase Order", {
				[field]: function (frm) {
					if (!frm.doc.items) return;
					frm.doc.items.forEach((row) => {
						row[field] = frm.doc[field];
					});

					frm.refresh_field("items");
				},
			});
		});
	},
	project: function (frm) {
		if (frm.doc.project) {
			if (frm.doc.items) {
				frm.doc.items.forEach((item) => {
					frappe.model.set_value(item.doctype, item.name, "project", frm.doc.project);
				});
				frm.refresh_field("items");
			}
			frappe.call({
				method: "buildsuite_core.utils.stock_entry.get_warehouse_from_project",
				args: {
					project: frm.doc.project,
				},
				freeze: true,
				callback: function (r) {
					if (r.message) {
						if (frm.doc.items) {
							frm.doc.items.forEach((item) => {
								frappe.model.set_value(
									item.doctype,
									item.name,
									"warehouse",
									r.message
								);
							});
							frm.refresh_field("items");
						}
						frm.set_value("set_warehouse", r.message);
					}
				},
			});
		} else {
			frm.set_value("set_warehouse", null);
		}
	},
	refresh(frm) {
		frm.set_query("warehouse", "items", function () {
			return {
				filters: { project: frm.doc.project, is_group: 0 },
			};
		});
		frm.set_query("set_warehouse", function () {
			return {
				filters: { project: frm.doc.project, is_group: 0 },
			};
		});
		frm.set_query("item_tax_template", "items", function (doc, cdt, cdn) {
			var item = frappe.get_doc(cdt, cdn);

			if (!item.item_code) {
				return doc.company
					? { filters: { company: doc.company, custom_purpose: "Sales" } }
					: {};
			} else {
				let filters = {
					item_code: item.item_code,
					valid_from: ["<=", doc.transaction_date || doc.bill_date || doc.posting_date],
					item_group: item.item_group,
					custom_purpose: "Purchase",
				};

				if (doc.tax_category) filters["tax_category"] = doc.tax_category;
				if (doc.company) filters["company"] = doc.company;
				return {
					query: "buildsuite_core.utils.purchase_order.get_tax_template",
					filters: filters,
				};
			}
		});
		render_banner(frm);
		add_update_rate_master_button(frm);
	},
	before_submit(frm) {
		if (frm.__rm_handled) return; // already decided this submit; let it through
		if (!rm_can_update || !changed_lines(frm).length) return;
		frappe.validated = false;
		show_rate_master_dialog(frm);
	},
});

frappe.ui.form.on("Purchase Order Item", {
	amount: function (frm, cdt, cdn) {
		let item = locals[cdt][cdn];
		if (item.qty && item.amount) {
			item.__manual_amount = true;
			frappe.model.set_value(
				cdt,
				cdn,
				"rate",
				flt(item.amount / item.qty, precision("rate", item))
			);
			frappe.model.set_value(cdt, cdn, "custom_amout", item.amount);
		}
	},
	rate: render_banner,
	item_code: render_banner,
	items_remove: render_banner,
});

// ---------------------------------------------------------------------------
// Rate Master sync: on submit, when a PO line's rate differs from the linked
// Construction Rate Master (up or down), offer to update the master. Rows whose
// change is above the Core Settings threshold are ticked by default. Shown only to
// users the server allows to update Rate Masters (get_rate_update_context); the
// SPA offers the same step after submit (api/rate_master.get_po_rate_updates).
// ---------------------------------------------------------------------------
let rm_threshold_pct = 5; // set from BuildSuite Core Settings on form load (onload)
let rm_can_update = false; // set from the server on form load (onload)
const esc = frappe.utils.escape_html;

function changed_lines(frm) {
	return (frm.doc.items || []).filter(
		(row) =>
			row.custom_rate_master &&
			flt(row.rate) > 0 &&
			flt(row.rate) !== flt(row.custom_rate_master_rate)
	);
}

function change_pct(old_rate, new_rate) {
	return old_rate > 0 ? ((new_rate - old_rate) / old_rate) * 100 : null;
}

// Several PO lines can share one Rate Master — keep just the line furthest from
// the master's rate, so each master shows once.
function dialog_rows(frm) {
	const by_rm = {};
	for (const row of changed_lines(frm)) {
		const code = row.custom_rate_master;
		const old_rate = flt(row.custom_rate_master_rate);
		const new_rate = flt(row.rate);
		const best = by_rm[code];
		if (!best || Math.abs(new_rate - old_rate) > Math.abs(best.new_rate - old_rate)) {
			const pct = change_pct(old_rate, new_rate);
			by_rm[code] = {
				rm_code: code,
				rm: row.custom_rate_master_name || code,
				items: row.item_code,
				old_rate: old_rate,
				new_rate: new_rate,
				delta: pct === null ? "—" : `${pct > 0 ? "+" : ""}${pct.toFixed(1)}%`,
				// ticked by default only when the change is above the threshold
				__checked: pct === null || Math.abs(pct) > rm_threshold_pct ? 1 : 0,
			};
		}
	}
	return Object.values(by_rm);
}

function render_banner(frm) {
	const field = frm.get_field("custom_rate_master_banner");
	if (!field) return;

	// one entry per Rate Master (deduped), same as the dialog
	const rows = frm.doc.docstatus === 0 && rm_can_update ? dialog_rows(frm) : [];
	if (!rows.length) {
		field.$wrapper.empty();
		return;
	}

	const items = rows
		.map(
			(r) =>
				`<li>• <b>${esc(r.rm)}</b> (${esc(r.rm_code)}) · ${format_currency(
					r.old_rate
				)} → ` +
				`<b style="color:var(--orange-600);">${format_currency(r.new_rate)}</b> (${esc(
					r.delta
				)})</li>`
		)
		.join("");

	field.$wrapper.html(`
		<div style="padding:12px 16px;border:1px solid var(--yellow-200);background:var(--yellow-50);border-radius:8px;">
			<b>⚠ ${__("On Submit: {0} Rate Master update(s) will be proposed", [rows.length])}</b>
			<ul style="margin:6px 0 0;padding-left:0;list-style:none;">${items}</ul>
			<div style="margin-top:8px;font-size:11px;color:var(--text-muted);font-style:italic;">
				${__(
					"Changes of more than {0}% from the Rate Master rate, up or down, are ticked by default at submit. Updating affects future estimates only.",
					[rm_threshold_pct]
				)}
			</div>
		</div>
	`);
}

// On a submitted PO: an "Update rate master" button for the rate-update roles that don't submit
// orders (PM, QS) or skipped the step at submit. The server offers the rows (none to users who
// may not update Rate Masters, so no button), read off the PO's items and their Rate Masters.
function add_update_rate_master_button(frm) {
	if (frm.doc.docstatus !== 1) return;
	frappe.call({
		method: "buildsuite_core.api.rate_master.get_po_rate_updates",
		args: { purchase_order: frm.doc.name },
		callback(r) {
			const res = r.message || {};
			if (!res.can_update || !(res.rows || []).length) return;
			if (res.threshold) rm_threshold_pct = flt(res.threshold);
			frm.add_custom_button(__("Update rate master"), () =>
				show_rate_master_dialog(frm, server_dialog_rows(res.rows))
			);
		},
	});
}

// get_po_rate_updates rows in the dialog's shape
function server_dialog_rows(rows) {
	return rows.map((r) => ({
		rm_code: r.rate_master,
		rm: r.rate_name || r.rate_master,
		items: (r.items || []).join(", "),
		old_rate: flt(r.current_rate),
		new_rate: flt(r.new_rate),
		delta:
			r.change_pct === null || r.change_pct === undefined
				? "—"
				: `${r.change_pct > 0 ? "+" : ""}${flt(r.change_pct).toFixed(1)}%`,
		__checked: r.selected ? 1 : 0,
	}));
}

function run_rate_update(frm, updates) {
	return frappe
		.call({
			method: "buildsuite_core.api.rate_master.update_rates_from_po",
			args: {
				purchase_order: frm.doc.name,
				updates,
			},
			freeze: true,
			freeze_message: __("Updating Rate Masters…"),
		})
		.then((r) => {
			const changed = (r && r.message) || [];
			if (changed.length) {
				frappe.show_alert({
					message: __("Updated {0} Rate Master(s).", [changed.length]),
					indicator: "green",
				});
			}
		});
}

// rows: given for a submitted PO (from the server); omitted at submit time (read off the form).
function show_rate_master_dialog(frm, rows) {
	const submitting = !rows;
	const d = new frappe.ui.Dialog({
		title: __("Update Rate Master rates?"),
		size: "large",
		fields: [
			{ fieldtype: "HTML", fieldname: "intro" },
			{
				fieldtype: "Table",
				fieldname: "rows",
				cannot_add_rows: 1,
				cannot_delete_rows: 1,
				in_place_edit: 1,
				fields: [
					{
						fieldname: "rm_code",
						fieldtype: "Data",
						label: __("RM Code"),
						hidden: 1,
					},
					{
						fieldname: "rm",
						fieldtype: "Data",
						label: __("Rate Master"),
						read_only: 1,
						in_list_view: 1,
					},
					{
						fieldname: "items",
						fieldtype: "Data",
						label: __("Items in PO"),
						read_only: 1,
						in_list_view: 1,
					},
					{
						fieldname: "old_rate",
						fieldtype: "Currency",
						label: __("Old rate"),
						read_only: 1,
						in_list_view: 1,
					},
					{
						fieldname: "new_rate",
						fieldtype: "Currency",
						label: __("New rate"),
						read_only: 1,
						in_list_view: 1,
					},
					{
						fieldname: "delta",
						fieldtype: "Data",
						label: "Δ",
						read_only: 1,
						in_list_view: 1,
					},
				],
			},
		],
		primary_action_label: __("Update rates"),
		primary_action() {
			const selected = d.fields_dict.rows.grid.get_selected_children();
			if (!selected.length) {
				frappe.msgprint(__("Tick at least one row to update."));
				return;
			}

			// checked rows, each carries a clean { rate_master, new_rate } for the server
			const updates = selected.map((r) => ({
				rate_master: r.rm_code,
				new_rate: flt(r.new_rate),
			}));

			d.hide();
			if (!submitting) {
				run_rate_update(frm, updates).then(() => frm.reload_doc());
				return;
			}
			frm.__rm_handled = true;

			// submit first — rates change only if the PO actually goes through,
			// and the submitted PO can be linked in the rate history.
			frm.save("Submit")
				.then(() => run_rate_update(frm, updates))
				.catch(() => {
					// submit failed → let the user retry the whole flow (dialog + update)
					frm.__rm_handled = false;
				});
		},
		secondary_action_label: __("Skip"),
		secondary_action() {
			// submit without touching any Rate Master
			d.hide();
			if (!submitting) return;
			frm.__rm_handled = true;
			frm.save("Submit").catch(() => {
				frm.__rm_handled = false;
			});
		},
	});

	d.fields_dict.intro.$wrapper.html(`
		<div style="padding:10px 12px;border:1px solid var(--border-color);background:var(--bg-light-gray);border-radius:6px;font-size:12px;">
			<b>${__("What this does")}</b>
			<ul style="margin:6px 0 0;padding-left:16px;">
				<li>${__("Updates the current Rate Master rate for each ticked row to the new value.")}</li>
				<li>${__("Records an audit row (old → new, source PO, user) in the rate history.")}</li>
				<li>${__("Affects future estimates only — existing BOQs keep their snapshot rates.")}</li>
				<li>${__("Rows changing by more than {0}% (up or down) are ticked; untick a row to skip it.", [
					rm_threshold_pct,
				])}</li>
			</ul>
		</div>
	`);

	d.fields_dict.rows.df.data = rows || dialog_rows(frm);

	d.fields_dict.rows.grid.refresh();

	d.show();
}
