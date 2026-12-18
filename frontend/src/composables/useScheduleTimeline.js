// The Gantt's geometry for ScheduleView: the layout constants, the date helpers, and the
// computed rows / bars / arrows / ticks built from the page's schedule state. Everything here
// is derived (no fetches, no writes); the page owns the state and the edits.
import { computed } from "vue";
import { __ } from "@/utils/translate";
import { LATN_DATE, dateLocale } from "@/utils/format";

// === Time scale =======================================================
const PX_PER_DAY = { day: 36, week: 12, month: 4, quarter: 2 };
const STRIDE_DAYS = { day: 1, week: 7, month: 30, quarter: 90 };

export const LEFT_PANE_WIDTH = 280;
export const ROW_HEIGHT = 52;
export const BAR_HEIGHT = 24;
export const SUMMARY_BAR_HEIGHT = 12;
export const SUMMARY_PAD_Y = (ROW_HEIGHT - SUMMARY_BAR_HEIGHT) / 2;
export const HEADER_HEIGHT = 70; // months 24 + sub-ticks 32 + project-boundary band 14
export const MIN_BODY_HEIGHT = 312;
export const DIAMOND_W = 18;
export const ROW_PAD_Y = (ROW_HEIGHT - BAR_HEIGHT) / 2;
export const SCROLLBAR_CLEARANCE = 16;

// === Date helpers (inline, view-side) =================================
export function parseISO(iso) {
	if (!iso) return null;
	return new Date(String(iso).slice(0, 10) + "T00:00:00");
}
export function msToISO(ms) {
	const d = new Date(ms);
	const y = d.getFullYear();
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}
export function addDays(iso, days) {
	if (!iso) return iso;
	const d = parseISO(iso);
	d.setDate(d.getDate() + Number(days || 0));
	return msToISO(d.getTime());
}
export function diffDays(a, b) {
	if (!a || !b) return 0;
	return Math.round((parseISO(b).getTime() - parseISO(a).getTime()) / 86400000);
}
export function fmtShort(iso) {
	if (!iso) return "";
	return parseISO(iso).toLocaleDateString(dateLocale(), {
		...LATN_DATE,
		day: "2-digit",
		month: "short",
	});
}

export const day = (d) => (d ? String(d).slice(0, 10) : null);

// === Type / status helpers ===========================================
function isOverdueTask(t) {
	if (!t || t.status === "Completed" || !t.endDate) return false;
	return t.endDate < msToISO(Date.now()); // local date (toISOString is UTC: a day off near midnight)
}
function isUndatedTask(t) {
	if (t.task_type === "Milestone") return !t.endDate;
	return !t.startDate || !t.endDate;
}

// === Summary roll-ups (computed) ======================================
function weightedProgress(members) {
	let totalDur = 0;
	let weightedSum = 0;
	let fallbackCount = 0;
	let fallbackSum = 0;
	for (const t of members) {
		const pct = Number(t.progress) || 0;
		fallbackCount++;
		fallbackSum += pct;
		if (t.task_type === "Milestone") continue;
		if (!t.startDate || !t.endDate) continue;
		const dur = diffDays(t.startDate, t.endDate) + 1;
		if (dur > 0) {
			totalDur += dur;
			weightedSum += pct * dur;
		}
	}
	if (totalDur > 0) return Math.round(weightedSum / totalDur);
	if (fallbackCount > 0) return Math.round(fallbackSum / fallbackCount);
	return 0;
}
function computeRollup(members, plannedStart = null, plannedEnd = null) {
	let computedStart = null;
	let computedFinish = null;
	for (const t of members) {
		if (t.task_type === "Milestone") continue;
		if (!t.startDate || !t.endDate) continue;
		if (!computedStart || t.startDate < computedStart) computedStart = t.startDate;
		if (!computedFinish || t.endDate > computedFinish) computedFinish = t.endDate;
	}
	for (const t of members) {
		if (t.task_type !== "Milestone" || !t.endDate) continue;
		if (!computedFinish || t.endDate > computedFinish) computedFinish = t.endDate;
	}
	const pct = weightedProgress(members);
	const slipDays =
		computedFinish && plannedEnd && computedFinish > plannedEnd
			? diffDays(plannedEnd, computedFinish)
			: 0;
	return {
		computedStart,
		computedFinish,
		pct,
		plannedStart,
		plannedEnd,
		slipDays,
		memberCount: members.length,
	};
}

export function useScheduleTimeline({
	selectedProject,
	allTasks,
	allDeps,
	wpData,
	stageData,
	projectMeta,
	search,
	groupBy,
	collapsedGroups,
	viewMode,
	draggedBar,
}) {
	const pxPerDay = computed(() => PX_PER_DAY[viewMode.value]);
	const strideDays = computed(() => STRIDE_DAYS[viewMode.value]);
	const strideWidth = computed(() => strideDays.value * pxPerDay.value);

	function xToISO(x) {
		if (!dateRange.value) return null;
		const days = Math.round(x / pxPerDay.value);
		return msToISO(dateRange.value.minMs + days * 86400000);
	}

	// === Data computeds ===================================================
	const allSorted = computed(() =>
		allTasks.value.slice().sort((a, b) => {
			const aDated = !!(a.startDate && a.endDate);
			const bDated = !!(b.startDate && b.endDate);
			if (aDated && !bDated) return -1;
			if (!aDated && bDated) return 1;
			if (aDated) {
				return (
					(a.startDate || "").localeCompare(b.startDate || "") ||
					(a.endDate || "").localeCompare(b.endDate || "")
				);
			}
			return (a.name || "").localeCompare(b.name || "");
		})
	);
	// Search filters the rows (client-side); the axis uses the unfiltered set so it doesn't shift.
	const tasks = computed(() => {
		const q = search.value.trim().toLowerCase();
		if (!q) return allSorted.value;
		return allSorted.value.filter(
			(t) => t.name.toLowerCase().includes(q) || t.id.toLowerCase().includes(q)
		);
	});

	const dateRange = computed(() => {
		if (!allSorted.value.length) return null;
		const dated = allSorted.value.filter((t) => t.startDate && t.endDate);
		if (!dated.length) {
			const now = Date.now();
			const minD = new Date(now - 30 * 86400000);
			minD.setDate(1);
			const maxD = new Date(now + 90 * 86400000);
			maxD.setMonth(maxD.getMonth() + 1);
			maxD.setDate(0);
			return { minMs: minD.getTime(), maxMs: maxD.getTime() };
		}
		let minMs = Infinity;
		let maxMs = -Infinity;
		for (const t of dated) {
			const s = parseISO(t.startDate).getTime();
			const e = parseISO(t.endDate).getTime();
			if (s < minMs) minMs = s;
			if (e > maxMs) maxMs = e;
		}
		const minD = new Date(minMs - 86400000 * 7);
		minD.setDate(1);
		const maxD = new Date(maxMs + 86400000 * 14);
		maxD.setMonth(maxD.getMonth() + 1);
		maxD.setDate(0);
		return { minMs: minD.getTime(), maxMs: maxD.getTime() };
	});

	function dateToX(iso) {
		if (!iso || !dateRange.value) return 0;
		const ms = parseISO(iso).getTime();
		return ((ms - dateRange.value.minMs) / 86400000) * pxPerDay.value;
	}
	const timelineWidth = computed(() => {
		if (!dateRange.value) return 1000;
		const days = (dateRange.value.maxMs - dateRange.value.minMs) / 86400000;
		return Math.max(800, days * pxPerDay.value);
	});
	const timelineHeight = computed(() => Math.max(layoutRows.value.length, 1) * ROW_HEIGHT);
	const effectiveBodyHeight = computed(
		() => Math.max(timelineHeight.value, MIN_BODY_HEIGHT) + SCROLLBAR_CLEARANCE
	);
	const todayX = computed(() => dateToX(msToISO(Date.now()))); // local date, as isOverdueTask

	// S164 — project boundary band: dashed markers at project start/end + a soft
	// in-bounds tint + a header pill. Hidden when the project lacks either date.
	const projectBand = computed(() => {
		const p = projectMeta.value;
		if (!p || !p.startDate || !p.endDate) return null;
		const startX = dateToX(p.startDate);
		const endX = dateToX(p.endDate);
		if (endX < startX) return null;
		return { startX, endX, startISO: p.startDate, endISO: p.endDate, name: p.name };
	});

	const wpNameMap = computed(() => {
		const m = {};
		for (const w of wpData.value) m[w.name] = w.work_package_name || w.name;
		return m;
	});

	// groupedRows — flat sequence of group headers + task rows (search-filtered tasks).
	const groupedRows = computed(() => {
		if (!selectedProject.value) return [];
		const rows = [];
		const all = tasks.value;
		if (groupBy.value === "none") {
			for (const t of all) rows.push({ kind: "task", task: t, groupKey: null });
			return rows;
		}
		if (groupBy.value === "stage") {
			// Schedule structure: membership + planned baseline → "+Nd LATE" slip badge.
			const seen = new Set();
			for (const stage of stageData.value) {
				const memberIds = stage.tasks || [];
				const members = all.filter((t) => memberIds.includes(t.id));
				members.forEach((t) => seen.add(t.id));
				const ru = computeRollup(
					members,
					day(stage.planned_start),
					day(stage.planned_end)
				);
				const collapsed = collapsedGroups.value.has(stage.name);
				rows.push({
					kind: "group",
					key: stage.name,
					axis: "stage",
					name: stage.stage_name || stage.name,
					members,
					collapsed,
					...ru,
				});
				if (!collapsed)
					for (const t of members)
						rows.push({ kind: "task", task: t, groupKey: stage.name });
			}
			const unstaged = all.filter((t) => !seen.has(t.id));
			if (unstaged.length) {
				const ru = computeRollup(unstaged);
				const collapsed = collapsedGroups.value.has("__unstaged__");
				rows.push({
					kind: "group",
					key: "__unstaged__",
					axis: "stage",
					name: __("Not in a stage"),
					members: unstaged,
					collapsed,
					...ru,
				});
				if (!collapsed)
					for (const t of unstaged)
						rows.push({ kind: "task", task: t, groupKey: "__unstaged__" });
			}
			return rows;
		}
		// By Work Package (cost/control axis — no baseline).
		const wpIds = [];
		for (const t of all)
			if (t.workPackageId && !wpIds.includes(t.workPackageId)) wpIds.push(t.workPackageId);
		for (const wpId of wpIds) {
			const members = all.filter((t) => t.workPackageId === wpId);
			const ru = computeRollup(members);
			const collapsed = collapsedGroups.value.has(wpId);
			rows.push({
				kind: "group",
				key: wpId,
				axis: "wp",
				name: wpNameMap.value[wpId] || wpId,
				members,
				collapsed,
				...ru,
			});
			if (!collapsed)
				for (const t of members) rows.push({ kind: "task", task: t, groupKey: wpId });
		}
		const noWP = all.filter((t) => !t.workPackageId);
		if (noWP.length) {
			const ru = computeRollup(noWP);
			const collapsed = collapsedGroups.value.has("__nowp__");
			rows.push({
				kind: "group",
				key: "__nowp__",
				axis: "wp",
				name: __("Direct project tasks"),
				members: noWP,
				collapsed,
				...ru,
			});
			if (!collapsed)
				for (const t of noWP) rows.push({ kind: "task", task: t, groupKey: "__nowp__" });
		}
		return rows;
	});
	const layoutRows = computed(() =>
		groupedRows.value.map((r, i) => ({ ...r, rowIndex: i, rowY: i * ROW_HEIGHT }))
	);

	const summaryBars = computed(() => {
		const out = [];
		for (const r of layoutRows.value) {
			if (r.kind !== "group") continue;
			if (!r.computedStart || !r.computedFinish) {
				out.push({ group: r, rowY: r.rowY, hasBar: false });
				continue;
			}
			const barStart =
				r.axis === "stage" && r.plannedStart ? r.plannedStart : r.computedStart;
			const x = dateToX(barStart);
			const width = Math.max(4, dateToX(r.computedFinish) - x);
			const plannedTickX = r.axis === "stage" && r.plannedEnd ? dateToX(r.plannedEnd) : null;
			let lateStartX = null;
			let lateWidth = 0;
			if (r.slipDays > 0 && r.plannedEnd) {
				lateStartX = dateToX(r.plannedEnd);
				lateWidth = Math.max(2, dateToX(r.computedFinish) - lateStartX);
			}
			const fillPx = (width * Math.min(100, r.pct)) / 100;
			out.push({
				group: r,
				rowY: r.rowY,
				x,
				width,
				fillPx,
				plannedTickX,
				lateStartX,
				lateWidth,
				hasBar: true,
			});
		}
		return out;
	});

	// === Bars =============================================================
	const bars = computed(() => {
		const out = [];
		for (const r of layoutRows.value) {
			if (r.kind !== "task") continue;
			const t = r.task;
			const isMilestone = t.task_type === "Milestone";
			const isInspection = t.task_type === "Inspection";
			const undated = isUndatedTask(t);
			let bx, bw;
			if (undated) {
				bx = 0;
				bw = 0;
			} else if (isMilestone) {
				bx = dateToX(t.endDate);
				bw = 0;
			} else {
				bx = dateToX(t.startDate);
				bw = Math.max(2, dateToX(t.endDate) - bx);
			}
			if (!undated && draggedBar.value && draggedBar.value.taskId === t.id) {
				const dx = draggedBar.value.deltaDays * pxPerDay.value;
				if (draggedBar.value.mode === "move") {
					bx += dx;
				} else if (!isMilestone && draggedBar.value.mode === "resize-start") {
					const right = bx + bw;
					bx = Math.min(bx + dx, right - 2);
					bw = right - bx;
				} else if (!isMilestone && draggedBar.value.mode === "resize-end") {
					bw = Math.max(2, bw + dx);
				}
			}
			out.push({
				task: t,
				x: bx,
				y: r.rowY + ROW_PAD_Y,
				width: bw,
				rowY: r.rowY,
				undated,
				isMilestone,
				isInspection,
				isOverdue: isOverdueTask(t),
			});
		}
		return out;
	});
	const barById = computed(() => {
		const m = new Map();
		for (const b of bars.value) m.set(b.task.id, b);
		return m;
	});

	// === Dependencies + arrows ============================================
	const dependencies = computed(() => {
		const visibleIds = new Set(tasks.value.map((t) => t.id));
		return allDeps.value.filter(
			(d) => visibleIds.has(d.predecessor) && visibleIds.has(d.successor)
		);
	});
	function arrowPath(fromX, fromY, toX, toY, type) {
		const stub = 12;
		if (type === "FS") {
			const midX = Math.max(fromX + stub, toX - stub);
			return `M ${fromX} ${fromY} L ${midX} ${fromY} L ${midX} ${toY} L ${toX} ${toY}`;
		}
		if (type === "SS") {
			const midX = Math.min(fromX, toX) - stub;
			return `M ${fromX} ${fromY} L ${midX} ${fromY} L ${midX} ${toY} L ${toX} ${toY}`;
		}
		const midX = Math.max(fromX, toX) + stub;
		return `M ${fromX} ${fromY} L ${midX} ${fromY} L ${midX} ${toY} L ${toX} ${toY}`;
	}
	const arrows = computed(() => {
		const out = [];
		for (const dep of dependencies.value) {
			const fromBar = barById.value.get(dep.predecessor);
			const toBar = barById.value.get(dep.successor);
			if (!fromBar || !toBar || fromBar.undated || toBar.undated) continue;
			let fromX, toX;
			if (dep.dependency_type === "FS") {
				fromX = fromBar.x + fromBar.width;
				toX = toBar.x;
			} else if (dep.dependency_type === "SS") {
				fromX = fromBar.x;
				toX = toBar.x;
			} else {
				fromX = fromBar.x + fromBar.width;
				toX = toBar.x + toBar.width;
			}
			const fromY = fromBar.y + BAR_HEIGHT / 2;
			const toY = toBar.y + BAR_HEIGHT / 2;
			out.push({
				dep,
				path: arrowPath(fromX, fromY, toX, toY, dep.dependency_type),
				isViolated: !!toBar.task.schedule_conflict,
			});
		}
		return out;
	});

	// === Header ticks =====================================================
	const monthTicks = computed(() => {
		if (!dateRange.value) return [];
		const out = [];
		const cursor = new Date(dateRange.value.minMs);
		cursor.setDate(1);
		while (cursor.getTime() < dateRange.value.maxMs) {
			out.push({
				label: cursor.toLocaleDateString(dateLocale(), {
					...LATN_DATE,
					month: "short",
					year: "2-digit",
				}),
				x: dateToX(msToISO(cursor.getTime())),
			});
			cursor.setMonth(cursor.getMonth() + 1);
		}
		return out;
	});
	function weekOf(d) {
		const start = new Date(d.getFullYear(), 0, 1);
		const days = Math.floor((d - start) / 86400000);
		return Math.ceil((days + start.getDay() + 1) / 7);
	}
	const subTicks = computed(() => {
		if (!dateRange.value) return [];
		const out = [];
		const cursor = new Date(dateRange.value.minMs);
		const stride = viewMode.value === "day" ? 1 : 7;
		while (cursor.getTime() < dateRange.value.maxMs) {
			let label = "";
			if (viewMode.value === "day") label = String(cursor.getDate());
			else if (viewMode.value === "week") label = `W${weekOf(cursor)}`;
			else if (viewMode.value === "month")
				label = cursor.toLocaleDateString(dateLocale(), { ...LATN_DATE, month: "short" });
			else label = `Q${Math.floor(cursor.getMonth() / 3) + 1}`;
			out.push({ label, x: dateToX(msToISO(cursor.getTime())) });
			// Month and quarter ticks step by calendar month from the range start (always the 1st):
			// a 30 / 90-day stride drifts off the month starts, so a month was labelled twice or
			// skipped (and a quarter repeated).
			if (viewMode.value === "month") cursor.setMonth(cursor.getMonth() + 1);
			else if (viewMode.value === "quarter")
				cursor.setMonth(cursor.getMonth() - (cursor.getMonth() % 3) + 3);
			else cursor.setDate(cursor.getDate() + stride);
		}
		return out;
	});

	return {
		pxPerDay,
		strideDays,
		strideWidth,
		xToISO,
		tasks,
		dateRange,
		timelineWidth,
		timelineHeight,
		effectiveBodyHeight,
		todayX,
		projectBand,
		groupedRows,
		layoutRows,
		summaryBars,
		bars,
		barById,
		arrows,
		monthTicks,
		subTicks,
	};
}
