<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
// Project Detail — Desk-styled (CLAUDE.md §12.4 destination: Desk in production).
// All computed properties, actions, and store calls are preserved exactly from the
// pre-rebuild version. Only markup and styling change.

import { ref, computed, watch, nextTick } from "vue";
import { __, flowArrow } from "@/utils/translate";
import { getFullDayHours } from "@/data/companyApi";
import { parseFullDayHours, FULL_DAY_HOURS_RULE } from "@/utils/fullDay";
import AccessDenied from "@/components/AccessDenied.vue";
import { isPermissionDenied, parseFrappeError } from "@/utils/frappeError";
import { useRouter, useRoute, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { useFormErrors } from "@/composables/useFormErrors";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
import StatusBadge from "@/components/StatusBadge.vue";
import UserAvatar from "@/components/UserAvatar.vue";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import { importProjectTemplate } from "@/data/projectTemplateApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskList from "@/components/desk/DeskList.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import DocTypeListView from "@/components/doctype/DocTypeListView.vue";
import { createDataAdapter } from "@/data/adapters";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { docFields } from "@/sdk/registry";
import { getProjectActualExpense } from "@/data/projectActualApi";
import { addProjectTeamMember, removeProjectTeamMember } from "@/data/projectTeamApi";
import { PROJECT_TABS } from "@/data/projectTabs";
import { getProjectTabOverrides, setProjectTabOverrides } from "@/data/projectSettingsApi";
import { toDateInputValue } from "@/utils/dateInput";
import { shownProjectStatus } from "@/utils/projectStatus";
import { fmtINR, fmtCompactINR, fmtDate } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import ProjectEditModal from "@/views/project-detail/ProjectEditModal.vue";
import ProjectTeamMemberModal from "@/views/project-detail/ProjectTeamMemberModal.vue";
import OverviewTab from "@/views/project-detail/tabs/OverviewTab.vue";
import AttachmentsTab from "@/views/project-detail/tabs/AttachmentsTab.vue";
import TeamTab from "@/views/project-detail/tabs/TeamTab.vue";
import {
	BOQ_COLS,
	PROJECT_REPORTS,
	SCO_COLS,
	SUB_COLS,
	TASK_COLS,
	TEAM_COLS,
	WP_COLS,
} from "@/views/project-detail/projectDetailConfig";
import { useProjectDetailListFilters } from "@/views/project-detail/useProjectDetailListFilters";

const props = defineProps({ id: String });
const router = useRouter();
const route = useRoute();
const store = useDataStore();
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
// Title-row ⋯ menu — Delete lives here (matches prototype S299; Edit stays visible).
const menuOpen = ref(false);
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

// Schedule helpers — elapsed / total / remaining days, plus a planned-progress
// % that we render alongside actual progress in the Overview hero so the user
// sees expected-vs-actual at a glance.
const scheduleSummary = computed(() => {
	const p = project.value;
	if (!p || !p.startDate || !p.endDate) return null;
	const start = new Date(p.startDate).getTime();
	const end = new Date(p.endDate).getTime();
	const today = new Date().getTime();
	const total = end - start;
	if (total <= 0) return null;
	const totalDays = Math.ceil(total / 86400000);
	const elapsedRaw = today - start;
	const elapsedDays = Math.max(0, Math.min(totalDays, Math.ceil(elapsedRaw / 86400000)));
	const remainingDays = Math.max(0, Math.ceil((end - today) / 86400000));
	const elapsedPct = Math.max(0, Math.min(100, (elapsedRaw / total) * 100));
	return { totalDays, elapsedDays, remainingDays, elapsedPct };
});

// Days the project is running behind expected schedule. Same logic as the
// Project Dashboard helper — larger of progress-slip and calendar overrun.
const delayedDays = computed(() => {
	const p = project.value;
	if (!p || !p.endDate) return 0;
	const today = new Date();
	const end = new Date(p.endDate).getTime();
	const overdueDays =
		today.getTime() > end && p.progress < 100
			? Math.ceil((today.getTime() - end) / 86400000)
			: 0;
	// Progress slip needs a planned span; a project with only an end date can still be overdue.
	if (!p.startDate) return overdueDays;
	const start = new Date(p.startDate).getTime();
	const total = end - start;
	if (total <= 0) return overdueDays;
	const totalDays = total / 86400000;
	const elapsed = Math.max(0, today.getTime() - start);
	const expectedPct = Math.min(100, (elapsed / total) * 100);
	const progressSlip =
		expectedPct > p.progress ? Math.ceil(((expectedPct - p.progress) / 100) * totalDays) : 0;
	return Math.max(progressSlip, overdueDays);
});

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
const TEAM_COLORS = [
	"bg-brand-600",
	"bg-info-600",
	"bg-violet-600",
	"bg-amber-600",
	"bg-rose-600",
	"bg-emerald-600",
];
function initialsOf(name) {
	return (
		String(name || "?")
			.trim()
			.split(/\s+/)
			.map((w) => w[0])
			.slice(0, 2)
			.join("")
			.toUpperCase() || "?"
	);
}
function colorOf(id) {
	let h = 0;
	for (const ch of String(id)) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
	return TEAM_COLORS[h % TEAM_COLORS.length];
}
// Resolve each team member's persona (the "Role" column) from their User record.
// The Project Team child row only carries user + full_name, so the human-readable
// role lives on the User's `persona` custom field — same as the prototype shows.
const teamUserIds = computed(() =>
	(project.value?.teamMembers || []).map((m) => m.user).filter(Boolean)
);
const teamUsersResource = ref(null);
watch(
	teamUserIds,
	(ids) => {
		if (!ids.length) {
			teamUsersResource.value = null;
			return;
		}
		teamUsersResource.value = adapter.list("User", {
			fields: ["name", "persona"],
			filters: [["name", "in", ids]],
			pageLength: ids.length,
			cache: `buildsuite-team-personas:${ids.slice().sort().join(",")}`,
			transform: (rows) => rows.map((r) => ({ name: r?.name, persona: r?.persona || "" })),
		});
	},
	{ immediate: true }
);
const teamPersonaMap = computed(() => {
	const raw = teamUsersResource.value?.data;
	const rows = Array.isArray(raw) ? raw : Array.isArray(raw?.value) ? raw.value : [];
	const map = {};
	for (const r of rows) map[r.name] = r.persona;
	return map;
});
const projectTeam = computed(() =>
	(project.value?.teamMembers || []).map((m) => ({
		id: m.user,
		name: m.fullName || m.user,
		role: teamPersonaMap.value[m.user] || "", // the user's persona, e.g. "Project Manager"
		initials: initialsOf(m.fullName || m.user),
		color: colorOf(m.user),
	}))
);

// Users already on the team (+ the PM) — excluded from the add picker.
const excludeTeamUsers = computed(() => {
	const ids = projectTeam.value.map((m) => m.id);
	if (project.value?.pm) ids.push(project.value.pm);
	return Array.from(new Set(ids));
});

// Add-team-member modal state.
const teamModalOpen = ref(false);
const teamPickUserId = ref("");
const teamSaving = ref(false);
const teamError = ref("");
function openTeamModal() {
	teamPickUserId.value = "";
	teamError.value = "";
	teamModalOpen.value = true;
}
function closeTeamModal() {
	teamModalOpen.value = false;
}
async function confirmAddMember() {
	if (!teamPickUserId.value) return;
	teamSaving.value = true;
	teamError.value = "";
	try {
		await addProjectTeamMember(resolvedProjectId.value, teamPickUserId.value);
		teamModalOpen.value = false;
		projectResource.value?.reload?.();
		showToast(__("Team member added"));
	} catch (err) {
		teamError.value = err?.message || __("Failed to add team member");
	} finally {
		teamSaving.value = false;
	}
}
async function removeTeamMember(userId) {
	if (!userId) return;
	const m = projectTeam.value.find((x) => x.id === userId);
	const ok = await confirmDialog({
		title: __("Remove team member"),
		message: __("Remove {0} from this project's team?", [m?.name || userId]),
		confirmLabel: __("Remove"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await removeProjectTeamMember(resolvedProjectId.value, userId);
		projectResource.value?.reload?.();
		showToast(__("Team member removed"));
	} catch (err) {
		showToast(err?.message || __("Failed to remove team member"), "error");
	}
}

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
	() => store.isAdmin || (!!project.value?.pm && project.value.pm === store.user?.id)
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
const importSaving = ref(false);
const importOpts = ref({ workPackages: true, stages: true, tasks: true });

function openImportTemplate() {
	importOpts.value = { workPackages: true, stages: true, tasks: true };
	importOpen.value = true;
}
const importDisabled = computed(
	() =>
		importSaving.value ||
		!(importOpts.value.workPackages || importOpts.value.stages || importOpts.value.tasks)
);
async function runImportTemplate() {
	importSaving.value = true;
	try {
		const r = await importProjectTemplate(resolvedProjectId.value, importOpts.value);
		importOpen.value = false;
		showToast(
			__("Imported {0} work packages, {1} tasks and {2} stages.", [
				r.work_packages,
				r.tasks,
				r.stages,
			])
		);
		// Refresh the affected lists so the imported records appear straight away.
		workPackagesResource.value?.reload?.();
		tasksResource.value?.reload?.();
		stageListRef.value?.reload?.();
		projectResource.value?.reload?.();
	} catch (err) {
		showToast(parseFrappeError(err).summary || __("Failed to import template"), "error");
	} finally {
		importSaving.value = false;
	}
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

async function seedFromTemplate() {
	if (!templateSummary.value) return;
	const n = templateSummary.value.stage_count;
	const ok = await confirmDialog({
		title: __("Seed default stages"),
		message: __(
			"Seed {0} default stages from the {1} template?\n\nThis creates {0} stages on top of any existing ones — it does not replace or merge.",
			[n, project.value.type]
		),
		confirmLabel: __("Seed stages"),
	});
	if (!ok) return;
	try {
		const body = new URLSearchParams({ project: resolvedProjectId.value });
		const res = await fetch(
			"/api/method/buildsuite_core.utils.project.seed_stages_from_template",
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
		const data = await res.json().catch(() => ({}));
		if (!res.ok) throw new Error(data?.exception || data?.exc_type || `HTTP ${res.status}`);
		showToast(__("Seeded {0} stages", [data?.message?.seeded ?? n]));
		stageListRef.value?.reload();
	} catch (err) {
		showToast(err.message || __("Failed to seed stages"), "error");
	}
}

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

// Visual-only stage status derivation. Same logic as StagePlanningsView; kept
// inline here to avoid an extra import for one helper. NO Stage Review aggregation.
const TODAY_STR = new Date().toISOString().slice(0, 10);
function stageStatus(s) {
	if (!s.planned_start && !s.planned_end) return "Not Started";
	if (s.planned_start && TODAY_STR < s.planned_start) return "Not Started";
	if (s.planned_end && TODAY_STR > s.planned_end) return "Complete";
	return "In Progress";
}
function stageStatusClass(s) {
	if (s === "Complete") return "bg-success-50 text-success-700";
	if (s === "In Progress") return "bg-info-50 text-info-700";
	return "bg-ink-100 text-ink-600";
}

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
	return all.filter((t) => {
		if (t.id === "overview") return true;
		if (t.id === "subprojects" && !subprojectsEnabled.value) return false;
		return tabVisible(t.id);
	});
});

// The "..." → Page tabs modal: a three-state choice per tab (default / show / hide).
const tabSettingsOpen = ref(false);
const tabChoices = ref({});
const savingTabs = ref(false);
const overriddenTabCount = computed(
	() =>
		PROJECT_TABS.filter(
			(t) => tabOverrides.value[t.id] === true || tabOverrides.value[t.id] === false
		).length
);
function tabChoiceOf(id) {
	const own = tabOverrides.value[id];
	return own === true ? "show" : own === false ? "hide" : "default";
}
function openTabSettings() {
	const c = {};
	for (const t of PROJECT_TABS) c[t.id] = tabChoiceOf(t.id);
	tabChoices.value = c;
	tabSettingsOpen.value = true;
}
async function saveTabSettings() {
	savingTabs.value = true;
	const overrides = {};
	for (const t of PROJECT_TABS) {
		const c = tabChoices.value[t.id];
		if (c === "show") overrides[t.id] = true;
		else if (c === "hide") overrides[t.id] = false;
	}
	try {
		tabOverrides.value = (await setProjectTabOverrides(project.value.id, overrides)) || {};
		tabSettingsOpen.value = false;
		showToast(__("Project tabs updated"), "success");
	} catch (e) {
		showToast(e.message || __("Could not update tabs"), "error");
	} finally {
		savingTabs.value = false;
	}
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

// Schedule-based variance + progress-bar color, same as the list view.
const today = new Date();
function scheduleVariance(p) {
	const start = new Date(p.startDate).getTime();
	const end = new Date(p.endDate).getTime();
	const total = end - start;
	if (total <= 0) return 0;
	const elapsed = Math.max(0, Math.min(total, today.getTime() - start));
	const expected = (elapsed / total) * 100;
	if (expected <= 0) return 0;
	return ((expected - p.progress) / expected) * 100;
}
function progressBarColor(p) {
	if (!p) return "bg-ink-300";
	const v = scheduleVariance(p);
	if (v > 15) return "bg-danger-500";
	if (v > 5) return "bg-warning-500";
	return "bg-success-500";
}

const subCols = SUB_COLS;
const wpCols = WP_COLS;
const taskCols = TASK_COLS;
const boqCols = BOQ_COLS;
const scoCols = SCO_COLS;
const teamCols = TEAM_COLS;

function onSubRowClick(row) {
	router.push(`/projects/${row.id}`);
}
function onWpRowClick(row) {
	router.push(`/work-packages/${row.id}`);
}
function onTaskRowClick(row) {
	router.push(`/tasks/${row.id}`);
}
function onBoqRowClick(row) {
	router.push(`/boq/${row.id}`);
}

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
			<!-- Schedule + Edit stay visible; Delete moves behind a ⋯ menu (matches prototype
			     S299 — Edit is reached constantly, Delete happens once in a project's life). -->
			<RouterLink
				:to="`/schedule?project=${resolvedProjectId}`"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 inline-flex items-center gap-1.5"
				style="border-radius: 6px"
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
				{{ __("Schedule") }}
			</RouterLink>
			<button
				v-if="canEdit('project')"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="startEdit"
			>
				{{ __("Edit") }}
			</button>
			<div v-if="canEdit('project') || canDelete('project')" class="relative">
				<button
					type="button"
					class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-600 flex items-center"
					style="border-radius: 6px"
					aria-haspopup="menu"
					:aria-expanded="menuOpen"
					:title="__('More actions')"
					@click="menuOpen = !menuOpen"
				>
					<svg
						class="w-3.5 h-3.5"
						viewBox="0 0 24 24"
						fill="currentColor"
						aria-hidden="true"
					>
						<circle cx="5" cy="12" r="1.6" />
						<circle cx="12" cy="12" r="1.6" />
						<circle cx="19" cy="12" r="1.6" />
					</svg>
				</button>
				<div v-if="menuOpen" class="fixed inset-0 z-30" @click="menuOpen = false"></div>
				<div
					v-if="menuOpen"
					class="absolute end-0 top-full mt-1 w-44 bg-white border border-ink-200 shadow-fp-lg z-40 py-1"
					style="border-radius: 8px"
					role="menu"
				>
					<button
						v-if="canEdit('project')"
						type="button"
						role="menuitem"
						class="w-full text-start px-3 py-1.5 text-xs text-ink-700 hover:bg-ink-50"
						@click="
							menuOpen = false;
							openImportTemplate();
						"
					>
						{{ __("Import project template") }}
					</button>
					<button
						v-if="canEdit('project')"
						type="button"
						role="menuitem"
						class="w-full text-start px-3 py-1.5 text-xs text-ink-700 hover:bg-ink-50"
						@click="
							menuOpen = false;
							openTabSettings();
						"
					>
						{{ __("Page tabs") }}
					</button>
					<div
						v-if="canEdit('project') && canDelete('project')"
						class="my-1 border-t border-ink-100"
					></div>
					<button
						v-if="canDelete('project')"
						type="button"
						role="menuitem"
						class="w-full text-start px-3 py-1.5 text-xs text-danger-700 hover:bg-danger-50"
						@click="
							menuOpen = false;
							deleteProject();
						"
					>
						{{ __("Delete project") }}
					</button>
				</div>
			</div>
		</template>

		<div>
			<!-- TASK-116 — a subproject shows a prominent, clickable "Subproject of" banner
				 linking to its master (parent) project. -->
			<button
				v-if="project.parentId"
				type="button"
				class="mb-3 w-full flex items-center gap-2 px-3 py-2 bg-brand-50 border border-brand-200 rounded-lg text-start hover:bg-brand-100 transition-colors group"
				@click="router.push(`/projects/${project.parentId}`)"
			>
				<svg
					class="w-4 h-4 text-brand-700 flex-shrink-0"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1.8"
					stroke-linecap="round"
					stroke-linejoin="round"
					aria-hidden="true"
					v-html="getWorkspaceIconPath('building-2')"
				/>
				<span class="text-xs text-ink-600">{{ __("Subproject of") }}</span>
				<span
					class="text-sm font-semibold text-ink-900 group-hover:text-brand-700 transition-colors truncate"
					>{{ parentName }}</span
				>
				<StatusBadge
					v-if="parentStatus"
					:status="parentStatus"
					size="xs"
					class="flex-shrink-0"
				/>
				<span class="ms-auto text-brand-700 text-xs flex-shrink-0">{{
					__("Open parent →")
				}}</span>
			</button>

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
			<div v-if="tab === 'subprojects' && subprojectsEnabled" class="pt-4">
				<div class="flex items-center gap-2 mb-2">
					<span class="text-xs text-ink-500">
						<span class="text-ink-900 font-medium"
							>{{ subs.length }}
							{{ subs.length === 1 ? __("subproject") : __("subprojects") }}</span
						>
					</span>
					<button
						v-if="canCreate('project')"
						type="button"
						class="desk-save-btn ms-auto"
						@click="addSubproject"
					>
						{{ __("+ New Subproject") }}
					</button>
				</div>
				<DeskList
					v-model="subSearch"
					:rows="subsFiltered"
					:columns="subCols"
					row-key="id"
					ext-doctype="Project"
					:search-placeholder="__('Search subprojects…')"
					@row-click="onSubRowClick"
				>
					<template #cell-code="{ row }">
						<DeskLink
							:to="`/projects/${row.id}`"
							@click.stop
							class="font-mono text-xs"
							>{{ row.code }}</DeskLink
						>
					</template>
					<template #cell-name="{ row }">
						<span class="text-ink-900 font-medium">{{ row.name }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge :status="row.status" />
					</template>
					<template #cell-budget="{ row }">
						<span class="tabular-nums">{{ fmtCompactINR(row.budget) }}</span>
					</template>
					<template #cell-progress="{ row }">
						<div class="flex items-center justify-end gap-2">
							<div
								class="w-14 h-1.5 bg-ink-100 overflow-hidden"
								style="border-radius: 2px"
							>
								<div
									class="h-full"
									:class="progressBarColor(row)"
									:style="`width:${row.progress}%`"
								></div>
							</div>
							<span class="text-xs tabular-nums w-8 text-end"
								>{{ row.progress }}%</span
							>
						</div>
					</template>
					<template #cell-pm="{ row }">
						<UserAvatar :user-id="row.pm" size="xs" />
					</template>
					<template #empty>
						<div class="text-sm text-ink-500">
							{{ __("No subprojects yet ·") }}
							<DeskLink @click="addSubproject">{{
								__("Create the first one →")
							}}</DeskLink>
						</div>
					</template>
				</DeskList>
			</div>

			<!-- Work Packages -->
			<div v-if="tab === 'work-packages'" class="pt-4">
				<div class="flex items-center gap-2 mb-2">
					<span class="text-xs text-ink-500">
						{{ workPackages.length }}
						{{ workPackages.length === 1 ? __("package") : __("packages") }} ·
						{{ __("avg progress") }}
						<span class="text-ink-900 font-medium">{{ wpProgress }}%</span>
					</span>
					<RouterLink
						v-if="canCreate('workPackage')"
						:to="{ name: 'wp-new', query: { projectId: project.id } }"
						class="desk-save-btn ms-auto"
						>{{ __("+ Add Work Package") }}</RouterLink
					>
				</div>
				<DeskList
					v-model="wpSearch"
					:rows="wpFiltered"
					:columns="wpCols"
					row-key="id"
					ext-doctype="Work Package"
					:search-placeholder="__('Search work packages…')"
					@row-click="onWpRowClick"
				>
					<template #filter-chips>
						<DeskSelect v-model="wpProjectFilter" class="!w-52">
							<option value="">{{ __("Project: Any") }}</option>
							<option v-for="p in wpProjectFilterOptions" :key="p.id" :value="p.id">
								{{ p.name }}
							</option>
						</DeskSelect>
					</template>
					<template #cell-code="{ row }">
						<DeskLink
							:to="`/work-packages/${row.id}`"
							@click.stop
							class="font-mono text-xs"
							>{{ row.code }}</DeskLink
						>
					</template>
					<template #cell-name="{ row }">
						<span class="text-ink-900 font-medium">{{ row.name }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge :status="row.status" />
					</template>
					<template #cell-budget="{ row }">
						<span class="tabular-nums">{{ fmtCompactINR(row.budget) }}</span>
					</template>
					<template #cell-progress="{ row }">
						<div class="flex items-center justify-end gap-2">
							<div
								class="w-14 h-1.5 bg-ink-100 overflow-hidden"
								style="border-radius: 2px"
							>
								<div
									class="h-full bg-success-500"
									:style="`width:${row.progress}%`"
								></div>
							</div>
							<span class="text-xs tabular-nums w-8 text-end"
								>{{ row.progress }}%</span
							>
						</div>
					</template>
					<template #cell-timeline="{ row }">
						<span class="text-xs text-ink-500 whitespace-nowrap"
							>{{ fmtDate(row.startDate) }} <span class="bidi-arrow">→</span>
							{{ fmtDate(row.endDate) }}</span
						>
					</template>
					<template #empty>
						<div class="text-sm text-ink-500">{{ __("No work packages yet.") }}</div>
					</template>
				</DeskList>
			</div>

			<!-- Tasks -->
			<div v-if="tab === 'tasks'" class="pt-4">
				<div class="flex items-center gap-2 mb-2">
					<span class="text-xs text-ink-500">
						<span class="text-ink-900 font-medium"
							>{{ taskStats.total }} {{ __("tasks") }}</span
						>
						· {{ taskStats.completed }} {{ __("completed") }} ·
						{{ taskStats.inProgress }} {{ __("in progress") }} ·
						{{ taskStats.yetToStart }} {{ __("yet to start") }}
					</span>
					<RouterLink
						v-if="canCreate('task')"
						:to="{ name: 'task-new', query: { projectId: project.id } }"
						class="desk-save-btn ms-auto"
						>{{ __("+ Add Task") }}</RouterLink
					>
				</div>
				<DeskList
					v-model="taskSearch"
					:rows="tasksFiltered"
					:columns="taskCols"
					row-key="id"
					ext-doctype="Task"
					:search-placeholder="__('Search tasks…')"
					@row-click="onTaskRowClick"
				>
					<template #filter-chips>
						<DeskSelect v-model="taskProjectFilter" class="!w-52">
							<option value="">{{ __("Project: Any") }}</option>
							<option
								v-for="p in taskProjectFilterOptions"
								:key="p.id"
								:value="p.id"
							>
								{{ p.name }}
							</option>
						</DeskSelect>
						<DeskSelect v-model="taskStatusFilter" class="!w-40">
							<option value="">{{ __("Status: Any") }}</option>
							<option value="Yet To Start">{{ __("Yet To Start") }}</option>
							<option value="In Progress">{{ __("In Progress") }}</option>
							<option value="In Delay">{{ __("In Delay") }}</option>
							<option value="Completed">{{ __("Completed") }}</option>
							<option value="Blocked">{{ __("Blocked") }}</option>
						</DeskSelect>
						<DeskSelect v-model="taskTypeFilter" class="!w-40">
							<option value="">{{ __("Task Type: Any") }}</option>
							<option value="Activity">{{ __("Activity") }}</option>
							<option value="Milestone">{{ __("Milestone") }}</option>
							<option value="Inspection">{{ __("Inspection") }}</option>
						</DeskSelect>
						<DeskSelect v-model="taskPriorityFilter" class="!w-36">
							<option value="">{{ __("Priority: Any") }}</option>
							<option value="Low">{{ __("Low") }}</option>
							<option value="Medium">{{ __("Medium") }}</option>
							<option value="High">{{ __("High") }}</option>
						</DeskSelect>
					</template>
					<template #cell-name="{ row }">
						<DeskLink
							:to="`/tasks/${row.id}`"
							@click.stop
							class="text-ink-900 hover:text-ink-900"
							>{{ row.name }}</DeskLink
						>
					</template>
					<template #cell-project="{ row }">
						<DeskLink
							v-if="row.projectId"
							:to="`/projects/${row.projectId}`"
							@click.stop
							class="text-xs text-ink-900 hover:text-ink-900"
							>{{
								taskProjectNameById.get(row.projectId) || row.projectId
							}}</DeskLink
						>
						<span v-else class="text-xs text-ink-500">—</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge :status="row.status" />
					</template>
					<template #cell-priority="{ row }">
						<StatusBadge :status="row.priority" size="xs" />
					</template>
					<template #cell-task_type="{ row }">
						<StatusBadge :status="row.task_type || 'Activity'" size="xs" />
					</template>
					<template #cell-assignee="{ row }">
						<UserAvatar :user-id="row.assignee" size="xs" />
					</template>
					<template #cell-endDate="{ row }">
						<span class="text-xs text-ink-500">{{ fmtDate(row.endDate) }}</span>
					</template>
					<template #cell-progress="{ row }">
						<div class="flex items-center justify-end gap-2">
							<div
								class="w-14 h-1.5 bg-ink-100 overflow-hidden"
								style="border-radius: 2px"
							>
								<div
									class="h-full"
									:class="
										row.progress === 100 ? 'bg-success-500' : 'bg-info-500'
									"
									:style="`width:${row.progress}%`"
								></div>
							</div>
							<span class="text-xs tabular-nums w-8 text-end"
								>{{ row.progress }}%</span
							>
						</div>
					</template>
					<template #empty>
						<div class="text-sm text-ink-500">
							{{ __("No tasks yet ·") }}
							<RouterLink
								:to="{ name: 'task-new', query: { projectId: project.id } }"
								class="desk-link"
								>{{ __("Create the first task →") }}</RouterLink
							>
						</div>
					</template>
				</DeskList>
			</div>

			<!-- Stage Planning — always mounted (v-show) so @count-change fires on load
           and the tab badge populates before the user switches to this tab. -->
			<div v-show="tab === 'stage-planning'" class="pt-4">
				<DocTypeListView
					ref="stageListRef"
					doctype="Stage Planning"
					:field-order="[
						'stage_name',
						'description',
						'planned_start',
						'planned_end',
						'task_count',
						'completed_task_count',
						'planned_task_count',
						'workflow_state',
					]"
					:columns="[
						{
							key: 'stage_name',
							label: __('Stage'),
							fields: ['stage_name', 'description'],
						},
						{ key: 'planned_start', label: __('Start') },
						{ key: 'planned_end', label: __('End') },
						{
							key: 'planned_task_count',
							label: __('Tasks'),
							fields: ['completed_task_count', 'task_count'],
						},
						{
							key: '_status',
							label: __('Status'),
							fields: ['planned_start', 'planned_end', 'workflow_state'],
						},
						{ key: '_open', label: '', fields: ['name'], align: 'right' },
					]"
					:base-filters="stageBaseFilters"
					:search-fields="['stage_name', 'name']"
					cache-key="buildsuite-stage-planning-project-tab-v2"
					row-key="name"
					initial-order-by="planned_start asc"
					:search-placeholder="__('Search stages…')"
					:compact="true"
					@row-click="(row) => router.push('/stage-plannings/' + row.name)"
					@count-change="stageCount = $event"
				>
					<template #actions>
						<RouterLink
							v-if="canCreate('stagePlanning')"
							:to="{ name: 'stage-planning-new', query: { projectId: project.id } }"
							class="desk-save-btn"
							>{{ __("+ Add Stage") }}</RouterLink
						>
					</template>

					<template #cell-stage_name="{ row }">
						<span class="text-ink-900 font-medium">{{ row.stage_name }}</span>
						<div
							v-if="row.description"
							class="text-[11px] text-ink-500 truncate mt-0.5"
						>
							{{ row.description }}
						</div>
					</template>
					<template #cell-planned_start="{ row }">
						<span class="text-xs text-ink-700">{{
							fmtDate(row.planned_start) || "—"
						}}</span>
					</template>
					<template #cell-planned_end="{ row }">
						<span class="text-xs text-ink-700">{{
							fmtDate(row.planned_end) || "—"
						}}</span>
					</template>
					<template #cell-planned_task_count="{ row }">
						<span
							class="text-xs text-ink-700 tabular-nums"
							:title="__('Completed tasks / total tasks in stage')"
							>{{ row.completed_task_count || 0 }} / {{ row.task_count || 0 }}</span
						>
					</template>
					<template #cell-_status="{ row }">
						<span class="inline-flex items-center gap-1">
							<span
								class="text-[10px] px-1.5 py-0.5 font-medium"
								style="border-radius: 2px"
								:class="stageStatusClass(stageStatus(row))"
								>{{ __(stageStatus(row)) }}</span
							>
							<StatusBadge
								v-if="row.workflow_state"
								:status="row.workflow_state"
								size="xs"
							/>
						</span>
					</template>
					<template #cell-_open="{ row }">
						<DeskLink
							:to="`/stage-plannings/${row.name}`"
							@click.stop
							class="text-xs"
							>{{ __("Open →") }}</DeskLink
						>
					</template>

					<template #empty>
						<div class="py-4">
							<div class="text-sm text-ink-500 italic mb-3">
								{{ __("No stages planned yet.") }}
							</div>
							<div v-if="templateSummary" class="flex items-center gap-2 flex-wrap">
								<button
									v-if="canCreate('stagePlanning')"
									type="button"
									class="desk-save-btn"
									@click="seedFromTemplate"
								>
									{{ __("+ Seed from {0} template", [project.type]) }}
								</button>
								<RouterLink
									v-if="canCreate('stagePlanning')"
									:to="{
										name: 'stage-planning-new',
										query: { projectId: project.id },
									}"
									class="desk-link text-xs"
								>
									{{ __("or plan one manually →") }}
								</RouterLink>
								<div class="basis-full text-[11px] text-ink-500 mt-1">
									{{
										__("Will seed {0} stages —", [templateSummary.stage_count])
									}}
									{{ templateSummary.stage_names.join(` ${flowArrow()} `) }}.
								</div>
							</div>
							<div v-else class="flex items-center gap-2 flex-wrap">
								<RouterLink
									v-if="canCreate('stagePlanning')"
									:to="{
										name: 'stage-planning-new',
										query: { projectId: project.id },
									}"
									class="desk-save-btn"
								>
									{{ __("+ Plan first stage") }}
								</RouterLink>
								<div class="basis-full text-[11px] text-ink-500 mt-1 italic">
									{{
										__(
											'No template configured for project type "{0}" — plan stages manually.',
											[project.type]
										)
									}}
								</div>
							</div>
						</div>
					</template>
				</DocTypeListView>
			</div>

			<!-- BOQ -->
			<div v-if="tab === 'boq'" class="pt-4">
				<div class="flex items-center gap-2 mb-2">
					<span class="text-xs text-ink-500">
						{{ boqs.length }}
						{{ boqs.length === 1 ? __("BOQ revision") : __("BOQ revisions") }}
						<template v-if="activeBoq">
							· {{ __("active:") }}
							<DeskLink :to="`/boq/${activeBoq.id}`" class="font-mono">{{
								activeBoq.id
							}}</DeskLink>
							({{ fmtCompactINR(activeBoq.totals.planned) }} {{ __("planned") }} ·
							{{ fmtCompactINR(activeBoq.totals.actual) }} {{ __("actual") }})
						</template>
					</span>
					<RouterLink
						to="/boq"
						class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1 border border-ink-200 bg-white ms-auto"
						style="border-radius: 2px"
						>{{ __("Open BOQ module →") }}</RouterLink
					>
				</div>
				<DeskList
					v-model="boqSearch"
					:rows="boqsFiltered"
					:columns="boqCols"
					row-key="id"
					ext-doctype="BOQ"
					:search-placeholder="__('Search BOQ revisions…')"
					@row-click="onBoqRowClick"
				>
					<template #cell-id="{ row }">
						<DeskLink :to="`/boq/${row.id}`" @click.stop class="font-mono text-xs">{{
							row.id
						}}</DeskLink>
					</template>
					<template #cell-title="{ row }">
						<span class="text-ink-900 text-xs">{{ row.title }}</span>
					</template>
					<template #cell-revision="{ row }">
						<span class="font-mono text-xs">R{{ row.revision }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge :status="row.status" />
					</template>
					<template #cell-sourceScoId="{ row }">
						<span class="text-xs font-mono text-ink-500">{{
							row.sourceScoId || "—"
						}}</span>
					</template>
					<template #cell-planned="{ row }">
						<span class="tabular-nums">{{ fmtCompactINR(row.totals.planned) }}</span>
					</template>
					<template #cell-actual="{ row }">
						<span class="tabular-nums text-ink-700">{{
							fmtCompactINR(row.totals.actual)
						}}</span>
					</template>
					<template #cell-preparedDate="{ row }">
						<span class="text-xs text-ink-500">{{ fmtDate(row.preparedDate) }}</span>
					</template>
					<template #empty>
						<div class="text-sm text-ink-500">
							{{ __("No BOQ on this project ·") }}
							<RouterLink to="/boq" class="desk-link">{{
								__("Create one in the BOQ module →")
							}}</RouterLink>
						</div>
					</template>
				</DeskList>
			</div>

			<!-- SCOs -->
			<div v-if="tab === 'scos'" class="pt-4">
				<DocTypeListView
					doctype="Scope Change Order"
					:field-order="[
						'title',
						'type',
						'impact',
						'recoverable',
						'status',
						'raised_date',
					]"
					:columns="[
						{ key: 'name', label: __('ID') },
						{ key: 'title', label: __('Title') },
						{ key: 'type', label: __('Type') },
						{ key: 'impact', label: __('Impact'), align: 'right' },
						{ key: 'status', label: __('Status') },
						{ key: 'raised_date', label: __('Date') },
					]"
					:base-filters="scoBaseFilters"
					:search-fields="['title', 'name']"
					cache-key="buildsuite-sco-project-tab"
					row-key="name"
					initial-order-by="creation desc"
					:search-placeholder="__('Search scope changes…')"
					:compact="true"
					@row-click="(row) => router.push('/sco/' + row.name)"
					@count-change="scoCount = $event"
				>
					<template #actions>
						<RouterLink
							v-if="canCreate('sco')"
							:to="`/sco/new?project=${resolvedProjectId}`"
							class="desk-save-btn"
							>{{ __("+ Raise SCO") }}</RouterLink
						>
					</template>
					<template #cell-name="{ row }">
						<DeskLink :to="`/sco/${row.name}`" class="font-mono text-xs" @click.stop>{{
							row.name
						}}</DeskLink>
					</template>
					<template #cell-title="{ row }">
						<span class="text-ink-900">{{ row.title }}</span>
					</template>
					<template #cell-impact="{ row }">
						<span
							class="tabular-nums"
							:class="
								Number(row.impact) >= 0 ? 'text-danger-700' : 'text-success-700'
							"
						>
							{{ Number(row.impact) >= 0 ? "+" : "-"
							}}{{ fmtINR(Math.abs(Number(row.impact) || 0)) }}
						</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge :status="row.status" />
					</template>
					<template #empty>
						<div class="text-sm text-ink-500">
							{{ __("No scope changes on this project.") }}
						</div>
					</template>
				</DocTypeListView>
			</div>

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
		<Teleport to="body">
			<div
				v-if="importOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
				@click.self="importOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-md shadow-xl flex flex-col"
					style="border-radius: 12px"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("Import project template") }}
						</h2>
						<button
							type="button"
							class="text-ink-400 hover:text-ink-900"
							:aria-label="__('Close')"
							@click="importOpen = false"
						>
							✕
						</button>
					</header>

					<div class="px-4 py-4 space-y-3">
						<template v-if="templateSummary">
							<p class="text-xs text-ink-600">
								{{ __("From the") }} <strong>{{ project.type }}</strong>
								{{
									__(
										"template. Your existing tasks, stages and work packages are kept — the template is added on top."
									)
								}}
							</p>
							<label class="flex items-center gap-2 text-sm text-ink-800">
								<input v-model="importOpts.workPackages" type="checkbox" />
								{{ __("Work Packages") }}
								<span class="text-ink-400"
									>({{ templateSummary.work_package_count }})</span
								>
							</label>
							<label class="flex items-center gap-2 text-sm text-ink-800">
								<input v-model="importOpts.stages" type="checkbox" />
								{{ __("Stages") }}
								<span class="text-ink-400"
									>({{ templateSummary.stage_count }})</span
								>
							</label>
							<label class="flex items-center gap-2 text-sm text-ink-800">
								<input v-model="importOpts.tasks" type="checkbox" />
								{{ __("Tasks") }}
								<span class="text-ink-400"
									>({{ templateSummary.task_count }})</span
								>
							</label>
						</template>
						<p v-else class="text-sm text-ink-500">
							{{ __("No template is configured for this project's category")
							}}<template v-if="project?.type"> ("{{ project.type }}")</template>.
						</p>
					</div>

					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
					>
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
							@click="importOpen = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							v-if="templateSummary"
							type="button"
							class="text-xs desk-save-btn"
							:disabled="importDisabled"
							:class="{ 'opacity-50 cursor-not-allowed': importDisabled }"
							@click="runImportTemplate"
						>
							{{ importSaving ? __("Importing…") : __("Import") }}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>

		<!-- Page tabs — per-project override of the site tab template (three states per tab) -->
		<Teleport to="body">
			<div
				v-if="tabSettingsOpen"
				class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
				@click.self="tabSettingsOpen = false"
			>
				<div
					class="bg-white border border-ink-200 w-full max-w-md shadow-xl flex flex-col"
					style="border-radius: 12px"
					@click.stop
				>
					<header
						class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
					>
						<h2 class="text-sm font-semibold text-ink-900">{{ __("Page tabs") }}</h2>
						<button
							type="button"
							class="text-ink-400 hover:text-ink-900"
							:aria-label="__('Close')"
							@click="tabSettingsOpen = false"
						>
							✕
						</button>
					</header>

					<div class="px-4 py-3">
						<p class="text-xs text-ink-600 mb-3">
							{{ __("Which tabs this project shows. Leave a tab on") }}
							<strong>{{ __("Default") }}</strong> {{ __("and it follows") }}
							<RouterLink
								v-if="store.isAdmin"
								to="/settings/project"
								class="text-brand-600 hover:underline"
								>{{ __("Project Settings") }}</RouterLink
							><span v-else>{{ __("the site template") }}</span
							>.
						</p>
						<div class="border border-ink-200 rounded-lg overflow-hidden">
							<div
								v-for="(t, i) in PROJECT_TABS"
								:key="t.id"
								class="flex items-center gap-3 px-3 py-2.5"
								:class="i ? 'border-t border-ink-100' : ''"
							>
								<div class="flex-1 min-w-0">
									<div class="text-sm text-ink-900">{{ __(t.label) }}</div>
									<div
										v-if="t.id === 'subprojects' && !subprojectsEnabled"
										class="text-[11px] text-warning-700 mt-0.5"
									>
										{{ __("Hidden anyway until this is a parent project.") }}
									</div>
								</div>
								<div
									class="flex-shrink-0 flex rounded-md border border-ink-200 overflow-hidden"
								>
									<button
										v-for="opt in [
											{
												k: 'default',
												label: store.siteProjectTabVisible(t.id)
													? __('Default (shown)')
													: __('Default (hidden)'),
											},
											{ k: 'show', label: __('Show') },
											{ k: 'hide', label: __('Hide') },
										]"
										:key="opt.k"
										type="button"
										class="text-[11px] px-2 py-1 whitespace-nowrap border-s border-ink-200 first:border-s-0"
										:class="
											tabChoices[t.id] === opt.k
												? 'bg-brand-600 text-white'
												: 'bg-white text-ink-600 hover:bg-ink-50'
										"
										@click="tabChoices[t.id] = opt.k"
									>
										{{ opt.label }}
									</button>
								</div>
							</div>
						</div>
					</div>

					<footer
						class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
					>
						<button
							type="button"
							class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
							@click="tabSettingsOpen = false"
						>
							{{ __("Cancel") }}
						</button>
						<button
							type="button"
							class="text-xs desk-save-btn"
							:disabled="savingTabs"
							:class="{ 'opacity-50 cursor-not-allowed': savingTabs }"
							@click="saveTabSettings"
						>
							{{ savingTabs ? __("Saving…") : __("Save") }}
						</button>
					</footer>
				</div>
			</div>
		</Teleport>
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
