<script setup>
// Add / edit a BOQ item. `modal` is { mode: "add", groupId } or { mode: "edit", id, item }. On add
// it raises `created` so the page can close the modal before exploding an assembly line (as the
// prototype's save flow does); on edit it raises `saved`.
import { computed, ref } from "vue";
import { createDataAdapter } from "@/data/adapters";
import { useDataStore } from "@/stores";
import { usePermissions } from "@/composables/usePermissions";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { fmtINR, currencySymbol } from "@/utils/format";
import { getWorkspaceIconPath } from "@/utils/workspaceIcons";
import { __ } from "@/utils/translate";

const props = defineProps({
	modal: { type: Object, required: true },
	boqId: { type: String, required: true },
	// The BOQ's project — scopes the Work Package + Task pickers so you can only link records that
	// belong to this BOQ's project.
	projectId: { type: String, default: "" },
	groups: { type: Array, default: () => [] },
	items: { type: Array, default: () => [] },
	// { assembly name: { name, uom, rate } } — the page loads the catalog once.
	assemblies: { type: Object, default: () => ({}) },
});
// created(name, hasAssembly) on add; saved() on edit.
const emit = defineEmits(["close", "created", "saved"]);
const adapter = createDataAdapter(useDataStore());
const { canEdit } = usePermissions();

function blankItemForm() {
	return {
		code: "",
		description: "",
		unit: "",
		plannedQty: 0,
		rate: 0,
		taskId: null,
		workPackageId: null,
		costHead: "",
		assemblyId: null,
	};
}
function formFor(item) {
	return {
		code: item.code,
		description: item.description,
		unit: item.unit,
		plannedQty: item.plannedQty,
		rate: item.rate,
		taskId: item.taskId,
		workPackageId: item.workPackageId,
		costHead: item.costHead || "",
		assemblyId: item.assemblyId,
	};
}
const form = ref(props.modal.mode === "edit" ? formFor(props.modal.item) : blankItemForm());

// WP + Task link pickers are project-scoped. A project-less estimate has no work packages or tasks
// to link, so match nothing rather than leaking every project's records.
const linkFilters = computed(() =>
	props.projectId ? [["project", "=", props.projectId]] : [["name", "=", "__none__"]]
);
const plannedAmountPreview = computed(
	() => (Number(form.value.plannedQty) || 0) * (Number(form.value.rate) || 0)
);
// S429 — assembly, description, quantity, unit and rate are what almost every
// line needs. The rest (code, work package, cost head, task) sits behind "More
// options", which says what is set when it is closed so a value never hides.
const moreOpen = ref(false);
const moreSummary = computed(() => {
	const f = form.value;
	const set = [];
	if ((f.code || "").trim()) set.push(__("code"));
	if (f.workPackageId) set.push(__("work package"));
	if (f.costHead) set.push(__("cost head"));
	if (f.taskId) set.push(__("task"));
	return set;
});
const moreSummaryText = computed(() =>
	moreSummary.value.length
		? __("{0} set", [moreSummary.value.join(", ")])
		: __("code, work package, cost head, task")
);

// Pick an assembly to auto-fill unit / rate / description (the page then auto-explodes the line
// into sub-items).
function onAssemblyPicked(id) {
	form.value.assemblyId = id || null;
	if (!id) return;
	const a = props.assemblies[id];
	if (!a) return;
	if (a.uom) form.value.unit = a.uom;
	form.value.rate = a.rate;
	if (!form.value.description.trim()) form.value.description = a.name;
}

// Code is optional. Blank → parentGroupCode.NN (A.01, A.02 …).
function nextItemCode(groupId) {
	const g = props.groups.find((x) => x.id === groupId);
	const prefix = g?.code || "X";
	const items = props.items.filter((i) => i.groupId === groupId);
	const used = new Set(items.map((i) => i.code || ""));
	const re = new RegExp("^" + prefix.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\.(\\d+)$");
	let max = 0;
	for (const it of items) {
		const m = (it.code || "").match(re);
		if (m) max = Math.max(max, parseInt(m[1], 10));
	}
	let n = max + 1;
	let code = `${prefix}.${String(n).padStart(2, "0")}`;
	while (used.has(code)) {
		n++;
		code = `${prefix}.${String(n).padStart(2, "0")}`;
	}
	return code;
}

async function saveItem() {
	const f = form.value;
	if (!f.description.trim() || !f.unit) {
		showToast(__("Description and unit are required."), "error");
		return;
	}
	const groupId =
		props.modal.mode === "add"
			? props.modal.groupId
			: props.items.find((i) => i.id === props.modal.id)?.groupId;
	const payload = {
		code: f.code.trim() || nextItemCode(groupId),
		description: f.description.trim(),
		unit: f.unit,
		planned_qty: Number(f.plannedQty) || 0,
		rate: Number(f.rate) || 0,
		task: f.taskId || null,
		work_package: f.workPackageId || null,
		cost_head: f.costHead || null,
		assembly: f.assemblyId || null,
		quantity_source: f.assemblyId ? "Assembly" : "Manual",
	};
	try {
		if (props.modal.mode === "add") {
			const created = await adapter.create("BOQ Item", {
				boq: props.boqId,
				boq_group: props.modal.groupId,
				...payload,
			});
			emit("created", created?.name || null, !!f.assemblyId);
		} else {
			await adapter.update("BOQ Item", props.modal.id, payload);
			emit("saved");
		}
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to save item"), "error");
	}
}
</script>

<template>
	<!-- ========== Item modal (add + edit) ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4"
		@click="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 shadow-fp-lg w-full max-w-lg"
			style="border-radius: 2px"
			@click.stop
		>
			<div class="px-4 py-3 border-b border-ink-200 flex items-center">
				<h2 class="text-sm font-semibold text-ink-900">
					{{ modal.mode === "add" ? __("New item") : __("Edit item") }}
				</h2>
				<button
					type="button"
					@click="emit('close')"
					class="ms-auto text-ink-400 hover:text-ink-900"
					:aria-label="__('Close')"
				>
					<svg
						class="w-4 h-4"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="1.8"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
						v-html="getWorkspaceIconPath('x')"
					/>
				</button>
			</div>
			<div class="p-4 space-y-3">
				<!-- S429 — what almost every line needs, upfront. The assembly comes
				     first because picking one fills the description, unit and rate;
				     leaving it empty makes a manual line, which then explodes into
				     snapshot sub-items on save. -->
				<DeskField
					:label="__('Assembly')"
					:hint="
						__(
							'Optional. Fills the unit and rate, and adds its materials and labour as sub-items when you save.'
						)
					"
				>
					<DeskLinkPicker
						v-model="form.assemblyId"
						doctype="Assembly"
						label-field="assembly_name"
						value-field="name"
						:search-fields="['assembly_code', 'assembly_name', 'name']"
						:placeholder="__('— Manual line —')"
						@change="onAssemblyPicked"
					/>
				</DeskField>
				<DeskField :label="__('Description')" required>
					<DeskTextarea
						v-model="form.description"
						:rows="2"
						:placeholder="__('What does this line of work include?')"
					/>
				</DeskField>
				<div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
					<DeskField :label="__('Quantity')">
						<DeskInput v-model="form.plannedQty" type="number" />
					</DeskField>
					<DeskField :label="__('Unit')" required>
						<DeskLinkPicker
							v-model="form.unit"
							doctype="UOM"
							label-field="name"
							value-field="name"
							:search-fields="['name']"
							:placeholder="__('— Unit —')"
						/>
					</DeskField>
					<DeskField
						:label="`${__('Rate')} (${currencySymbol()})`"
						:hint="form.assemblyId ? __('From the assembly') : ''"
					>
						<DeskInput v-model="form.rate" type="number" />
					</DeskField>
					<DeskField :label="__('Amount')">
						<div class="desk-input bg-ink-50 text-end tabular-nums">
							{{ fmtINR(plannedAmountPreview) }}
						</div>
					</DeskField>
				</div>

				<!-- Everything else, one click away. Says what is set while closed. -->
				<button
					type="button"
					class="w-full flex items-center gap-2 text-xs text-ink-700 hover:text-ink-900 pt-1"
					:aria-expanded="moreOpen"
					@click="moreOpen = !moreOpen"
				>
					<svg
						class="w-3.5 h-3.5 transition-transform rtl:-scale-x-100"
						:class="moreOpen ? 'rotate-90 rtl:-rotate-90' : ''"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
						aria-hidden="true"
					>
						<path d="m9 18 6-6-6-6" />
					</svg>
					<span class="font-medium">{{ __("More options") }}</span>
					<span v-if="!moreOpen" class="text-ink-500 truncate">{{
						moreSummaryText
					}}</span>
				</button>

				<div v-if="moreOpen" class="space-y-3 border-t border-ink-100 pt-3">
					<div class="grid grid-cols-2 gap-3">
						<DeskField
							:label="__('Code')"
							:hint="__('Blank picks the next one (e.g. A.05).')"
						>
							<DeskInput v-model="form.code" :placeholder="__('Auto')" />
						</DeskField>
						<DeskField :label="__('Cost head')">
							<DeskSelect v-model="form.costHead">
								<option value="">—</option>
								<option value="Material">{{ __("Material") }}</option>
								<option value="Labour">{{ __("Labour") }}</option>
								<option value="Equipment">{{ __("Equipment") }}</option>
								<option value="Subcontract">
									{{ __("Subcontract") }}
								</option>
								<option value="Preliminaries">
									{{ __("Preliminaries") }}
								</option>
								<option value="Other">{{ __("Other") }}</option>
							</DeskSelect>
						</DeskField>
						<DeskField
							:label="__('Work package')"
							:hint="__('Rolls this line up under its work package.')"
						>
							<DeskLinkPicker
								v-model="form.workPackageId"
								doctype="Work Package"
								label-field="work_package_name"
								value-field="name"
								:search-fields="['work_package_name', 'code', 'name']"
								:filters="linkFilters"
								:placeholder="__('— None —')"
							/>
						</DeskField>
						<DeskField
							:label="__('Link to task')"
							:hint="__('Actuals follow the linked task progress.')"
						>
							<DeskLinkPicker
								v-model="form.taskId"
								doctype="Task"
								label-field="subject"
								value-field="name"
								:search-fields="['subject', 'name']"
								:filters="linkFilters"
								:placeholder="__('— Not linked —')"
							/>
						</DeskField>
					</div>
				</div>
			</div>
			<div class="px-4 py-2 border-t border-ink-200 flex items-center justify-end gap-2">
				<button
					type="button"
					@click="emit('close')"
					class="text-xs text-ink-600 hover:text-ink-900 px-2 py-1"
				>
					{{ __("Cancel") }}
				</button>
				<button
					v-if="canEdit('boq')"
					type="button"
					@click="saveItem"
					class="desk-save-btn"
				>
					{{ modal.mode === "add" ? __("Create item") : __("Save changes") }}
				</button>
			</div>
		</div>
	</div>
</template>
