<script setup>
// The form for the two Stock Entry purposes that are not consumption (prototype S480/S481):
//
//   Material Transfer  from one warehouse to another. Only what is in stock at the source can be
//                      picked, and never more than is there.
//   Material Receipt   stock coming in with no purchase order: opening stock, free-issue material
//                      from the client. Any stock item.
//
// It moves between WAREHOUSES: a project's site store or a company warehouse such as a central
// store, so "site to site" and "central store to site" are the same form.
//
// New: /stock/stock-entries/new?purpose=…   Edit (Draft only): /stock/stock-entries/:id/edit
// "Save as draft" moves nothing; Submit posts it. Every rule (same company, not below zero, the
// date) is the server's (api.stock_entry); this form shows the reason it gives.
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useStockEntryPurposes } from "@/composables/useStockEntryPurposes";
import { companyAwarenessEnabled } from "@/composables/useActiveCompany";
import {
	getStockEntry,
	getWarehouseOptions,
	getWarehouseStock,
	saveStockEntry,
	submitStockEntry,
} from "@/data/stockEntryApi";
import { localToday } from "@/utils/pettyCash";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, default: "" } });
const route = useRoute();
const router = useRouter();
const { canCreate, canEdit } = usePermissions();
const { canCreatePurpose } = useStockEntryPurposes();
const multiCompany = companyAwarenessEnabled();

const PURPOSES = ["Material Transfer", "Material Receipt"];
const isEdit = computed(() => !!props.id);
const allowedPurposes = computed(() =>
	(isEdit.value ? canEdit("stockEntry") : canCreate("stockEntry"))
		? PURPOSES.filter((p) => canCreatePurpose(p))
		: []
);

const purpose = ref("");
const fromWarehouse = ref("");
const toWarehouse = ref("");
const postingDate = ref(localToday());
const remarks = ref("");
// Moving material whose cost the source project booked on the supplier's bill: it is no longer in
// stock, and its cost goes with it.
const moveBooked = ref(false);
// Where the destination project books it, when it is booked there on arrival.
const costCode = ref(null);
const lines = ref([]); // { item_code, item_name, uom, qty }
const error = ref("");
const saving = ref(false);
const today = localToday();
let loading = false; // true while an existing Draft is being put on the form

const isTransfer = computed(() => purpose.value === "Material Transfer");

const warehouses = ref([]);
const byName = computed(() => new Map(warehouses.value.map((w) => [w.name, w])));

onMounted(async () => {
	try {
		warehouses.value = await getWarehouseOptions();
	} catch (err) {
		error.value = err.message;
	}
	if (!isEdit.value) {
		const asked = route.query.purpose;
		purpose.value = allowedPurposes.value.includes(asked)
			? asked
			: allowedPurposes.value[0] || "";
		return;
	}
	try {
		const rec = await getStockEntry(props.id);
		if (rec.docstatus !== 0 || !allowedPurposes.value.includes(rec.purpose)) {
			router.replace(`/stock/stock-entries/${props.id}`);
			return;
		}
		loading = true;
		purpose.value = rec.purpose;
		fromWarehouse.value = rec.from_warehouse || "";
		toWarehouse.value = rec.to_warehouse || "";
		postingDate.value = rec.posting_date || today;
		remarks.value = rec.remarks || "";
		moveBooked.value = !!rec.move_booked;
		costCode.value = rec.cost_code_label
			? {
					type: (rec.cost_code_type || "").toLowerCase(),
					group_code: rec.cost_code_group || "",
					item_code: rec.cost_code_item || null,
					label: rec.cost_code_label,
			  }
			: null;
		lines.value = (rec.items || []).map((it) => ({
			item_code: it.item_code,
			item_name: it.item_name || it.item_code,
			uom: it.uom || "",
			qty: it.qty,
		}));
		if (isTransfer.value) await loadSourceStock(fromWarehouse.value);
		Promise.resolve().then(() => (loading = false));
	} catch (err) {
		error.value = err.message;
	}
});

// A warehouse of a finished project is not offered, unless the entry already names it.
function live(w) {
	if (!w.project || w.name === fromWarehouse.value || w.name === toWarehouse.value) return true;
	return w.project_status === "Ongoing" || w.project_status === "Delayed";
}
const option = (w) => ({
	value: w.name,
	label: w.warehouse_name || w.name,
	hint: [w.project_name, multiCompany.value ? w.company : ""].filter(Boolean).join(" · "),
	group: w.project ? __("Site stores") : __("Company warehouses"),
});
const fromOptions = computed(() => warehouses.value.filter(live).map(option));
// A transfer stays inside one company, so the destination list is the source's company, less
// the source itself.
const toOptions = computed(() => {
	const all = warehouses.value.filter(live);
	if (!isTransfer.value) return all.map(option);
	const from = byName.value.get(fromWarehouse.value);
	return all
		.filter((w) => w.name !== fromWarehouse.value && (!from || w.company === from.company))
		.map(option);
});

const sourceBooks = computed(
	() => isTransfer.value && !!byName.value.get(fromWarehouse.value)?.has_booked
);
const target = computed(() => byName.value.get(toWarehouse.value));
// Booked on arrival, except material still waiting for its bill: the bill books that one, with
// this same cost code.
const targetBooks = computed(() => !!target.value?.books_on_invoice);

// ---- what is at the source (transfers) -------------------------------------------------------
const sourceStock = ref([]);
let stockReq = 0;
async function loadSourceStock(warehouse) {
	const my = ++stockReq;
	sourceStock.value = [];
	if (!warehouse) return;
	try {
		const rows = await getWarehouseStock(warehouse, moveBooked.value);
		if (my === stockReq) sourceStock.value = rows || [];
	} catch (err) {
		if (my === stockReq) error.value = err.message;
	}
}
const stockByItem = computed(() => new Map(sourceStock.value.map((r) => [r.item_code, r])));
const available = (code) => stockByItem.value.get(code)?.available ?? 0;
const leftAfter = (l) => Math.max(0, available(l.item_code) - (Number(l.qty) || 0));
const over = (l) =>
	isTransfer.value && !!l.item_code && (Number(l.qty) || 0) > available(l.item_code);

// The lines belong to the source: change it and they no longer mean anything.
watch(fromWarehouse, (v) => {
	if (loading || !isTransfer.value) return;
	lines.value = [];
	// Usually what is moved from such a project has been billed.
	moveBooked.value = !!byName.value.get(v)?.books_on_invoice;
	loadSourceStock(v);
	const from = byName.value.get(v);
	const to = byName.value.get(toWarehouse.value);
	if (to && from && (to.company !== from.company || to.name === from.name))
		toWarehouse.value = "";
});
watch(moveBooked, () => {
	if (loading) return;
	lines.value = [];
	loadSourceStock(fromWarehouse.value);
});
watch(toWarehouse, () => {
	if (!loading) costCode.value = null;
});
watch(purpose, (v, old) => {
	if (old && v !== old && !isEdit.value) {
		lines.value = [];
		fromWarehouse.value = "";
	}
});

// ---- adding items ------------------------------------------------------------------------------
const usedItems = computed(() => lines.value.map((l) => l.item_code));
const addPick = ref(null);
const stockPickerOptions = computed(() =>
	sourceStock.value
		.filter((r) => !usedItems.value.includes(r.item_code))
		.map((r) => ({
			value: r.item_code,
			label: r.item_name || r.item_code,
			hint: __("{0} {1} available · {2}", [r.available, r.uom, r.item_code]),
		}))
);
function addFromStock(code) {
	addPick.value = null;
	const r = stockByItem.value.get(code);
	if (!r || usedItems.value.includes(code)) return;
	lines.value.push({
		item_code: r.item_code,
		item_name: r.item_name || r.item_code,
		uom: r.uom,
		qty: null,
	});
}
// A receipt takes any stock item: not a fixed asset, not a template with variants.
const RECEIPT_ITEM_FILTERS = { is_stock_item: 1, disabled: 0, is_fixed_asset: 0, has_variants: 0 };
const itemPick = ref("");
async function addItem(code) {
	itemPick.value = "";
	if (!code || usedItems.value.includes(code)) return;
	let item = {};
	try {
		item =
			(await frappeRequest({
				url: "frappe.client.get_value",
				params: { doctype: "Item", filters: code, fieldname: ["item_name", "stock_uom"] },
			})) || {};
	} catch {
		/* the name stands in for the label */
	}
	lines.value.push({
		item_code: code,
		item_name: item.item_name || code,
		uom: item.stock_uom || "",
		qty: null,
	});
}
function removeLine(i) {
	lines.value.splice(i, 1);
}

const chosen = computed(() =>
	lines.value
		.filter((l) => l.item_code && (Number(l.qty) || 0) > 0)
		.map((l) => ({ item_code: l.item_code, qty: Number(l.qty) }))
);
const canSave = computed(
	() =>
		!saving.value &&
		!!purpose.value &&
		!!toWarehouse.value &&
		(!isTransfer.value || !!fromWarehouse.value) &&
		chosen.value.length > 0 &&
		!lines.value.some(over)
);

async function save(submit) {
	error.value = "";
	saving.value = true;
	try {
		let res = await saveStockEntry({
			name: props.id || undefined,
			purpose: purpose.value,
			from_warehouse: isTransfer.value ? fromWarehouse.value : undefined,
			to_warehouse: toWarehouse.value,
			posting_date: postingDate.value,
			remarks: remarks.value,
			move_booked: sourceBooks.value && moveBooked.value,
			cost_code: targetBooks.value ? costCode.value : null,
			items: chosen.value,
		});
		if (submit) {
			try {
				res = await submitStockEntry(res.name);
			} catch (err) {
				// Saved as a draft, but not posted: open the draft and say why.
				showToast(err.message, "error");
			}
		}
		router.push(`/stock/stock-entries/${res.name}`);
	} catch (err) {
		error.value = err.message;
	} finally {
		saving.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Stock"), to: "/stock" },
	{ label: __("Stock Entry"), to: "/stock/stock-entries" },
	{ label: isEdit.value ? props.id : purpose.value ? __(purpose.value) : __("New") },
]);
const subtitle = computed(() =>
	isTransfer.value
		? __(
				"Stock Entry · moves material from one warehouse to another: site to site, or a central store to a site. Nothing moves until it is submitted."
		  )
		: __(
				"Stock Entry · stock coming in with no purchase order: opening stock, or material the client supplied."
		  )
);
const title = computed(() =>
	isEdit.value
		? __("Edit {0}", [props.id])
		: purpose.value
		? __(purpose.value)
		: __("New Stock Entry")
);
</script>

<template>
	<DeskPage :title="title" :subtitle="subtitle" :breadcrumbs="breadcrumbs">
		<div
			v-if="!isEdit && !allowedPurposes.length"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to record a stock transfer or receipt.") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="__('Submit')"
					:saving-label="__('Saving…')"
					:cancel-label="__('Cancel')"
					:can-save="canSave"
					:saving="saving"
					@save="save(true)"
					@cancel="router.back()"
				>
					<template #menu>
						<button
							type="button"
							:disabled="!canSave"
							class="text-xs text-ink-700 px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 disabled:opacity-50 disabled:cursor-not-allowed"
							style="border-radius: 6px"
							data-test="stock-entry-save-draft"
							@click="save(false)"
						>
							{{ __("Save as draft") }}
						</button>
					</template>
				</DeskActionBar>
			</template>

			<div
				v-if="error"
				class="mb-4 bg-danger-50 border border-danger-200 rounded-lg px-4 py-3 text-sm text-danger-700"
				role="alert"
			>
				{{ error }}
			</div>

			<DeskSection :title="__('Movement')" :cols="2">
				<DeskField
					:label="__('Purpose')"
					required
					:hint="isEdit ? __('Fixed once the entry exists.') : ''"
				>
					<DeskSelect v-model="purpose" :disabled="isEdit || allowedPurposes.length < 2">
						<option
							v-for="p in isEdit ? [purpose] : allowedPurposes"
							:key="p"
							:value="p"
						>
							{{ __(p) }}
						</option>
					</DeskSelect>
				</DeskField>
				<DeskField
					:label="__('Date')"
					required
					:hint="__('The day the material moved. Not a future date.')"
				>
					<DeskInput v-model="postingDate" type="date" :max="today" />
				</DeskField>
				<DeskField
					v-if="isTransfer"
					:label="__('From warehouse')"
					required
					:hint="
						__(
							'Where the material is now: a project\'s site store or a company warehouse.'
						)
					"
				>
					<DeskSearchableSelect
						v-model="fromWarehouse"
						:options="fromOptions"
						:placeholder="__('— Select warehouse —')"
						:search-placeholder="__('Search warehouses…')"
					/>
				</DeskField>
				<DeskField
					:label="isTransfer ? __('To warehouse') : __('Warehouse')"
					required
					:hint="
						isTransfer
							? multiCompany
								? __('A warehouse of the same company as the source.')
								: __('Where it is going.')
							: __('The warehouse whose stock this adds to.')
					"
				>
					<DeskSearchableSelect
						v-model="toWarehouse"
						:options="toOptions"
						:placeholder="__('— Select warehouse —')"
						:search-placeholder="__('Search warehouses…')"
						:disabled="isTransfer && !fromWarehouse"
					/>
				</DeskField>
				<DeskField
					v-if="sourceBooks"
					:label="__('Material')"
					:hint="
						moveBooked
							? __(
									'Its cost moves too: off the source project and onto the destination. Submit it when the material arrives.'
							  )
							: !byName.get(fromWarehouse)?.books_on_invoice
							? __('In stock at the source. It moves as stock.')
							: __(
									'Received at the source and not yet on a bill. It moves as stock, and its bill charges the project it went to.'
							  )
					"
				>
					<DeskSelect
						:model-value="moveBooked ? 'booked' : 'stock'"
						data-test="move-booked"
						@update:model-value="moveBooked = $event === 'booked'"
					>
						<option value="booked">{{ __("Already booked to the project") }}</option>
						<option value="stock">
							{{
								byName.get(fromWarehouse)?.books_on_invoice
									? __("Waiting for its bill")
									: __("In stock")
							}}
						</option>
					</DeskSelect>
				</DeskField>
				<DeskField
					v-if="targetBooks"
					:label="__('Cost code')"
					:hint="
						__('Optional. The BOQ group or line it is booked to at the destination.')
					"
				>
					<CostCodePicker
						v-model="costCode"
						:project-id="target.project"
						:placeholder="__('— Not cost-coded —')"
					/>
				</DeskField>
				<DeskField
					:label="__('Remarks')"
					class="md:col-span-2"
					:hint="
						isTransfer
							? __('Why it is moving, the vehicle, who is carrying it.')
							: __(
									'Where it came from: opening count, client free-issue, and so on.'
							  )
					"
				>
					<DeskTextarea v-model="remarks" :rows="2" />
				</DeskField>
			</DeskSection>

			<DeskSection
				v-if="isTransfer ? fromWarehouse : purpose"
				:title="__('Items')"
				:cols="1"
			>
				<div class="w-96 max-w-full mb-4">
					<DeskSearchableSelect
						v-if="isTransfer"
						:model-value="addPick"
						:options="stockPickerOptions"
						:placeholder="__('+ Add item: search name or code…')"
						:search-placeholder="__('Search stock at the source…')"
						@update:model-value="addFromStock"
					/>
					<DeskLinkPicker
						v-else
						:model-value="itemPick"
						doctype="Item"
						label-field="item_name"
						value-field="name"
						:search-fields="['item_name', 'item_code']"
						:filters="RECEIPT_ITEM_FILTERS"
						:placeholder="__('+ Add item: search name or code…')"
						@update:model-value="addItem"
					/>
					<p class="text-[11px] text-ink-500 mt-1.5">
						<template v-if="sourceBooks && moveBooked">{{
							__(
								"Only material booked to the source project and not moved or returned since."
							)
						}}</template>
						<template v-else-if="isTransfer">{{
							__("Only what is in stock at the source warehouse can be moved.")
						}}</template>
						<template v-else>{{
							__(
								"Stock items only. Fixed assets (items under Assets) are not stock."
							)
						}}</template>
					</p>
				</div>

				<div v-if="lines.length" class="border border-ink-200 rounded-lg overflow-x-auto">
					<div
						:class="[
							'grid gap-2 items-center px-3 py-2 bg-ink-50 border-b border-ink-200 text-[10px] uppercase tracking-wider text-ink-500 font-medium min-w-[520px]',
							isTransfer
								? 'grid-cols-[1fr_110px_140px_110px_44px]'
								: 'grid-cols-[1fr_140px_44px]',
						]"
					>
						<span>{{ __("Item") }}</span>
						<span v-if="isTransfer" class="text-end">{{
							sourceBooks && moveBooked ? __("Booked") : __("In stock")
						}}</span>
						<span class="text-end">{{
							isTransfer ? __("Transfer") : __("Quantity")
						}}</span>
						<span v-if="isTransfer" class="text-end">{{ __("Left after") }}</span>
						<span></span>
					</div>
					<div
						v-for="(l, i) in lines"
						:key="l.item_code"
						:class="[
							'grid gap-2 items-center px-3 py-2.5 border-b border-ink-100 last:border-0 min-w-[520px]',
							isTransfer
								? 'grid-cols-[1fr_110px_140px_110px_44px]'
								: 'grid-cols-[1fr_140px_44px]',
						]"
					>
						<div class="min-w-0">
							<div class="text-sm text-ink-900 truncate">{{ l.item_name }}</div>
							<div class="text-[11px] text-ink-500">{{ l.uom || "—" }}</div>
							<div v-if="over(l)" class="text-[11px] text-danger-700">
								{{
									sourceBooks && moveBooked
										? __("More than is booked there.")
										: __("More than is in stock.")
								}}
							</div>
						</div>
						<div v-if="isTransfer" class="text-xs tabular-nums text-ink-600 text-end">
							{{ available(l.item_code) }}
						</div>
						<DeskInput
							v-model.number="l.qty"
							type="number"
							min="0"
							:max="isTransfer ? available(l.item_code) : undefined"
							placeholder="0"
							class="!text-end"
							:aria-label="__('Quantity of {0}', [l.item_name])"
						/>
						<div
							v-if="isTransfer"
							class="text-xs tabular-nums text-end"
							:class="
								leftAfter(l) === 0
									? 'text-warning-700 font-medium'
									: 'text-ink-600'
							"
						>
							{{ leftAfter(l) }}
						</div>
						<button
							type="button"
							class="text-ink-400 hover:text-danger-600 text-sm justify-self-end"
							:aria-label="__('Remove {0}', [l.item_name])"
							@click="removeLine(i)"
						>
							✕
						</button>
					</div>
				</div>
				<div
					v-else
					class="border border-dashed border-ink-200 rounded-lg py-6 text-center text-sm text-ink-500"
				>
					{{ __("Nothing added yet. Use the picker above.") }}
				</div>
			</DeskSection>
		</DeskForm>
	</DeskPage>
</template>
