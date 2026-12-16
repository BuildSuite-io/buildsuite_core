<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
// Stage Planning detail — adapter-backed. UI follows the prototype detail
// layout (KPI strip, details card, StageTaskPicker for tasks, edit modal).
// Workflow approval / activity log surfaces are omitted until the backend
// DocType carries those fields.

import { ref, computed, watch } from "vue";
import { __ } from "@/utils/translate";
import AccessDenied from "@/components/AccessDenied.vue";
import { isPermissionDenied } from "@/utils/frappeError";
import { useRouter, useRoute, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useSessionStore } from "@/stores/session";
import { showToast } from "@/utils/appToast";
import { useFormErrors } from "@/composables/useFormErrors";
import { createDataAdapter } from "@/data/adapters";
import { useProjectNames } from "@/composables/useProjectNames";
import { usePermissions } from "@/composables/usePermissions";
import { outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";

// Mirrors the backend Stage Planning Approval workflow (permissions/setup.py
// _STAGE_TRANSITIONS) — real BuildSuite roles, checked against session.access.roles.
const STAGE_FULL_ROLES = [
	"BuildSuite Director",
	"BuildSuite PM",
	"BuildSuite Administrator",
	"System Manager",
];
const STAGE_FIELD_ROLES = [...STAGE_FULL_ROLES, "BuildSuite Site Engineer", "BuildSuite Foreman"];

const WORKFLOW_ACTIONS = {
	Draft: [{ action: "Submit for Approval", roles: STAGE_FIELD_ROLES, variant: "primary" }],
	"Pending Approval": [
		{ action: "Approve", roles: STAGE_FULL_ROLES, variant: "success" },
		{ action: "Reject", roles: STAGE_FULL_ROLES, variant: "danger" },
	],
	// Rejected is an audit record (SAW-006): editing it isn't allowed; instead
	// "Revise" CLONES it into a fresh Draft and opens the clone in edit mode.
	Rejected: [{ action: "Revise", roles: STAGE_FIELD_ROLES, variant: "warning", clone: true }],
	Approved: [
		{ action: "Revise", roles: STAGE_FULL_ROLES, variant: "warning" },
		{ action: "Cancel", roles: STAGE_FULL_ROLES, variant: "danger" },
	],
};

// Roles allowed to edit the document in each workflow state. Site Engineer /
// Foreman may edit their OWN Draft/Rejected stages (own-scope enforced server-side);
// Approved is locked (Revise → Draft first; only System Manager has a direct override).
const STATE_EDIT_ROLES = {
	Draft: STAGE_FIELD_ROLES,
	"Pending Approval": STAGE_FULL_ROLES,
	// SAW-011 — an Approved stage is fully locked (Revise → Draft to change it).
	Approved: [],
	// SAW-006 — a Rejected stage is read-only; "Revise" clones it instead.
	Rejected: [],
	Cancelled: [],
};

// Delete gating per state. S100: an Approved stage may only be deleted by an
// approver (full roles), not the creating Site Engineer / Foreman.
const STATE_DELETE_ROLES = {
	Draft: STAGE_FIELD_ROLES,
	"Pending Approval": STAGE_FULL_ROLES,
	Approved: STAGE_FULL_ROLES,
	Rejected: STAGE_FIELD_ROLES,
	Cancelled: STAGE_FULL_ROLES,
};
import StatusBadge from "@/components/StatusBadge.vue";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import StageTaskPicker from "@/components/StageTaskPicker.vue";
import { fmtDate, isArabicUi, dateLocale, LATN_DATE } from "@/utils/format";
import { toDateInputValue } from "@/utils/dateInput";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";

const props = defineProps({ id: String });
const router = useRouter();
const route = useRoute();
const store = useDataStore();
const { projectName } = useProjectNames();
const session = useSessionStore();
const adapter = createDataAdapter(store);

const TODAY_ISO = new Date().toISOString().slice(0, 10);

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
		workflowState: row.workflow_state || "Draft",
		rejectReason: row.reject_reason || "",
		delayReasonsCount: (row.delay_reasons || []).length,
		plannedStart: row.planned_start || null,
		plannedEnd: row.planned_end || null,
		plannedTaskCount: Number(row.planned_task_count) || 0,
		plannedCompletionPct: Number(row.planned_completion_pct) || 0,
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

// Derived operational status (same rule as the stage list views), shown beside the
// approval state (workflowState) after the title.
const stageStatus = computed(() => {
	const s = stage.value;
	if (!s) return "";
	if (!s.plannedStart && !s.plannedEnd) return "Not Started";
	if (s.plannedStart && TODAY_ISO < s.plannedStart) return "Not Started";
	if (s.plannedEnd && TODAY_ISO > s.plannedEnd) return "Complete";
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

function taskName(id) {
	return tasksById.value[id]?.name || id;
}
function taskStatus(id) {
	return tasksById.value[id]?.status || "—";
}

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

const availableActions = computed(() => {
	const state = stage.value?.workflowState || "Draft";
	return (WORKFLOW_ACTIONS[state] || []).filter((a) =>
		a.roles.some((r) => userRoles.value.includes(r))
	);
});

const canEdit = computed(() => {
	const state = stage.value?.workflowState || "Draft";
	const editRoles = STATE_EDIT_ROLES[state] || [];
	return editRoles.some((r) => userRoles.value.includes(r));
});

// DocPerm capability gate (separate from the workflow/role gate above) — used to
// AND the persona's edit permission into the task-list controls.
const { canEdit: canEditPerm } = usePermissions();

const canDelete = computed(() => {
	const state = stage.value?.workflowState || "Draft";
	const delRoles = STATE_DELETE_ROLES[state] || [];
	return delRoles.some((r) => userRoles.value.includes(r));
});

// SAW-011 — once Approved, the task list + planned quantities are locked for
// everyone (the Add/Remove control and the inline qty inputs go read-only).
const tasksLocked = computed(() => stage.value?.workflowState === "Approved");

// Confirmation copy per workflow action — mirrors the prototype's stage dialogs
// so Submit / Approve / Revise / Cancel all ask before they act.
const ACTION_CONFIRM = {
	"Submit for Approval": {
		title: __("Submit for approval"),
		message: __(
			"This stage will be sent for approval. You won't be able to edit it while it is pending."
		),
		confirmLabel: __("Submit"),
	},
	Approve: {
		title: __("Approve stage"),
		message: __(
			"Approving will lock the stage scope, dates, and task list. Subsequent edits require Revise."
		),
		confirmLabel: __("Approve"),
	},
	Revise: {
		title: __("Revise stage"),
		message: __(
			"This stage will move back to Draft. You can keep editing and resubmit for approval when ready."
		),
		confirmLabel: __("Revise"),
	},
	Cancel: {
		title: __("Cancel stage"),
		message: __("This will cancel the stage."),
		confirmLabel: __("Cancel stage"),
		destructive: true,
	},
};

// The workflow action awaiting confirmation (drives the ConfirmDialog below).
const pendingAction = ref(null);
const confirmContent = computed(() => {
	const wf = pendingAction.value;
	if (!wf) return {};
	// Revise on a Rejected stage clones into a fresh Draft — say so explicitly.
	if (wf.action === "Revise" && wf.clone) {
		return {
			title: __("Revise stage"),
			message: __(
				"A new draft copy will be created from this rejected stage so you can edit and resubmit it. The rejected stage is kept as a record."
			),
			confirmLabel: __("Revise"),
		};
	}
	return ACTION_CONFIRM[wf.action] || {};
});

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
			throw new Error(data?.exception || data?.exc_type || `HTTP ${response.status}`);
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
			throw new Error(data?.exception || data?.exc_type || `HTTP ${response.status}`);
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
// transition comments) and rendered in the Activity panel.
const ACTIVITY_GLYPHS = {
	created: { glyph: "✓", cls: "text-ink-500" },
	submitted: { glyph: "⌛", cls: "text-info-700" },
	approved: { glyph: "✓", cls: "text-success-700" },
	rejected: { glyph: "✕", cls: "text-danger-700" },
	revised: { glyph: "↺", cls: "text-warning-700" },
	cancelled: { glyph: "⊘", cls: "text-ink-500" },
	info: { glyph: "•", cls: "text-ink-500" },
};
function activityGlyph(type) {
	return ACTIVITY_GLYPHS[type]?.glyph || "•";
}
function activityGlyphCls(type) {
	return ACTIVITY_GLYPHS[type]?.cls || "text-ink-500";
}
function activityWhen(at) {
	if (!at) return "";
	const d = new Date(String(at).replace(" ", "T"));
	return isNaN(d) ? at : d.toLocaleString(isArabicUi() ? dateLocale() : undefined, LATN_DATE);
}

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
			throw new Error(data?.exception || data?.exc_type || `HTTP ${response.status}`);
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

function toggleDependency(depId) {
	const list = [...(editForm.value.dependencies || [])];
	const i = list.indexOf(depId);
	if (i === -1) list.push(depId);
	else list.splice(i, 1);
	editForm.value.dependencies = list;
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
	const boundsErr = outOfParentBoundsError(
		editForm.value.plannedStart,
		editForm.value.plannedEnd,
		b.start,
		b.end,
		"project"
	);
	if (boundsErr) {
		setErrors(
			boundsErr.startsWith("Start") ? { plannedStart: boundsErr } : { plannedEnd: boundsErr }
		);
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
		const nextRows = (stage.value?.stagePlanningTasks || []).map((r) => {
			const q = pendingQty.value[r.id];
			return q !== undefined ? { ...r, plannedQty: q, qtyUnit: "%" } : r;
		});
		persistQtyRows(nextRows);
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

const stageDurationDays = computed(() => {
	const s = stage.value;
	if (!s?.plannedStart || !s?.plannedEnd) return null;
	const days = Math.ceil((new Date(s.plannedEnd) - new Date(s.plannedStart)) / 86400000) + 1;
	return Math.max(0, days);
});

const stageTaskStats = computed(() => {
	const rows = stage.value?.stagePlanningTasks || [];
	let completed = 0;
	let inProgress = 0;
	for (const r of rows) {
		const t = tasksById.value[r.task];
		if (!t) continue;
		const progress = Number(t.progress) || 0;
		if (progress >= 100) completed++;
		else if (progress > 0) inProgress++;
	}
	return { total: rows.length, completed, inProgress };
});

const dependencyCount = computed(() => (stage.value?.dependencies || []).length);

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
			<!-- Stage Review — available in every state; gates on a delay reason if behind -->
			<button
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-200 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium dark:bg-brand-950/30 dark:border-brand-800 dark:text-brand-300 dark:hover:bg-brand-950/50"
				style="border-radius: 6px"
				@click="onStageReview"
			>
				{{ __("Stage Review") }}
			</button>

			<!-- Workflow action buttons -->
			<template v-for="wf in availableActions" :key="wf.action">
				<button
					v-if="wf.variant === 'primary'"
					type="button"
					class="desk-save-btn"
					:disabled="!!workflowActing"
					@click="runAction(wf)"
				>
					{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
				</button>
				<button
					v-else-if="wf.variant === 'success'"
					type="button"
					class="text-xs px-2.5 py-1 bg-success-600 hover:bg-success-700 text-white font-medium"
					style="border-radius: 6px"
					:disabled="!!workflowActing"
					@click="runAction(wf)"
				>
					{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
				</button>
				<button
					v-else-if="wf.variant === 'warning'"
					type="button"
					class="text-xs px-2.5 py-1 border border-warning-300 bg-white hover:bg-warning-50 text-warning-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
					style="border-radius: 6px"
					:disabled="!!workflowActing"
					@click="runAction(wf)"
				>
					{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
				</button>
				<button
					v-else-if="wf.variant === 'danger'"
					type="button"
					class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
					style="border-radius: 6px"
					:disabled="!!workflowActing"
					@click="runAction(wf)"
				>
					{{ workflowActing === wf.action ? `${__(wf.action)}…` : __(wf.action) }}
				</button>
			</template>

			<!-- Edit only shown when the current state permits editing for this user's roles -->
			<button
				v-if="canEdit"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
				style="border-radius: 6px"
				@click="startEdit"
			>
				{{ __("Edit") }}
			</button>

			<button
				v-if="canDelete"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700 dark:bg-ink-800 dark:border-ink-700 dark:hover:bg-ink-700"
				style="border-radius: 6px"
				@click="showDeleteConfirm = true"
			>
				{{ __("Delete") }}
			</button>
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

		<!-- KPI strip -->
		<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
			<div
				class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 8px"
			>
				<div
					class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
				>
					<svg
						class="w-3 h-3 text-ink-400"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('calendar')"
					/>
					{{ __("Window") }}
				</div>
				<div class="text-sm font-semibold text-ink-900 mt-1.5 dark:text-[#F5F5F5]">
					{{ fmtDate(stage.plannedStart) || "—" }}
				</div>
				<div class="text-[11px] text-ink-500 mt-0.5">
					{{ __("to") }} {{ fmtDate(stage.plannedEnd) || "—" }}
				</div>
			</div>
			<div
				class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 8px"
			>
				<div
					class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
				>
					<svg
						class="w-3 h-3 text-ink-400"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('chart-line')"
					/>
					{{ __("Duration") }}
				</div>
				<div
					class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]"
				>
					{{ stageDurationDays !== null ? stageDurationDays : "—" }}
					<span
						v-if="stageDurationDays !== null"
						class="text-xs text-ink-500 font-normal"
						>{{ stageDurationDays === 1 ? __("day") : __("days") }}</span
					>
				</div>
			</div>
			<div
				class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 8px"
			>
				<div
					class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
				>
					<svg
						class="w-3 h-3 text-ink-400"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('clipboard-list')"
					/>
					{{ __("Tasks") }}
				</div>
				<div
					class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]"
				>
					{{ stageTaskStats.total }}
				</div>
				<div class="text-[11px] text-ink-500 mt-0.5">
					<span class="text-success-700 font-medium">{{
						stageTaskStats.completed
					}}</span>
					{{ __("done ·") }}
					<span class="text-info-700 font-medium">{{ stageTaskStats.inProgress }}</span>
					{{ __("in progress") }}
				</div>
			</div>
			<div
				class="bg-white border border-ink-200 px-4 py-3 dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 8px"
			>
				<div
					class="text-[10px] uppercase tracking-wider text-ink-500 font-medium flex items-center gap-1.5"
				>
					<svg
						class="w-3 h-3 text-ink-400"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('refresh-ccw')"
					/>
					{{ __("Dependencies") }}
				</div>
				<div
					class="text-lg font-semibold text-ink-900 mt-1 tabular-nums dark:text-[#F5F5F5]"
				>
					{{ dependencyCount }}
				</div>
				<div class="text-[11px] text-ink-500 mt-0.5">
					{{
						dependencyCount === 0
							? __("starts independently")
							: dependencyCount === 1
							? __("stage must complete first")
							: __("stages must complete first")
					}}
				</div>
			</div>
		</div>

		<!-- Stage details card -->
		<section
			class="bg-white border border-ink-200 overflow-hidden mb-5 dark:bg-[#242424] dark:border-ink-700"
			style="border-radius: 12px"
		>
			<header
				class="px-5 py-3 bg-gradient-to-r from-brand-50 to-white border-b border-ink-100 flex items-center gap-2 dark:from-brand-950/30 dark:to-[#242424] dark:border-ink-700"
			>
				<svg
					class="w-4 h-4 text-brand-700"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('info')"
				/>
				<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
					{{ __("Stage details") }}
				</h2>
			</header>
			<div class="p-5 space-y-4">
				<div>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Project") }}
					</div>
					<div class="text-sm mt-1">
						<DeskLink v-if="project" :to="`/projects/${project.id}`">{{
							project.name
						}}</DeskLink>
						<span v-else class="text-ink-500">{{ projectName(stage.project) }}</span>
					</div>
				</div>
				<div>
					<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
						{{ __("Description") }}
					</div>
					<div class="text-sm text-ink-700 mt-1 whitespace-pre-line dark:text-ink-300">
						{{ stage.description || "—" }}
					</div>
				</div>
			</div>
		</section>

		<!-- Dependencies -->
		<DeskSection id="dependencies" :title="__('Dependencies')">
			<div class="md:col-span-2">
				<div v-if="(stage.dependencies || []).length" class="flex flex-wrap gap-1.5">
					<DeskLink
						v-for="depId in stage.dependencies"
						:key="depId"
						:to="`/stage-plannings/${depId}`"
						class="text-[11px] px-2 py-0.5 bg-brand-50 text-brand-700 font-medium hover:no-underline dark:bg-brand-950/30 dark:text-brand-300"
						style="border-radius: 9999px"
						>{{ stagesById[depId]?.stageName || depId }}</DeskLink
					>
				</div>
				<div v-else class="text-xs text-ink-400 italic">
					{{ __("No dependencies · this stage can start independently.") }}
				</div>
			</div>
		</DeskSection>

		<!-- Tasks in this stage -->
		<section class="mb-6">
			<div class="flex items-center justify-between mb-2">
				<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Tasks in this stage") }}
				</div>
				<div class="flex items-center gap-3">
					<span class="text-[11px] text-ink-500 tabular-nums">
						{{ (stage.stagePlanningTasks || []).length }}
						{{
							(stage.stagePlanningTasks || []).length === 1
								? __("task")
								: __("tasks")
						}}
					</span>
					<span v-if="tasksLocked" class="text-[11px] text-ink-400 italic">{{
						__("Locked — stage is approved")
					}}</span>
					<button
						v-else-if="canEditPerm('stagePlanning')"
						type="button"
						class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
						style="border-radius: 6px"
						:disabled="saving"
						@click="openPicker"
					>
						{{ __("Add/Remove Tasks") }}
					</button>
				</div>
			</div>
			<div class="md:col-span-2">
				<div
					v-if="(stage.stagePlanningTasks || []).length"
					class="border border-ink-200 dark:border-ink-700"
					style="border-radius: 6px"
				>
					<div
						class="grid bg-ink-50 border-b border-ink-200 text-[10px] uppercase tracking-wider text-ink-500 font-medium dark:bg-ink-800 dark:border-ink-700"
						style="grid-template-columns: minmax(220px, 1fr) 110px 110px 110px 110px"
					>
						<div class="px-3 py-1.5">{{ __("Task") }}</div>
						<div class="px-3 py-1.5">{{ __("Planned Start") }}</div>
						<div class="px-3 py-1.5">{{ __("Planned End") }}</div>
						<div class="px-3 py-1.5 text-end">{{ __("Planned Progress (%)") }}</div>
						<div class="px-3 py-1.5">{{ __("Status") }}</div>
					</div>
					<div
						v-for="row in stage.stagePlanningTasks"
						:key="row.id"
						class="grid desk-row-stripe hover:bg-brand-50 border-b border-ink-100 last:border-b-0 text-sm text-ink-800 items-center dark:border-ink-800 dark:hover:bg-brand-950/20"
						style="grid-template-columns: minmax(220px, 1fr) 110px 110px 110px 110px"
					>
						<div class="px-3 py-1.5">
							<RouterLink
								v-if="row.task"
								:to="`/tasks/${row.task}`"
								class="text-ink-900 font-medium hover:underline dark:text-[#F5F5F5]"
								>{{ taskName(row.task) }}</RouterLink
							>
							<span v-else class="text-ink-400 italic">{{
								__("No task linked")
							}}</span>
						</div>
						<div class="px-3 py-1.5 text-xs text-ink-700 dark:text-ink-300">
							{{ fmtDate(row.plannedStart) || "—" }}
						</div>
						<div class="px-3 py-1.5 text-xs text-ink-700 dark:text-ink-300">
							{{ fmtDate(row.plannedEnd) || "—" }}
						</div>
						<div class="px-2 py-1">
							<div class="flex items-center gap-1 justify-end">
								<DeskInput
									:model-value="pendingQty[row.id] ?? row.plannedQty ?? 100"
									type="number"
									min="0"
									max="100"
									step="1"
									class="!text-xs !text-end !py-1"
									:disabled="tasksLocked || !canEditPerm('stagePlanning')"
									@update:model-value="onPlannedQtyChange(row, $event)"
								/>
								<span class="text-[11px] text-ink-500">%</span>
							</div>
						</div>
						<div class="px-3 py-1.5 whitespace-nowrap">
							<StatusBadge
								v-if="row.task"
								:status="taskStatus(row.task)"
								size="xs"
							/>
							<span v-else class="text-[10px] text-ink-400">—</span>
						</div>
					</div>
				</div>
				<div v-else class="text-xs text-ink-400 italic">
					{{
						__(
							'No task rows yet · click "Add/Remove Tasks" above to pick tasks for this stage.'
						)
					}}
				</div>
			</div>
		</section>

		<!-- Activity — workflow transition timeline (actor + timestamp) -->
		<section
			data-test="stage-activity"
			class="mb-6 border border-ink-200 dark:border-ink-700"
			style="border-radius: 6px"
		>
			<header
				class="px-4 py-2.5 border-b border-ink-200 bg-ink-50 dark:bg-ink-800 dark:border-ink-700"
				style="border-radius: 6px 6px 0 0"
			>
				<div class="text-[11px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Activity") }}
				</div>
			</header>
			<div v-if="activityEntries.length" class="divide-y divide-ink-100 dark:divide-ink-800">
				<div
					v-for="(entry, i) in activityEntries"
					:key="i"
					class="px-4 py-2.5 flex items-start gap-3"
				>
					<span
						:class="activityGlyphCls(entry.type)"
						class="inline-flex items-center justify-center w-5 h-5 text-sm flex-shrink-0 leading-none"
						>{{ activityGlyph(entry.type) }}</span
					>
					<div class="min-w-0 flex-1">
						<div class="text-sm text-ink-800 dark:text-[#D4D4D4]">
							{{ entry.text || entry.type }}
						</div>
						<div class="text-[11px] text-ink-500 mt-0.5">
							{{ __("by") }} {{ entry.by_name || entry.by }} ·
							{{ activityWhen(entry.at) }}
						</div>
					</div>
				</div>
			</div>
			<div v-else class="px-4 py-3 text-xs text-ink-400 italic">
				{{ __("No activity yet.") }}
			</div>
		</section>

		<!-- Edit modal -->
		<Teleport to="body">
			<div
				v-if="editing"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
				@click.self="cancelEdit"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-3xl shadow-fp-lg flex flex-col dark:bg-[#242424] dark:border-ink-700"
					style="border-radius: 12px; max-height: calc(100vh - 3rem)"
					@click.stop
				>
					<header
						class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 bg-white dark:bg-[#242424] dark:border-ink-700"
						style="border-radius: 12px 12px 0 0"
					>
						<div class="min-w-0 flex-1">
							<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
								{{ __("Edit stage") }}
							</h2>
							<p class="text-[11px] text-ink-500 mt-0.5 truncate">
								{{ stage.stageName
								}}<template v-if="project"> · {{ project.name }}</template>
							</p>
						</div>
						<button
							type="button"
							class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3 dark:text-ink-400 dark:hover:text-ink-200"
							:aria-label="__('Close')"
							@click="cancelEdit"
						>
							×
						</button>
					</header>

					<div class="p-5 overflow-y-auto flex-1">
						<DeskSection id="stage-details" :title="__('Stage details')">
							<DeskField
								:label="__('Stage name')"
								required
								:error="errors.stageName"
							>
								<DeskInput
									v-model="editForm.stageName"
									@input="clearError('stageName')"
								/>
							</DeskField>
							<DeskField
								:label="__('Project')"
								:hint="
									__(
										'Locked after create — move tasks instead of reparenting a stage.'
									)
								"
							>
								<DeskInput
									:model-value="project ? project.name : editForm.project"
									disabled
								/>
							</DeskField>
							<DeskField :label="__('Planned start')">
								<DeskInput v-model="editForm.plannedStart" type="date" />
							</DeskField>
							<DeskField :label="__('Planned end')" :error="errors.plannedEnd">
								<DeskInput
									v-model="editForm.plannedEnd"
									type="date"
									@input="clearError('plannedEnd')"
								/>
							</DeskField>
							<DeskField :label="__('Description')">
								<DeskTextarea v-model="editForm.description" :rows="3" />
							</DeskField>
						</DeskSection>

						<DeskSection id="dependencies-2" :title="__('Dependencies')">
							<div class="md:col-span-2">
								<div v-if="siblingStages.length" class="flex flex-wrap gap-2">
									<label
										v-for="sib in siblingStages"
										:key="sib.id"
										class="inline-flex items-center gap-1.5 text-xs text-ink-800 cursor-pointer px-2 py-1 border border-ink-200 hover:bg-ink-50 dark:border-ink-700 dark:hover:bg-ink-800"
										style="border-radius: 6px"
									>
										<input
											type="checkbox"
											:checked="
												(editForm.dependencies || []).includes(sib.id)
											"
											class="accent-brand-600"
											@change="toggleDependency(sib.id)"
										/>
										<span class="font-mono text-[10px] text-ink-500">{{
											sib.id
										}}</span>
										<span>{{ sib.stageName }}</span>
									</label>
								</div>
								<div v-else class="text-xs text-ink-400 italic">
									{{
										__(
											"No other stages on this project yet · add one to create a dependency."
										)
									}}
								</div>
								<div class="text-[11px] text-ink-500 mt-1.5">
									{{
										__(
											"Pick the stages that must complete before this one can start."
										)
									}}
								</div>
							</div>
						</DeskSection>

						<DeskSection id="tasks" :title="__('Tasks')">
							<div class="md:col-span-2 text-xs text-ink-500">
								{{
									(stage.stagePlanningTasks || []).length === 1
										? __("{0} task linked · manage via the", [
												(stage.stagePlanningTasks || []).length,
										  ])
										: __("{0} tasks linked · manage via the", [
												(stage.stagePlanningTasks || []).length,
										  ])
								}}
								<span class="font-medium text-ink-700 dark:text-ink-300">{{
									__("Add/Remove Tasks")
								}}</span>
								{{ __("button on the page.") }}
							</div>
						</DeskSection>
					</div>

					<footer
						class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 bg-white dark:bg-[#242424] dark:border-ink-700"
						style="border-radius: 0 0 12px 12px"
					>
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
							style="border-radius: 6px"
							:disabled="saving"
							@click="cancelEdit"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="desk-save-btn"
							:disabled="saving"
							@click="saveEdit"
						>
							{{ saving ? __("Saving…") : __("Save") }}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>

		<StageTaskPicker
			v-model:open="pickerOpen"
			:project-id="stage.project"
			:stage-name="stage.stageName"
			:planned-start="stage.plannedStart || ''"
			:planned-end="stage.plannedEnd || ''"
			:initial-selected-task-ids="
				(stage.stagePlanningTasks || []).map((r) => r.task).filter(Boolean)
			"
			:existing-task-rows="stage.stagePlanningTasks || []"
			mode="modal"
			@save="onPickerSave"
		/>

		<!-- Reject modal -->
		<Teleport to="body">
			<div
				v-if="showRejectModal"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
				@click.self="showRejectModal = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-lg shadow-fp-lg flex flex-col dark:bg-[#242424] dark:border-ink-700"
					style="border-radius: 12px"
					@click.stop
				>
					<header
						class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 dark:border-ink-700"
						style="border-radius: 12px 12px 0 0"
					>
						<div class="min-w-0 flex-1">
							<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
								{{ __("Reject stage") }}
							</h2>
							<p class="text-[11px] text-ink-500 mt-0.5 truncate">
								{{ stage.stageName }}
							</p>
						</div>
						<button
							type="button"
							class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3 dark:text-ink-400 dark:hover:text-ink-200"
							:aria-label="__('Close')"
							@click="showRejectModal = false"
						>
							×
						</button>
					</header>

					<div class="p-5">
						<DeskField :label="__('Rejection reason')" required :error="rejectError">
							<DeskTextarea
								v-model="rejectReason"
								data-test="reject-reason-input"
								:rows="4"
								:placeholder="__('Explain why this stage is being rejected…')"
								@input="rejectError = ''"
							/>
						</DeskField>
						<p class="text-[11px] text-ink-500 mt-1.5">
							{{
								__(
									"This reason is recorded on the stage. Rejection is final — the stage cannot be revised afterwards."
								)
							}}
						</p>
					</div>

					<footer
						class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 dark:border-ink-700"
						style="border-radius: 0 0 12px 12px"
					>
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
							style="border-radius: 6px"
							:disabled="workflowActing === 'Reject'"
							@click="showRejectModal = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							data-test="reject-submit"
							class="text-xs px-3 py-1.5 bg-danger-600 hover:bg-danger-700 text-white font-medium"
							style="border-radius: 6px"
							:disabled="workflowActing === 'Reject'"
							@click="confirmReject"
						>
							{{
								workflowActing === "Reject" ? __("Rejecting…") : __("Reject stage")
							}}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>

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
