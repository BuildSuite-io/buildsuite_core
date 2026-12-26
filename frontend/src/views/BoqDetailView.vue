<script setup>
import { usePageTitle } from "@/composables/usePageTitle";
// BOQ Detail — backend-backed (data adapter + boqApi). The Desk template is kept
// verbatim; only the data layer changed: the local store became adapter reads of
// BOQ + its Group/Item/Sub-Item children (transformed back to the prototype's
// camelCase shape), CRUD became adapter.create/update/remove, and the workflow /
// revision / explode / clone / import / recalc actions call the whitelisted boqApi.

import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useSessionStore } from "@/stores/session";
import { createDataAdapter } from "@/data/adapters";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import * as boqApi from "@/utils/boqApi";
import { useBoqTree } from "@/composables/useBoqTree";
import { useBoqCosts } from "@/composables/useBoqCosts";
import StatusBadge from "@/components/StatusBadge.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import BoqActionMenu from "@/components/boq/BoqActionMenu.vue";
import BoqKpiStrip from "@/components/boq/BoqKpiStrip.vue";
import BoqTreeToolbar from "@/components/boq/BoqTreeToolbar.vue";
import BoqTree from "@/components/boq/BoqTree.vue";
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import BoqGroupModal from "@/components/boq/BoqGroupModal.vue";
import BoqItemModal from "@/components/boq/BoqItemModal.vue";
import BoqSubItemModal from "@/components/boq/BoqSubItemModal.vue";
import BoqRevisionModal from "@/components/boq/BoqRevisionModal.vue";
import BoqAttachModal from "@/components/boq/BoqAttachModal.vue";
import BoqBidModal from "@/components/boq/BoqBidModal.vue";
import BoqProjectModal from "@/components/boq/BoqProjectModal.vue";
import BoqImportTemplateModal from "@/components/boq/BoqImportTemplateModal.vue";
import BoqCloneModal from "@/components/boq/BoqCloneModal.vue";
import BoqActualsDrill from "@/components/boq/BoqActualsDrill.vue";
import BoqCommittedDrill from "@/components/boq/BoqCommittedDrill.vue";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, required: true } });
const router = useRouter();
const adapter = createDataAdapter();
const session = useSessionStore();
const confirmDialog = useConfirm();
// Gate BOQ mutations by the persona's capability, not just status. (Submit for approval and
// Approve are gated by write / the approve-role list below — see the primary-action block — not
// the "submit" DocPerm, which BOQ doesn't use.)
const { canEdit, canCreate } = usePermissions();

// === Data load: BOQ header + the three child levels ===
const boqResource = adapter.read("BOQ", props.id, { fields: ["*"] });
function childList(doctype, orderBy) {
	return adapter.list(doctype, {
		filters: [["boq", "=", props.id]],
		fields: ["*"],
		pageLength: 0,
		orderBy,
	});
}
const groupsRes = childList("BOQ Group", "idx_order asc");
const itemsRes = childList("BOQ Item", "code asc");
const subsRes = childList("BOQ Sub Item", "creation asc");
// The site's BOQ workflow settings (Project Settings); explosion is on unless the site turned it off.
const boqRules = ref({ explode: true });
boqApi
	.getBoqRules()
	.then((rules) => (boqRules.value = rules || boqRules.value))
	.catch(() => {});
const canExplode = computed(() => boqRules.value.explode !== false);
function reloadTree() {
	boqResource?.reload?.();
	groupsRes?.reload?.();
	itemsRes?.reload?.();
	subsRes?.reload?.();
}
const rowsOf = (res) => res?.data || [];

const boqDoc = computed(() => boqResource?.doc || null);
const boq = computed(() => {
	const d = boqDoc.value;
	if (!d) return null;
	return {
		id: d.name,
		status: d.status,
		revision: d.revision,
		title: d.title,
		projectId: d.project,
		customer: d.customer,
		preparedBy: d.prepared_by,
		preparedDate: d.prepared_date,
		approvedBy: d.approved_by,
		approvedDate: d.approved_date,
		baseRevisionId: d.base_revision,
		sourceScoId: d.source_sco,
	};
});

usePageTitle(() => boq.value?.id);

// Resolve just this BOQ's project (its name feeds the breadcrumb) with a single
// document read — not a scan over a capped project list, which left the raw
// project id (e.g. "PROJ-0260") in the breadcrumb. Mirrors TaskDetailView.
const projectResource = ref(null);
function loadProjectResource(projectId) {
	if (!projectId) {
		projectResource.value = null;
		return;
	}
	projectResource.value = adapter.read("Project", projectId, {
		fields: ["name", "project_name", "project_category"],
		transform(rows) {
			return rows.map((row) => ({
				id: row?.name || "",
				category: row?.project_category || "",
				name: row?.project_name || row?.name || "",
			}));
		},
	});
}
watch(() => boq.value?.projectId, loadProjectResource, { immediate: true });
const project = computed(() => firstResourceRow(projectResource.value));

function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

// Sibling revisions (for baseBoq label) + base-revision items (for compare mode).
const projectBoqsRes = useDocTypeList("BOQ", {
	filters: [["project", "=", props.id ? undefined : ""]],
	fields: ["name", "revision", "title"],
	pageLength: 0,
	auto: false,
});
watch(
	() => boq.value?.projectId,
	(pid) => {
		if (pid) {
			projectBoqsRes.filters = [["project", "=", pid]];
			projectBoqsRes.reload?.();
		}
	},
	{ immediate: true }
);
const baseBoq = computed(() => {
	const bid = boq.value?.baseRevisionId;
	if (!bid) return null;
	const b = (projectBoqsRes.data || []).find((x) => x.name === bid);
	return b ? { id: b.name, revision: b.revision } : { id: bid, revision: "?" };
});
const sourceSco = computed(() => (boq.value?.sourceScoId ? { id: boq.value.sourceScoId } : null));

// Lazily load base-revision items when compare is on.
const baseItems = ref([]);
async function loadBaseItems() {
	const bid = boq.value?.baseRevisionId;
	if (!bid) {
		baseItems.value = [];
		return;
	}
	try {
		const res = adapter.list("BOQ Item", {
			filters: [["boq", "=", bid]],
			fields: ["code", "planned_amount"],
			pageLength: 0,
			auto: false,
		});
		await res.reload?.();
		baseItems.value = res.data || [];
	} catch {
		baseItems.value = [];
	}
}

// === Tree shape (camelCase, matching the template) ===
const groups = computed(() =>
	rowsOf(groupsRes).map((g) => ({
		id: g.name,
		code: g.code,
		name: g.group_name,
		order: g.idx_order,
	}))
);
const allItems = computed(() =>
	rowsOf(itemsRes).map((i) => ({
		id: i.name,
		groupId: i.boq_group,
		code: i.code,
		description: i.description,
		unit: i.unit,
		plannedQty: i.planned_qty,
		rate: i.rate,
		plannedAmount: i.planned_amount,
		actualQty: i.actual_qty,
		actualAmount: i.actual_amount,
		taskId: i.task,
		workPackageId: i.work_package,
		costHead: i.cost_head,
		assemblyId: i.assembly,
		drivingQty: i.driving_qty,
	}))
);
const allSubs = computed(() =>
	rowsOf(subsRes).map((s) => ({
		id: s.name,
		itemId: s.boq_item,
		rateMasterId: s.rate_master,
		description: s.description,
		qtyPerUnit: s.qty_per_unit,
		uom: s.uom,
		rate: s.rate,
		amount: s.amount,
	}))
);

// Group → Item → Sub-item lookups, expand / collapse and the tree search (useBoqTree).
const tree = useBoqTree(groups, allItems, allSubs);
const {
	boqItemsByGroup,
	boqSubItemsByItem,
	expandedGroups,
	expandAll,
	collapseAll,
	search,
	searching,
	filterState,
} = tree;

const compareMode = ref(false);
watch(compareMode, (on) => {
	if (on) loadBaseItems();
});

// Committed + Actual per group / item, and their drill-downs (useBoqCosts).
const costs = useBoqCosts(() => boq.value?.projectId);
const { committedDrill, closeCommittedDrill, actualsDrill, closeActualsDrill } = costs;

const totals = computed(() => {
	const planned = allItems.value.reduce((a, i) => a + (i.plannedAmount || 0), 0);
	// Actual = the cost-code actuals log total (Material + Subcontract + Expense), the same
	// figure the per-group rows and the drill-down reconcile against (R2).
	const actual = costs.actualsSummary.value.total || 0;
	const variance = actual - planned;
	return {
		planned,
		actual,
		variance,
		variancePct: planned ? (variance / planned) * 100 : 0,
		itemCount: allItems.value.length,
	};
});

const wpRes = useDocTypeList("Work Package", {
	fields: ["name", "code", "work_package_name"],
	orderBy: "code asc",
	pageLength: 0,
	cache: "buildsuite-wp-code-map",
});
const wpMap = computed(() => {
	const m = {};
	(wpRes.data || []).forEach((w) => {
		m[w.name] = { code: w.code || w.name, name: w.work_package_name || "" };
	});
	return m;
});

function baseAmount(code) {
	if (!baseBoq.value) return null;
	const base = baseItems.value.find((i) => i.code === code);
	return base?.planned_amount ?? null;
}

// === Workflow / advanced actions (boqApi) ===
async function submit() {
	const ok = await confirmDialog({
		title: __("Submit for approval"),
		message: __("Submit BOQ {0} for approval?", [boq.value.id]),
		confirmLabel: __("Submit"),
	});
	if (!ok) return;
	try {
		await boqApi.submitBoq(boq.value.id);
		reloadTree();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to submit"), "error");
	}
}
async function approve() {
	const others = (projectBoqsRes.data || []).filter(
		(b) => b.name !== boq.value.id && b.revision !== boq.value.revision
	);
	void others;
	const ok = await confirmDialog({
		title: __("Approve revision"),
		message: __(
			"Approve revision {0}? Any other approved revision on this project is superseded.",
			[boq.value.revision]
		),
		confirmLabel: __("Approve"),
	});
	if (!ok) return;
	try {
		await boqApi.approveBoq(boq.value.id);
		reloadTree();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to approve"), "error");
	}
}

// Revision popup (BoqRevisionModal).
const revisionModalOpen = ref(false);
function openRevisionModal() {
	revisionModalOpen.value = true;
}
function closeRevisionModal() {
	revisionModalOpen.value = false;
}

async function removeBoq() {
	const ok = await confirmDialog({
		title: __("Delete BOQ"),
		message: __("Delete BOQ {0} and all its rows? This cannot be undone.", [boq.value.id]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("BOQ", boq.value.id);
		router.push("/boq");
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete BOQ"), "error");
	}
}
async function explode(item) {
	if (!item.assemblyId) {
		showToast(__("Link an Assembly to this item first."), "error");
		return;
	}
	try {
		await boqApi.explodeItem(item.id);
		reloadTree();
		showToast(__("Exploded from assembly"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to explode"), "error");
	}
}

// Sub-item rates are a snapshot of the Rate Master (a revision keeps its source's rates), so taking
// today's rates is an explicit action.
async function refreshRates() {
	const ok = await confirmDialog({
		title: __("Refresh rates"),
		message: __(
			"Take the current Rate Master rate for every linked sub-item of this BOQ? Item rates and totals are recalculated."
		),
		confirmLabel: __("Refresh rates"),
	});
	if (!ok) return;
	try {
		const res = await boqApi.refreshRates(boq.value.id);
		reloadTree();
		showToast(
			res?.updated
				? __("{0} sub-item rate(s) updated.", [res.updated])
				: __("All rates already match the Rate Master.")
		);
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to refresh rates"), "error");
	}
}

// === CSV export (client-side, flat tree dump) ===
function csvCell(v) {
	const s = String(v ?? "");
	return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
function exportCsv() {
	const lines = [];
	lines.push(
		["BOQ", boq.value.id, "Rev", boq.value.revision, "Status", boq.value.status]
			.map(csvCell)
			.join(",")
	);
	lines.push(
		[
			"Type",
			"Code",
			"Description",
			"Unit",
			"Planned Qty",
			"Rate",
			"Planned Amount",
			"Actual Qty",
			"Actual Amount",
			"Work Package",
			"Cost Head",
		]
			.map(csvCell)
			.join(",")
	);
	for (const g of groups.value) {
		lines.push(["Group", g.code, g.name].map(csvCell).join(","));
		for (const it of boqItemsByGroup(g.id)) {
			lines.push(
				[
					"Item",
					it.code,
					it.description,
					it.unit,
					it.plannedQty,
					it.rate,
					it.plannedAmount,
					it.actualQty,
					it.actualAmount,
					it.workPackageId || "",
					it.costHead || "",
				]
					.map(csvCell)
					.join(",")
			);
			for (const si of boqSubItemsByItem(it.id)) {
				lines.push(
					["Sub", "↳", si.description, "", si.qtyPerUnit, si.rate, si.amount]
						.map(csvCell)
						.join(",")
				);
			}
		}
	}
	const blob = new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
	const url = URL.createObjectURL(blob);
	const a = document.createElement("a");
	a.href = url;
	a.download = `${boq.value.id}.csv`;
	a.click();
	URL.revokeObjectURL(url);
}

// === Import Estimate Template (BoqImportTemplateModal) ===
const importModal = ref(false);
function openImport() {
	importModal.value = true;
}

// === Clone (project->project or WP->WP) (BoqCloneModal) ===
const cloneModal = ref(false);
function openClone() {
	cloneModal.value = true;
}

const canSubmit = computed(() => boq.value?.status === "Draft");
const canApprove = computed(() => boq.value?.status === "Submitted");

// Who may APPROVE a BOQ — mirrors the server's authoritative check
// (buildsuite_core.permissions.setup.BOQ_APPROVE_ROLES, enforced in api.boq.approve_boq).
// BOQ isn't a submittable doctype, so approval is a role gate, not the "submit" DocPerm — which
// no role holds, so gating the button on it showed Approve to the Administrator alone.
const BOQ_APPROVE_ROLES = [
	"BuildSuite Director",
	"BuildSuite PM",
	"BuildSuite Administrator",
	"System Manager",
];
const canApproveBoq = computed(() =>
	(session.access?.roles || []).some((r) => BOQ_APPROVE_ROLES.includes(r))
);
const isLocked = computed(
	() => boq.value?.status === "Approved" || boq.value?.status === "Superseded"
);
// A Draft's lines change only for a user who may edit them (the Director reads them only).
const isEditable = computed(() => boq.value?.status === "Draft" && canEdit("boqItem"));

// ===== Group add/edit/delete (BoqGroupModal) =====
const groupModal = ref(null);
function openAddGroup() {
	groupModal.value = { mode: "add" };
}
function openEditGroup(g) {
	groupModal.value = { mode: "edit", id: g.id, code: g.code, name: g.name };
}
function onGroupSaved(createdName) {
	// S429 — a new group is empty; open it so its "+ Add item" row is right
	// there, rather than leaving the first-time user to find the toggle.
	if (createdName) expandedGroups.value[createdName] = true;
	groupModal.value = null;
	reloadTree();
}

async function deleteGroupConfirm(g) {
	const items = boqItemsByGroup(g.id);
	const msg = !items.length
		? __('Delete group "{0} — {1}"?', [g.code, g.name])
		: items.length === 1
		? __('Delete group "{0} — {1}" with {2} item and their sub-items?', [
				g.code,
				g.name,
				items.length,
		  ])
		: __('Delete group "{0} — {1}" with {2} items and their sub-items?', [
				g.code,
				g.name,
				items.length,
		  ]);
	if (
		!(await confirmDialog({
			title: __("Delete group"),
			message: msg,
			confirmLabel: __("Delete"),
			destructive: true,
		}))
	)
		return;
	try {
		await adapter.remove("BOQ Group", g.id);
		reloadTree();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete group"), "error");
	}
}

// ===== Item add/edit/delete (BoqItemModal) =====
const itemModal = ref(null);

// The BOQ's project — scopes the Work Package + Task pickers in the item modal
// so you can only link records that belong to this BOQ's project.
const boqProjectId = computed(() => boq.value?.projectId || "");

// Assemblies for the "Source" picker — pick one to auto-fill unit / rate /
// description (the save handler then auto-explodes the line into sub-items).
const assembliesRes = useDocTypeList("Assembly", {
	fields: ["name", "assembly_name", "uom", "rate_per_unit"],
	pageLength: 5000,
	cache: "buildsuite-boq-item-assemblies",
	auto: false, // fetched once on load (shared catalog, no company scope)
});
const assembliesMap = computed(() => {
	const m = {};
	for (const a of assembliesRes.data || [])
		m[a.name] = {
			name: a.assembly_name || a.name,
			uom: a.uom || "",
			rate: a.rate_per_unit || 0,
		};
	return m;
});

function openAddItem(groupId) {
	itemModal.value = { mode: "add", groupId };
}
function openEditItem(item) {
	itemModal.value = { mode: "edit", id: item.id, item };
}
async function onItemCreated(name, hasAssembly) {
	itemModal.value = null;
	// An Assembly-sourced line auto-explodes so its snapshot sub-items
	// appear in the tree immediately (mirrors the prototype's save flow).
	if (hasAssembly && name && canExplode.value) {
		try {
			await boqApi.explodeItem(name);
		} catch (e) {
			showToast(
				parseFrappeError(e).summary ?? __("Item saved, but explode failed"),
				"error"
			);
		}
	}
	reloadTree();
}
function onItemSaved() {
	itemModal.value = null;
	reloadTree();
}

async function deleteItemConfirm(item) {
	const subs = boqSubItemsByItem(item.id);
	const msg = !subs.length
		? __('Delete item "{0} — {1}"?', [item.code, item.description])
		: subs.length === 1
		? __('Delete item "{0} — {1}" with {2} sub-item?', [
				item.code,
				item.description,
				subs.length,
		  ])
		: __('Delete item "{0} — {1}" with {2} sub-items?', [
				item.code,
				item.description,
				subs.length,
		  ]);
	if (
		!(await confirmDialog({
			title: __("Delete item"),
			message: msg,
			confirmLabel: __("Delete"),
			destructive: true,
		}))
	)
		return;
	try {
		await adapter.remove("BOQ Item", item.id);
		reloadTree();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete item"), "error");
	}
}

// ===== Sub-item add/edit/delete (BoqSubItemModal) =====
const subItemModal = ref(null);

const rateMasterRes = useDocTypeList("Construction Rate Master", {
	fields: ["name", "rate_code", "rate_name", "current_rate", "category"],
	orderBy: "rate_code asc",
	pageLength: 0,
	cache: "buildsuite-boq-rate-master",
	auto: false, // fetched once on load (shared catalog, no company scope)
});

// Assembly + Rate Master are a shared, company-agnostic catalog — fetch the whole library once
// (no company scoping; a BOQ of any company can use any assembly/rate).
assembliesRes.fetch?.();
rateMasterRes.fetch?.();
const rateMasterOptions = computed(() =>
	(rateMasterRes.data || []).map((r) => ({
		id: r.name,
		code: r.rate_code,
		description: r.rate_name,
		currentRate: r.current_rate,
		category: r.category,
	}))
);

function openAddSubItem(item) {
	subItemModal.value = { mode: "add", itemId: item.id, parentUnit: item.unit };
}
function openEditSubItem(si, item) {
	subItemModal.value = { mode: "edit", id: si.id, parentUnit: item.unit, subItem: si };
}
function onSubItemSaved() {
	subItemModal.value = null;
	reloadTree();
}

async function deleteSubItemConfirm(si) {
	if (
		!(await confirmDialog({
			title: __("Delete sub-item"),
			message: __('Delete sub-item "{0}"?', [si.description]),
			confirmLabel: __("Delete"),
			destructive: true,
		}))
	)
		return;
	try {
		await adapter.remove("BOQ Sub Item", si.id);
		reloadTree();
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to delete sub-item"), "error");
	}
}

// An Approved estimate (no project) is ready to be bid — the terminal step of the estimate
// workflow: price it, approve it, then raise a Quotation/Tender when you pursue the work.
const hasProject = computed(() => !!boq.value?.projectId);
const canRaiseBid = computed(() => boq.value?.status === "Approved" && !hasProject.value);

// Create a project from this approved estimate (BOQ groups → Work Packages, items → Tasks), or
// set up that work on a project it's already attached to.
const canCreateProjectHere = computed(
	() => boq.value?.status === "Approved" && !hasProject.value && canCreate("project")
);
const canSetUpWork = computed(
	() =>
		boq.value?.status === "Approved" &&
		hasProject.value &&
		canCreate("workPackage") &&
		canCreate("task")
);

// The secondary actions collapse into a single ⋯ overflow menu (was a flat row of buttons).
const mobileMenuOpen = ref(false);

// The bids behind this estimate: the one won for it (creating the project is then the suggested
// next step, with its price and payment terms), those not decided yet, and the project a won bid
// already made (the estimate joins that one).
const projectOptions = ref({});
watch(
	() => [boq.value?.id, boq.value?.status, hasProject.value],
	async () => {
		projectOptions.value = {};
		if (boq.value?.status === "Approved" && !hasProject.value) {
			try {
				projectOptions.value = await boqApi.boqProjectOptions(boq.value.id);
			} catch {
				projectOptions.value = {};
			}
		}
	},
	{ immediate: true }
);
// Create project leads over create bid once a bid exists (the bid was the point; now bank it).
const offerProject = computed(() => (canEdit("boq") && projectOptions.value.made) || null);
const projectIsPrimary = computed(
	() => (canCreateProjectHere.value && !!projectOptions.value.won) || !!offerProject.value
);

// Primary action dispatcher — Submit when Draft, Approve when Submitted, Create bid when it's an
// approved estimate.
// Submit for approval is a write (server: submit_boq → _require_write); Approve is the role gate
// above (server: approve_boq → BOQ_APPROVE_ROLES). Each button mirrors exactly what the server
// allows, so the person who sees it can actually do it.
const canSubmitForApproval = computed(() => canSubmit.value && canEdit("boq"));
const canApproveHere = computed(() => canApprove.value && canApproveBoq.value);
const showPrimary = computed(
	() =>
		canSubmitForApproval.value ||
		canApproveHere.value ||
		projectIsPrimary.value ||
		canRaiseBid.value
);
const primaryLabel = computed(() =>
	canSubmitForApproval.value
		? __("Submit for approval")
		: canApproveHere.value
		? __("Approve")
		: offerProject.value
		? __("Add to project")
		: projectIsPrimary.value
		? __("Create project")
		: canRaiseBid.value
		? __("Create bid from this estimate")
		: ""
);
function primaryAction() {
	if (canSubmitForApproval.value) submit();
	else if (canApproveHere.value) approve();
	else if (projectIsPrimary.value) openProjectModal(offerProject.value ? "join" : "create");
	else if (canRaiseBid.value) openBidModal();
}

// ---- Raise a bid (Quotation or Tender) from this estimate (BoqBidModal) ----
const bidModalOpen = ref(false);

// A bid can price every BOQ item, or roll each group into one lump-sum line. Show the count for
// each so the choice is made with the answer in front of you.
const bidLineCounts = computed(() => ({
	item: allItems.value.length,
	group: groups.value.filter((g) => boqItemsByGroup(g.id).length).length,
}));

function openBidModal() {
	bidModalOpen.value = true;
}

// ---- Attach this estimate to a project (once the work is won) (BoqAttachModal) ----
const attachModalOpen = ref(false);
function openAttachModal() {
	attachModalOpen.value = true;
}

// ---- Create a project from this estimate (groups → WPs, items → Tasks) (BoqProjectModal) ----
// mode: 'create' spins up a new project from the estimate; 'setup' builds the work breakdown on
// the project this estimate is already attached to.
const projectModal = ref(null);
function openProjectModal(mode) {
	projectModal.value = mode;
	mobileMenuOpen.value = false;
}

// The BOQ id + revision live in the subtitle (as in the prototype), so the
// breadcrumb trail ends at the project — not a raw BOQ-id crumb.
const subtitle = computed(() => (boq.value ? `${boq.value.id} · R${boq.value.revision}` : ""));

const breadcrumbs = computed(() => {
	const out = [
		{ label: "BuildSuite Core", to: "/" },
		{ label: __("BOQ"), to: "/boq" },
	];
	if (project.value)
		out.push({ label: project.value.name, to: `/projects/${project.value.id}` });
	return out;
});
</script>

<template>
	<div v-if="!boq" class="px-6 py-12 text-center text-ink-500">
		<div class="text-sm">
			BOQ <span class="font-mono">{{ id }}</span> {{ __("not found.") }}
		</div>
		<DeskLink to="/boq" class="text-sm mt-2 inline-block">{{
			__("← Back to BOQ list")
		}}</DeskLink>
	</div>

	<DeskPage
		v-else
		:title="boq.title"
		:subtitle="subtitle"
		:breadcrumbs="breadcrumbs"
		:status="boq.status"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					:show-save="showPrimary"
					:save-label="primaryLabel"
					:show-cancel="false"
					@save="primaryAction"
				>
					<template #left>
						<span v-if="sourceSco" class="text-xs text-ink-500">
							{{ __("from SCO") }}
							<DeskLink to="/sco" class="font-mono">{{ sourceSco.id }}</DeskLink>
						</span>
					</template>
					<template #menu>
						<BoqActionMenu
							v-model:menuOpen="mobileMenuOpen"
							v-model:compareMode="compareMode"
							:boq="boq"
							:base-boq="baseBoq"
							:can-create-project-here="canCreateProjectHere"
							:project-is-primary="projectIsPrimary"
							:can-set-up-work="canSetUpWork"
							:has-project="hasProject"
							:is-editable="isEditable"
							:is-locked="isLocked"
							@export-csv="exportCsv"
							@revision="openRevisionModal"
							@import-template="openImport"
							@refresh-rates="refreshRates"
							@clone="openClone"
							@attach="openAttachModal"
							@project="openProjectModal"
							@delete="removeBoq"
						/>
					</template>
				</DeskActionBar>
			</template>

			<BoqKpiStrip
				:boq="boq"
				:base-boq="baseBoq"
				:group-count="groups.length"
				:totals="totals"
			/>

			<!-- The tree, with installed apps' "boq.detail.side" panel beside it on wide screens
			     (below it on narrow ones). Nothing registered: the tree keeps the full width. -->
			<div class="xl:flex xl:items-start xl:gap-3">
				<div class="min-w-0 xl:flex-1">
					<BoqTreeToolbar
						v-model:search="search"
						:boq="boq"
						:base-boq="baseBoq"
						:searching="searching"
						:filter-state="filterState"
						:compare-mode="compareMode"
						:is-editable="isEditable"
						@expand-all="expandAll"
						@collapse-all="collapseAll"
						@add-group="openAddGroup"
						@revision="openRevisionModal"
					/>

					<BoqTree
						:boq="boq"
						:tree="tree"
						:costs="costs"
						:has-groups="groups.length > 0"
						:has-project="hasProject"
						:is-editable="isEditable"
						:can-explode="canExplode"
						:compare-mode="compareMode"
						:base-amount="baseAmount"
						:wp-map="wpMap"
						@add-group="openAddGroup"
						@edit-group="openEditGroup"
						@delete-group="deleteGroupConfirm"
						@add-item="openAddItem"
						@explode="explode"
						@edit-item="openEditItem"
						@delete-item="deleteItemConfirm"
						@add-sub-item="openAddSubItem"
						@edit-sub-item="openEditSubItem"
						@delete-sub-item="deleteSubItemConfirm"
					/>
				</div>
				<ExtensionSlot
					name="boq.detail.side"
					:context="{ boq, isEditable }"
					wrapper-class="mt-3 xl:mt-0 xl:w-80 xl:shrink-0 flex flex-col gap-3"
				/>
			</div>

			<BoqGroupModal
				v-if="groupModal"
				:modal="groupModal"
				:boq-id="boq.id"
				:groups="groups"
				@close="groupModal = null"
				@saved="onGroupSaved"
			/>
			<BoqItemModal
				v-if="itemModal"
				:modal="itemModal"
				:boq-id="boq.id"
				:project-id="boqProjectId"
				:groups="groups"
				:items="allItems"
				:assemblies="assembliesMap"
				@close="itemModal = null"
				@created="onItemCreated"
				@saved="onItemSaved"
			/>
			<BoqSubItemModal
				v-if="subItemModal"
				:modal="subItemModal"
				:boq-id="boq.id"
				:rate-master-options="rateMasterOptions"
				@close="subItemModal = null"
				@saved="onSubItemSaved"
			/>
			<BoqRevisionModal
				v-if="revisionModalOpen"
				:boq="boq"
				:project-boqs="projectBoqsRes.data || []"
				@close="closeRevisionModal"
			/>
			<BoqAttachModal
				v-if="attachModalOpen"
				:boq-id="boq.id"
				@close="attachModalOpen = false"
				@attached="reloadTree"
			/>
			<BoqBidModal
				v-if="bidModalOpen"
				:boq="boq"
				:line-counts="bidLineCounts"
				@close="bidModalOpen = false"
			/>
			<BoqProjectModal
				v-if="projectModal"
				:mode="projectModal"
				:boq="boq"
				:options="projectOptions"
				@close="projectModal = null"
				@reload="reloadTree"
			/>
			<BoqImportTemplateModal
				v-if="importModal"
				:boq-id="boq.id"
				:project-category="project?.category || ''"
				@close="importModal = false"
				@imported="reloadTree"
			/>
			<BoqCloneModal
				v-if="cloneModal"
				:boq="boq"
				@close="cloneModal = false"
				@reload="reloadTree"
			/>
		</DeskForm>

		<BoqActualsDrill v-if="actualsDrill" :drill="actualsDrill" @close="closeActualsDrill" />
		<BoqCommittedDrill
			v-if="committedDrill"
			:drill="committedDrill"
			@close="closeCommittedDrill"
		/>
	</DeskPage>
</template>

<style>
/* The expand button on the BOQ tree (groups and items). A small chip, 20px, with a 14px
   chevron that turns down when open, and a 32px touch area around it (the ::after) so a finger
   on a tablet still lands it. An item with no sub-items shows the chevron alone, with no chip:
   it still opens, to "+ Add sub-item", but the lines with something inside stand out.
   Unscoped, so the html.dark rules below reach it. */
.boq-toggle {
	position: relative;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 20px;
	height: 20px;
	padding: 0;
	border: 1px solid #cbd5e1;
	border-radius: 5px;
	background: #ffffff;
	box-shadow: 0 1px 1px rgba(15, 23, 42, 0.06);
	color: #475569;
	cursor: pointer;
	transition: background-color 120ms, border-color 120ms, color 120ms;
}
.boq-toggle::after {
	content: "";
	position: absolute;
	inset: -6px;
}
.boq-toggle svg {
	width: 14px;
	height: 14px;
	transition: transform 150ms;
}
.boq-toggle:hover {
	background: #f0fdf4;
	border-color: #16a34a;
	color: #15803d;
}
.boq-toggle:focus-visible {
	outline: 2px solid #16a34a;
	outline-offset: 2px;
}
.boq-toggle-open {
	background: #f0fdf4;
	border-color: #86efac;
	color: #15803d;
}
.boq-toggle-open svg {
	transform: rotate(90deg);
}
.boq-toggle-empty {
	background: transparent;
	border-color: transparent;
	box-shadow: none;
	color: #64748b;
}
html.dark .boq-toggle {
	background: #2a2a2a;
	border-color: #4a4a4a;
	box-shadow: none;
	color: #d4d4d4;
}
html.dark .boq-toggle:hover {
	background: #1f2e24;
	border-color: #4ade80;
	color: #4ade80;
}
html.dark .boq-toggle-open {
	background: #1f2e24;
	border-color: #2f6b45;
	color: #4ade80;
}
html.dark .boq-toggle-empty {
	background: transparent;
	border-color: transparent;
	color: #a3a3a3;
}
@media print {
	.boq-toggle {
		display: none;
	}
}
</style>
