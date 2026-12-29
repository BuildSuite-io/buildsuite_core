<script setup>
// The Material Issue purpose of Stock Entry, in the Stock workspace (/stock/material-issue/...):
// record / edit a draft. The store is derived from the project, never picked.

import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useProjectOptions } from "@/composables/useProjectOptions";
import {
	getMaterialConsumption,
	getSiteStock,
	saveMaterialConsumption,
} from "@/data/materialConsumptionApi";
import { showToast } from "@/utils/appToast";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, default: "" } });
const router = useRouter();
const { projectOptions } = useProjectOptions();
const { canEdit, canCreate } = usePermissions();
const { canCreatePurpose } = useStockEntryPurposes();

const editing = computed(() => !!props.id);
const canSaveForm = computed(
	() =>
		canCreatePurpose("Material Issue") &&
		(editing.value ? canEdit("materialConsumption") : canCreate("materialConsumption"))
);
const form = reactive({ project: "", cost_code: null, lines: [] });
const ext = useExtensionFields("Stock Entry", form);
if (!editing.value) ext.defaults();
const saving = ref(false);
const warehouse = ref("");
// This project's bills book its material, so nothing is issued by hand.
const booksOnInvoice = ref(false);
const stock = ref([]);
const loadingStock = ref(false);
const addPick = ref(null);

// reqId: a slower reply for the old project must not land last.
let stockReq = 0;
async function loadStock(project) {
	const my = ++stockReq;
	warehouse.value = "";
	booksOnInvoice.value = false;
	stock.value = [];
	if (!project) return;
	loadingStock.value = true;
	try {
		const res = await getSiteStock(project);
		if (my !== stockReq) return;
		warehouse.value = res.warehouse || "";
		booksOnInvoice.value = !!res.books_on_invoice;
		stock.value = res.rows || [];
	} catch (err) {
		if (my === stockReq) showToast(err.message || __("Could not load site stock"), "error");
	} finally {
		if (my === stockReq) loadingStock.value = false;
	}
}

// Cost code and stock both belong to one project, so both reset. In edit mode
// onMounted owns the load — a second one here would race it and the guard would
// drop whichever lost, leaving the lines built from empty stock.
watch(
	() => form.project,
	(project) => {
		if (editing.value) return;
		form.cost_code = null;
		form.lines = [];
		addPick.value = null;
		loadStock(project);
	}
);

onMounted(async () => {
	if (!editing.value) return;
	try {
		const doc = await getMaterialConsumption(props.id);
		if (doc.docstatus !== 0) {
			// A posted entry has moved stock — cancelled, never edited.
			router.replace(`/stock/material-issue/${props.id}`);
			return;
		}
		await ext.load(doc); // an installed app's Custom Fields
		form.project = doc.project || "";
		form.cost_code = doc.cost_code_label
			? {
					type: (doc.cost_code_type || "").toLowerCase(),
					group_code: doc.cost_code_group || "",
					item_code: doc.cost_code_item || null,
					label: doc.cost_code_label,
			  }
			: null;
		await loadStock(form.project);
		// A draft deducts nothing, so availability still includes it.
		form.lines = (doc.items || []).map((it) => {
			const s = stock.value.find((r) => r.item_code === it.item_code);
			return {
				item_code: it.item_code,
				item_name: it.item_name || it.item_code,
				uom: it.uom || s?.uom || "",
				available: s?.available ?? 0,
				qty: it.qty,
			};
		});
	} catch (err) {
		showToast(err.message || __("Could not load this entry"), "error");
	}
});

const added = computed(() => new Set(form.lines.map((l) => l.item_code)));

const pickerOptions = computed(() =>
	stock.value
		.filter((r) => !added.value.has(r.item_code))
		.map((r) => ({
			value: r.item_code,
			label: r.item_name,
			// Code trails the qty so search matches either.
			hint: `${r.available} ${r.uom} available · ${r.item_code}`,
		}))
);

function addItem(code) {
	const row = stock.value.find((r) => r.item_code === code);
	if (row) form.lines.push({ ...row, qty: null });
	addPick.value = null;
}

// `max` stops the spinner, not typing or pasting.
function setQty(line, value) {
	const n = Number(value);
	line.qty = !Number.isFinite(n) || n <= 0 ? null : Math.min(n, line.available);
}

// Clamped: an old draft can hold more than the store still has.
function leftAfter(line) {
	const qty = Math.min(Number(line.qty) || 0, line.available);
	return Math.max(0, line.available - qty);
}

const filledLines = computed(() => form.lines.filter((l) => Number(l.qty) > 0));
const canSave = computed(
	() => !!form.project && !booksOnInvoice.value && filledLines.value.length > 0
);

async function onSave() {
	saving.value = true;
	try {
		const payload = {
			name: props.id || undefined,
			project: form.project,
			cost_code: form.cost_code,
			items: filledLines.value.map((l) => ({
				item_code: l.item_code,
				qty: Number(l.qty),
				uom: l.uom,
			})),
			custom_fields: ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form);
		const res = await saveMaterialConsumption(payload);
		await ext.afterSave(res, { isNew: !editing.value });
		showToast(editing.value ? __("Material issue updated") : __("Material issue recorded"));
		router.push(
			editing.value
				? `/stock/material-issue/${res.name}`
				: { path: "/stock/stock-entries", query: { purpose: "Material Issue" } }
		);
	} catch (err) {
		showToast(err.message || __("Failed to save the material issue"), "error");
	} finally {
		saving.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Stock Entry"), to: "/stock/stock-entries" },
	{ label: editing.value ? props.id : __("Material Issue") },
]);
</script>

<template>
	<DeskPage
		:title="editing ? __('Edit {0}', [props.id]) : __('Material Issue')"
		:subtitle="
			__(
				'Stock Entry · material used at site, taken out of the project\'s stock. Cost-code it against the BOQ if you want it costed.'
			)
		"
		:breadcrumbs="breadcrumbs"
	>
		<div
			v-if="!canSaveForm"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{
				editing
					? __("You don't have permission to edit this material issue.")
					: __("You don't have permission to record a material issue.")
			}}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="
						saving ? __('Saving…') : editing ? __('Save changes') : __('Record issue')
					"
					:cancel-label="__('Cancel')"
					:can-save="canSave"
					:saving="saving"
					@save="onSave"
					@cancel="router.back()"
				/>
			</template>
			<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />

			<DeskSection id="booking" :title="__('Booking')" :cols="2">
				<DeskField
					name="project"
					:label="__('Project')"
					required
					:hint="
						editing ? 'Locked while editing — the record stays on its project.' : ''
					"
				>
					<DeskSearchableSelect
						v-model="form.project"
						:options="projectOptions"
						:disabled="editing"
						:placeholder="__('— Select project —')"
						search-placeholder="Search projects…"
					/>
				</DeskField>

				<DeskField
					name="cost_code"
					:label="__('Cost code')"
					hint="Optional. Set it to book this material against a BOQ group or line; leave it blank to record the issue without cost-coding it."
				>
					<CostCodePicker
						v-model="form.cost_code"
						:project-id="form.project"
						:placeholder="__('— Not cost-coded —')"
					/>
				</DeskField>
			</DeskSection>

			<DeskSection
				id="items-consumed"
				v-if="form.project"
				:title="__('Items consumed')"
				:cols="1"
			>
				<p v-if="booksOnInvoice" class="text-sm text-ink-700" data-test="books-on-invoice">
					{{
						__(
							"This project books material cost when the supplier's bill is submitted, so there is nothing to issue here."
						)
					}}
				</p>

				<!-- No store: an empty picker would look like an empty store. -->
				<p v-else-if="!warehouse && !loadingStock" class="text-sm text-danger-700">
					{{ __("This project has no store, so nothing can be issued from it.") }}
				</p>

				<template v-else-if="stock.length">
					<div class="w-96 max-w-full">
						<DeskSearchableSelect
							:model-value="addPick"
							:options="pickerOptions"
							:placeholder="__('+ Add item — search name or code…')"
							search-placeholder="Search site stock…"
							@update:model-value="addItem"
						/>
						<p class="text-[11px] text-ink-500 mt-1.5">
							{{
								stock.length === 1
									? __(
											"{0} of 1 item in site stock still to pick from. Availability shows as you search.",
											[pickerOptions.length]
									  )
									: __(
											"{0} of {1} items in site stock still to pick from. Availability shows as you search.",
											[pickerOptions.length, stock.length]
									  )
							}}
						</p>
					</div>

					<div
						v-if="form.lines.length"
						class="border border-ink-200 overflow-hidden mt-4"
						style="border-radius: 8px"
					>
						<div
							class="grid grid-cols-[1fr_110px_140px_110px_44px] gap-2 items-center px-3 py-2 bg-ink-50 border-b border-ink-200 text-[10px] uppercase tracking-wider text-ink-500 font-medium"
						>
							<span>{{ __("Item") }}</span>
							<span class="text-end">{{ __("In stock") }}</span>
							<span class="text-end">{{ __("Issue now") }}</span>
							<span class="text-end">{{ __("Left after") }}</span>
							<span></span>
						</div>
						<div
							v-for="(line, i) in form.lines"
							:key="line.item_code"
							class="grid grid-cols-[1fr_110px_140px_110px_44px] gap-2 items-center px-3 py-2.5 border-b border-ink-100 last:border-0"
						>
							<div class="min-w-0">
								<div class="text-sm text-ink-900 truncate">
									{{ line.item_name }}
								</div>
								<div class="text-[11px] text-ink-400">{{ line.uom }}</div>
							</div>
							<div class="text-xs tabular-nums text-ink-600 text-end">
								{{ line.available }}
							</div>
							<DeskInput
								:model-value="line.qty"
								type="number"
								min="0"
								:max="line.available"
								placeholder="0"
								class="!text-end"
								@update:model-value="setQty(line, $event)"
							/>
							<div
								class="text-xs tabular-nums text-end"
								:class="
									leftAfter(line) === 0
										? 'text-warning-700 font-medium'
										: 'text-ink-600'
								"
							>
								{{ leftAfter(line) }}
							</div>
							<button
								type="button"
								class="text-ink-400 hover:text-danger-600 text-sm justify-self-end"
								:aria-label="`Remove ${line.item_name}`"
								@click="form.lines.splice(i, 1)"
							>
								✕
							</button>
						</div>
					</div>

					<p v-if="form.lines.length" class="text-[11px] text-ink-400 mt-2">
						{{
							__(
								"You can't issue more than is at the project: quantities cap at what has come in less what has already gone out."
							)
						}}
					</p>
					<div
						v-else
						class="border border-dashed border-ink-200 py-6 text-center text-sm text-ink-500 mt-4"
						style="border-radius: 8px"
					>
						{{
							__(
								"Nothing added yet. Use the picker above to choose what left the store."
							)
						}}
					</div>
				</template>

				<p v-else-if="!loadingStock" class="text-sm text-ink-500">
					{{
						__(
							"Nothing in stock at this project. Material shows up here once a delivery is received, or it is transferred in or received as opening stock."
						)
					}}
				</p>
			</DeskSection>
			<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
		</DeskForm>
	</DeskPage>
</template>
