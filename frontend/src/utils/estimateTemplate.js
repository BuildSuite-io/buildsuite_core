// How an estimate template is measured (prototype S533). The rules for what an import adds are the
// server's (buildsuite_core/utils/estimate_template.py); this file only labels the measure and
// gives the forms their starting values.
import { fmtNumber } from "@/utils/format";
import { __ } from "@/utils/translate";

export const MEASURE_FIELDS = ["measure_by", "repeat_unit", "base_size", "size_uom"];
export const SIZE_UOMS = ["sq ft", "m²", "sq yd", "rft", "m", "km", "acre"];
export const REPEAT_UNITS = ["Floor", "Flat", "Villa", "Block", "Room", "Bay", "Span"];

/** { by, unit, sized, size, uom } of a template record. */
export function templateMeasure(t) {
	const by = ["Size", "Unit"].includes(t?.measure_by) ? t.measure_by : "Fixed";
	const size = Number(t?.base_size) || 0;
	const sized = by !== "Fixed" && size > 0 && !!t.size_uom;
	return {
		by,
		unit: by === "Unit" ? t.repeat_unit || "Unit" : "",
		sized,
		size: sized ? size : 0,
		uom: sized ? t.size_uom : "",
	};
}

/** "By size · 4,000 sq ft", "Per floor · 8,000 sq ft", "Fixed package". */
export function templateMeasureLabel(t) {
	const m = templateMeasure(t);
	const size = m.sized ? ` · ${fmtNumber(m.size)} ${__(m.uom)}` : "";
	if (m.by === "Size") return __("By size") + size;
	if (m.by === "Unit") return __("Per {0}", [__(m.unit).toLowerCase()]) + size;
	return __("Fixed package");
}

/** Why a measure cannot be saved, or "". The server checks the same. */
export function templateMeasureIssue(form) {
	if (!["Size", "Unit"].includes(form.measure_by)) return "";
	const size = Number(form.base_size) || 0;
	if (form.measure_by === "Unit" && !form.repeat_unit?.trim())
		return __("Say what repeats, such as Floor.");
	if (size < 0) return __("The base size cannot be negative.");
	if (form.measure_by === "Size" && !size)
		return __("Give the base size the quantities are for.");
	if (size && !form.size_uom?.trim()) return __("Give the unit of the size, such as sq ft.");
	return "";
}

/** The measure's fields as they are saved. */
export function measurePayload(form) {
	return {
		measure_by: form.measure_by || "Fixed",
		repeat_unit: form.repeat_unit?.trim() || "",
		base_size: Number(form.base_size) || 0,
		size_uom: form.size_uom?.trim() || "",
	};
}

/** What the import window starts with for a template. */
export function defaultImportOptions(t) {
	const m = templateMeasure(t);
	return {
		name: "",
		...(m.sized && { size: m.size }),
		...(m.by === "Unit" && { unit_name: m.unit, from_no: 1, to_no: 1, mode: "separate" }),
	};
}
