<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
// Stage Planning detail — adapter-backed. UI follows the prototype detail
// layout (KPI strip, details card, StageTaskPicker for tasks, edit modal).
// Workflow approval / activity log surfaces are omitted until the backend
// DocType carries those fields.

import { ref, computed, watch } from "vue";
import { __ } from "@/utils/translate";
import AccessDenied from "@/components/AccessDenied.vue";
import { isPermissionDenied, serverErrorMessage } from "@/utils/frappeError";
import { useRouter, useRoute, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useSessionStore } from "@/stores/session";
import { showToast } from "@/utils/appToast";
import { useFormErrors } from "@/composables/useFormErrors";
import { createDataAdapter } from "@/data/adapters";
import { useProjectNames } from "@/composables/useProjectNames";
import { outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
import { useStageWorkflow } from "@/composables/useStageWorkflow";

import ConfirmDialog from "@/components/ConfirmDialog.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import StageTaskPicker from "@/components/StageTaskPicker.vue";
import StageActionButtons from "@/components/stage-planning/StageActionButtons.vue";
import StageKpiStrip from "@/components/stage-planning/StageKpiStrip.vue";
import StageDetailsCard from "@/components/stage-planning/StageDetailsCard.vue";
import StageTasksTable from "@/components/stage-planning/StageTasksTable.vue";
import StageActivityPanel from "@/components/stage-planning/StageActivityPanel.vue";
import StageEditModal from "@/components/stage-planning/StageEditModal.vue";
import StageRejectModal from "@/components/stage-planning/StageRejectModal.vue";
import { toDateInputValue } from "@/utils/dateInput";

const props = defineProps({ id: String });
const router = useRouter();
const route = useRoute();
const store = useDataStore();
// Starts the shared Project directory load at page setup (StageDetailsCard reads it).
useProjectNames();
const session = useSessionStore();
const adapter = createDataAdapter(store);

function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

function resourceRows(resource) {
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw;
	if (Array.isArray(raw?.value)) return raw.value;
	return [];
}

function mapChildRowsFromBackend(rows) {
	return (rows || []).map((r, idx) => ({
		name: r?.name || "",
		id: r?.name || `row-${idx}`,
		task: r?.task || "",
		plannedStart: r?.planned_start || null,
		plannedEnd: r?.planned_end || null,
		plannedQty: Number(r?.planned_qty ?? 100),
		qtyUnit: r?.qty_unit || "%",
	}));
}

function mapStageRow(row) {
	if (!row) return null;
	return {
		id: row.name || "",
		stageName: row.stage_name || "",
		project: row.project || "",
		owner: row.owner || "",
		workflowState: row.workflow_state || "Draft",
		rejectReason: row.reject_reason || "",
		delayReasonsCount: (row.delay_reasons || []).length,
		plannedStart: row.planned_start || null,
		plannedEnd: row.planned_end || null,
		plannedTaskCount: Number(row.planned_task_count) || 0,
		plannedCompletionPct: Number(row.planned_completion_pct) || 0,
		meanProgress: Number(row.mean_progress) || 0,
		description: row.description || "",
		dependencies: (row.dependencies || []).map((d) => d.stage).filter(Boolean),
		stagePlanningTasks: mapChildRowsFromBackend(row.stage_planning_tasks),
	};
}

function childRowName(row) {
	if (row?.name) return row.name;
	const id = String(row?.id || "");
	if (!id || id.startsWith("SPT-") || id.startsWith("row-")) return "";
	return id;
}

function mapChildRowsToBackend(rows) {
	return (rows || [])
		.filter((r) => r && r.task)
		.map((r) => {
			const out = {
				task: r.task,
				planned_start: r.plannedStart || null,
				planned_end: r.plannedEnd || null,
				planned_qty: Number(r.plannedQty ?? 100),
				qty_unit: r.qtyUnit || "%",
			};
			const name = childRowName(r);
			if (name) out.name = name;
			return out;
		});
}

const stageResource = ref(null);
const accessDenied = computed(() => isPermissionDenied(stageResource.value?.error));

function loadStageResource() {
	if (!props.id) {
		stageResource.value = null;
		return;
	}
	stageResource.value = adapter.read("Stage Planning", props.id, {
		fields: [
			"name",
			"stage_name",
			"project",
			"workflow_state",
			"planned_start",
			"planned_end",
			"planned_task_count",
			"planned_completion_pct",
			"description",
			"dependencies",
			"stage_planning_tasks",
			"delay_reasons",
		],
		cache: `buildsuite-stage-detail:${props.id}`,
		transform(rows) {
			return rows.map(mapStageRow);
		},
	});
}

watch(() => props.id, loadStageResource, { immediate: true });

const stage = computed(() => {
	const backend = firstResourceRow(stageResource.value);
	if (backend) return backend;
	const local = store.stagePlanningById(props.id);
	return local || null;
});

// Derived operational status, shown beside the approval state (workflowState) after the
// title. Same rule as the stage list (StagePlanningsView): the server-maintained mean task
// progress, not the planned dates.
const stageStatus = computed(() => {
	const s = stage.value;
	if (!s) return "";
	const p = Number(s.meanProgress) || 0;
	if (p <= 0) return "Not Started";
	if (p >= 100) return "Completed";
	return "In Progress";
});

const projectResource = ref(null);

function loadProjectResource(projectId) {
	if (!projectId) {
		projectResource.value = null;
		return;
	}
	projectResource.value = adapter.read("Project", projectId, {
		fields: ["name", "project_name"],
		cache: `buildsuite-stage-detail-project:${projectId}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.project_name || row?.name || "",
			}));
		},
	});
}

watch(() => stage.value?.project, loadProjectResource, { immediate: true });

const project = computed(() => {
	const backend = firstResourceRow(projectResource.value);
	if (backend) return backend;
	return stage.value ? store.projectById(stage.value.project) : null;
});

const projectStagesResource = ref(null);

function loadProjectStagesResource(projectId) {
	if (!projectId) {
		projectStagesResource.value = null;
		return;
	}
	projectStagesResource.value = adapter.list("Stage Planning", {
		fields: ["name", "stage_name", "project"],
		filters: [["project", "=", projectId]],
		pageLength: 200,
		cache: `buildsuite-stage-detail-siblings:${projectId}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				stageName: row?.stage_name || row?.name || "",
				project: row?.project || "",
			}));
		},
	});
}

watch(() => stage.value?.project, loadProjectStagesResource, { immediate: true });

const projectStages = computed(() => resourceRows(projectStagesResource.value));

const stagesById = computed(() => {
	const map = {};
	for (const s of projectStages.value) map[s.id] = s;
	if (stage.value) map[stage.value.id] = stage.value;
	return map;
});

const siblingStages = computed(() => {
	if (!stage.value) return [];
	return projectStages.value.filter((sp) => sp.id !== stage.value.id);
});

const tasksResource = ref(null);

function loadTasksResource(projectId) {
	if (!projectId) {
		tasksResource.value = null;
		return;
	}
	tasksResource.value = adapter.list("Task", {
		// Use the BuildSuite custom `task_status` (Yet To Start / In Progress /
		// In Delay / Completed / Blocked) — the ideal status the rest of the app
		// shows — not the native ERPNext `status` (Open / Working / …).
		fields: ["name", "subject", "task_status", "progress"],
		filters: [["project", "=", projectId]],
		pageLength: 500,
		// No cache key: the stage task list must reflect each task's CURRENT status
		// and progress. A cached resource would serve stale values after a task's
		// progress changes elsewhere (e.g. a Progress Entry), so we fetch fresh on
		// every visit and reload below.
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.subject || row?.name || "",
				status: row?.task_status || "Yet To Start",
				progress: Number(row?.progress) || 0,
			}));
		},
	});
	// Guarantee a fresh fetch even if a same-key resource was cached earlier.
	tasksResource.value.reload?.();
}

watch(() => stage.value?.project, loadTasksResource, { immediate: true });

const tasksById = computed(() => {
	const map = {};
	for (const t of resourceRows(tasksResource.value)) {
		map[t.id] = t;
	}
	for (const t of stage.value?.project ? store.tasksByProject(stage.value.project) : []) {
		if (!map[t.id]) map[t.id] = t;
	}
	return map;
});

const editing = ref(false);
const saving = ref(false);
const editForm = ref({});
const showDeleteConfirm = ref(false);
const pickerOpen = ref(false);
const workflowActing = ref(null);
const showRejectModal = ref(false);
const rejectReason = ref("");
const rejectError = ref("");
// Stage Review entry — open the review page directly. Any delay reason is captured on
// the review page itself, so there's no gating modal here.
function onStageReview() {
	if (stage.value) router.push(`/stage-plannings/${stage.value.id}/review`);
}

const userRoles = computed(() => session.access?.roles || []);
// What the server lets this user do to the stage (get_stage_access); null until it loads.
const stageAccess = ref(null);
const {
	availableActions,
	canEdit,
	canDelete,
	canChangeTasks,
	tasksLocked,
	pendingAction,
	confirmContent,
} = useStageWorkflow(stage, userRoles, stageAccess);

// Route a workflow button to the right handler: Reject opens the reason modal;
// every other action (Submit / Approve / Revise / Cancel) confirms first.
function runAction(wf) {
	if (wf.action === "Reject") return openRejectModal();
	pendingAction.value = wf;
}

// Run the action the user just confirmed: a `clone` action (Revise on a Rejected
// stage) clones into a fresh Draft, everything else applies the workflow transition.
function onConfirmAction() {
	const wf = pendingAction.value;
	pendingAction.value = null;
	if (!wf) return;
	if (wf.clone) return reviseRejectedStage();
	return applyWorkflowAction(wf.action);
}

// The message a failed workflow / reject / revise call shows: the one the server raised
// ("Not a valid Workflow Action"), not the raw "frappe.exceptions.X: ..." exception line.
function failureMessage(data, response) {
	return (
		serverErrorMessage(data?._server_messages) ||
		data?.exception ||
		data?.exc_type ||
		`HTTP ${response.status}`
	);
}

async function applyWorkflowAction(action) {
	if (!stage.value) return;
	workflowActing.value = action;
	try {
		const body = new URLSearchParams({
			doc: JSON.stringify({ doctype: "Stage Planning", name: stage.value.id }),
			action,
		});
		const response = await fetch("/api/method/frappe.model.workflow.apply_workflow", {
			method: "POST",
			credentials: "include",
			headers: {
				"Content-Type": "application/x-www-form-urlencoded",
				"X-Frappe-CSRF-Token": window.csrf_token || "",
			},
			body: body.toString(),
		});
		if (!response.ok) {
			const data = await response.json().catch(() => ({}));
			throw new Error(failureMessage(data, response));
		}
		await stageResource.value?.reload?.();
		await fetchActivity();
		showToast(__("{0} applied", [action]));
	} catch (err) {
		showToast(err.message || __("Failed to apply {0}", [action]), "error");
	} finally {
		workflowActing.value = null;
	}
}

// SAW-006 — clone a Rejected stage into a fresh Draft (the original stays as an
// audit record) and open the clone in edit mode.
async function reviseRejectedStage() {
	if (!stage.value) return;
	workflowActing.value = "Revise";
	try {
		const body = new URLSearchParams({ name: stage.value.id });
		const response = await fetch(
			"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.revise_stage_planning",
			{
				method: "POST",
				credentials: "include",
				headers: {
					"Content-Type": "application/x-www-form-urlencoded",
					"X-Frappe-CSRF-Token": window.csrf_token || "",
				},
				body: body.toString(),
			}
		);
		const data = await response.json().catch(() => ({}));
		if (!response.ok) {
			throw new Error(failureMessage(data, response));
		}
		const newName = data?.message?.name;
		showToast(__("Stage revised — editing the new draft"));
		if (newName) router.push({ path: `/stage-plannings/${newName}`, query: { edit: "1" } });
	} catch (err) {
		showToast(err.message || __("Failed to revise stage"), "error");
	} finally {
		workflowActing.value = null;
	}
}

// SAW-013 — activity log. Fetched from the backend timeline (creation + workflow
// transition comments) and rendered in the Activity panel (StageActivityPanel).
const activityEntries = ref([]);
async function fetchActivity() {
	if (!stage.value) {
		activityEntries.value = [];
		return;
	}
	try {
		const res = await fetch(
			"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.get_stage_activity?" +
				new URLSearchParams({ name: stage.value.id }),
			{
				credentials: "include",
				headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
			}
		);
		const data = await res.json().catch(() => ({}));
		activityEntries.value = Array.isArray(data?.message) ? data.message : [];
	} catch {
		activityEntries.value = [];
	}
}

// The server's per-stage flags: whether this user may change / delete this stage. Loaded
// with the stage and again when its state changes (the site team's rights end at submit).
async function fetchAccess() {
	const name = stage.value?.id;
	if (!name) {
		stageAccess.value = null;
		return;
	}
	try {
		const res = await fetch(
			"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.get_stage_access?" +
				new URLSearchParams({ name }),
			{
				credentials: "include",
				headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
			}
		);
		const data = await res.json().catch(() => ({}));
		if (stage.value?.id !== name) return;
		stageAccess.value = {
			canWrite: !!data?.message?.can_write,
			canDelete: !!data?.message?.can_delete,
		};
	} catch {
		stageAccess.value = { canWrite: false, canDelete: false };
	}
}

watch(() => [stage.value?.id, stage.value?.workflowState], fetchAccess, { immediate: true });

function openRejectModal() {
	rejectReason.value = "";
	rejectError.value = "";
	showRejectModal.value = true;
}

async function confirmReject() {
	if (!stage.value) return;
	const reason = rejectReason.value.trim();
	if (!reason) {
		rejectError.value = __("Please enter a rejection reason.");
		return;
	}
	rejectError.value = "";
	workflowActing.value = "Reject";
	try {
		const body = new URLSearchParams({ name: stage.value.id, reason });
		const response = await fetch(
			"/api/method/buildsuite_core.buildsuite_core.doctype.stage_planning.stage_planning.reject_stage_planning",
			{
				method: "POST",
				credentials: "include",
				headers: {
					"Content-Type": "application/x-www-form-urlencoded",
					"X-Frappe-CSRF-Token": window.csrf_token || "",
				},
				body: body.toString(),
			}
		);
		if (!response.ok) {
			const data = await response.json().catch(() => ({}));
			throw new Error(failureMessage(data, response));
		}
		showRejectModal.value = false;
		await stageResource.value?.reload?.();
		await fetchActivity();
		showToast(__("Stage rejected"));
	} catch (err) {
		rejectError.value = err.message || __("Failed to reject stage");
	} finally {
		workflowActing.value = null;
	}
}

const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	stage_name: "stageName",
	planned_start: "plannedStart",
	planned_end: "plannedEnd",
	project: "project",
});

function snapshotStage(s) {
	if (!s) return {};
	const data = JSON.parse(JSON.stringify(s));
	data.plannedStart = toDateInputValue(data.plannedStart);
	data.plannedEnd = toDateInputValue(data.plannedEnd);
	return data;
}

watch(
	stage,
	(s) => {
		if (s && !editing.value) editForm.value = snapshotStage(s);
	},
	{ immediate: true }
);

// Load the activity feed when the stage resolves / changes; auto-enter edit mode
// when arrived via ?edit=1 (the revise-clone flow lands here).
watch(
	() => stage.value?.id,
	(id) => {
		if (!id) return;
		fetchActivity();
		if (route.query.edit && canEdit.value && !editing.value) startEdit();
	},
	{ immediate: true }
);
// Edit is offered once the server's access flags arrive, which can be after the stage.
watch(canEdit, (ok) => {
	if (ok && route.query.edit && !editing.value) startEdit();
});

function startEdit() {
	if (!canEdit.value) return;
	editForm.value = snapshotStage(stage.value);
	setErrors({});
	editing.value = true;
}

function cancelEdit() {
	editForm.value = snapshotStage(stage.value);
	setErrors({});
	editing.value = false;
}

function validateEdit() {
	const e = {};
	if (!editForm.value.stageName?.trim()) e.stageName = __("Stage name is required");
	if (
		editForm.value.plannedEnd &&
		editForm.value.plannedStart &&
		editForm.value.plannedEnd < editForm.value.plannedStart
	) {
		e.plannedEnd = __("End must be on or after start");
	}
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function saveEdit() {
	if (!validateEdit() || !stage.value) return;
	const b = await fetchProjectBounds(stage.value.project);
	// Which bound failed decides the field (the message is translated, so not its first word).
	const startErr = outOfParentBoundsError(
		editForm.value.plannedStart,
		null,
		b.start,
		null,
		"project"
	);
	const boundsErr =
		startErr ||
		outOfParentBoundsError(null, editForm.value.plannedEnd, null, b.end, "project");
	if (boundsErr) {
		setErrors(startErr ? { plannedStart: boundsErr } : { plannedEnd: boundsErr });
		showToast(boundsErr, "error");
		return;
	}
	saving.value = true;
	try {
		await adapter.update("Stage Planning", stage.value.id, {
			stage_name: editForm.value.stageName.trim(),
			planned_start: editForm.value.plannedStart || null,
			planned_end: editForm.value.plannedEnd || null,
			description: editForm.value.description || "",
			dependencies: (editForm.value.dependencies || []).map((dep) => ({ stage: dep })),
		});
		await stageResource.value?.reload?.();
		editing.value = false;
		showToast(__("Stage updated"));
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to update stage"), "error");
	} finally {
		saving.value = false;
	}
}

async function persistChildRows(rows) {
	if (!stage.value) return;
	const childRows = mapChildRowsToBackend(rows);
	saving.value = true;
	try {
		await adapter.update("Stage Planning", stage.value.id, {
			stage_planning_tasks: childRows,
			planned_task_count: childRows.length,
		});
		await stageResource.value?.reload?.();
		pendingQty.value = {}; // authoritative data reloaded — drop optimistic overrides
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to update stage tasks"), "error");
		throw err;
	} finally {
		saving.value = false;
	}
}

// Inline planned-progress edits are optimistic + debounced: the typed value is held
// locally (pendingQty) so the input stays controlled, and the save runs quietly
// (no `saving` toggle, no reload) so it never disables or re-renders the focused
// input mid-keystroke.
const pendingQty = ref({});
let qtyTimer = null;

// The stage's task rows with the planned progress typed inline and not reloaded yet.
function withPendingQty(rows) {
	return (rows || []).map((r) => {
		const q = pendingQty.value[r.id];
		return q !== undefined ? { ...r, plannedQty: q, qtyUnit: "%" } : r;
	});
}
// The picker rebuilds the task rows from these, so a typed planned progress survives its save.
const pickerTaskRows = computed(() => withPendingQty(stage.value?.stagePlanningTasks));

async function persistQtyRows(rows) {
	if (!stage.value) return;
	const childRows = mapChildRowsToBackend(rows);
	try {
		await adapter.update("Stage Planning", stage.value.id, {
			stage_planning_tasks: childRows,
			planned_task_count: childRows.length,
		});
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to save planned progress"), "error");
	}
}

async function onPickerSave(payload) {
	clearTimeout(qtyTimer); // the picker's rows already carry the typed planned progress
	try {
		await persistChildRows(payload?.newChildRows || []);
		showToast(__("Stage tasks updated"));
	} catch {
		// toast already shown
	}
}

function onPlannedQtyChange(row, value) {
	if (!stage.value || !row) return;
	const qty = Math.max(0, Math.min(100, Number(value) || 0));
	// Optimistic: hold the typed value locally so the controlled input keeps it.
	pendingQty.value = { ...pendingQty.value, [row.id]: qty };
	// Debounced quiet save — only fires once the user pauses typing.
	clearTimeout(qtyTimer);
	qtyTimer = setTimeout(() => {
		persistQtyRows(withPendingQty(stage.value?.stagePlanningTasks));
	}, 500);
}

function openPicker() {
	pickerOpen.value = true;
}

async function confirmDelete() {
	if (!stage.value) return;
	try {
		await adapter.remove("Stage Planning", stage.value.id);
		showDeleteConfirm.value = false;
		if (project.value) router.push(`/projects/${project.value.id}`);
		else router.push("/stage-plannings");
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to delete stage"), "error");
	}
}

const breadcrumbs = computed(() => {
	const out = [
		{ label: __("BuildSuite Core"), to: "/" },
		{ label: __("Stage Planning"), to: "/stage-plannings" },
	];
	if (project.value)
		out.push({ label: project.value.name, to: `/projects/${project.value.id}` });
	return out;
});

usePageTitle(() => stage.value?.stageName);
</script>

<template>
	<DeskPage
		v-if="stage"
		:title="stage.stageName"
		:subtitle="`${stage.id} · ${project ? project.name : stage.project}`"
		:status="[stage.workflowState, stageStatus].filter(Boolean)"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<StageActionButtons
				:available-actions="availableActions"
				:workflow-acting="workflowActing"
				:can-edit="canEdit"
				:can-delete="canDelete"
				@review="onStageReview"
				@action="runAction"
				@edit="startEdit"
				@delete="showDeleteConfirm = true"
			/>
		</template>

		<!-- Rejected banner -->
		<div
			v-if="stage.workflowState === 'Rejected'"
			class="mb-5 px-4 py-3 border border-danger-200 bg-danger-50 dark:bg-ink-800 dark:border-danger-700"
			style="border-radius: 8px"
		>
			<div class="text-[11px] uppercase tracking-wider font-semibold text-danger-700 mb-1">
				{{ __("Stage rejected") }}
			</div>
			<div
				v-if="stage.rejectReason"
				class="text-sm text-ink-800 dark:text-[#D4D4D4] whitespace-pre-line"
			>
				{{ stage.rejectReason }}
			</div>
			<div v-else class="text-sm text-ink-500 italic">{{ __("No reason recorded.") }}</div>
		</div>

		<StageKpiStrip :stage="stage" :tasks-by-id="tasksById" />

		<StageDetailsCard :stage="stage" :project="project" :stages-by-id="stagesById" />

		<StageTasksTable
			:stage="stage"
			:tasks-by-id="tasksById"
			:tasks-locked="tasksLocked"
			:can-change-tasks="canChangeTasks"
			:saving="saving"
			:pending-qty="pendingQty"
			@open-picker="openPicker"
			@qty-change="onPlannedQtyChange"
		/>

		<StageActivityPanel :activity-entries="activityEntries" />

		<StageEditModal
			:open="editing"
			:stage="stage"
			:project="project"
			:form="editForm"
			:errors="errors"
			:sibling-stages="siblingStages"
			:saving="saving"
			@cancel="cancelEdit"
			@save="saveEdit"
			@clear-error="clearError"
		/>

		<StageTaskPicker
			v-model:open="pickerOpen"
			:project-id="stage.project"
			:stage-name="stage.stageName"
			:planned-start="stage.plannedStart || ''"
			:planned-end="stage.plannedEnd || ''"
			:initial-selected-task-ids="
				(stage.stagePlanningTasks || []).map((r) => r.task).filter(Boolean)
			"
			:existing-task-rows="pickerTaskRows"
			mode="modal"
			@save="onPickerSave"
		/>

		<StageRejectModal
			v-model:reason="rejectReason"
			v-model:error="rejectError"
			:open="showRejectModal"
			:stage="stage"
			:workflow-acting="workflowActing"
			@close="showRejectModal = false"
			@submit="confirmReject"
		/>

		<ConfirmDialog
			v-model:open="showDeleteConfirm"
			:title="__('Delete stage')"
			:message="
				__(
					'Delete &quot;{0}&quot;? Dependencies in other stages pointing at this one will be cleaned up automatically.',
					[stage.stageName]
				)
			"
			:confirm-label="__('Delete')"
			:destructive="true"
			@confirm="confirmDelete"
		/>

		<!-- Workflow action confirmation (Submit / Approve / Revise / Cancel) -->
		<ConfirmDialog
			:open="!!pendingAction"
			:title="confirmContent.title"
			:message="confirmContent.message"
			:confirm-label="confirmContent.confirmLabel"
			:destructive="!!confirmContent.destructive"
			@update:open="
				(v) => {
					if (!v) pendingAction = null;
				}
			"
			@confirm="onConfirmAction"
		/>
	</DeskPage>

	<AccessDenied
		v-else-if="accessDenied"
		:title="__('You don\'t have access to this stage')"
		back-to="/stage-plannings"
		:back-label="__('Back to Stage Planning')"
	/>

	<div v-else class="px-6 py-20 text-center text-sm text-ink-400">
		{{ __("Stage not found") }} ·
		<RouterLink to="/stage-plannings" class="desk-link"
			>{{ __("Back to list") }} <span class="bidi-arrow">→</span></RouterLink
		>
	</div>
</template>
