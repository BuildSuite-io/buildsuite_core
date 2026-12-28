// How a claim's quantities read on screen. The arithmetic of a claim is the server's
// (buildsuite_core/utils/client_claim.py); a Percent line is the same quantity shown as a share of
// its contract quantity.
import { fmtNumber } from "@/utils/format";

export const isPercent = (line) => line.valuation === "Percent" && Number(line.contract_qty) > 0;
const round = (n, places) => Number((Number(n) || 0).toFixed(places));

/** The figure for an input: a percent of the contract, or the quantity. */
export const toInput = (line, qty) =>
	isPercent(line) ? round((qty / line.contract_qty) * 100, 2) : round(qty, 6);
export const fromInput = (line, value) =>
	isPercent(line) ? (Number(value) / 100) * line.contract_qty : Number(value);
export const qtyText = (n) => fmtNumber(round(n, 3));
export const showQty = (line, qty) =>
	isPercent(line) ? `${fmtNumber(toInput(line, qty))}%` : qtyText(qty);

/** One row of a measurement sheet: a blank dimension counts as 1, a deduction is negative. */
export function sheetRowQty(row) {
	const part = (v) => (v === "" || v == null ? 1 : Number(v) || 0);
	const qty = ["nos", "length", "breadth", "depth"].reduce((a, k) => a * part(row[k]), 1);
	return round(row.is_deduction ? -qty : qty, 3);
}
export const sheetRowUsed = (row) =>
	["nos", "length", "breadth", "depth"].some((k) => row[k] !== "" && row[k] != null);
