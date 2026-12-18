<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
// Project Detail — Desk-styled (CLAUDE.md §12.4 destination: Desk in production).
// All computed properties, actions, and store calls are preserved exactly from the
// pre-rebuild version. Only markup and styling change.

import { ref, computed, watch, nextTick } from "vue";
import { __ } from "@/utils/translate";
import { getFullDayHours } from "@/data/companyApi";
import { parseFullDayHours, FULL_DAY_HOURS_RULE } from "@/utils/fullDay";
import AccessDenied from "@/components/AccessDenied.vue";
import { isPermissionDenied, parseFrappeError } from "@/utils/frappeError";
import { useRouter, useRoute, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useSessionStore } from "@/stores/session";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { useFormErrors } from "@/composables/useFormErrors";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import { createDataAdapter } from "@/data/adapters";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { docFields, withProjectTabs, projectForExtensions } from "@/sdk/registry";
import ExtensionBoundary from "@/components/ExtensionBoundary.vue";
import { getProjectActualExpense } from "@/data/projectActualApi";
import { PROJECT_TABS } from "@/data/projectTabs";
import { getProjectTabOverrides } from "@/data/projectSettingsApi";
import { toDateInputValue } from "@/utils/dateInput";
import { shownProjectStatus } from "@/utils/projectStatus";
import ProjectEditModal from "@/views/project-detail/ProjectEditModal.vue";
import ProjectTeamMemberModal from "@/views/project-detail/ProjectTeamMemberModal.vue";
import ProjectActionMenu from "@/views/project-detail/ProjectActionMenu.vue";
import ProjectParentBanner from "@/views/project-detail/ProjectParentBanner.vue";
import ProjectImportTemplateModal from "@/views/project-detail/ProjectImportTemplateModal.vue";
import ProjectTabSettingsModal from "@/views/project-detail/ProjectTabSettingsModal.vue";
import OverviewTab from "@/views/project-detail/tabs/OverviewTab.vue";
import SubprojectsTab from "@/views/project-detail/tabs/SubprojectsTab.vue";
import WorkPackagesTab from "@/views/project-detail/tabs/WorkPackagesTab.vue";
import TasksTab from "@/views/project-detail/tabs/TasksTab.vue";
import StagePlanningTab from "@/views/project-detail/tabs/StagePlanningTab.vue";
import BoqTab from "@/views/project-detail/tabs/BoqTab.vue";
import ScopeChangesTab from "@/views/project-detail/tabs/ScopeChangesTab.vue";
import AttachmentsTab from "@/views/project-detail/tabs/AttachmentsTab.vue";
import TeamTab from "@/views/project-detail/tabs/TeamTab.vue";
import { PROJECT_REPORTS, TEAM_COLS } from "@/views/project-detail/projectDetailConfig";
import { useProjectDetailListFilters } from "@/views/project-detail/useProjectDetailListFilters";
import { useProjectScheduleHealth } from "@/views/project-detail/useProjectScheduleHealth";
import { useProjectTeam } from "@/views/project-detail/useProjectTeam";

const props = defineProps({ id: String });
const router = useRouter();
const route = useRoute();
const store = useDataStore();
const session = useSessionStore();
const confirmDialog = useConfirm();
const { canEdit, canDelete, canCreate } = usePermissions();
const adapter = createDataAdapter(store);

const {
	errors: editErrors,
	applyServerErrors: applyEditErrors,
	setErrors: setEditErrors,
	clearError: clearEditError,
} = useFormErrors({
	project_name: "name",
	custom_project_id: "code",
	company: "company",
	customer: "client",
	project_category: "type",
	expected_end_date: "endDate",
	expected_start_date: "startDate",
	project_manager: "pm",
});

function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

const projectResource = ref(null);
const accessDenied = computed(() => isPermissionDenied(projectResource.value?.error));

// Route param is a Frappe record name first; seed-data aliases are only a
// fallback for local prototype sessions that still carry older records.
function loadProjectResource() {
	if (!props.id) {
		projectResource.value = null;
		return;
	}

	projectResource.value = adapter.read("Project", props.id, {
		nameField: "name",
		fields: [
			"name",
			"custom_project_id",
			"project_name",
			"customer",
			"project_category",
			"project_type",
			"status",
			"project_status",
			"priority",
			"estimated_costing",
			"percent_complete",
			"expected_start_date",
			"expected_end_date",
			"owner",
			"project_manager",
			"company",
			"location",
			"is_group",
			"notes",
			"creation",
			"modified",
			"parent_project",
			...docFields("Project"), // an installed app's Custom Fields
			"full_day_hours",
		],
		cache: `buildsuite-project-detail:${props.id}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || row?.id,
				code: row?.custom_project_id || "",
				name: row?.project_name || row?.name || "",
				client: row?.customer || "",
				status: row?.project_status || row?.status || "New",
				priority: row?.priority || "Medium",
				type: row?.project_category || "",
				projectType: row?.project_type || "",
				company: row?.company || "",
				startDate: row?.expected_start_date || null,
				endDate: row?.expected_end_date || null,
				budget: Number(row?.estimated_costing) || 0,
				progress: Number(row?.percent_complete) || 0,
				pm: row?.project_manager || "",
				// A blank project value is stored as 0 (a Float can't be NULL): 0 means "use the company's".
				fullDayHours: row?.full_day_hours || "",
				location: row?.location || "",
				description: row?.notes || row?.description || "",
				extCustom: Object.fromEntries(
					docFields("Project").map((f) => [f, row?.[f] ?? null])
				),
				isGroup: Number(row?.is_group ?? (row?.parent_project ? 0 : 1)) === 1,
				parentId: row?.parent_project || null,
				createdAt: row?.creation || null,
				// custom_team_members (Project Team child rows) ride along on the
				// frappe.client.get document even though they're not in `fields`.
				teamMembers: (row?.custom_team_members || []).map((r) => ({
					user: r.user,
					fullName: r.full_name || r.user,
				})),
			}));
		},
	});
}

watch(() => props.id, loadProjectResource, { immediate: true });

const project = computed(() => {
	const backendProject = firstResourceRow(projectResource.value);
	if (backendProject) return backendProject;

	const key = props.id;
	return (
		store.projectById(key) ||
		store.projects.find((p) => p.code === key) ||
		store.projects.find((p) => p.name === key) ||
		null
	);
});

// Resolve the Project Manager's full name (project.pm is a User id/email).
const pmUserResource = ref(null);
watch(
	() => project.value?.pm,
	(pm) => {
		if (!pm) {
			pmUserResource.value = null;
			return;
		}
		pmUserResource.value = adapter.list("User", {
			fields: ["name", "full_name"],
			filters: [["name", "=", pm]],
			pageLength: 1,
			cache: `buildsuite-pm-user:${pm}`,
			transform: (rows) =>
				rows.map((r) => ({ name: r?.name, fullName: r?.full_name || r?.name })),
		});
	},
	{ immediate: true }
);
const pmName = computed(() => {
	const rows = pmUserResource.value?.data;
	const row = Array.isArray(rows) ? rows[0] : null;
	return row?.fullName || project.value?.pm || "";
});
const resolvedProjectId = computed(() => project.value?.id || props.id);
const parent = computed(() =>
	project.value?.parentId ? store.projectById(project.value.parentId) : null
);
// Resolve the master (parent) project's display name reliably in remote mode, where the
// Pinia store may not hold the parent (TASK-116 — surface the master-project link on a subproject).
const parentResource = ref(null);
watch(
	() => project.value?.parentId,
	(pid) => {
		parentResource.value = pid
			? adapter.read("Project", pid, {
					fields: ["name", "project_name", "project_status", "status"],
					cache: `buildsuite-project-parent:${pid}`,
			  })
			: null;
	},
	{ immediate: true }
);
const parentName = computed(
	() =>
		parentResource.value?.doc?.project_name ||
		parent.value?.name ||
		project.value?.parentId ||
		""
);
const parentStatus = computed(() => {
	const d = parentResource.value?.doc;
	return d?.project_status || d?.status || parent.value?.status || "";
});
const subprojectsResource = ref(null);
const subprojectFilterKey = computed(() => resolvedProjectId.value);

function loadSubprojectsResource() {
	if (!resolvedProjectId.value) {
		subprojectsResource.value = null;
		return;
	}

	const subprojectFields = [
		"name",
		"custom_project_id",
		"project_name",
		"project_status",
		"estimated_costing",
		"percent_complete",
		"owner",
		"project_manager",
		"parent_project",
	];
	const subprojectFilters = {
		parent_project: ["=", resolvedProjectId.value],
	};

	subprojectsResource.value = adapter.list("Project", {
		fields: subprojectFields,
		filters: subprojectFilters,
		orderBy: "modified desc",
		pageLength: 100,
		cache: `buildsuite-project-detail-subs:${resolvedProjectId.value}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || row?.id,
				code: row?.custom_project_id || "",
				name: row?.project_name || row?.name || "",
				status: row?.project_status || row?.status || "New",
				budget: Number(row?.estimated_costing) || 0,
				progress: Number(row?.percent_complete) || 0,
				pm: row?.project_manager || "",
				parentId: row?.parent_project || resolvedProjectId.value,
			}));
		},
	});
}

watch(
	subprojectFilterKey,
	() => {
		loadSubprojectsResource();
	},
	{ immediate: true }
);

const subs = computed(() => {
	const raw = subprojectsResource.value?.data;
	if (Array.isArray(raw)) return raw;
	if (Array.isArray(raw?.value)) return raw.value;
	return [];
});

const subprojectIdsKey = computed(() =>
	subs.value
		.map((p) => p.id)
		.filter(Boolean)
		.join("|")
);

// A parent project's tabs show only records owned by that project — NOT aggregated
// across its subprojects (each subproject owns and shows its own). Aggregating
// duplicated rows onto the parent, so scope every record tab to the project itself.
const workPackageProjectIds = computed(() => [resolvedProjectId.value].filter(Boolean));
const workPackagesResource = ref(null);
const workPackageFilterKey = computed(() => workPackageProjectIds.value.join("|"));

function loadWorkPackagesResource() {
	if (!workPackageProjectIds.value.length) {
		workPackagesResource.value = null;
		return;
	}

	const workPackageFields = [
		"name",
		"code",
		"work_package_name",
		"project",
		"status",
		"budget",
		"progress",
		"start_date",
		"end_date",
	];
	const workPackageFilters = {
		project: ["in", workPackageProjectIds.value],
	};
	const workPackageScopeKey = workPackageProjectIds.value.join("|");

	workPackagesResource.value = adapter.list("Work Package", {
		fields: workPackageFields,
		filters: workPackageFilters,
		orderBy: "modified desc",
		pageLength: 200,
		cache: `buildsuite-project-detail-wp:${resolvedProjectId.value}:${workPackageScopeKey}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || row?.id,
				code: row?.code || "",
				name: row?.work_package_name || row?.name || "",
				projectId: row?.project || row?.projectId || "",
				status: row?.status || "",
				budget: Number(row?.budget) || 0,
				progress: Number(row?.progress) || 0,
				startDate: row?.start_date || row?.startDate || null,
				endDate: row?.end_date || row?.endDate || null,
			}));
		},
	});
	// A cached list resource returns stale data when we return to this view after
	// creating a Work Package elsewhere — force a fresh fetch so new WPs appear.
	workPackagesResource.value?.reload?.();
}

watch(
	workPackageFilterKey,
	() => {
		loadWorkPackagesResource();
	},
	{ immediate: true }
);

watch(subprojectIdsKey, (next, prev) => {
	if (next === prev) return;
	loadWorkPackagesResource();
});

const workPackages = computed(() => {
	const raw = workPackagesResource.value?.data;
	if (Array.isArray(raw)) return raw;
	if (Array.isArray(raw?.value)) return raw.value;
	return [];
});

// Own-project scope (see workPackageProjectIds) — not the subproject subtree.
const taskProjectIds = computed(() => [resolvedProjectId.value].filter(Boolean));
// Assignee is Frappe-native `_assign` (JSON list); UI is single-assignee.
function parseAssignee(raw) {
	try {
		const list = JSON.parse(raw || "[]");
		return Array.isArray(list) && list.length ? list[0] : "";
	} catch {
		return "";
	}
}

const tasksResource = ref(null);
const taskFilterKey = computed(() => taskProjectIds.value.join("|"));

function loadTasksResource() {
	if (!taskProjectIds.value.length) {
		tasksResource.value = null;
		return;
	}

	const taskFields = [
		"name",
		"subject",
		"project",
		"type as task_type",
		"task_status",
		"priority",
		"progress",
		"_assign",
		"exp_start_date",
		"exp_end_date",
	];
	const taskFilters = {
		project: ["in", taskProjectIds.value],
	};
	const taskScopeKey = taskProjectIds.value.join("|");

	tasksResource.value = adapter.list("Task", {
		fields: taskFields,
		filters: taskFilters,
		orderBy: "modified desc",
		pageLength: 300,
		cache: `buildsuite-project-detail-task:${resolvedProjectId.value}:${taskScopeKey}`,
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || row?.id,
				name: row?.subject || row?.task_name || row?.name || "",
				projectId: row?.project || "",
				status: row?.task_status || "Yet To Start",
				priority: row?.priority || "Medium",
				task_type: row?.task_type || "Activity",
				assignee: parseAssignee(row?._assign),
				startDate: row?.exp_start_date || row?.start_date || null,
				endDate: row?.exp_end_date || row?.end_date || null,
				progress: Number(row?.progress) || 0,
			}));
		},
	});
}

watch(
	taskFilterKey,
	() => {
		loadTasksResource();
	},
	{ immediate: true }
);

watch(subprojectIdsKey, (next, prev) => {
	if (next === prev) return;
	loadTasksResource();
});

const tasks = computed(() => {
	const raw = tasksResource.value?.data;
	if (Array.isArray(raw)) return raw;
	if (Array.isArray(raw?.value)) return raw.value;
	return [];
});

const scos = computed(() => store.scosByProject(resolvedProjectId.value));

const stageCount = ref(null);
const stageListRef = ref(null);
const stageBaseFilters = computed(() => {
	const ids = workPackageProjectIds.value;
	if (!ids.length) return [];
	return [["project", "in", ids]];
});

// Scope Change Orders tab — backend-backed, scoped to the project + its subprojects.
// scoCount tracks the live count emitted by the tab's list while it's open; the
// eager count below shows the tab badge without the user opening the tab first.
const scoCount = ref(null);
const scoBaseFilters = computed(() => {
	const ids = workPackageProjectIds.value;
	if (!ids.length) return [];
	return [["project", "in", ids]];
});

// Eagerly fetch the SCO count (not behind the tab v-if) so the "Scope Changes"
// badge shows a number on first render — mirrors the attachment-count pattern.
const scoCountResource = ref(null);
function loadScoCount() {
	const ids = workPackageProjectIds.value;
	if (!ids.length) {
		scoCountResource.value = null;
		return;
	}
	scoCountResource.value = adapter.list("Scope Change Order", {
		filters: [["project", "in", ids]],
		fields: ["name"],
		pageLength: 500,
	});
}
watch(workPackageProjectIds, loadScoCount, { immediate: true });

const scoCountEager = computed(() => {
	const raw = scoCountResource.value?.data;
	if (Array.isArray(raw)) return raw.length;
	if (Array.isArray(raw?.value)) return raw.value.length;
	return null;
});

// Attachment count — fetched eagerly (not behind the tab v-if) so the badge
// shows on the tab heading without the user needing to open the tab first.
const fileCountResource = ref(null);

function loadFileCount(projectId) {
	if (!projectId) {
		fileCountResource.value = null;
		return;
	}
	fileCountResource.value = adapter.list("File", {
		filters: [
			["attached_to_doctype", "=", "Project"],
			["attached_to_name", "=", projectId],
		],
		fields: ["name"],
		pageLength: 500,
	});
}

watch(resolvedProjectId, loadFileCount, { immediate: true });

const attachmentCount = computed(() => {
	const raw = fileCountResource.value?.data;
	if (Array.isArray(raw)) return raw.length;
	if (Array.isArray(raw?.value)) return raw.value.length;
	return null;
});
// BOQ tab — backend-backed (like the standalone BOQ module). Fetch the project's
// BOQs straight from the server, scoped to the project + its subprojects, so a BOQ
// created for the project actually shows here. (The old store.boqsByProject read
// the seed/localStorage store, which is never hydrated from the backend, so real
// BOQs never appeared.) The transform mirrors BoqView so the row shape is identical.
const boqsResource = ref(null);
function loadBoqsResource() {
	if (!resolvedProjectId.value) {
		boqsResource.value = null;
		return;
	}
	boqsResource.value = adapter.list("BOQ", {
		fields: [
			"name",
			"title",
			"project",
			"revision",
			"status",
			"source_sco",
			"planned_amount",
			"actual_amount",
			"prepared_date",
		],
		filters: { project: ["in", taskProjectIds.value] },
		orderBy: "creation desc",
		pageLength: 500,
		cache: `buildsuite-project-detail-boq:${taskFilterKey.value}`,
		transform(rows) {
			return rows.map((b) => {
				const planned = b.planned_amount || 0;
				const actual = b.actual_amount || 0;
				const variance = actual - planned;
				return {
					id: b.name,
					title: b.title || b.name,
					projectId: b.project || "",
					revision: b.revision,
					status: b.status,
					sourceScoId: b.source_sco || "",
					preparedDate: b.prepared_date,
					totals: {
						planned,
						actual,
						variance,
						variancePct: planned ? (variance / planned) * 100 : 0,
					},
				};
			});
		},
	});
}
watch(taskFilterKey, loadBoqsResource, { immediate: true });

const boqs = computed(() => {
	const raw = boqsResource.value?.data;
	const list = Array.isArray(raw) ? raw : Array.isArray(raw?.value) ? raw.value : [];
	return list.slice().sort((a, b) => (b.preparedDate || "").localeCompare(a.preparedDate || ""));
});
const activeBoq = computed(() => boqs.value.find((b) => b.status === "Approved") || null);

// Cost rollups for the summary strip. Planned honours the active BOQ's
// planned total when one exists, otherwise falls back to the project budget.
// Actual is the project's expense booked in the ledger (same source as the
// finance reports), not the BOQ's quantity-driven actual.
const ledgerActual = ref(null);
watch(
	() => props.id,
	async (id) => {
		ledgerActual.value = null;
		ledgerActual.value = await getProjectActualExpense(id);
	},
	{ immediate: true }
);
const plannedCost = computed(() => {
	if (activeBoq.value) return activeBoq.value.totals.planned;
	return project.value?.budget || 0;
});
const actualCost = computed(() => ledgerActual.value ?? 0);
const costDeviation = computed(() => actualCost.value - plannedCost.value);
const costDeviationPct = computed(() =>
	plannedCost.value ? (costDeviation.value / plannedCost.value) * 100 : 0
);
function deviationColor(pct) {
	if (Math.abs(pct) < 0.5) return "text-ink-500";
	return pct > 0 ? "text-danger-700" : "text-success-700";
}

// Schedule helpers (elapsed / total / remaining days, days behind, progress-bar colour).
const { scheduleSummary, delayedDays, progressBarColor } = useProjectScheduleHealth(project);

// Reset to the Overview tab whenever the route navigates to a different
// project record (Vue Router reuses the component instance when only the
// `id` param changes, so the previously-active tab would otherwise persist
// across projects — surfaces a blank panel when clicking into a subproject
// from the parent's Subprojects tab, since Subprojects is filtered out for
// subprojects themselves).
const tab = ref("overview");
const editing = ref(false);
const editForm = ref({});
const ext = useExtensionFields("Project", editForm);

watch(
	() => props.id,
	() => {
		tab.value = "overview";
		editing.value = false;
	}
);

// Project team — read from the project's custom_team_members child table
// (mapped in the read transform), persisted via the backend API.
const {
	projectTeam,
	excludeTeamUsers,
	teamModalOpen,
	teamPickUserId,
	teamSaving,
	teamError,
	openTeamModal,
	closeTeamModal,
	confirmAddMember,
	removeTeamMember,
} = useProjectTeam({ project, resolvedProjectId, projectResource, adapter, confirmDialog });

function buildProjectEditForm(source) {
	if (!source) return {};

	return {
		...source,
		startDate: toDateInputValue(source.startDate),
		endDate: toDateInputValue(source.endDate),
	};
}

// Full day hours: blank means the company's value, which the server resolves (the Company field is
// permlevel-protected, so the SPA can't read it directly). Only an admin or this project's own
// Project Manager may set it — the server enforces the same rule.
const companyFullDay = ref(null);
const canEditFullDay = computed(
	() => store.isAdmin || (!!project.value?.pm && project.value.pm === session.user)
);
const fullDayError = computed(() =>
	parseFullDayHours(editForm.value.fullDayHours) === undefined ? __(FULL_DAY_HOURS_RULE) : ""
);
async function loadCompanyFullDay() {
	try {
		companyFullDay.value = (
			await getFullDayHours({ project: resolvedProjectId.value })
		)?.company_hours;
	} catch {
		companyFullDay.value = null;
	}
}

async function startEdit() {
	editForm.value = buildProjectEditForm(project.value);
	setEditErrors({});
	loadCompanyFullDay();
	await ext.load(project.value?.extCustom);
	editing.value = true;
}
async function saveEdit() {
	if (fullDayError.value) {
		showToast(fullDayError.value, "error");
		return;
	}
	const endErr = endBeforeStartError(editForm.value.startDate, editForm.value.endDate);
	let boundsErr = endErr;
	if (!boundsErr && project.value?.parentId) {
		const b = await fetchProjectBounds(project.value.parentId);
		boundsErr = outOfParentBoundsError(
			editForm.value.startDate,
			editForm.value.endDate,
			b.start,
			b.end,
			"parent project"
		);
	}
	if (boundsErr) {
		setEditErrors(
			boundsErr.startsWith("Start") ? { startDate: boundsErr } : { endDate: boundsErr }
		);
		showToast(boundsErr, "error");
		return;
	}
	try {
		const payload = {
			project_name: editForm.value.name,
			custom_project_id: editForm.value.code,
			is_group: editForm.value.isGroup ? 1 : 0,
			project_status: editForm.value.status,
			priority: editForm.value.priority,
			// percent_complete is NOT written here — project progress is always the
			// weighted rollup of task progress (server-derived); the form must never
			// overwrite it (status and progress are decoupled).
			expected_start_date: editForm.value.startDate,
			expected_end_date: editForm.value.endDate,
			customer: editForm.value.client,
			project_category: editForm.value.type,
			project_type: editForm.value.projectType || null,
			location: editForm.value.location || null,
			// company is locked/inferred server-side (§14) — not editable from the form.
			estimated_costing: Number(editForm.value.budget),
			project_manager: editForm.value.pm || null,
			...(canEditFullDay.value
				? { full_day_hours: parseFullDayHours(editForm.value.fullDayHours) }
				: {}),
			notes: editForm.value.description,
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, editForm.value);
		await adapter.update("Project", resolvedProjectId.value, payload);
		await ext.afterSave(project.value, { isNew: false });
		editing.value = false;
		projectResource.value?.reload?.();
		showToast(__("Project updated"));
	} catch (err) {
		showToast(applyEditErrors(err) ?? __("Failed to save project"), "error");
	}
}
function cancelEdit() {
	editForm.value = buildProjectEditForm(project.value);
	setEditErrors({});
	editing.value = false;
}
function onPrimary() {
	if (editing.value) saveEdit();
	else startEdit();
}

const showDeleteConfirm = ref(false);
const deleteLoading = ref(false);

function deleteProject() {
	showDeleteConfirm.value = true;
}

async function confirmDelete() {
	deleteLoading.value = true;
	try {
		await adapter.remove("Project", resolvedProjectId.value);
		showDeleteConfirm.value = false;
		await router.push("/projects");
		await nextTick();
		showToast(__("Project deleted"));
	} catch (err) {
		// Surface the server's reason (e.g. linked accounting/stock records) instead
		// of a generic failure, so the user knows exactly what blocks the delete.
		showToast(parseFrappeError(err).summary || __("Failed to delete project"), "error");
		console.error("deleteProject failed:", err);
	} finally {
		deleteLoading.value = false;
	}
}

// --- Import project template (⋯ menu) — append the category template's Work Packages / Stages
//     / Tasks onto this EXISTING project. Existing data is kept (see import_project_template).
//     Reuses `templateSummary` (already loaded from the project's category via loadTemplateSummary).
const importOpen = ref(false);

function openImportTemplate() {
	importOpen.value = true;
}
// Refresh the affected lists so the imported records appear straight away.
function onTemplateImported() {
	workPackagesResource.value?.reload?.();
	tasksResource.value?.reload?.();
	stageListRef.value?.reload?.();
	projectResource.value?.reload?.();
}

function addSubproject() {
	// Nested subprojects are not allowed — guard the action even though the
	// entry button is hidden by `isSubproject`.
	if (project.value?.parentId) return;
	if (project.value?.isGroup === false) return;
	router.push({ path: "/projects/new", query: { parentId: resolvedProjectId.value } });
}

// PTT-005 — re-seed stages from the backend BuildSuite Project Template. The
// summary (stage names + count) and the seed action both go through the backend
// so an existing project gets real Stage Planning records (the old store-fixture
// path was a silent no-op in production).
const templateSummary = ref(null);
async function loadTemplateSummary(type) {
	templateSummary.value = null;
	if (!type) return;
	try {
		const res = await fetch(
			"/api/method/buildsuite_core.utils.project.get_project_template_summary?" +
				new URLSearchParams({ project_category: type }),
			{
				credentials: "include",
				headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
			}
		);
		const data = await res.json();
		const s = data?.message || null;
		templateSummary.value = s && s.exists ? s : null;
	} catch {
		templateSummary.value = null;
	}
}
watch(() => project.value?.type, loadTemplateSummary, { immediate: true });

const {
	boqSearch,
	boqsFiltered,
	scoSearch,
	scosFiltered,
	subSearch,
	subsFiltered,
	taskProjectFilter,
	taskProjectFilterOptions,
	taskProjectNameById,
	taskSearch,
	taskStatusFilter,
	taskTypeFilter,
	taskPriorityFilter,
	taskStats,
	tasksFiltered,
	wpFiltered,
	wpProgress,
	wpProjectFilter,
	wpProjectFilterOptions,
	wpSearch,
} = useProjectDetailListFilters({
	project,
	subs,
	workPackages,
	tasks,
	scos,
	boqs,
});

// Subprojects tab + the "+ Add Subproject" button are hidden when this
// record IS itself a subproject — nested subprojects are not allowed.
const isSubproject = computed(() => !!project.value?.parentId);
const subprojectsEnabled = computed(() => !isSubproject.value && project.value?.isGroup !== false);

const projectReports = PROJECT_REPORTS;

// --- Configurable page tabs (two-level, S387) --------------------------------------------
// This project's sparse overrides of the site-wide tab template ({ tabId: shown } for tabs it
// explicitly Shows/Hides). Fetched per project; a tab left on Default follows the site template.
const tabOverrides = ref({});
async function loadTabOverrides() {
	const id = project.value?.id;
	if (!id) {
		tabOverrides.value = {};
		return;
	}
	try {
		tabOverrides.value = (await getProjectTabOverrides(id)) || {};
	} catch {
		tabOverrides.value = {};
	}
}
watch(() => project.value?.id, loadTabOverrides, { immediate: true });

// Resolve a tab: the project's own opinion (a real boolean) wins; otherwise the site default.
function tabVisible(tabId) {
	const own = tabOverrides.value[tabId];
	if (own === true || own === false) return own;
	return store.siteProjectTabVisible(tabId);
}

const tabs = computed(() => {
	// Each tab carries a count when it corresponds to a list of child records.
	// Counts render as " (N)" appended to the label. Overview / Activity have
	// no count.
	const all = [
		{ id: "overview", label: __("Overview"), count: null },
		{ id: "subprojects", label: __("Subprojects"), count: subs.value.length },
		{ id: "work-packages", label: __("Work Packages"), count: workPackages.value.length },
		{ id: "tasks", label: __("Tasks"), count: tasks.value.length },
		{ id: "stage-planning", label: __("Stage Planning"), count: stageCount.value },
		{ id: "boq", label: __("BOQ"), count: boqs.value.length },
		{ id: "scos", label: __("Scope Changes"), count: scoCountEager.value ?? scoCount.value },
		{ id: "attachments", label: __("Attachments"), count: attachmentCount.value },
		{ id: "team", label: __("Team"), count: projectTeam.value.length },
	];
	// Overview is always shown (landing + fallback). Subprojects also needs the group flag.
	// Every other tab follows its resolved (project-over-site) visibility.
	const shown = all.filter((t) => {
		if (t.id === "overview") return true;
		if (t.id === "subprojects" && !subprojectsEnabled.value) return false;
		return tabVisible(t.id);
	});
	// Installed apps' tabs (sdk.project.addTab), placed by their order.
	return withProjectTabs(shown, extensionTabContext.value);
});
// What an app's tab (and its count / when) is given.
const extensionTabContext = computed(() => ({
	project: projectForExtensions(project.value),
	projectId: resolvedProjectId.value,
}));
const activeExtensionTab = computed(() =>
	tabs.value.find((t) => t.extension && t.id === tab.value)
);

// The "..." → Page tabs modal: a three-state choice per tab (default / show / hide).
const tabSettingsOpen = ref(false);
const overriddenTabCount = computed(
	() =>
		PROJECT_TABS.filter(
			(t) => tabOverrides.value[t.id] === true || tabOverrides.value[t.id] === false
		).length
);
function openTabSettings() {
	tabSettingsOpen.value = true;
}

// Reflect the active tab in the URL hash (#tasks, #team, …) so tab changes are
// browser-history entries: Back returns to the previous tab, and a hashed URL
// deep-links straight to that tab. Overview is the bare URL (no hash).
function selectTab(id) {
	router.push({ hash: id === "overview" ? "" : "#" + id });
}
function applyHashTab() {
	const id = (route.hash || "").replace(/^#/, "");
	tab.value = tabs.value.some((t) => t.id === id) ? id : "overview";
}
watch(() => route.hash, applyHashTab, { immediate: true });
// The tab list changes after the first render: the project's own Show / Hide overrides load
// after it, a subproject drops Subprojects, and Page tabs can hide the open tab. Resolve the
// hash again so a tab that is no longer offered falls back to Overview (rather than its panel
// staying open with no tab), and a deep link to a tab this project shows opens once it is.
watch(() => tabs.value.map((t) => t.id).join("|"), applyHashTab);

const breadcrumbs = computed(() => {
	const out = [
		{ label: __("BuildSuite Core"), to: "/" },
		{ label: __("Project"), to: "/projects" },
	];
	if (parent.value) out.push({ label: parent.value.name, to: `/projects/${parent.value.id}` });
	return out;
});

const titleStatuses = computed(() =>
	project.value
		? [shownProjectStatus(project.value.status, delayedDays.value > 0), project.value.priority]
		: []
);

const teamCols = TEAM_COLS;

usePageTitle(() => project.value?.name);
</script>

<template>
	<DeskPage
		v-if="project"
		:title="project.name"
		:subtitle="project.code && project.code !== project.name ? project.code : ''"
		:breadcrumbs="breadcrumbs"
		:status="titleStatuses"
	>
		<!-- Edit + Delete buttons share the title row (DeskPage #actions slot) -->
		<template #actions>
			<ProjectActionMenu
				:resolved-project-id="resolvedProjectId"
				@edit="startEdit"
				@import-template="openImportTemplate"
				@page-tabs="openTabSettings"
				@delete="deleteProject"
			/>
		</template>

		<div>
			<!-- TASK-116 — a subproject shows a prominent, clickable "Subproject of" banner
				 linking to its master (parent) project. -->
			<ProjectParentBanner
				:project="project"
				:parent-name="parentName"
				:parent-status="parentStatus"
			/>

			<!-- Tabs (thin underline, brand-green for active) -->
			<div class="border-b border-ink-200 flex overflow-x-auto scrollbar-thin mb-0">
				<button
					v-for="t in tabs"
					:key="t.id"
					type="button"
					class="px-3 py-2 text-xs font-medium whitespace-nowrap transition-colors"
					:class="tab === t.id ? 'text-brand-600' : 'text-ink-600 hover:text-ink-900'"
					:style="
						tab === t.id
							? 'border-bottom: 2px solid currentColor; margin-bottom: -1px;'
							: 'border-bottom: 2px solid transparent; margin-bottom: -1px;'
					"
					@click="selectTab(t.id)"
				>
					{{ t.label
					}}<span v-if="t.count !== null" class="ms-1 text-ink-400 tabular-nums"
						>({{ t.count }})</span
					>
				</button>
			</div>

			<!-- ===== Tab content ===== -->

			<!-- Overview — view mode -->
			<OverviewTab
				v-if="tab === 'overview'"
				:project="project"
				:pm-name="pmName"
				:active-boq="activeBoq"
				:actual-expense="ledgerActual"
				:project-reports="projectReports"
				:delayed-days="delayedDays"
				:schedule-summary="scheduleSummary"
				:progress-bar-color="progressBarColor"
				@edit="startEdit"
			/>

			<!-- Subprojects — hidden when this record is itself a subproject -->
			<SubprojectsTab
				v-if="tab === 'subprojects' && subprojectsEnabled"
				v-model:sub-search="subSearch"
				:subs="subs"
				:subs-filtered="subsFiltered"
				:progress-bar-color="progressBarColor"
				@add="addSubproject"
			/>

			<!-- Work Packages -->
			<WorkPackagesTab
				v-if="tab === 'work-packages'"
				v-model:wp-search="wpSearch"
				v-model:wp-project-filter="wpProjectFilter"
				:project="project"
				:work-packages="workPackages"
				:wp-filtered="wpFiltered"
				:wp-progress="wpProgress"
				:wp-project-filter-options="wpProjectFilterOptions"
			/>

			<!-- Tasks -->
			<TasksTab
				v-if="tab === 'tasks'"
				v-model:task-search="taskSearch"
				v-model:task-project-filter="taskProjectFilter"
				v-model:task-status-filter="taskStatusFilter"
				v-model:task-type-filter="taskTypeFilter"
				v-model:task-priority-filter="taskPriorityFilter"
				:project="project"
				:task-stats="taskStats"
				:tasks-filtered="tasksFiltered"
				:task-project-filter-options="taskProjectFilterOptions"
				:task-project-name-by-id="taskProjectNameById"
			/>

			<!-- Stage Planning — always mounted (v-show) so @count-change fires on load
           and the tab badge populates before the user switches to this tab. -->
			<StagePlanningTab
				v-show="tab === 'stage-planning'"
				ref="stageListRef"
				:project="project"
				:resolved-project-id="resolvedProjectId"
				:stage-base-filters="stageBaseFilters"
				:template-summary="templateSummary"
				@count-change="stageCount = $event"
			/>

			<!-- BOQ -->
			<BoqTab
				v-if="tab === 'boq'"
				v-model:boq-search="boqSearch"
				:boqs="boqs"
				:boqs-filtered="boqsFiltered"
				:active-boq="activeBoq"
			/>

			<!-- SCOs -->
			<ScopeChangesTab
				v-if="tab === 'scos'"
				:resolved-project-id="resolvedProjectId"
				:sco-base-filters="scoBaseFilters"
				@count-change="scoCount = $event"
			/>

			<AttachmentsTab
				v-if="tab === 'attachments'"
				:project-id="resolvedProjectId"
				@count-change="loadFileCount(resolvedProjectId)"
			/>

			<TeamTab
				v-if="tab === 'team'"
				:project="project"
				:team="projectTeam"
				:team-cols="teamCols"
				:has-candidates="true"
				@add="openTeamModal"
				@remove="removeTeamMember"
			/>

			<!-- An installed app's tab (sdk.project.addTab) -->
			<ExtensionBoundary
				v-if="activeExtensionTab"
				:key="`${activeExtensionTab.id}:${resolvedProjectId}`"
				:extension="activeExtensionTab.extension"
			>
				<component :is="activeExtensionTab.component" v-bind="extensionTabContext" />
			</ExtensionBoundary>

			<!-- Comments / Attachments / Assignment — stub footer per CLAUDE.md §12.4 Desk convention -->
			<!-- Hidden for now (Session 44+ request) — restore by un-commenting.
      <section class="mt-8 pt-4 border-t border-ink-200">
        <div class="flex items-center gap-6 text-xs text-ink-500 flex-wrap">
          <div class="flex items-center gap-1.5">
            <svg class="w-3.5 h-3.5 text-ink-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" v-html="getWorkspaceIconPath('message-circle')" />
            <span>Comments — <span class="font-medium text-ink-700">0</span></span>
            <span class="text-ink-400 italic ms-1">stub</span>
          </div>
          <div class="flex items-center gap-1.5">
            <svg class="w-3.5 h-3.5 text-ink-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" v-html="getWorkspaceIconPath('paperclip')" />
            <span>Attachments — <span class="font-medium text-ink-700">0</span></span>
            <span class="text-ink-400 italic ms-1">stub</span>
          </div>
          <div class="flex items-center gap-1.5">
            <svg class="w-3.5 h-3.5 text-ink-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" v-html="getWorkspaceIconPath('users')" />
            <span>Assigned to —</span>
            <UserAvatar :user-id="project.pm" size="xs" />
          </div>
        </div>
      </section>
      -->
		</div>

		<ProjectEditModal
			:open="editing"
			:project="project"
			:edit-form="editForm"
			:errors="editErrors"
			:is-subproject="isSubproject"
			:subs-count="subs.length"
			:is-multi-company="store.isMultiCompany"
			:ext-context="ext.context"
			:can-edit-full-day="canEditFullDay"
			:company-full-day="companyFullDay"
			:full-day-error="fullDayError"
			@close="cancelEdit"
			@save="saveEdit"
			@clear-error="clearEditError"
		/>

		<ProjectTeamMemberModal
			:open="teamModalOpen"
			:project-name="project?.name || ''"
			:exclude-users="excludeTeamUsers"
			:model-value="teamPickUserId"
			:saving="teamSaving"
			:error="teamError"
			@update:model-value="(value) => (teamPickUserId = value)"
			@close="closeTeamModal"
			@confirm="confirmAddMember"
		/>

		<!-- Delete confirmation dialog -->
		<ConfirmDialog
			v-model:open="showDeleteConfirm"
			:title="__('Delete project')"
			:message="
				__(
					'Delete \'{0}\' and all its subprojects, work packages, and tasks? This cannot be undone.',
					[project?.name]
				)
			"
			:confirm-label="__('Delete')"
			:destructive="true"
			:loading="deleteLoading"
			@confirm="confirmDelete"
		/>

		<!-- Import project template — append the category template's layers onto this project -->
		<ProjectImportTemplateModal
			v-model:import-open="importOpen"
			:project="project"
			:resolved-project-id="resolvedProjectId"
			:template-summary="templateSummary"
			@imported="onTemplateImported"
		/>

		<!-- Page tabs — per-project override of the site tab template (three states per tab) -->
		<ProjectTabSettingsModal
			v-model:tab-settings-open="tabSettingsOpen"
			:project="project"
			:tab-overrides="tabOverrides"
			:subprojects-enabled="subprojectsEnabled"
			@saved="(overrides) => (tabOverrides = overrides)"
		/>
	</DeskPage>

	<AccessDenied
		v-else-if="accessDenied"
		:title="__('You don\'t have access to this project')"
		back-to="/projects"
		:back-label="__('Back to Projects')"
	/>

	<div v-else class="px-6 py-20 text-center">
		<div class="text-ink-400 mb-3">{{ __("Project not found") }}</div>
		<RouterLink to="/projects" class="desk-link text-sm">{{
			__("Back to projects")
		}}</RouterLink>
	</div>
</template>
