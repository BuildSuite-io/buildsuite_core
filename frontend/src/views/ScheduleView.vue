<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import TaskFormModal from "@/components/TaskFormModal.vue";
import ScheduleToolbar from "@/components/schedule/ScheduleToolbar.vue";
import ScheduleRevisionsMenu from "@/components/schedule/ScheduleRevisionsMenu.vue";
import ScheduleTaskList from "@/components/schedule/ScheduleTaskList.vue";
import ScheduleTimeline from "@/components/schedule/ScheduleTimeline.vue";
import ScheduleDependencyPopover from "@/components/schedule/ScheduleDependencyPopover.vue";
import ScheduleCascadeModal from "@/components/schedule/ScheduleCascadeModal.vue";
import ScheduleLegend from "@/components/schedule/ScheduleLegend.vue";
import { createDataAdapter } from "@/data/adapters";
import { usePermissions } from "@/composables/usePermissions";
import {
	getProjectSchedule,
	addTaskPredecessor,
	removeTaskPredecessor,
	rescheduleDownstream,
} from "@/utils/scheduleApi";
import { dateBoundsError } from "@/utils/dateBounds";
import { parseFrappeError } from "@/utils/frappeError";
import { computeAllConflicts, hasCycle, computeCascade } from "@/composables/useScheduleEngine";
import {
	useScheduleTimeline,
	HEADER_HEIGHT,
	ROW_HEIGHT,
	BAR_HEIGHT,
	addDays,
	diffDays,
	day,
} from "@/composables/useScheduleTimeline";
import { useScheduleSnapshots } from "@/composables/useScheduleSnapshots";
import { useConfirm } from "@/composables/useConfirm";
import { __ } from "@/utils/translate";
const adapter = createDataAdapter();
const { canCreate, canEditRecord } = usePermissions();
const route = useRoute();
const router = useRouter();

// === State ============================================================
const selectedProject = ref(route.query.project || "");
const viewMode = ref("week"); // day | week | month | quarter (zoom)
const groupBy = ref("none"); // none | stage | wp
const collapsedGroups = ref(new Set());
const search = ref("");
const allTasks = ref([]); // view-model: {id,name,task_type,status,startDate,endDate,progress,workPackageId,owner,schedule_conflict,conflict_reason}
const allDeps = ref([]); // {id,predecessor,successor,dependency_type,lag}
const wpData = ref([]); // {name, work_package_name} — By-WP group labels
const stageData = ref([]); // {name, stage_name, planned_start, planned_end, tasks[]} — By-Stage grouping
const projectMeta = ref(null); // {name, startDate, endDate} — project boundary band (S164)
const loading = ref(false);
const errorMsg = ref("");
let errorTimer = null;

const confirmDialog = useConfirm();

// === Schedule snapshots: undo (auto) + revisions (named) ==============
const {
	revisions,
	newRevisionLabel,
	snapBusy,
	undoCount,
	refreshSnapshots,
	onUndo,
	onSaveRevision,
	onRestoreRevision,
	onDeleteRevision,
} = useScheduleSnapshots({ selectedProject, loadSchedule, flashError, confirmDialog });

const newTaskOpen = ref(false);
const draggedDep = ref(null);
const popoverDep = ref(null);
const draggedBar = ref(null);
const previewState = ref(null);
const undatedHover = ref(null);

const timelinePane = ref(null); // ScheduleTimeline; exposes its scroll container
const timelineRef = computed(() => timelinePane.value?.timelineRef || null);
const containerRef = ref(null);

// === Time scale, rows, bars, arrows, ticks (useScheduleTimeline) ====
const {
	pxPerDay,
	strideDays,
	strideWidth,
	xToISO,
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
} = useScheduleTimeline({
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
});

const isDarkMode = computed(
	() => typeof document !== "undefined" && document.documentElement.classList.contains("dark")
);
const diamondBaseFill = computed(() => (isDarkMode.value ? "#F1F5F9" : "#0F172A"));
const diamondBaseStroke = computed(() => (isDarkMode.value ? "#94A3B8" : "#0F172A"));
const diamondTextClass = computed(() => (isDarkMode.value ? "text-ink-100" : "text-ink-900"));

// === Data load ========================================================

function mapTask(t) {
	return {
		id: t.name,
		name: t.subject || t.name,
		task_type: t.task_type || "Activity",
		status: t.task_status || "Yet To Start",
		startDate: day(t.exp_start_date) || "",
		endDate: day(t.exp_end_date) || "",
		progress: Number(t.progress) || 0,
		workPackageId: t.work_package || null,
		owner: t.owner || null,
		schedule_conflict: false,
		conflict_reason: "",
	};
}
function buildDeps(list) {
	const out = [];
	for (const t of list) {
		for (const p of t.predecessors || []) {
			out.push({
				id: `${t.name}<-${p.task}`,
				predecessor: p.task,
				successor: t.name,
				dependency_type: p.dependency_type || "FS",
				lag: p.lag_days || 0,
			});
		}
	}
	return out;
}
// Each load takes a number; a response that comes back after a newer load started (the project
// was switched while it was in flight) is dropped, so it can't overwrite the newer schedule.
let loadSeq = 0;
async function loadSchedule() {
	const seq = ++loadSeq;
	if (!selectedProject.value) {
		allTasks.value = [];
		allDeps.value = [];
		wpData.value = [];
		stageData.value = [];
		projectMeta.value = null;
		loading.value = false;
		refreshSnapshots();
		return;
	}
	loading.value = true;
	try {
		const res = await getProjectSchedule(selectedProject.value);
		if (seq !== loadSeq) return;
		const list = res?.tasks || [];
		allTasks.value = list.map(mapTask);
		allDeps.value = buildDeps(list);
		wpData.value = res?.work_packages || [];
		stageData.value = res?.stages || [];
		projectMeta.value = {
			name: res?.project_name || selectedProject.value,
			startDate: day(res?.project_start),
			endDate: day(res?.project_end),
		};
		recomputeLocalConflicts();
	} catch (err) {
		if (seq !== loadSeq) return;
		flashError(parseFrappeError(err).summary || __("Failed to load the schedule."));
		allTasks.value = [];
		allDeps.value = [];
		wpData.value = [];
		stageData.value = [];
		projectMeta.value = null;
	} finally {
		if (seq === loadSeq) {
			loading.value = false;
			nextTick(jumpToToday);
			refreshSnapshots();
		}
	}
}
// Keep the selected project in the URL (?project=) so the schedule is bookmarkable
// and the browser back button restores the last project after visiting a task.
watch(selectedProject, (val) => {
	if ((route.query.project || "") !== (val || "")) {
		router.push({ query: { ...route.query, project: val || undefined } });
	}
});
watch(
	() => route.query.project,
	(val) => {
		if ((val || "") !== (selectedProject.value || "")) selectedProject.value = val || "";
	}
);
watch(selectedProject, loadSchedule, { immediate: true });

// === Permissions ======================================================
const canEditAny = computed(() => allTasks.value.some((t) => canEditRecord("task", t)));
function canEditTask(task) {
	return canEditRecord("task", task);
}
const canCreateHere = computed(() => !!selectedProject.value && canCreate("task"));

// === Grouping controls ================================================
function toggleGroup(key) {
	const next = new Set(collapsedGroups.value);
	if (next.has(key)) next.delete(key);
	else next.add(key);
	collapsedGroups.value = next;
}
function expandAllGroups() {
	collapsedGroups.value = new Set();
}
function collapseAllGroups() {
	const keys = new Set();
	for (const r of groupedRows.value) if (r.kind === "group") keys.add(r.key);
	collapsedGroups.value = keys;
}

// === Inline date inputs ===============================================
// Manual date edit from the task list — persists this task's own dates only
// (no downstream cascade in this read-only-first increment).
async function onScheduleInput(task, field, evt) {
	if (!canEditTask(task)) return;
	const newDate = evt.target?.value || "";
	const isMs = task.task_type === "Milestone";
	const newStart = isMs ? null : field === "startDate" ? newDate : task.startDate;
	const newEnd = field === "endDate" ? newDate : task.endDate;
	const boundsErr = dateBoundsError({
		start: newStart,
		end: newEnd,
		parentStart: projectMeta.value?.startDate,
		parentEnd: projectMeta.value?.endDate,
		parentLabel: "project",
	});
	if (boundsErr) {
		flashError(boundsErr);
		allTasks.value = [...allTasks.value]; // re-render to reset the rejected input
		return;
	}
	await commitDates(task, newStart, newEnd, {
		startDate: task.startDate,
		endDate: task.endDate,
	});
}

// === Zoom (Ctrl+wheel) + Today ========================================
function onTimelineWheel(e) {
	if (!(e.ctrlKey || e.metaKey)) return;
	e.preventDefault();
	const order = ["quarter", "month", "week", "day"];
	const i = order.indexOf(viewMode.value);
	if (e.deltaY < 0 && i < order.length - 1) viewMode.value = order[i + 1];
	else if (e.deltaY > 0 && i > 0) viewMode.value = order[i - 1];
}
function jumpToToday() {
	if (!timelineRef.value) return;
	timelineRef.value.scrollLeft = Math.max(0, todayX.value - timelineRef.value.clientWidth / 2);
}

// === Misc =============================================================
function flashError(msg) {
	if (!msg) return;
	errorMsg.value = msg;
	if (errorTimer) clearTimeout(errorTimer);
	errorTimer = setTimeout(() => (errorMsg.value = ""), 4000);
}
function onTaskCreated() {
	loadSchedule();
}
// === Bar drag (move / resize) =========================================
function onBarMouseDown(task, e, mode) {
	if (e.button !== 0) return;
	if (e.target.dataset?.linkArrow) return;
	if (!canEditTask(task) && mode !== "move") return;
	e.preventDefault();
	e.stopPropagation();
	draggedBar.value = {
		taskId: task.id,
		mode,
		startClientX: e.clientX,
		originalStart: task.startDate,
		originalEnd: task.endDate,
		deltaDays: 0,
		canEdit: canEditTask(task),
	};
	window.addEventListener("mousemove", onBarMouseMove);
	window.addEventListener("mouseup", onBarMouseUp);
}
function onBarMouseMove(e) {
	if (!draggedBar.value) return;
	draggedBar.value.deltaDays = Math.round(
		(e.clientX - draggedBar.value.startClientX) / pxPerDay.value
	);
}
function onBarMouseUp() {
	window.removeEventListener("mousemove", onBarMouseMove);
	window.removeEventListener("mouseup", onBarMouseUp);
	const drag = draggedBar.value;
	draggedBar.value = null;
	if (!drag || drag.deltaDays === 0 || !drag.canEdit) return;
	applyBarDrop(drag);
}
async function applyBarDrop(drag) {
	const task = allTasks.value.find((t) => t.id === drag.taskId);
	if (!task) return;
	const isMs = task.task_type === "Milestone";
	let newStart = drag.originalStart;
	let newEnd = drag.originalEnd;
	if (drag.mode === "move") {
		if (isMs) {
			newStart = "";
			newEnd = addDays(drag.originalEnd, drag.deltaDays);
		} else {
			newStart = addDays(drag.originalStart, drag.deltaDays);
			newEnd = addDays(drag.originalEnd, drag.deltaDays);
		}
	} else if (drag.mode === "resize-start") {
		if (isMs) return;
		newStart = addDays(drag.originalStart, drag.deltaDays);
		if (diffDays(newStart, drag.originalEnd) < 0) newStart = drag.originalEnd;
	} else if (drag.mode === "resize-end") {
		if (isMs) return;
		newEnd = addDays(drag.originalEnd, drag.deltaDays);
		if (diffDays(drag.originalStart, newEnd) < 0) newEnd = drag.originalStart;
	}
	await commitDates(task, newStart, newEnd, {
		startDate: drag.originalStart,
		endDate: drag.originalEnd,
	});
}

// Optimistically move the task (instant), preview the cascade (client), persist the
// root (server flags downstream), then open the cascade modal if anything shifts.
async function commitDates(task, newStart, newEnd, before) {
	const isMs = task.task_type === "Milestone";
	task.startDate = isMs ? "" : newStart;
	task.endDate = newEnd;
	recomputeLocalConflicts();
	const { byId, edges } = engineInputs();
	const moves = computeCascade(task.id, byId, edges, { start: newStart, end: newEnd });
	try {
		await adapter.update("Task", task.id, {
			exp_start_date: isMs ? null : newStart || null,
			exp_end_date: newEnd || null,
		});
	} catch (err) {
		// Revert the optimistic change to this one task; no full reload.
		task.startDate = before?.startDate ?? task.startDate;
		task.endDate = before?.endDate ?? task.endDate;
		recomputeLocalConflicts();
		flashError(parseFrappeError(err).summary || __("Could not reschedule."));
		return;
	}
	// A single-task move is already reflected locally (the client conflict engine
	// mirrors the server) — no reload. Only a downstream cascade reloads, and only
	// after the user confirms it.
	if (moves && moves.length > 0) {
		previewState.value = {
			rootTaskId: task.id,
			rootAfter: { startDate: newStart, endDate: newEnd },
			moves,
		};
	}
}

// === Cascade modal ====================================================
async function confirmCascade() {
	if (!previewState.value) return;
	const ps = previewState.value;
	previewState.value = null;
	try {
		await rescheduleDownstream(
			ps.rootTaskId,
			ps.rootAfter.startDate || null,
			ps.rootAfter.endDate || null,
			0
		);
	} catch (err) {
		flashError(parseFrappeError(err).summary || __("Cascade failed."));
	}
	await loadSchedule();
}
async function cancelCascade() {
	previewState.value = null;
	await loadSchedule();
}

// === Undated row hover-to-place =======================================
function onUndatedRowMouseMove(task, e) {
	if (!canEditTask(task) || !dateRange.value) return;
	const rect = timelineRef.value?.getBoundingClientRect();
	if (!rect) return;
	const innerX = e.clientX - rect.left + (timelineRef.value?.scrollLeft || 0);
	const blockIdx = Math.max(0, Math.floor(innerX / strideWidth.value));
	const ghostX = blockIdx * strideWidth.value;
	undatedHover.value = { taskId: task.id, ghostX, ghostStartISO: xToISO(ghostX) };
}
function onUndatedRowMouseLeave() {
	undatedHover.value = null;
}
async function onUndatedRowClick(task) {
	if (!undatedHover.value || undatedHover.value.taskId !== task.id || !canEditTask(task)) return;
	const start = undatedHover.value.ghostStartISO;
	const end = addDays(start, strideDays.value);
	undatedHover.value = null;
	await commitDates(task, start, end, { startDate: task.startDate, endDate: task.endDate });
}

// === Conflict engine (client mirror; server stores the authoritative flags) ===
function engineInputs() {
	const byId = {};
	for (const t of allTasks.value) {
		byId[t.id] = {
			name: t.id,
			type: t.task_type,
			start: t.startDate || null,
			end: t.endDate || null,
			status: t.status,
		};
	}
	const edges = allDeps.value.map((d) => ({
		predecessor: d.predecessor,
		successor: d.successor,
		type: d.dependency_type,
		lag: d.lag,
	}));
	return { byId, edges };
}
function recomputeLocalConflicts() {
	const { byId, edges } = engineInputs();
	const c = computeAllConflicts(byId, edges);
	for (const t of allTasks.value) {
		const r = c[t.id];
		t.schedule_conflict = !!r?.conflict;
		t.conflict_reason = r?.reason || "";
	}
	allTasks.value = [...allTasks.value];
}

// === Dependency creation drag (drag the handle from one bar onto another) ===
function onArrowHandleMouseDown(task, e) {
	if (!canEditTask(task) || e.button !== 0) return;
	e.preventDefault();
	e.stopPropagation();
	draggedDep.value = {
		fromTaskId: task.id,
		mouseX: e.clientX,
		mouseY: e.clientY,
		hoverTargetId: null,
	};
	window.addEventListener("mousemove", onDepDragMove);
	window.addEventListener("mouseup", onDepDragUp);
}
function hitTestTaskAt(clientX, clientY) {
	let node = document.elementFromPoint(clientX, clientY);
	while (node && !node.dataset?.barTaskId) node = node.parentElement;
	if (node?.dataset?.barTaskId) return node.dataset.barTaskId;
	const rect = timelineRef.value?.getBoundingClientRect();
	if (!rect) return null;
	const innerY = clientY - rect.top - HEADER_HEIGHT;
	if (innerY < 0) return null;
	const row = layoutRows.value[Math.floor(innerY / ROW_HEIGHT)];
	return row && row.kind === "task" ? row.task.id : null;
}
function onDepDragMove(e) {
	if (!draggedDep.value) return;
	draggedDep.value.mouseX = e.clientX;
	draggedDep.value.mouseY = e.clientY;
	draggedDep.value.hoverTargetId = hitTestTaskAt(e.clientX, e.clientY);
}
async function onDepDragUp(e) {
	window.removeEventListener("mousemove", onDepDragMove);
	window.removeEventListener("mouseup", onDepDragUp);
	const drag = draggedDep.value;
	draggedDep.value = null;
	if (!drag) return;
	const targetId = hitTestTaskAt(e.clientX, e.clientY) || drag.hoverTargetId;
	if (!targetId || targetId === drag.fromTaskId) return;
	const { edges } = engineInputs();
	if (hasCycle(drag.fromTaskId, targetId, edges)) {
		flashError(__("Creating this dependency would close a cycle."));
		return;
	}
	// Optimistic: draw the edge + reflag conflicts immediately, persist in background.
	const edge = {
		id: `${targetId}<-${drag.fromTaskId}`,
		predecessor: drag.fromTaskId,
		successor: targetId,
		dependency_type: "FS",
		lag: 0,
	};
	if (allDeps.value.some((d) => d.id === edge.id)) return;
	allDeps.value = [...allDeps.value, edge];
	recomputeLocalConflicts();
	try {
		await addTaskPredecessor(targetId, drag.fromTaskId, "FS", 0);
	} catch (err) {
		allDeps.value = allDeps.value.filter((d) => d.id !== edge.id);
		recomputeLocalConflicts();
		flashError(parseFrappeError(err).summary || __("Could not create dependency."));
	}
}
const depGhost = computed(() => {
	if (!draggedDep.value) return null;
	const fromBar = barById.value.get(draggedDep.value.fromTaskId);
	if (!fromBar) return null;
	const rect = timelineRef.value?.getBoundingClientRect();
	const scrollLeft = timelineRef.value?.scrollLeft || 0;
	const innerX = rect ? draggedDep.value.mouseX - rect.left + scrollLeft : 0;
	const innerY = rect ? draggedDep.value.mouseY - rect.top - HEADER_HEIGHT : 0;
	return {
		x1: fromBar.x + fromBar.width,
		y1: fromBar.y + BAR_HEIGHT / 2,
		x2: innerX,
		y2: innerY,
	};
});

// === Dependency popover (click an arrow to edit type / lag / delete) ===
const POPOVER_W = 256;
const POPOVER_H = 280;
function onArrowClick(arrow, e) {
	e.stopPropagation();
	let x = Math.min(e.clientX, window.innerWidth - POPOVER_W - 12);
	let y = e.clientY + 12;
	if (y + POPOVER_H > window.innerHeight - 12) y = Math.max(12, e.clientY - POPOVER_H - 12);
	popoverDep.value = { dep: { ...arrow.dep }, x, y };
}
async function applyPopover(edited) {
	if (!popoverDep.value) return;
	const d = edited;
	popoverDep.value = null;
	const idx = allDeps.value.findIndex((x) => x.id === d.id);
	const prev = idx >= 0 ? { ...allDeps.value[idx] } : null;
	if (idx >= 0) {
		allDeps.value[idx] = {
			...allDeps.value[idx],
			dependency_type: d.dependency_type,
			lag: Number(d.lag) || 0,
		};
		allDeps.value = [...allDeps.value];
		recomputeLocalConflicts();
	}
	try {
		await addTaskPredecessor(
			d.successor,
			d.predecessor,
			d.dependency_type,
			Number(d.lag) || 0
		);
	} catch (err) {
		if (prev && idx >= 0) {
			allDeps.value[idx] = prev;
			allDeps.value = [...allDeps.value];
			recomputeLocalConflicts();
		}
		flashError(parseFrappeError(err).summary || __("Could not update dependency."));
	}
}
async function deleteFromPopover() {
	if (!popoverDep.value) return;
	const d = popoverDep.value.dep;
	popoverDep.value = null;
	const prev = allDeps.value;
	allDeps.value = allDeps.value.filter((x) => x.id !== d.id);
	recomputeLocalConflicts();
	try {
		await removeTaskPredecessor(d.successor, d.predecessor);
	} catch (err) {
		allDeps.value = prev;
		recomputeLocalConflicts();
		flashError(parseFrappeError(err).summary || __("Could not delete dependency."));
	}
}

onBeforeUnmount(() => {
	if (errorTimer) clearTimeout(errorTimer);
	window.removeEventListener("mousemove", onBarMouseMove);
	window.removeEventListener("mouseup", onBarMouseUp);
	window.removeEventListener("mousemove", onDepDragMove);
	window.removeEventListener("mouseup", onDepDragUp);
});
</script>

<template>
	<div class="px-6 py-4">
		<div class="flex items-center justify-between mb-4">
			<div>
				<h1 class="text-lg font-semibold text-ink-900">{{ __("Schedule") }}</h1>
				<p class="text-xs text-ink-500 mt-0.5">
					{{
						__(
							"Gantt timeline — view the schedule and adjust task dates from the list"
						)
					}}
				</p>
			</div>
			<div class="flex items-center gap-2 flex-wrap justify-end">
				<div
					v-if="!canEditAny && allTasks.length"
					class="text-[11px] px-2 py-1 bg-ink-100 text-ink-600 rounded-full"
				>
					{{ __("Read-only — your role cannot edit tasks") }}
				</div>
				<RouterLink
					v-if="selectedProject"
					:to="`/projects/${selectedProject}`"
					data-test="schedule-go-to-project"
					class="text-xs px-3 py-1.5 border border-ink-200 rounded-md bg-white hover:bg-ink-50 text-ink-700 whitespace-nowrap"
					>{{ __("Go to project") }} <span class="bidi-arrow">→</span></RouterLink
				>
			</div>
		</div>

		<!-- Edit hint -->
		<div
			v-if="canEditAny && allTasks.length"
			class="mb-2 text-[11px] text-ink-500 flex items-center gap-2 flex-wrap"
		>
			<span>{{
				__("Edit a task's start / due dates inline in the list on the left.")
			}}</span>
		</div>

		<!-- Toolbar -->
		<ScheduleToolbar
			v-model:project="selectedProject"
			v-model:view-mode="viewMode"
			v-model:group-by="groupBy"
			:undo-count="undoCount"
			:snap-busy="snapBusy"
			:can-create-here="canCreateHere"
			:all-tasks="allTasks"
			:all-deps="allDeps"
			@today="jumpToToday"
			@undo="onUndo"
			@new-task="newTaskOpen = true"
		>
			<template #revisions>
				<ScheduleRevisionsMenu
					v-if="selectedProject"
					v-model:label="newRevisionLabel"
					:revisions="revisions"
					:snap-busy="snapBusy"
					:can-edit-any="canEditAny"
					@save="onSaveRevision"
					@restore="onRestoreRevision"
					@delete="onDeleteRevision"
				/>
			</template>
		</ScheduleToolbar>

		<!-- Gantt container -->
		<div
			ref="containerRef"
			class="bg-white border border-ink-200 border-t-0 rounded-b-lg overflow-hidden relative"
		>
			<div v-if="!selectedProject" class="p-10 text-center text-sm text-ink-400">
				{{ __("Select a project to view its schedule.") }}
			</div>
			<div v-else-if="loading" class="p-10 text-center text-sm text-ink-400">
				{{ __("Loading schedule…") }}
			</div>
			<div v-else-if="!allTasks.length" class="p-10 text-center text-sm text-ink-400">
				{{ __("No tasks in this project yet.") }}
			</div>

			<div
				v-else
				class="flex"
				:style="{ height: HEADER_HEIGHT + effectiveBodyHeight + 'px' }"
			>
				<!-- Left pane -->
				<ScheduleTaskList
					v-model:search="search"
					:layout-rows="layoutRows"
					:group-by="groupBy"
					:can-edit-task="canEditTask"
					@toggle-group="toggleGroup"
					@expand-all="expandAllGroups"
					@collapse-all="collapseAllGroups"
					@schedule-input="onScheduleInput"
				/>

				<!-- Right pane — timeline. Time always runs left to right, also in RTL languages. -->
				<ScheduleTimeline
					ref="timelinePane"
					:view-mode="viewMode"
					:timeline-width="timelineWidth"
					:timeline-height="timelineHeight"
					:effective-body-height="effectiveBodyHeight"
					:layout-rows="layoutRows"
					:summary-bars="summaryBars"
					:arrows="arrows"
					:bars="bars"
					:month-ticks="monthTicks"
					:sub-ticks="subTicks"
					:project-band="projectBand"
					:dep-ghost="depGhost"
					:undated-hover="undatedHover"
					:today-x="todayX"
					:stride-width="strideWidth"
					:can-edit-task="canEditTask"
					:diamond-base-fill="diamondBaseFill"
					:diamond-base-stroke="diamondBaseStroke"
					:diamond-text-class="diamondTextClass"
					@zoom-wheel="onTimelineWheel"
					@bar-mousedown="onBarMouseDown"
					@arrow-handle-mousedown="onArrowHandleMouseDown"
					@arrow-click="onArrowClick"
					@undated-mousemove="onUndatedRowMouseMove"
					@undated-mouseleave="onUndatedRowMouseLeave"
					@undated-click="onUndatedRowClick"
				/>
			</div>
		</div>

		<!-- Dependency popover (edit type / lag / delete) -->
		<ScheduleDependencyPopover
			:popover-dep="popoverDep"
			:can-edit-any="canEditAny"
			@close="popoverDep = null"
			@save="applyPopover"
			@delete="deleteFromPopover"
		/>

		<!-- Cascade preview modal -->
		<ScheduleCascadeModal
			:preview-state="previewState"
			:all-tasks="allTasks"
			@confirm="confirmCascade"
			@cancel="cancelCascade"
		/>

		<!-- Legend -->
		<ScheduleLegend
			:group-by="groupBy"
			:diamond-base-fill="diamondBaseFill"
			:diamond-base-stroke="diamondBaseStroke"
		/>

		<!-- Error toast -->
		<Teleport to="body">
			<div
				v-if="errorMsg"
				class="fixed bottom-6 end-6 bg-danger-50 border border-danger-200 text-danger-700 text-sm px-3 py-2 rounded-lg shadow-fp-lg z-[70] max-w-md"
			>
				{{ errorMsg }}
			</div>
		</Teleport>

		<!-- New-task modal -->
		<TaskFormModal
			v-model:open="newTaskOpen"
			:project-id="selectedProject"
			@created="onTaskCreated"
		/>
	</div>
</template>

<style>
.hit-fat:hover + path[stroke] {
	stroke: #15803d !important;
}
/* Inline date inputs in the left-pane row. Transparent track + color: inherit so
   the row's theme text shows through, and color-scheme flips on html.dark so the
   native date-picker chrome (text, dropdown) adapts to the active theme — otherwise
   the input renders as a white box in dark mode. Unscoped so html.dark works. */
.schedule-date-input {
	font-size: 10px;
	height: 18px;
	padding: 0 4px;
	border: 1px solid #e2e8f0;
	border-radius: 4px;
	background-color: transparent;
	color: inherit;
	color-scheme: light;
	width: 95px;
	flex-shrink: 0;
}
.schedule-date-input:focus {
	outline: none;
	border-color: #16a34a;
	box-shadow: 0 0 0 1px rgba(22, 163, 74, 0.2);
}
.schedule-date-input:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
html.dark .schedule-date-input {
	border-color: #333333;
	color-scheme: dark;
}
html.dark .schedule-date-input:focus {
	border-color: #4ade80;
	box-shadow: 0 0 0 1px rgba(74, 222, 128, 0.25);
}
/* S175 — In Delay track: the same amber wash in both light and dark mode
   (peach over white, muted amber over the dark canvas). The saturated
   warning-600 progress fill layers on top. */
.gantt-in-delay-track {
	background-color: rgba(245, 158, 11, 0.48);
}
/* S163 — bars are LIGHT-track + SATURATED-fill; the label is text-ink-900
   (near-black light / near-white dark). A same-mode halo lifts it off the
   fill in either theme. */
.gantt-bar-label {
	text-shadow: 0 0 3px rgba(255, 255, 255, 0.85), 0 1px 1px rgba(255, 255, 255, 0.55);
}
html.dark .gantt-bar-label {
	text-shadow: 0 0 3px rgba(0, 0, 0, 0.65), 0 1px 1px rgba(0, 0, 0, 0.45);
}
</style>
