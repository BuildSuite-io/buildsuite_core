// Purchase Taxes and Charges rows (ERPNext's child table on a Purchase Order): a live preview of
// what each row adds, as ERPNext's controller computes it on save.
//
// On Net Total: rate % of the net. Actual: a fixed amount. On Previous Row Amount / Total: rate %
// of the row named by row_id (its amount, or the running total after it). A "Deduct" row
// subtracts. A row in the "Valuation" category goes into the item cost, not the order total.

export const EDITABLE_CHARGE_TYPES = ["On Net Total", "Actual"];

export function blankTaxRow() {
	return { charge_type: "On Net Total", account_head: "", rate: 0, tax_amount: 0 };
}

export function computeTaxes(net, rows) {
	const out = [];
	let running = Number(net) || 0;
	for (const r of rows || []) {
		const rate = Number(r.rate) || 0;
		const prev = out[(Number(r.row_id) || out.length) - 1];
		let amount = 0;
		if (r.charge_type === "Actual") amount = Number(r.tax_amount) || 0;
		else if (r.charge_type === "On Previous Row Amount")
			amount = ((prev?.amount || 0) * rate) / 100;
		else if (r.charge_type === "On Previous Row Total")
			amount = ((prev?.total ?? running) * rate) / 100;
		else amount = ((Number(net) || 0) * rate) / 100;
		if (r.add_deduct_tax === "Deduct") amount = -amount;
		if (r.category !== "Valuation") running += amount;
		out.push({ ...r, amount, total: running });
	}
	const tax = out.reduce((a, r) => a + (r.category === "Valuation" ? 0 : r.amount), 0);
	return { rows: out, tax, grandTotal: (Number(net) || 0) + tax };
}

// The rows to send on save: only what ERPNext needs to recompute them.
export function taxPayload(rows) {
	return (rows || [])
		.filter((r) => r.account_head)
		.map((r) => ({
			charge_type: r.charge_type || "On Net Total",
			account_head: r.account_head,
			description: r.description || r.account_head,
			rate: Number(r.rate) || 0,
			tax_amount: Number(r.tax_amount) || 0,
			row_id: r.row_id || null,
			category: r.category || "Total",
			add_deduct_tax: r.add_deduct_tax || "Add",
		}));
}
