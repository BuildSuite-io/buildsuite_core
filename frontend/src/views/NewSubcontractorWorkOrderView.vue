<script setup>
// Subcontractor Work Order form — create + edit. Header fields (all Link
// fields use DeskLinkPicker) + an editable Schedule of Values grid. Each
// SOV line carries scope, a BOQ cost code (CostCodePicker), qty/uom, rate
// and a computed amount. Saved via the whitelisted save_work_order (the
// SOV child table can't go through the generic adapter). Status is
// workflow-driven, so it is never set from this form.

import { computed, defineAsyncComponent, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import { showToast } from "@/utils/appToast";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { usePermissions } from "@/composables/usePermissions";
import { getWorkOrder, saveWorkOrder } from "@/data/subcontractApi";
import { getTradeSuggestions } from "@/data/subcontractorManpowerApi";
import { BILLING_BASES, DEFAULT_BILLING_BASIS } from "@/utils/subconManpower";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import { activeCompanyFilter } from "@/composables/useActiveCompany";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

// Heavy (TipTap) — loaded lazily with the form.
const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

const route = useRoute();
const router = useRouter();
const { canCreate, canEdit } = usePermissions();
// Scope the Project picker to the active company; re-queries when the switcher changes.
const companyFilter = activeCompanyFilter();

const editingId = computed(() => route.params.id || null);
const isEdit = computed(() => !!editingId.value);
// Edit mode needs edit rights; create mode needs create rights.
const canSaveForm = computed(() =>
	isEdit.value ? canEdit("subcontractorWorkOrder") : canCreate("subcontractorWorkOrder")
);

function emptyLine() {
	return { scope: "", trade: "", cost_code: null, uom: "", qty: 0, rate: 0 };
}

function todayIso() {
	return new Date().toISOString().slice(0, 10);
}

const form = ref({
	subcontractor: route.query.subcontractor || "",
	project: route.query.project || "",
	date: todayIso(),
	delivery_type: "",
	billing_basis: DEFAULT_BILLING_BASIS,
	retention_percent: 5,
	terms_template: "",
	terms: "",
	lines: [emptyLine()],
});
const ext = useExtensionFields("Subcontractor Work Order", form);
ext.defaults();
const errors = ref({});
const saving = ref(false);
const loading = ref(false);

// Reconstruct the CostCodePicker object shape from the stored line fields.
function costCodeFromLine(l) {
	if (!l.cost_code_type) return null;
	return {
		type: (l.cost_code_type || "").toLowerCase(),
		group_code: l.cost_code_group || "",
		item_code: l.cost_code_item || null,
		label: l.cost_code_label || "",
	};
}

// Load an existing WO into the form in edit mode.
watch(
	editingId,
	async (id) => {
		if (!id) return;
		loading.value = true;
		try {
			const wo = await getWorkOrder(id);
			form.value = {
				subcontractor: wo.subcontractor || "",
				project: wo.project || "",
				date: wo.date || todayIso(),
				delivery_type: wo.delivery_type || "",
				billing_basis: wo.billing_basis || DEFAULT_BILLING_BASIS,
				retention_percent: wo.retention_percent ?? 5,
				terms_template: wo.terms_template || "",
				terms: wo.terms || "",
				lines: (wo.lines || []).map((l) => ({
					scope: l.scope || "",
					trade: l.trade || "",
					cost_code: costCodeFromLine(l),
					uom: l.uom || "",
					qty: l.qty || 0,
					rate: l.rate || 0,
				})),
			};
			await ext.load(wo);
			editorKey.value += 1;
			if (!form.value.lines.length) form.value.lines = [emptyLine()];
		} catch (err) {
			showToast(err.message || __("Failed to load work order"), "error");
		} finally {
			loading.value = false;
		}
	},
	{ immediate: true }
);

const total = computed(() =>
	form.value.lines.reduce((a, l) => a + (Number(l.qty) || 0) * (Number(l.rate) || 0), 0)
);

function lineAmount(line) {
	return (Number(line.qty) || 0) * (Number(line.rate) || 0);
}
function addLine() {
	form.value.lines.push(emptyLine());
}
function removeLine(idx) {
	form.value.lines.splice(idx, 1);
}

// Remount the rich-text editor when terms are set for us (template pull or record load), so it
// initialises with that body.
const editorKey = ref(0);

// Importing a Terms and Conditions template fills the editable terms box.
async function onPickTermsTemplate(id) {
	form.value.terms_template = id;
	if (!id) return;
	try {
		const res = await frappeRequest({
			url: "frappe.client.get_value",
			params: { doctype: "Terms and Conditions", filters: id, fieldname: "terms" },
		});
		if (res?.terms) {
			form.value.terms = res.terms;
			editorKey.value += 1;
		}
	} catch {
		/* leave terms as-is if the template can't be read */
	}
}

// How the order is paid. On a Man-day order each line is a trade at a man-day rate, and the
// daily manpower count is what it is billed on.
const isManDay = computed(() => form.value.billing_basis === "Man-day");
const tradeSuggestions = ref([]);
getTradeSuggestions()
	.then((t) => (tradeSuggestions.value = t))
	.catch(() => {});

function validate() {
	const e = {};
	if (!form.value.subcontractor) e.subcontractor = __("Pick a subcontractor.");
	if (!form.value.project) e.project = __("Pick a project.");
	if (!form.value.lines.length) e.lines = __("Add at least one schedule-of-values line.");
	else if (isManDay.value && form.value.lines.some((l) => !(l.trade || "").trim()))
		e.lines = __(
			"A man-day work order needs a trade on every line: it is what the site team counts."
		);
	errors.value = e;
	return Object.keys(e).length === 0;
}

// Map a CostCodePicker selection onto the backend line fields.
function lineForSave(line) {
	const cc = line.cost_code;
	const out = {
		scope: line.scope,
		trade: isManDay.value ? (line.trade || "").trim() : line.trade || "",
		uom: line.uom,
		qty: Number(line.qty) || 0,
		rate: Number(line.rate) || 0,
		cost_code_type: "",
		cost_code_group: "",
		cost_code_item: "",
		cost_code_label: "",
	};
	if (cc && typeof cc === "object") {
		out.cost_code_type = cc.type === "item" ? "Item" : "Group";
		out.cost_code_group = cc.group_code || "";
		out.cost_code_item = cc.item_code || "";
		out.cost_code_label = cc.label || "";
	}
	return out;
}

async function onSave() {
	if (!validate()) return;
	saving.value = true;
	try {
		const payload = {
			name: editingId.value || undefined,
			subcontractor: form.value.subcontractor,
			project: form.value.project,
			date: form.value.date,
			delivery_type: form.value.delivery_type || null,
			billing_basis: form.value.billing_basis || DEFAULT_BILLING_BASIS,
			retention_percent: form.value.retention_percent,
			terms_template: form.value.terms_template || null,
			terms: form.value.terms,
			lines: form.value.lines.map(lineForSave),
			custom_fields: ext.payload(), // an installed app's Custom Fields (allow-listed server-side)
		};
		await ext.beforeSave(payload, form.value);
		const wo = await saveWorkOrder(payload);
		await ext.afterSave(wo, { isNew: !editingId.value });
		router.push(`/subcontractor-work-orders/${encodeURIComponent(wo.name)}`);
	} catch (err) {
		showToast(err.message || __("Failed to save work order"), "error");
	} finally {
		saving.value = false;
	}
}
function onCancel() {
	router.back();
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Subcontract"), to: "/subcontract" },
	{ label: __("Work Orders"), to: "/subcontractor-work-orders" },
	isEdit.value
		? {
				label: editingId.value,
				to: `/subcontractor-work-orders/${encodeURIComponent(editingId.value)}`,
		  }
		: { label: __("New") },
	...(isEdit.value ? [{ label: __("Edit") }] : []),
]);
const pageTitle = computed(() =>
	isEdit.value ? __("Edit {0}", [editingId.value]) : __("New Work Order")
);
const saveLabel = computed(() =>
	saving.value ? __("Saving…") : isEdit.value ? __("Save changes") : __("Create work order")
);
</script>

<template>
	<DeskPage :title="pageTitle" :breadcrumbs="breadcrumbs">
		<div
			v-if="!canSaveForm"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{
				isEdit
					? __("You don't have permission to edit this work order.")
					: __("You don't have permission to create a work order.")
			}}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="saveLabel"
					:saving="saving"
					@save="onSave"
					@cancel="onCancel"
				/>
			</template>
			<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />

			<DeskSection id="header" :title="__('Header')" :cols="3">
				<DeskField
					name="subcontractor"
					:label="__('Subcontractor')"
					required
					:error="errors.subcontractor"
				>
					<DeskLinkPicker
						v-model="form.subcontractor"
						data-test="pick-subcontractor"
						doctype="Supplier"
						label-field="supplier_name"
						value-field="name"
						:search-fields="['supplier_name', 'name']"
						:filters="[['supplier_type', '=', 'Subcontractor']]"
						:placeholder="__('Pick a subcontractor…')"
					/>
				</DeskField>
				<DeskField name="project" :label="__('Project')" required :error="errors.project">
					<DeskLinkPicker
						v-model="form.project"
						data-test="pick-project"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:search-fields="['project_name', 'name']"
						:filters="companyFilter"
						:placeholder="__('Pick a project…')"
					/>
				</DeskField>
				<DeskField name="date" :label="__('Date')" required
					><DeskInput v-model="form.date" type="date"
				/></DeskField>
				<DeskField name="delivery_type" :label="__('Delivery type')">
					<DeskLinkPicker
						v-model="form.delivery_type"
						doctype="Subcontract Delivery Type"
						label-field="name"
						value-field="name"
						:placeholder="__('Pick a delivery type…')"
					/>
				</DeskField>
				<DeskField
					name="billing_basis"
					:label="__('Billing basis')"
					required
					:hint="
						__(
							'Man-day: paid on the daily manpower count. Measured Quantity: paid on measured work; manpower is a cross-check.'
						)
					"
				>
					<DeskSelect v-model="form.billing_basis">
						<option v-for="b in BILLING_BASES" :key="b" :value="b">{{ __(b) }}</option>
					</DeskSelect>
				</DeskField>
				<DeskField name="retention_percent" :label="__('Retention %')"
					><DeskInput
						v-model.number="form.retention_percent"
						type="number"
						min="0"
						max="20"
						step="0.5"
				/></DeskField>
			</DeskSection>

			<!-- Schedule of values editor -->
			<section class="mt-6">
				<div class="flex items-center justify-between mb-2 gap-3">
					<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
						{{ __("Schedule of values") }}
					</h3>
					<button
						type="button"
						class="text-xs text-brand-700 hover:underline"
						@click="addLine"
					>
						{{ __("+ Add line") }}
					</button>
				</div>
				<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
					<table class="w-full text-xs" style="min-width: 720px">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-left px-3 py-2">{{ __("Scope") }}</th>
								<th class="text-left px-3 py-2">{{ __("Cost code") }}</th>
								<th v-if="isManDay" class="text-left px-3 py-2 w-40">
									{{ __("Trade") }}
								</th>
								<th class="text-right px-3 py-2">{{ __("Qty") }}</th>
								<th class="text-left px-3 py-2">{{ __("UOM") }}</th>
								<th class="text-right px-3 py-2">{{ __("Rate") }}</th>
								<th class="text-right px-3 py-2">{{ __("Amount") }}</th>
								<th class="text-center px-2 py-2 w-8"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(line, idx) in form.lines"
								:key="idx"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-3">
									<input
										v-model="line.scope"
										class="w-full bg-transparent text-xs py-1.5 focus:outline-none"
										:placeholder="__('Describe the work — free text')"
									/>
								</td>
								<td class="px-3 py-3" style="min-width: 160px">
									<CostCodePicker
										v-model="line.cost_code"
										:project-id="form.project"
										:placeholder="__('Pick code…')"
									/>
								</td>
								<td v-if="isManDay" class="px-3 py-3" style="min-width: 140px">
									<input
										v-model="line.trade"
										list="wo-line-trades"
										class="w-full bg-transparent text-xs py-1.5 focus:outline-none"
										:placeholder="__('Mason, helper…')"
									/>
								</td>
								<td class="px-3 py-3">
									<input
										v-model.number="line.qty"
										type="number"
										min="0"
										class="w-full bg-transparent text-xs text-right tabular-nums py-1.5 focus:outline-none"
									/>
								</td>
								<td class="px-3 py-3" style="min-width: 120px">
									<!-- On a Man-day order Qty is man-days: the server sets the Man-day unit. -->
									<span v-if="isManDay" class="text-xs text-ink-600">{{
										__("Man-day")
									}}</span>
									<DeskLinkPicker
										v-else
										v-model="line.uom"
										doctype="UOM"
										label-field="name"
										value-field="name"
										placeholder="—"
									/>
								</td>
								<td class="px-3 py-3">
									<input
										v-model.number="line.rate"
										type="number"
										min="0"
										step="0.01"
										class="w-full bg-transparent text-xs text-right tabular-nums py-1.5 focus:outline-none"
									/>
								</td>
								<td
									class="px-3 py-3 text-right tabular-nums text-ink-900 font-medium"
								>
									{{ fmtINR(lineAmount(line)) }}
								</td>
								<td class="px-2 py-3 text-center">
									<button
										type="button"
										class="text-ink-400 hover:text-danger-600"
										:title="__('Remove')"
										@click="removeLine(idx)"
									>
										✕
									</button>
								</td>
							</tr>
						</tbody>
						<tfoot>
							<tr class="border-t-2 border-ink-200 bg-ink-50">
								<td
									:colspan="isManDay ? 6 : 5"
									class="px-3 py-2 text-right text-xs font-semibold text-ink-700 uppercase tracking-wider"
								>
									{{ __("Total") }}
								</td>
								<td
									class="px-3 py-2 text-right tabular-nums text-sm font-semibold text-ink-900"
								>
									{{ fmtINR(total) }}
								</td>
								<td></td>
							</tr>
						</tfoot>
					</table>
				</div>
				<datalist id="wo-line-trades">
					<option v-for="t in tradeSuggestions" :key="t" :value="t" />
				</datalist>
				<p v-if="isManDay" class="text-[10px] text-ink-400 mt-1">
					{{
						__(
							"Man-day order: Qty is the man-days awarded, Rate the price of one man-day of that trade."
						)
					}}
				</p>
				<p v-if="errors.lines" class="text-xs text-danger-700 mt-1">{{ errors.lines }}</p>
			</section>

			<!-- Terms & conditions — extra top margin so the header isn't cramped against
					 the schedule-of-values table above. -->
			<DeskSection
				id="terms-conditions"
				:title="__('Terms & conditions')"
				:cols="1"
				class="mt-8"
			>
				<DeskField
					name="terms_template"
					:label="__('Import from template')"
					:hint="
						__(
							'Pick a standard template to fill the box below. You can edit the text after importing.'
						)
					"
				>
					<DeskLinkPicker
						:model-value="form.terms_template"
						doctype="Terms and Conditions"
						label-field="name"
						value-field="name"
						:placeholder="__('— Choose a terms template —')"
						@update:model-value="onPickTermsTemplate"
					/>
				</DeskField>
				<DeskField name="terms" :label="__('Terms')">
					<RichTextEditor :key="editorKey" v-model="form.terms" min-height="10rem" />
				</DeskField>
			</DeskSection>
			<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
		</DeskForm>
	</DeskPage>
</template>
