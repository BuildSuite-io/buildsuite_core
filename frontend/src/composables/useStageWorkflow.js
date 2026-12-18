// The Stage Planning page's workflow gates: which workflow buttons, Edit and Delete each role
// gets in each approval state, whether the task list is locked, and the confirmation copy for
// the action awaiting confirmation. The calls themselves stay on the page.
import { ref, computed } from "vue";
import { __ } from "@/utils/translate";
import { getSessionUser } from "@/utils/session";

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
	// The site team's Submit transition carries the condition doc.owner == session user
	// (setup.py _STAGE_TRANSITIONS, own_only): they submit only the stages they created.
	Draft: [
		{
			action: "Submit for Approval",
			roles: STAGE_FIELD_ROLES,
			variant: "primary",
			ownOnly: true,
		},
	],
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

// stage: a ref / computed of the mapped stage ({ workflowState, ... }); userRoles: a ref /
// computed of the session's roles; access: a ref of the server's per-stage flags
// ({ canWrite, canDelete } from get_stage_access, null until loaded). The role gates can't
// tell whose stage it is (the site team may change only their own), so Edit, Delete and
// the task-list controls also need the server's yes.
export function useStageWorkflow(stage, userRoles, access) {
	const availableActions = computed(() => {
		const state = stage.value?.workflowState || "Draft";
		const leads = STAGE_FULL_ROLES.some((r) => userRoles.value.includes(r));
		const owns = !!stage.value?.owner && stage.value.owner === getSessionUser();
		return (WORKFLOW_ACTIONS[state] || []).filter(
			(a) =>
				a.roles.some((r) => userRoles.value.includes(r)) && (!a.ownOnly || leads || owns)
		);
	});

	const canEdit = computed(() => {
		const state = stage.value?.workflowState || "Draft";
		const editRoles = STATE_EDIT_ROLES[state] || [];
		return !!access.value?.canWrite && editRoles.some((r) => userRoles.value.includes(r));
	});

	const canDelete = computed(() => {
		const state = stage.value?.workflowState || "Draft";
		const delRoles = STATE_DELETE_ROLES[state] || [];
		return !!access.value?.canDelete && delRoles.some((r) => userRoles.value.includes(r));
	});

	// Add/Remove Tasks and the planned progress inputs save to this stage.
	const canChangeTasks = computed(() => !!access.value?.canWrite);

	// SAW-011 — once Approved, the task list + planned quantities are locked for
	// everyone (the Add/Remove control and the inline qty inputs go read-only).
	// Rejected and Cancelled stages are final records and locked the same way;
	// the server refuses task changes in all three states.
	const tasksLocked = computed(() =>
		["Approved", "Rejected", "Cancelled"].includes(stage.value?.workflowState)
	);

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

	// The workflow action awaiting confirmation (drives the page's ConfirmDialog).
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

	return {
		availableActions,
		canEdit,
		canDelete,
		canChangeTasks,
		tasksLocked,
		pendingAction,
		confirmContent,
	};
}
