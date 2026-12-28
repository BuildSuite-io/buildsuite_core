// Small helpers for the project dashboard's screens. The figures and the rules are the server's
// (buildsuite_core/utils/site_diary.py); nothing is worked out again here.
import { __ } from "@/utils/translate";

const DAY = 86400000;
const at = (iso) => new Date(`${iso}T00:00:00`).getTime();
export const daysApart = (a, b) => Math.round((at(b) - at(a)) / DAY);

export function addDays(iso, n) {
	const d = new Date(`${iso}T00:00:00`);
	d.setDate(d.getDate() + n);
	const two = (v) => String(v).padStart(2, "0");
	return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

export function ago(iso, asOf) {
	const n = daysApart(iso, asOf);
	if (n <= 0) return __("today");
	return n === 1 ? __("yesterday") : __("{0} days ago", [n]);
}

export const countDays = (n) => (n === 1 ? __("1 day") : __("{0} days", [n]));

// The diary's filters. Photos have a tab of their own.
export const DIARY_FILTERS = [
	{ key: "", label: "Everything" },
	{ key: "progress", label: "Progress" },
	{ key: "labour", label: "Labour" },
	{ key: "purchases", label: "Purchases" },
	{ key: "used", label: "Material used" },
	{ key: "delays", label: "Delays" },
];

export const isBlocked = (day) => day.moves.some((m) => m.blocker);
export const isDelayed = (day) =>
	day.due.length > 0 ||
	day.finished.some((f) => f.days_late) ||
	day.stages.some((s) => s.kind === "end" && s.pct !== null && s.pct < 100);

/** A photo as AttachmentLightbox takes it: named by its task. */
export const asLightboxItem = (p) => ({ ...p, file_name: p.caption, creation: p.taken_on });
