import { LATN } from "./format";
// Subcontractor manpower: the frontend half of the rules. Mirrors
// buildsuite_core/utils/subcon_manpower.py, which decides; this only previews.
//
// The daily count is EVIDENCE, never cost. On a Man-day work order it is the quantity (a
// Measurement Book is made from it); on any other order it only cross-checks the claimed quantity.

export const BILLING_BASES = ["Measured Quantity", "Man-day", "Lump Sum"];
export const DEFAULT_BILLING_BASIS = "Measured Quantity";
export const SHIFTS = ["Day", "Night"];
export const DEFAULT_FULL_DAY_HOURS = 8;

export const isManDayBasis = (wo) => (wo?.billing_basis || DEFAULT_BILLING_BASIS) === "Man-day";

const r2 = (n) => Math.round((Number(n) || 0) * 100) / 100;

/** One man-day per person on the shift, plus overtime hours turned into days at the full day. */
export function rowManDays(row, fullDay) {
	const full =
		Number(fullDay) > 0 && Number(fullDay) <= 24 ? Number(fullDay) : DEFAULT_FULL_DAY_HOURS;
	return r2((Number(row?.headcount) || 0) + (Number(row?.overtime_hours) || 0) / full);
}

export function blankRow(patch = {}) {
	return {
		trade: "",
		headcount: 0,
		overtime_hours: 0,
		billable: false,
		work_order_line: "",
		cost_code_type: "",
		cost_code_group: "",
		cost_code_item: "",
		cost_code_label: "",
		...patch,
	};
}

const lineCode = (l) => ({
	cost_code_type: l?.cost_code_type || "",
	cost_code_group: l?.cost_code_group || "",
	cost_code_item: l?.cost_code_item || "",
	cost_code_label: l?.cost_code_label || "",
});

/**
 * The rows a new entry starts with, from the work order. A Man-day order gets one billable row
 * per line (each line is a trade at a man-day rate). Any other order gets one info-only row under
 * the subcontractor's trade, coded to the first line.
 */
export function defaultRowsForWorkOrder(wo) {
	if (!wo) return [];
	if (isManDayBasis(wo)) {
		return (wo.lines || []).map((l) =>
			blankRow({
				trade: l.trade || l.scope || "",
				work_order_line: l.name,
				billable: true,
				...lineCode(l),
			})
		);
	}
	return [blankRow({ trade: wo.subcontractor_trade || "", ...lineCode((wo.lines || [])[0]) })];
}

export { lineCode };

/** CostCodePicker's value from a row's four stored fields, and back. */
export function costCodeFromRow(r) {
	if (!r?.cost_code_type) return null;
	return {
		type: r.cost_code_type.toLowerCase(),
		group_code: r.cost_code_group || "",
		item_code: r.cost_code_item || null,
		label: r.cost_code_label || "",
	};
}
export function costCodeToRow(cc) {
	if (!cc)
		return {
			cost_code_type: "",
			cost_code_group: "",
			cost_code_item: "",
			cost_code_label: "",
		};
	return {
		cost_code_type: cc.type === "item" ? "Item" : "Group",
		cost_code_group: cc.group_code || "",
		cost_code_item: cc.item_code || "",
		cost_code_label: cc.label || "",
	};
}

export const fmtQty = (n) =>
	r2(n).toLocaleString(undefined, { ...LATN, maximumFractionDigits: 2 });
