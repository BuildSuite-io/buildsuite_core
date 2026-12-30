<script setup>
// The Material Issue purpose of Stock Entry (/stock/material-issue/:id): view / edit / delete,
// draft only. A posted entry is read-only. Submit comes from a Frappe Workflow, if a site
// configures one: useWorkflow renders its transitions as buttons.

import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useConfirm } from "@/composables/useConfirm";
import { useWorkflow } from "@/composables/useWorkflow";
import { useProjectOptions } from "@/composables/useProjectOptions";
import {
	amendMaterialConsumption,
	cancelMaterialConsumption,
	getMaterialConsumption,
	submitMaterialConsumption,
} from "@/data/materialConsumptionApi";
import { createDataAdapter } from "@/data/adapters";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { isPermissionDenied } from "@/utils/frappeError";
import DeskPage from "@/components/desk/DeskPage.vue";
import AccessDenied from "@/components/AccessDenied.vue";
import DeskLink from "@/components/desk/DeskLink.vue";
import FrappeUserBadge from "@/components/FrappeUserBadge.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { __ } from "@/utils/translate";

const props = defineProps({ id: String });
const router = useRouter();
const confirmDialog = useConfirm();
const adapter = createDataAdapter();
const { canEdit, canDelete, canSubmit, canCreate } = usePermissions();
// Managing an issue needs the Stock Entry permission and the Material Issue purpose's.
const { canCreatePurpose } = useStockEntryPurposes();
const mayManage = computed(
	() => !madeBy.value && !lockedAtSwitch.value && canCreatePurpose("Material Issue")
);
const { projectLabel } = useProjectOptions();
const {
	active: wfActive,
	state: wfState,
	transitions: wfTransitions,
	refresh: refreshWorkflow,
	applyAction: applyWorkflowAction,
} = useWorkflow("Stock Entry");

const DOCSTATUS_LABELS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };

const doc = ref(null);
const loading = ref(true);
const loadError = ref(null);

const accessDenied = computed(() => isPermissionDenied(loadError.value));
const isDraft = computed(() => doc.value?.docstatus === 0);
// Made by a bill or a transfer: it is cancelled with that one, never alone.
const lockedAtSwitch = computed(() => !!doc.value?.locked_at_switch);
const madeBy = computed(() => doc.value?.source_bill || doc.value?.source_entry || "");
const isSubmitted = computed(() => doc.value?.docstatus === 1);
const isCancelled = computed(() => doc.value?.docstatus === 2);
// A workflow owns the status label once active.
const stateLabel = computed(() =>
	wfActive.value
		? wfState.value || DOCSTATUS_LABELS[doc.value?.docstatus]
		: DOCSTATUS_LABELS[doc.value?.docstatus] || "Draft"
);
const busy = ref(false);

// The API returns the child rows; a list read would not.
async function load() {
	loading.value = true;
	loadError.value = null;
	try {
		doc.value = await getMaterialConsumption(props.id);
		await refreshWorkflow(props.id);
	} catch (err) {
		doc.value = null;
		loadError.value = err;
	} finally {
		loading.value = false;
	}
}
// Not onMounted — the router reuses this component when only :id changes.
watch(() => props.id, load, { immediate: true });

async function run(fn, okMsg) {
	busy.value = true;
	try {
		await fn();
		await load();
		showToast(okMsg);
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}

async function onSubmit() {
	const ok = await confirmDialog({
		title: __("Submit material issue?"),
		message: __(
			"Submitting posts it: the quantities deduct from site stock, and book against the cost code if one is set. A submitted record is cancelled, not edited."
		),
		confirmLabel: __("Submit"),
	});
	if (ok) await run(() => submitMaterialConsumption(props.id), __("Material issue submitted"));
}

async function onCancelEntry() {
	const ok = await confirmDialog({
		title: __("Cancel material issue?"),
		message: __(
			"Cancelling reverses it: the quantities return to site stock. Amend later to raise a corrected copy."
		),
		confirmLabel: __("Cancel record"),
		destructive: true,
	});
	if (ok) await run(() => cancelMaterialConsumption(props.id), __("Material issue cancelled"));
}

async function onAmend() {
	busy.value = true;
	try {
		const copy = await amendMaterialConsumption(props.id);
		router.push(`/stock/material-issue/${copy.name}`);
	} catch (err) {
		showToast(err.message || __("Could not amend"), "error");
	} finally {
		busy.value = false;
	}
}

async function onWorkflowAction(action) {
	busy.value = true;
	try {
		await applyWorkflowAction(props.id, action);
		await load();
		showToast(`${action} done.`);
	} catch (err) {
		showToast(err.message || __("Action failed"), "error");
	} finally {
		busy.value = false;
	}
}

async function onDelete() {
	const ok = await confirmDialog({
		title: __("Delete material issue?"),
		message: __("Permanently delete {0}?", [props.id]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("Stock Entry", props.id);
		showToast(__("Material issue deleted"));
		router.push({ path: "/stock/stock-entries", query: { purpose: "Material Issue" } });
	} catch (err) {
		showToast(err.message || __("Failed to delete"), "error");
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Stock Entry"), to: "/stock/stock-entries" },
	{ label: props.id },
]);
</script>

<template>
	<DeskPage
		v-if="doc"
		:title="doc.name"
		:subtitle="__('Stock Entry · Material Issue · {0}', [fmtDate(doc.posting_date) || '—'])"
		:status="stateLabel"
		:breadcrumbs="breadcrumbs"
	>
		<template #actions>
			<button
				v-if="mayManage && isDraft && canEdit('materialConsumption')"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				@click="router.push(`/stock/material-issue/${doc.name}/edit`)"
			>
				{{ __("Edit") }}
			</button>
			<button
				v-if="mayManage && (isDraft || isCancelled) && canDelete('materialConsumption')"
				type="button"
				class="text-xs px-2.5 py-1 border border-danger-200 bg-white hover:bg-danger-50 text-danger-700"
				style="border-radius: 6px"
				@click="onDelete"
			>
				{{ __("Delete") }}
			</button>

			<button
				v-if="mayManage && !wfActive && isDraft && canSubmit('materialConsumption')"
				type="button"
				class="desk-save-btn !text-xs"
				:disabled="busy"
				@click="onSubmit"
			>
				{{ __("Submit") }}
			</button>
			<button
				v-if="mayManage && !wfActive && isSubmitted && canSubmit('materialConsumption')"
				type="button"
				class="text-xs px-2.5 py-1 border border-warning-300 bg-warning-50 hover:bg-warning-100 text-warning-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onCancelEntry"
			>
				{{ __("Cancel") }}
			</button>
			<button
				v-if="mayManage && !wfActive && isCancelled && canCreate('materialConsumption')"
				type="button"
				class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onAmend"
			>
				{{ __("Amend") }}
			</button>

			<!-- One button per allowed transition. -->
			<button
				v-for="t in wfActive && mayManage ? wfTransitions : []"
				:key="t.action"
				type="button"
				class="text-xs px-2.5 py-1 border border-brand-300 bg-brand-50 hover:bg-brand-100 text-brand-700 font-medium"
				style="border-radius: 6px"
				:disabled="busy"
				@click="onWorkflowAction(t.action)"
			>
				{{ t.action }}
			</button>
		</template>

		<div
			v-if="!madeBy && !lockedAtSwitch"
			class="mb-4 px-3 py-2 border border-ink-200 text-xs text-ink-600"
			:class="isCancelled ? 'bg-ink-100' : 'bg-ink-50'"
			style="border-radius: 6px"
		>
			<template v-if="isDraft">
				{{
					__(
						"Draft — not posted; nothing is deducted from site stock yet. Submit to post it."
					)
				}}
			</template>
			<template v-else-if="isCancelled">
				{{ __("This record is") }}
				<span class="font-semibold">{{ __("cancelled") }}</span>
				{{ __("— the quantities went back to site stock. Click") }}
				<span class="font-medium">{{ __("Amend") }}</span>
				{{ __("to create a corrected Draft.") }}
			</template>
			<template v-else>
				{{ __("Posted — the quantities have left site stock. Cancel to reverse it.") }}
			</template>
		</div>

		<div
			v-if="doc.booked_at_switch"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
		>
			{{
				__(
					"Booked when the project changed to On Purchase Invoice: material already billed and still in its store."
				)
			}}
		</div>
		<div
			v-if="madeBy"
			class="mb-4 px-4 py-2.5 bg-ink-50 border border-ink-200 rounded-md text-xs text-ink-600"
			data-test="made-by"
		>
			{{ __("Made automatically by") }}
			<DeskLink
				:to="
					doc.source_bill
						? `/project-finance/supplier-bills/${doc.source_bill}`
						: `/stock/stock-entries/${doc.source_entry}`
				"
				class="font-mono"
				>{{ madeBy }}</DeskLink
			>{{ __(", and cancelled with it.") }}
		</div>
		<div v-if="doc.amended_from" class="mb-4 text-xs text-ink-500">
			{{ __("Amended from") }}
			<DeskLink :to="`/stock/material-issue/${doc.amended_from}`" class="font-mono">
				{{ doc.amended_from }}
			</DeskLink>
		</div>

		<!-- Summary strip -->
		<div class="grid grid-cols-2 md:grid-cols-3 gap-2 mb-4">
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Project") }}
				</div>
				<DeskLink v-if="doc.project" :to="`/projects/${doc.project}`" class="text-sm">
					{{ doc.project_name || projectLabel(doc.project) || doc.project }}
				</DeskLink>
				<div v-else class="text-sm text-ink-400 mt-0.5">—</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Cost code") }}
				</div>
				<span
					v-if="doc.cost_code_label"
					class="inline-block mt-1 text-[11px] px-2 py-0.5 bg-info-50 text-info-700"
					style="border-radius: 4px"
					>{{ doc.cost_code_label }}</span
				>
				<div v-else class="text-sm text-ink-400 mt-0.5">{{ __("Not cost-coded") }}</div>
			</div>
			<div class="bg-white border border-ink-200 px-3 py-2" style="border-radius: 6px">
				<div class="text-[10px] uppercase tracking-wider text-ink-500 font-medium">
					{{ __("Recorded by") }}
				</div>
				<div class="mt-0.5">
					<FrappeUserBadge v-if="doc.owner" :user-id="doc.owner" size="xs" />
					<span v-else class="text-sm text-ink-400">—</span>
				</div>
			</div>
		</div>

		<div class="border border-ink-200 overflow-hidden" style="border-radius: 6px">
			<div
				class="grid grid-cols-[1fr_140px_120px] gap-2 bg-ink-50 border-b border-ink-200 px-3 py-2 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
			>
				<span>{{ __("Item") }}</span>
				<span class="text-end">{{ __("Qty issued") }}</span>
				<span>UOM</span>
			</div>
			<div
				v-for="row in doc.items"
				:key="row.item_code"
				class="grid grid-cols-[1fr_140px_120px] gap-2 px-3 py-2 border-b border-ink-100 last:border-0 text-sm"
			>
				<span class="text-ink-900">{{ row.item_name || row.item_code }}</span>
				<span class="text-end tabular-nums font-medium text-ink-900">{{ row.qty }}</span>
				<span class="text-ink-500 text-xs pt-0.5">{{ row.uom || "—" }}</span>
			</div>
			<div
				v-if="!doc.items.length"
				class="px-3 py-6 text-center text-xs text-ink-400 italic"
			>
				{{ __("No items on this entry.") }}
			</div>
		</div>
	</DeskPage>

	<AccessDenied v-else-if="accessDenied" />

	<div v-else-if="!loading" class="desk-page">
		<p class="text-sm text-ink-500">
			{{ __("Stock entry not found.") }}
			<DeskLink to="/stock/stock-entries">{{ __("Back to Stock Entry →") }}</DeskLink>
		</p>
	</div>
</template>
