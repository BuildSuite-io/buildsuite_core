// How a task's progress is measured (prototype S509/S514/S519; server: utils/progress_measure.py).
//
// By default it is a percentage. An Activity task can instead be measured in a quantity:
// `progress_uom` (m³, m…) and `progress_total_qty` (the whole task in that unit), set on the task
// only. Its progress entries then carry `progress_qty`, the quantity done so far, and their
// percentage is worked out from it on the server. Only the task's own pages show the quantity;
// every list, roll-up and report keeps reading the percentage.
import { LATN, numberLocale } from "@/utils/format";
import { __ } from "@/utils/translate";

/** { byQty, uom, total } of a task as the pages hold it ({ progressUom, progressTotalQty }). */
export function taskMeasure(task) {
	const uom = String(task?.progressUom || "").trim();
	const total = Number(task?.progressTotalQty) || 0;
	if (uom && total > 0) return { byQty: true, uom, total };
	return { byQty: false, uom: "%", total: 100 };
}

/** The percentage a quantity done stands for, as the server works it out (2 decimals; 100 only
 *  when the whole total is done). */
export function pctFromQty(qty, total) {
	const q = Number(qty) || 0;
	const t = Number(total) || 0;
	if (t <= 0 || q <= 0) return 0;
	if (q >= t) return 100;
	return Math.min(Math.max(Math.round((q / t) * 10000) / 100, 0.01), 99.99);
}

/** A quantity in the user's language, up to 3 decimals: 3,200 · 12.5 */
export function fmtQty(n) {
	return new Intl.NumberFormat(numberLocale(), { ...LATN, maximumFractionDigits: 3 }).format(
		Number(n) || 0
	);
}

/** "315 of 420 m³" */
export function qtyOfTotal(qty, measure) {
	return __("{0} of {1} {2}", [fmtQty(qty), fmtQty(measure.total), measure.uom]);
}

/** Where a task measured in a quantity stands: the most recorded on its entries, or the whole
 *  total once the task is at 100% (as the server's qty_done). */
export function qtyDone(task, entries) {
	const m = taskMeasure(task);
	if (!m.byQty) return null;
	if ((Number(task?.progress) || 0) >= 100) return m.total;
	return Math.max(0, ...(entries || []).map((e) => Number(e.progressQty) || 0));
}

/** True once an entry records progress above zero: the percentage or unit is then fixed. */
export function measureLocked(entries) {
	return (entries || []).some(
		(e) => (Number(e.progressPct) || 0) > 0 || (Number(e.progressQty) || 0) > 0
	);
}

// ---- The measure as the task forms edit it: { byQty, uom, total } ----------
export function measureDraftOf(task) {
	const m = taskMeasure(task);
	return m.byQty
		? { byQty: true, uom: m.uom, total: m.total }
		: { byQty: false, uom: "", total: "" };
}

/** What a draft writes on the Task. */
export function measureFields(draft) {
	return draft?.byQty
		? {
				progress_uom: String(draft.uom || "").trim() || null,
				progress_total_qty: Number(draft.total) || 0,
		  }
		: { progress_uom: null, progress_total_qty: 0 };
}

/** What is missing on a draft: { uom?, total? }, empty when it can be saved. */
export function measureDraftErrors(draft) {
	const e = {};
	if (!draft?.byQty) return e;
	if (!String(draft.uom || "").trim()) e.uom = __("Pick the unit");
	if (!(Number(draft.total) > 0)) e.total = __("Give the total quantity");
	return e;
}
