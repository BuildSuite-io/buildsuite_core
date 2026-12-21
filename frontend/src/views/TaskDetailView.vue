<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
// Task Detail. Edit + Delete + quick-status actions live on the title row
// (DeskPage #actions slot). Editing opens a modal so the inline content
// stays readable. Progress block is pinned to the top so the headline number
// is the first thing visible.
//
// The page keeps the reads (task, assignee, project, work package, entries), the edit / status /
// delete actions and which dialog is open. The cards and dialogs live in components/task/; the
// dependency and progress-entry logic in useTaskDependencies / useTaskProgressEntry.

import { ref, computed, watch, nextTick } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useUserNames } from "@/composables/useUserNames";
import { showToast } from "@/utils/appToast";
import { parseFrappeError, isPermissionDenied } from "@/utils/frappeError";
import AccessDenied from "@/components/AccessDenied.vue";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import { useTaskTypes } from "@/composables/useTaskTypes";
import { useTaskDependencies } from "@/composables/useTaskDependencies";
import { useTaskProgressEntry } from "@/composables/useTaskProgressEntry";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import TaskAttachments from "@/components/TaskAttachments.vue";
import TaskProgressCard from "@/components/task/TaskProgressCard.vue";
import TaskDependenciesCard from "@/components/task/TaskDependenciesCard.vue";
import TaskRecentEntries from "@/components/task/TaskRecentEntries.vue";
import TaskEditModal from "@/components/task/TaskEditModal.vue";
import TaskProgressEntryModal from "@/components/task/TaskProgressEntryModal.vue";
import TaskDependencyModal from "@/components/task/TaskDependencyModal.vue";
import { createDataAdapter } from "@/data/adapters";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { docFields } from "@/sdk/registry";
import { setTaskAssignee, getTaskAssignee } from "@/data/taskAssignmentApi";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";
import {
	taskMeasure,
	qtyDone,
	measureLocked,
	measureDraftOf,
	measureFields,
	measureDraftErrors,
	fmtQty,
} from "@/utils/progressMeasure";

const props = defineProps({ id: String });
const route = useRoute();
const router = useRouter();
const { userName } = useUserNames();
const adapter = createDataAdapter();
const { canEditRecord, canDeleteRecord } = usePermissions();
const { taskTypes } = useTaskTypes();

// Assignee is Frappe-native assignment (`_assign`, a JSON list of users). The
// UI is single-assignee, so we surface the first entry.
function parseAssignee(raw) {
	try {
		const list = JSON.parse(raw || "[]");
		return Array.isArray(list) && list.length ? list[0] : "";
	} catch {
		return "";
	}
}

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

const taskResource = ref(null);
const accessDenied = computed(() => isPermissionDenied(taskResource.value?.error));

function loadTaskResource() {
	if (!props.id) {
		taskResource.value = null;
		return;
	}

	taskResource.value = adapter.read("Task", props.id, {
		nameField: "name",
		fields: [
			"name",
			"subject",
			"project",
			"work_package",
			"task_status",
			"priority",
			"progress",
			"owner",
			"exp_start_date",
			"exp_end_date",
			"type",
			"description",
			"progress_uom",
			"progress_total_qty",
			...docFields("Task"), // an installed app's Custom Fields
		],
		cache: `buildsuite-task-detail:${props.id}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.subject || row?.name || "",
				projectId: row?.project || "",
				workPackageId: row?.work_package || "",
				status: row?.task_status || "Yet To Start",
				priority: row?.priority || "Medium",
				progress: Number(row?.progress) || 0,
				extCustom: Object.fromEntries(docFields("Task").map((f) => [f, row?.[f] ?? null])),
				assignee: parseAssignee(row?._assign),
				owner: row?.owner || "",
				startDate: row?.exp_start_date || null,
				endDate: row?.exp_end_date || null,
				task_type: row?.type || "Activity",
				description: row?.description || "",
				progressUom: row?.progress_uom || "",
				progressTotalQty: Number(row?.progress_total_qty) || 0,
			}));
		},
	});
}

watch(() => props.id, loadTaskResource, { immediate: true });

const task = computed(() => firstResourceRow(taskResource.value));

// ===== Dependencies — Connections-style cards (prototype S135); see useTaskDependencies. =====
// The extension scopes of the two sub-forms on this page (see ExtensionFormScope): they carry the field
// rules, field errors and save hooks registered for "Task Depends On" and "Task Progress Entry". Each
// dialog exposes its scope.
const depModal = ref(null);
const progressModal = ref(null);
const depScope = computed(() => depModal.value?.scope ?? null);
const progressScope = computed(() => progressModal.value?.scope ?? null);
const {
	deps,
	depModalOpen,
	depSaving,
	depForm,
	openAddPredecessor,
	openAddSuccessor,
	openEditDep,
	saveDep,
	deleteDep,
	depPickerFilters,
} = useTaskDependencies(props, { task, depScope });

// Assignee lives in Frappe's native `_assign`, which frappe.client.get (the
// detail read path) does NOT return — so fetch it separately and keep it in
// sync. This is the source of truth for the read display and the edit form.
const currentAssignee = ref("");
async function loadAssignee() {
	if (!props.id) {
		currentAssignee.value = "";
		return;
	}
	try {
		currentAssignee.value = (await getTaskAssignee(props.id)) || "";
	} catch {
		currentAssignee.value = "";
	}
}
watch(() => props.id, loadAssignee, { immediate: true });

const canEditDeps = computed(() => canEditRecord("task", task.value));

const projectResource = ref(null);

function loadProjectResource(projectId) {
	if (!projectId) {
		projectResource.value = null;
		return;
	}

	projectResource.value = adapter.read("Project", projectId, {
		fields: ["name", "project_name"],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.project_name || row?.name || "",
			}));
		},
	});
}

watch(() => task.value?.projectId, loadProjectResource, { immediate: true });

const project = computed(() => firstResourceRow(projectResource.value));

const wpResource = ref(null);

function loadWpResource(workPackageId) {
	if (!workPackageId) {
		wpResource.value = null;
		return;
	}

	wpResource.value = adapter.read("Work Package", workPackageId, {
		fields: ["name", "work_package_name"],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				name: row?.work_package_name || row?.name || "",
			}));
		},
	});
}

watch(() => task.value?.workPackageId, loadWpResource, { immediate: true });

const wp = computed(() => firstResourceRow(wpResource.value));

const entriesResource = adapter.list("Task Progress Entry", {
	fields: [
		"name",
		"task",
		"entry_date",
		"cumulative_progress",
		"progress_qty",
		"narrative",
		"skilled",
		"unskilled",
		"weather",
		"blocker",
		"blocker_detail",
		"owner",
	],
	filters: [["task", "=", props.id]],
	// Newest first; two entries of one day in the order filed, so the latest is the last filed.
	orderBy: "entry_date desc, creation desc",
	// Every entry, not a list's default 20: the entry count, "View all" and the progress photos
	// (TaskAttachments) all read this list.
	pageLength: 0,
	transform(rows) {
		return rows.map((row) => ({
			id: row?.name || "",
			task: row?.task || "",
			entryDate: row?.entry_date || null,
			progressPct: Number(row?.cumulative_progress) || 0,
			progressQty: Number(row?.progress_qty) || 0,
			narrative: row?.narrative || "",
			skilledLabour: Number(row?.skilled) || 0,
			unskilledLabour: Number(row?.unskilled) || 0,
			weather: row?.weather || "",
			blockerFlag: !!row?.blocker,
			blockerNote: row?.blocker_detail || "",
			enteredBy: row?.owner || "",
			owner: row?.owner || "",
		}));
	},
});
const entryRows = computed(() => resourceRows(entriesResource));
const recentEntries = computed(() => entryRows.value.slice(0, 3));
const entryCount = computed(() => entryRows.value.length);
const latestEntry = computed(() => entryRows.value[0] || null);

// How this task's progress is measured: a percentage (default) or a quantity (utils/progressMeasure).
const measure = computed(() => taskMeasure(task.value));
const qtyNow = computed(() => qtyDone(task.value, entryRows.value));
const isMeasureLocked = computed(() => measureLocked(entryRows.value));
// Only someone who may edit an Activity task changes its unit or total.
const canEditMeasure = computed(
	() => task.value?.task_type === "Activity" && canEditRecord("task", task.value)
);

// ----- File Progress Entry modal (useTaskProgressEntry) -------------------
const {
	filingProgress,
	savingProgress,
	progressForm,
	enteredByName,
	enteredByRole,
	progressErrors,
	clearProgressError,
	pendingAttachments,
	onProgressFilesPicked,
	removePendingAttachment,
	fileProgressEntry,
	cancelProgressEntry,
	saveProgressEntry,
} = useTaskProgressEntry(props, {
	task,
	taskResource,
	entriesResource,
	adapter,
	userName,
	progressScope,
	measure,
	qtyNow,
});
// --- Edit modal error handling ---
const {
	errors: editErrors,
	applyServerErrors: applyEditErrors,
	setErrors: setEditErrors,
	clearError: clearEditError,
	reset: resetEditErrors,
} = useFormErrors({
	subject: "name",
	work_package: "workPackageId",
	task_status: "status",
	priority: "priority",
	type: "task_type",
	owner: "assignee",
	exp_start_date: "startDate",
	exp_end_date: "endDate",
});

// Edit modal state. `editing` controls visibility; `form` is the working copy
// that gets reset on cancel so the store record isn't touched mid-edit.
const editing = ref(false);
const form = ref({});
const editMeasure = ref(measureDraftOf(null));
const editMeasureErrors = ref({});
const ext = useExtensionFields("Task", form);

// Normalize task fields for the edit modal so native date inputs receive a
// browser-compatible YYYY-MM-DD value instead of a full datetime string.
function toDateInputValue(value) {
	if (!value) return "";
	if (typeof value === "string") return value.slice(0, 10);

	const date = new Date(value);
	if (Number.isNaN(date.getTime())) return "";
	return date.toISOString().slice(0, 10);
}

function buildEditForm(source) {
	if (!source) return {};

	return {
		...source,
		assignee: currentAssignee.value, // `_assign` isn't on the doc read; use the fetched value
		startDate: toDateInputValue(source.startDate),
		endDate: toDateInputValue(source.endDate),
	};
}

// Rebuild the form when the task loads OR the (async) assignee resolves.
watch(
	[task, currentAssignee],
	() => {
		if (task.value && !editing.value) form.value = buildEditForm(task.value);
	},
	{ immediate: true }
);

async function startEdit() {
	if (!task.value) return;
	form.value = buildEditForm(task.value);
	resetEditErrors();
	editMeasure.value = measureDraftOf(task.value);
	editMeasureErrors.value = {};
	await ext.load(task.value.extCustom);
	editing.value = true;
}
// From a progress entry form to the task's Edit form: here, or arriving from New Progress Entry
// (?edit=1), once the task has loaded.
function editFromEntry() {
	cancelProgressEntry();
	startEdit();
}
let editFromQueryDone = false;
watch(
	task,
	(t) => {
		if (editFromQueryDone || !t || !route.query.edit) return;
		editFromQueryDone = true;
		if (canEditRecord("task", t)) startEdit();
		router.replace({ query: { ...route.query, edit: undefined } });
	},
	{ immediate: true }
);
// What the Edit form's measure would leave wrong, or {} (the server holds the same rules).
function measureErrors() {
	if (form.value.task_type !== "Activity") return {};
	const e = measureDraftErrors(editMeasure.value);
	if (Object.keys(e).length || !isMeasureLocked.value || !measure.value.byQty) return e;
	if (Number(editMeasure.value.total) < (qtyNow.value || 0))
		e.total = __("{0} {1} is already done, so the total can't be less.", [
			fmtQty(qtyNow.value),
			measure.value.uom,
		]);
	return e;
}
async function saveEdit() {
	// A Milestone saves on its due date (its start collapses onto it), so check that date, not the
	// Start the dialog hides for a Milestone.
	const start = form.value.task_type === "Milestone" ? form.value.endDate : form.value.startDate;
	const endErr = endBeforeStartError(start, form.value.endDate);
	const b = await fetchProjectBounds(task.value?.projectId);
	// Which check failed, not the (translated) message, says which field the error goes under.
	const startErr = endErr ? "" : outOfParentBoundsError(start, null, b.start, null, "project");
	const boundsErr =
		endErr ||
		startErr ||
		outOfParentBoundsError(start, form.value.endDate, b.start, b.end, "project");
	editMeasureErrors.value = measureErrors();
	if (Object.keys(editMeasureErrors.value).length) return;
	if (boundsErr) {
		// a Milestone has no Start on screen: its error goes under Due
		const onStart = startErr && form.value.task_type !== "Milestone";
		setEditErrors(onStart ? { startDate: boundsErr } : { endDate: boundsErr });
		showToast(boundsErr, "error");
		return;
	}
	try {
		const payload = {
			subject: form.value.name,
			work_package: form.value.workPackageId || null,
			task_status: form.value.status,
			priority: form.value.priority,
			type: form.value.task_type,
			// Milestone = a single date: start collapses onto the due (end) date.
			exp_start_date:
				form.value.task_type === "Milestone" ? form.value.endDate : form.value.startDate,
			exp_end_date: form.value.endDate,
			description: form.value.description,
			// how progress is measured: an Activity's unit and total, or a percentage
			...(form.value.task_type === "Activity" ? measureFields(editMeasure.value) : {}),
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form.value);
		await adapter.update("Task", props.id, payload);
		await ext.afterSave(task.value, { isNew: false });
		// Assignee is Frappe-native `_assign` — reassign only when it changed.
		if ((form.value.assignee || "") !== (currentAssignee.value || "")) {
			await setTaskAssignee(props.id, form.value.assignee);
			await loadAssignee();
		}
		editing.value = false;
		// a corrected total works the entries' percentages out again
		await Promise.all([taskResource.value?.reload?.(), entriesResource.fetch()]);
		showToast(__("Task updated"));
	} catch (err) {
		showToast(applyEditErrors(err) ?? __("Failed to save task"), "error");
	}
}
function cancelEdit() {
	form.value = buildEditForm(task.value);
	resetEditErrors();
	editing.value = false;
}

async function quickStatus(status) {
	const patch = { task_status: status };
	if (status === "Completed") patch.progress = 100;
	if (status === "Yet To Start") patch.progress = 0;

	try {
		await adapter.update("Task", props.id, patch);
		taskResource.value?.reload?.();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to update task status"), "error");
	}
}

const showDeleteConfirm = ref(false);
const deleteLoading = ref(false);

function deleteTask() {
	showDeleteConfirm.value = true;
}

async function confirmDelete() {
	deleteLoading.value = true;
	try {
		await adapter.remove("Task", props.id);
		showDeleteConfirm.value = false;
		await router.push("/tasks");
		await nextTick();
		showToast(__("Task deleted"));
	} catch (err) {
		// say why (e.g. another task depends on this one)
		showToast(parseFrappeError(err).summary ?? __("Failed to delete task"), "error");
		console.error("confirmDelete failed:", err);
	} finally {
		deleteLoading.value = false;
	}
}

const breadcrumbs = computed(() => {
	const out = [
		{ label: "BuildSuite Core", to: "/" },
		{ label: __("Task"), to: "/tasks" },
	];
	if (project.value)
		out.push({ label: project.value.name, to: `/projects/${project.value.id}` });
	return out;
});

// Title-strip badges. task_type sits alongside status + priority.
const titleStatuses = computed(() => {
	if (!task.value) return [];
	const out = [task.value.status, task.value.priority];
	if (task.value.task_type) out.push(task.value.task_type);
	return out;
});

usePageTitle(() => task.value?.name);
</script>

<template>
	<DeskPage
		v-if="task"
		:title="task.name"
		:subtitle="task.id"
		:breadcrumbs="breadcrumbs"
		:status="titleStatuses"
	>
		<!-- Edit / Delete / quick-status actions share the title row -->
		<template #actions>
			<button
				v-if="task.status === 'Yet To Start' && canEditRecord('task', task)"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="quickStatus('In Progress')"
			>
				{{ __("Start") }}
			</button>
			<button
				v-if="task.status !== 'Completed' && canEditRecord('task', task)"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50"
				style="border-radius: 6px; color: #15803d"
				@click="quickStatus('Completed')"
			>
				{{ __("Mark complete") }}
			</button>
			<button
				v-if="canEditRecord('task', task)"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="startEdit"
			>
				{{ __("Edit") }}
			</button>
			<button
				v-if="canDeleteRecord('task', task)"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				:disabled="deleteLoading"
				@click="deleteTask"
			>
				{{ __("Delete") }}
			</button>
		</template>

		<!-- ===== Two-column body: progress + details on left, connections
         panel on right (S82 — progress block moved inside the left column). ===== -->
		<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
			<div class="lg:col-span-2 space-y-4">
				<!-- Progress block -->
				<TaskProgressCard
					:task="task"
					:latest-entry="latestEntry"
					:entry-count="entryCount"
					:measure="measure"
					:qty-now="qtyNow"
					@file="fileProgressEntry"
				/>

				<DeskSection id="details" :title="__('Details')">
					<DeskField name="name" :label="__('Name')">
						<div class="text-sm text-ink-900 py-1">{{ task.name }}</div>
					</DeskField>
					<DeskField
						name="task_type"
						:label="__('Task Type')"
						:hint="__('Drives workflow.')"
					>
						<div class="py-1">
							<StatusBadge :status="task.task_type || 'Activity'" />
						</div>
					</DeskField>
					<DeskField name="description" :label="__('Description')">
						<div class="text-sm text-ink-700 py-1 whitespace-pre-line">
							{{ task.description || "—" }}
						</div>
					</DeskField>
					<DeskField name="start_date" :label="__('Start')">
						<div class="text-sm text-ink-900 py-1">{{ fmtDate(task.startDate) }}</div>
					</DeskField>
					<DeskField name="end_date" :label="__('Due')">
						<div class="text-sm text-ink-900 py-1">{{ fmtDate(task.endDate) }}</div>
					</DeskField>
				</DeskSection>

				<!-- Files — the task's own attachments + photos from its progress entries -->
				<TaskAttachments
					:task-id="id"
					:entries="entryRows"
					:can-manage="canEditRecord('task', task)"
				/>
			</div>

			<!-- Connections panel — related records on the right -->
			<aside class="lg:col-span-1 space-y-2">
				<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("Project") }}
					</div>
					<DeskLink
						v-if="project"
						:to="`/projects/${project.id}`"
						class="text-sm font-medium"
						>{{ project.name }}</DeskLink
					>
					<span v-else class="text-sm text-ink-500">—</span>
				</div>
				<div
					v-if="wp"
					class="bg-white border border-ink-200 px-3 py-2"
					style="border-radius: 6px"
				>
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("Work Package") }}
					</div>
					<DeskLink :to="`/work-packages/${wp.id}`" class="text-sm font-medium">{{
						wp.name
					}}</DeskLink>
				</div>
				<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("Assignee") }}
					</div>
					<UserAvatar
						v-if="currentAssignee"
						:user-id="currentAssignee"
						:show-name="true"
					/>
					<span v-else class="text-sm text-ink-400">{{ __("Unassigned") }}</span>
				</div>
				<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
					<div
						class="text-[10px] uppercase tracking-wider text-ink-500 font-medium mb-1"
					>
						{{ __("Timeline") }}
					</div>
					<div class="text-sm text-ink-700">
						{{ fmtDate(task.startDate) }} <span class="bidi-arrow">→</span>
						{{ fmtDate(task.endDate) }}
					</div>
				</div>

				<TaskDependenciesCard
					:task="task"
					:deps="deps"
					:can-edit-deps="canEditDeps"
					@add-predecessor="openAddPredecessor"
					@add-successor="openAddSuccessor"
					@edit="openEditDep"
					@delete="deleteDep"
				/>
				<TaskRecentEntries
					:task="task"
					:recent-entries="recentEntries"
					:entry-count="entryCount"
					:measure="measure"
				/>
			</aside>
		</div>

		<!-- ===== Edit modal — opens via the title-row Edit button ===== -->
		<TaskEditModal
			:editing="editing"
			:task="task"
			:form="form"
			:edit-errors="editErrors"
			:ext="ext"
			:task-types="taskTypes"
			v-model:measure="editMeasure"
			:measure-errors="editMeasureErrors"
			:measure-locked="isMeasureLocked"
			@cancel="cancelEdit"
			@save="saveEdit"
			@clear-error="clearEditError"
		/>

		<!-- ===== File Progress Entry modal — opens via the "+ File Progress
         Entry" button in the Progress card header. ===== -->
		<TaskProgressEntryModal
			ref="progressModal"
			:filing-progress="filingProgress"
			:task="task"
			:progress-form="progressForm"
			:progress-errors="progressErrors"
			:pending-attachments="pendingAttachments"
			:saving-progress="savingProgress"
			:entered-by-name="enteredByName"
			:entered-by-role="enteredByRole"
			:measure="measure"
			:can-edit-on-task="canEditMeasure"
			@edit-task="editFromEntry"
			@cancel="cancelProgressEntry"
			@save="saveProgressEntry"
			@clear-error="clearProgressError"
			@files-picked="onProgressFilesPicked"
			@remove-attachment="removePendingAttachment"
		/>

		<ConfirmDialog
			v-model:open="showDeleteConfirm"
			:title="__('Delete task')"
			:message="__('Delete \'{0}\'? This cannot be undone.', [task?.name])"
			:confirm-label="__('Delete')"
			:destructive="true"
			:loading="deleteLoading"
			@confirm="confirmDelete"
		/>

		<!-- Add / edit dependency modal -->
		<TaskDependencyModal
			ref="depModal"
			:dep-modal-open="depModalOpen"
			:dep-form="depForm"
			:dep-saving="depSaving"
			:dep-picker-filters="depPickerFilters"
			@close="depModalOpen = false"
			@save="saveDep"
		/>
	</DeskPage>

	<AccessDenied
		v-else-if="accessDenied"
		:title="__('You don\'t have access to this task')"
		back-to="/tasks"
		:back-label="__('Back to Tasks')"
	/>

	<div v-else class="px-6 py-20 text-center text-sm text-ink-400">
		{{ __("Task not found") }}
	</div>
</template>
