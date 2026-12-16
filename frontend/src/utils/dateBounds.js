// Client-side mirror of the backend hierarchy date-boundary checks
// (buildsuite_core/utils/date_bounds.py). Gives instant feedback before a save;
// the server remains authoritative. Each function returns a clear error message
// string, or "" when the dates are valid. Blank boundaries are skipped.
import { __ } from "./translate";
import { dateLocale, LATN_DATE } from "./format";

function toDate(v) {
	if (!v) return null;
	const d = new Date(String(v).slice(0, 10) + "T00:00:00");
	return Number.isNaN(d.getTime()) ? null : d;
}

function fmt(v) {
	const d = toDate(v);
	if (!d) return "";
	return d.toLocaleDateString(dateLocale(), {
		...LATN_DATE,
		day: "2-digit",
		month: "short",
		year: "numeric",
	});
}

// End date may not precede start date on the same record.
export function endBeforeStartError(start, end) {
	const s = toDate(start);
	const e = toDate(end);
	if (s && e && e < s) {
		return __("End date ({0}) can't be earlier than the start date ({1}).", [
			fmt(end),
			fmt(start),
		]);
	}
	return "";
}

// Dates must sit within the parent's [start, end] window. `parentLabel` names the
// boundary in the message (e.g. "project" or "parent project").
export function outOfParentBoundsError(
	start,
	end,
	parentStart,
	parentEnd,
	parentLabel = "project"
) {
	// Callers pass an English noun ("project", "parent project", ...); translate it for the message.
	const label = __(parentLabel);
	const s = toDate(start);
	const e = toDate(end);
	const ps = toDate(parentStart);
	const pe = toDate(parentEnd);
	if (s && ps && s < ps) {
		return __("Start date ({0}) can't be before the {1} start date ({2}).", [
			fmt(start),
			label,
			fmt(parentStart),
		]);
	}
	if (e && pe && e > pe) {
		return __("End date ({0}) can't be after the {1} end date ({2}).", [
			fmt(end),
			label,
			fmt(parentEnd),
		]);
	}
	return "";
}

// One-shot check: end>=start, then within-parent. Returns the first error or "".
export function dateBoundsError({ start, end, parentStart, parentEnd, parentLabel } = {}) {
	return (
		endBeforeStartError(start, end) ||
		outOfParentBoundsError(start, end, parentStart, parentEnd, parentLabel)
	);
}
