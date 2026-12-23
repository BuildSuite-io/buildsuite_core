<script setup>
// Purchase Order form — create + edit (draft only). Supplier + project header and
// an editable item grid (item, qty, uom, rate → amount). Honors ?mr=<id> to convert
// an approved Material Request: project + still-to-order lines pre-fill and the PO's
// lines are linked back to the request. Saved via save_purchase_order.
// Taxes and Charges: a new order starts with the quotation's taxes, else the company's default
// Purchase Taxes and Charges Template; pick another template or edit the rows, as on a supplier bill.
import { computed, defineAsyncComponent, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { frappeRequest } from "frappe-ui-frappe-request";
import { showToast } from "@/utils/appToast";
import {
	getPurchaseOrder,
	getMrForPo,
	getPoTaxDefaults,
	savePurchaseOrder,
} from "@/data/procurementApi";
import { getSqForPo, todayISO } from "@/data/rfqApi";
import { getSupplierBillItemDetails } from "@/data/supplierBillApi";
import SupplierPicker from "@/components/procurement/SupplierPicker.vue";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import CostCodePicker from "@/components/CostCodePicker.vue";
import ItemFormModal from "@/components/ItemFormModal.vue";
import { usePermissions } from "@/composables/usePermissions";
import { useSupplierTrades } from "@/composables/useSupplierTrades";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import { workingCompanyFilter } from "@/composables/useActiveCompany";
import {
	EDITABLE_CHARGE_TYPES,
	blankTaxRow,
	computeTaxes,
	taxPayload,
} from "@/utils/purchaseTaxes";
import { fmtINR } from "@/utils/format";
import { __ } from "@/utils/translate";

const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

const route = useRoute();
const router = useRouter();
const { canEdit, canCreate } = usePermissions();
// Picking a trade narrows the supplier picker to the suppliers that sell it.
const supplierTrades = useSupplierTrades();
onMounted(() => supplierTrades.load().catch(() => {}));

const editingId = computed(() => route.params.id || null);
const isEdit = computed(() => !!editingId.value);
const canSaveForm = computed(() =>
	isEdit.value ? canEdit("purchaseOrder") : canCreate("purchaseOrder")
);

function emptyLine() {
	return { item_code: "", description: "", qty: null, uom: "", rate: null, cost_code: null };
}
// Default the line's UOM, rate (and description, when blank) from the Item master on pick — mirrors the
// Supplier Bill direct-line behaviour so choosing an item never leaves UOM empty (get_item_details
// returns the Item's stock_uom as `uom`).
async function onPickItem(line) {
	if (!line.item_code) return;
	try {
		const d = await getSupplierBillItemDetails(line.item_code);
		if (d.uom) line.uom = d.uom;
		if (!line.description) line.description = d.description || "";
		// get_item_details' buying rate (Item Price buying list, else last purchase rate)
		if (Number(d.rate) > 0) line.rate = Number(d.rate);
	} catch {
		/* leave the row for manual entry */
	}
}
function inDays(n) {
	return new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
}

// Create a new Item straight from a line's item picker (reuses the shared ItemFormModal). The line
// the picker belongs to is held so the created item can be selected back into it.
const itemModalOpen = ref(false);
const itemModalInitial = ref("");
let itemModalLine = null;
function openItemCreate(line, text) {
	itemModalLine = line;
	itemModalInitial.value = text || "";
	itemModalOpen.value = true;
}
async function onItemCreated(code) {
	if (itemModalLine && code) {
		itemModalLine.item_code = code;
		await onPickItem(itemModalLine);
	}
	itemModalOpen.value = false;
	itemModalLine = null;
}

const form = ref({
	supplier: "",
	project: route.query.project || "",
	// The order's own date: today unless changed, so an order placed on an earlier day can be
	// entered with that day. Never a day still to come.
	transaction_date: todayISO(),
	schedule_date: inDays(10),
	site_contact: "",
	material_request: null,
	// The supplier quotation the order is raised from (/new?sq=<id>).
	supplier_quotation: null,
	tc_name: "",
	terms: "",
	taxes_and_charges: "",
	taxes: [],
	lines: [emptyLine()],
});
// Remount the rich-text editor when the terms are set for us (template pull or record load), so it
// initialises with that body rather than reporting it as an edit and dropping the template link.
const editorKey = ref(0);

// A template copies its text in; editing afterwards makes the terms this order's own, so the link drops.
async function onPickTerms(name) {
	form.value.tc_name = name || "";
	if (!name) return;
	try {
		const res = await frappeRequest({
			url: "frappe.client.get_value",
			params: { doctype: "Terms and Conditions", filters: name, fieldname: "terms" },
		});
		form.value.terms = res?.terms || "";
		editorKey.value += 1;
	} catch {
		form.value.tc_name = "";
		showToast(__("Could not read that terms template."), "error");
	}
}
function onTermsEdited() {
	form.value.tc_name = "";
}
const errors = ref({});
const saving = ref(false);

// Edit mode: load the draft PO.
watch(
	editingId,
	async (id) => {
		if (!id) return;
		try {
			const po = await getPurchaseOrder(id);
			if (po.state !== "Draft") {
				showToast(__("Only a draft order can be edited."), "error");
				router.replace(`/procurement/purchase-orders/${id}`);
				return;
			}
			form.value = {
				supplier: po.supplier || "",
				project: po.project || "",
				transaction_date: po.transaction_date || todayISO(),
				schedule_date: po.schedule_date || inDays(10),
				site_contact: po.site_contact?.user || "",
				material_request: null,
				supplier_quotation: po.supplier_quotation || null,
				tc_name: po.tc_name || "",
				terms: po.terms || "",
				taxes_and_charges: po.taxes_and_charges || "",
				taxes: (po.taxes || []).map((t) => ({ ...t })),
				lines: (po.items || []).map((it) => ({
					item_code: it.item_code || "",
					description: it.description || "",
					qty: it.qty,
					uom: it.uom || "",
					rate: it.rate ?? null,
					cost_code: it.cost_code || null,
					material_request: it.material_request || null,
					material_request_item: it.material_request_item || null,
					supplier_quotation: it.supplier_quotation || null,
					supplier_quotation_item: it.supplier_quotation_item || null,
				})),
			};
			if (!form.value.lines.length) form.value.lines = [emptyLine()];
			editorKey.value += 1;
		} catch (err) {
			showToast(err.message || __("Failed to load order"), "error");
		}
	},
	{ immediate: true }
);

// Convert-from-MR: prefill project + lines when opened as /new?mr=<id>.
watch(
	() => route.query.mr,
	async (mrId) => {
		if (!mrId || isEdit.value) return;
		try {
			const pre = await getMrForPo(mrId);
			form.value.project = pre.project || form.value.project;
			form.value.material_request = pre.material_request;
			if (pre.lines?.length) {
				form.value.lines = pre.lines.map((l) => ({
					item_code: l.item_code || "",
					description: l.description || "",
					qty: l.qty,
					uom: l.uom || "",
					rate: l.rate ?? null,
					cost_code: l.cost_code || null,
					material_request: pre.material_request,
					material_request_item: l.material_request_item || null,
				}));
			}
		} catch (err) {
			showToast(err.message || __("Failed to load material request"), "error");
		}
	},
	{ immediate: true }
);

// From a submitted Supplier Quotation: the supplier, the project, the lines the supplier priced
// at the quoted rates (each linked to its quotation line) and the taxes quoted, when opened as
// /new?sq=<id>.
watch(
	() => route.query.sq,
	async (sqId) => {
		if (!sqId || isEdit.value) return;
		try {
			const pre = await getSqForPo(sqId);
			form.value.supplier = pre.supplier || form.value.supplier;
			form.value.project = pre.project || form.value.project;
			form.value.supplier_quotation = pre.supplier_quotation;
			if (pre.schedule_date && pre.schedule_date >= todayISO())
				form.value.schedule_date = pre.schedule_date;
			taxesTouched = true;
			form.value.taxes_and_charges = pre.taxes_and_charges || "";
			form.value.taxes = (pre.taxes || []).map((t) => ({ ...t }));
			if (pre.lines?.length) {
				form.value.lines = pre.lines.map((l) => ({
					item_code: l.item_code || "",
					description: l.description || "",
					qty: l.qty,
					uom: l.uom || "",
					rate: l.rate ?? null,
					cost_code: l.cost_code || null,
					material_request: l.material_request || null,
					material_request_item: l.material_request_item || null,
					supplier_quotation: l.supplier_quotation || null,
					supplier_quotation_item: l.supplier_quotation_item || null,
				}));
			} else {
				showToast(__("Everything on this quotation is already on an order."), "error");
			}
			if (pre.status === "Expired")
				showToast(
					__(
						"This quotation's validity has ended. Confirm the rates with the supplier."
					),
					"error"
				);
		} catch (err) {
			showToast(err.message || __("Failed to load supplier quotation"), "error");
		}
	},
	{ immediate: true }
);

// A new order (not from a quotation) starts with the company's default tax template, until the
// taxes are changed by hand.
let taxesTouched = false;
// The order's company is the project's (as the server sets it), so the template and tax account
// pickers offer only that company's: a site with several companies has a template of the same
// name for each, and another company's is refused on save.
const orderCompany = ref("");
const workingCompany = workingCompanyFilter();
const companyFilter = computed(() =>
	orderCompany.value ? [["company", "=", orderCompany.value]] : workingCompany.value
);
const taxAccountFilters = computed(() => [["is_group", "=", 0], ...companyFilter.value]);
watch(
	() => form.value.project,
	async (project) => {
		try {
			const d = await getPoTaxDefaults(project);
			if (project !== form.value.project) return;
			orderCompany.value = d.company || "";
			if (isEdit.value || route.query.sq || taxesTouched) return;
			form.value.taxes_and_charges = d.taxes_and_charges || "";
			form.value.taxes = d.taxes || [];
		} catch {
			/* no default: the order starts with no taxes */
		}
	},
	{ immediate: true }
);
async function onPickTaxTemplate(template) {
	taxesTouched = true;
	form.value.taxes_and_charges = template || "";
	if (!template) {
		form.value.taxes = [];
		return;
	}
	try {
		form.value.taxes = (await getPoTaxDefaults(form.value.project, template)).taxes || [];
	} catch (err) {
		showToast(err.message || __("Failed to load tax template"), "error");
	}
}
// Editing a row makes the taxes this order's own, so the template link drops (as on the bill).
function onTaxEdited() {
	taxesTouched = true;
	form.value.taxes_and_charges = "";
}
function addTaxRow() {
	form.value.taxes.push(blankTaxRow());
	onTaxEdited();
}
function removeTaxRow(idx) {
	form.value.taxes.splice(idx, 1);
	onTaxEdited();
}

const validLines = computed(() =>
	form.value.lines.filter((l) => l.item_code && Number(l.qty) > 0)
);
const total = computed(() =>
	validLines.value.reduce((a, l) => a + Number(l.qty) * (Number(l.rate) || 0), 0)
);

const taxes = computed(() => computeTaxes(total.value, form.value.taxes));
const taxRatePct = computed(() =>
	form.value.taxes
		.filter((t) => t.charge_type === "On Net Total")
		.reduce((a, t) => a + (Number(t.rate) || 0), 0)
);

function addLine() {
	form.value.lines.push(emptyLine());
}
function removeLine(idx) {
	form.value.lines.splice(idx, 1);
	if (!form.value.lines.length) addLine();
}
function lineAmount(l) {
	return (Number(l.qty) || 0) * (Number(l.rate) || 0);
}

function validate() {
	const e = {};
	if (!form.value.supplier) e.supplier = __("Pick a supplier.");
	if (!form.value.project) e.project = __("Pick a project.");
	if (!validLines.value.length) e.lines = __("Add at least one item with a quantity.");
	if (!form.value.transaction_date) e.transaction_date = __("Order date is required.");
	else if (form.value.transaction_date > todayISO())
		e.transaction_date = __("The order date cannot be in the future.");
	errors.value = e;
	return Object.keys(e).length === 0;
}

async function onSave() {
	if (!validate()) return;
	saving.value = true;
	try {
		const po = await savePurchaseOrder({
			name: editingId.value || undefined,
			supplier: form.value.supplier,
			project: form.value.project,
			transaction_date: form.value.transaction_date,
			schedule_date: form.value.schedule_date,
			site_contact: form.value.site_contact || "",
			material_request: form.value.material_request || undefined,
			supplier_quotation: form.value.supplier_quotation || undefined,
			terms: form.value.terms || "",
			tc_name: form.value.tc_name || "",
			taxes_and_charges: form.value.taxes_and_charges || "",
			taxes: taxPayload(form.value.taxes),
			items: validLines.value.map((l) => ({
				item_code: l.item_code,
				description: l.description,
				qty: Number(l.qty),
				uom: l.uom || null,
				rate: Number(l.rate) || 0,
				cost_code: l.cost_code || null,
				// Keeps the line tied to its Material Request line, so the request shows as ordered.
				material_request: l.material_request || null,
				material_request_item: l.material_request_item || null,
				// And to its Supplier Quotation line, so the quotation shows as ordered.
				supplier_quotation: l.supplier_quotation || null,
				supplier_quotation_item: l.supplier_quotation_item || null,
			})),
		});
		showToast(isEdit.value ? __("Order saved.") : __("Order created."));
		router.push(`/procurement/purchase-orders/${po.name}`);
	} catch (err) {
		showToast(err.message || __("Failed to save order"), "error");
	} finally {
		saving.value = false;
	}
}
function onCancel() {
	router.back();
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Procurement"), to: "/procurement" },
	{ label: __("Purchase Orders"), to: "/procurement/purchase-orders" },
	isEdit.value
		? { label: editingId.value, to: `/procurement/purchase-orders/${editingId.value}` }
		: { label: __("New") },
	...(isEdit.value ? [{ label: __("Edit") }] : []),
]);
const pageTitle = computed(() =>
	isEdit.value ? __("Edit {0}", [editingId.value]) : __("New Purchase Order")
);
const saveLabel = computed(() =>
	saving.value ? __("Saving…") : isEdit.value ? __("Save changes") : __("Create order")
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
					? __("You don't have permission to edit this purchase order.")
					: __("You don't have permission to create a purchase order.")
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

			<div
				v-if="form.material_request"
				class="mb-4 px-4 py-2 bg-info-50 border border-info-200 rounded-md text-xs text-info-700"
			>
				{{ __("Converting from Material Request") }}
				<span class="font-mono">{{ form.material_request }}</span> —
				{{ __("lines pre-filled; set the supplier and rates.") }}
			</div>
			<div
				v-if="form.supplier_quotation && !isEdit"
				class="mb-4 px-4 py-2 bg-info-50 border border-info-200 rounded-md text-xs text-info-700"
				data-test="po-from-sq"
			>
				{{ __("From Supplier Quotation") }}
				<span class="font-mono">{{ form.supplier_quotation }}</span> —
				{{ __("supplier, lines and quoted rates pre-filled.") }}
				<template v-if="form.taxes.length">
					{{ __("The taxes quoted come across; change them below.") }}
				</template>
			</div>

			<DeskSection id="order" :title="__('Order')" :cols="4">
				<DeskField :label="__('Trade')">
					<DeskSelect
						v-model="supplierTrades.selectedTrade.value"
						data-test="po-trade-filter"
					>
						<option value="">{{ __("All trades") }}</option>
						<option
							v-for="o in supplierTrades.tradeOptions.value"
							:key="o.trade"
							:value="o.trade"
						>
							{{ o.trade }} ({{ o.count }})
						</option>
					</DeskSelect>
				</DeskField>
				<DeskField :label="__('Supplier')" required :error="errors.supplier">
					<SupplierPicker
						v-model="form.supplier"
						:trade="supplierTrades.selectedTrade.value"
						:suppliers="supplierTrades.suppliers.value"
						:all-trades="supplierTrades.allTrades.value"
						:create-trade="supplierTrades.createTrade"
						:placeholder="__('— Select supplier —')"
						data-test="po-supplier-picker"
						@created="supplierTrades.load().catch(() => {})"
					/>
				</DeskField>
				<DeskField
					:label="__('Project')"
					required
					:error="errors.project"
					:hint="isEdit ? __('Locked while editing.') : ''"
				>
					<DeskLinkPicker
						v-model="form.project"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:search-fields="['project_name', 'name']"
						:disabled="isEdit"
						:placeholder="__('— Select project —')"
					/>
				</DeskField>
				<DeskField
					:label="__('Order date')"
					required
					:error="errors.transaction_date"
					:hint="__('Today unless the order was placed earlier.')"
				>
					<DeskInput
						v-model="form.transaction_date"
						type="date"
						:max="todayISO()"
						name="transaction_date"
					/>
				</DeskField>
				<DeskField :label="__('Required by')">
					<DeskInput v-model="form.schedule_date" type="date" />
				</DeskField>
				<DeskField
					:label="__('Site contact')"
					:hint="
						__(
							'Optional — printed on the PO with their mobile so the supplier knows who to coordinate delivery with.'
						)
					"
				>
					<DeskLinkPicker
						v-model="form.site_contact"
						doctype="User"
						label-field="full_name"
						value-field="name"
						:search-fields="['full_name', 'name']"
						:filters="[['enabled', '=', 1]]"
						order-by="full_name asc"
						allow-clear
						:placeholder="__('— Optional —')"
					/>
				</DeskField>
			</DeskSection>

			<!-- Item lines -->
			<section class="mt-6">
				<div class="flex items-center justify-between mb-2 gap-3">
					<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
						{{ __("Items") }}
					</h3>
					<button
						type="button"
						class="text-xs text-brand-700 hover:underline"
						@click="addLine"
					>
						+ {{ __("Add item") }}
					</button>
				</div>
				<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
					<table class="w-full text-xs" style="min-width: 920px">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2" style="min-width: 200px">
									{{ __("Item") }}
								</th>
								<th class="text-start px-3 py-2">{{ __("Notes") }}</th>
								<th class="text-start px-3 py-2" style="min-width: 160px">
									{{ __("Cost code") }}
								</th>
								<th class="text-end px-3 py-2 w-20">{{ __("Qty") }}</th>
								<th class="text-start px-3 py-2 w-28">{{ __("UOM") }}</th>
								<th class="text-end px-3 py-2 w-28">{{ __("Rate") }}</th>
								<th class="text-end px-3 py-2 w-28">{{ __("Amount") }}</th>
								<th class="text-center px-2 py-2 w-8"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(line, idx) in form.lines"
								:key="idx"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2" style="min-width: 200px">
									<DeskLinkPicker
										v-model="line.item_code"
										doctype="Item"
										label-field="item_name"
										value-field="name"
										:search-fields="['item_name', 'item_code', 'name']"
										:placeholder="__('— Item —')"
										:allow-create="canCreate('item')"
										:create-label="__('item')"
										@update:model-value="onPickItem(line)"
										@create="(text) => openItemCreate(line, text)"
									/>
								</td>
								<td class="px-3 py-2">
									<input
										v-model="line.description"
										class="w-full bg-transparent text-xs py-1.5 focus:outline-none"
										:placeholder="__('Notes…')"
									/>
								</td>
								<td class="px-3 py-2" style="min-width: 160px">
									<CostCodePicker
										v-model="line.cost_code"
										:project-id="form.project"
										:placeholder="__('— Cost code —')"
									/>
								</td>
								<td class="px-3 py-2">
									<input
										v-model.number="line.qty"
										type="number"
										min="0"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
									/>
								</td>
								<td class="px-3 py-2" style="min-width: 110px">
									<DeskLinkPicker
										v-model="line.uom"
										doctype="UOM"
										label-field="name"
										value-field="name"
										placeholder="—"
									/>
								</td>
								<td class="px-3 py-2">
									<input
										v-model.number="line.rate"
										type="number"
										min="0"
										step="0.01"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
									/>
								</td>
								<td
									class="px-3 py-2 text-end tabular-nums text-ink-900 font-medium"
								>
									{{ fmtINR(lineAmount(line)) }}
								</td>
								<td class="px-2 py-2 text-center">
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
									colspan="6"
									class="px-3 py-2 text-end text-xs font-semibold text-ink-700 uppercase tracking-wider"
								>
									{{ __("Total") }}
								</td>
								<td
									class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
								>
									{{ fmtINR(total) }}
								</td>
								<td></td>
							</tr>
						</tfoot>
					</table>
				</div>
				<p v-if="errors.lines" class="text-xs text-danger-700 mt-1">{{ errors.lines }}</p>
			</section>

			<!-- Taxes and Charges (ERPNext's Purchase Taxes and Charges), as on the supplier bill. -->
			<section class="mt-6" data-po-taxes>
				<div class="flex flex-wrap items-center justify-between mb-2 gap-3">
					<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
						{{ __("Taxes and charges") }}
					</h3>
					<div class="flex items-center gap-2 text-[11px] text-ink-500">
						{{ __("Template") }}
						<div class="w-56">
							<DeskLinkPicker
								:model-value="form.taxes_and_charges"
								doctype="Purchase Taxes and Charges Template"
								label-field="title"
								value-field="name"
								:filters="companyFilter"
								allow-clear
								:placeholder="__('No template')"
								@update:model-value="onPickTaxTemplate"
							/>
						</div>
					</div>
				</div>
				<div class="bg-white border border-ink-200 rounded-lg overflow-x-auto">
					<table class="w-full text-xs" style="min-width: 640px">
						<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
							<tr>
								<th class="text-start px-3 py-2 w-10">#</th>
								<th class="text-start px-3 py-2 w-40">{{ __("Type") }}</th>
								<th class="text-start px-3 py-2">{{ __("Account head") }}</th>
								<th class="text-end px-3 py-2 w-28">{{ __("Tax rate") }}</th>
								<th class="text-end px-3 py-2 w-32">{{ __("Amount") }}</th>
								<th class="w-8"></th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="(t, idx) in form.taxes"
								:key="idx"
								class="border-t border-ink-100"
							>
								<td class="px-3 py-2 text-ink-500">{{ idx + 1 }}</td>
								<td class="px-3 py-2">
									<select
										v-if="EDITABLE_CHARGE_TYPES.includes(t.charge_type)"
										v-model="t.charge_type"
										class="desk-input !py-1 !text-xs"
										@change="onTaxEdited"
									>
										<option
											v-for="ct in EDITABLE_CHARGE_TYPES"
											:key="ct"
											:value="ct"
										>
											{{ __(ct) }}
										</option>
									</select>
									<span v-else class="text-ink-700">{{
										__(t.charge_type)
									}}</span>
								</td>
								<td class="px-3 py-2" style="min-width: 200px">
									<DeskLinkPicker
										v-model="t.account_head"
										doctype="Account"
										label-field="name"
										value-field="name"
										:filters="taxAccountFilters"
										:placeholder="__('Tax account…')"
										@update:model-value="onTaxEdited"
									/>
								</td>
								<td class="px-3 py-2 text-end">
									<span v-if="t.charge_type === 'Actual'" class="text-ink-400"
										>—</span
									>
									<input
										v-else
										v-model.number="t.rate"
										type="number"
										min="0"
										step="0.5"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
										@input="onTaxEdited"
									/>
								</td>
								<td class="px-3 py-2 text-end tabular-nums text-ink-900">
									<input
										v-if="t.charge_type === 'Actual'"
										v-model.number="t.tax_amount"
										type="number"
										min="0"
										step="0.01"
										class="w-full bg-transparent text-xs text-end tabular-nums py-1.5 focus:outline-none"
										@input="onTaxEdited"
									/>
									<template v-else>{{
										fmtINR(taxes.rows[idx]?.amount || 0)
									}}</template>
								</td>
								<td class="px-2 py-2 text-center">
									<button
										type="button"
										class="text-ink-400 hover:text-danger-600"
										:aria-label="__('Remove tax row')"
										@click="removeTaxRow(idx)"
									>
										✕
									</button>
								</td>
							</tr>
							<tr v-if="!form.taxes.length">
								<td
									colspan="6"
									class="px-3 py-3 text-center text-xs text-ink-400 italic"
								>
									{{ __("No tax. Pick a template or add a row.") }}
								</td>
							</tr>
						</tbody>
					</table>
					<div class="px-3 py-2 border-t border-ink-100">
						<button
							type="button"
							class="text-xs text-brand-700 hover:underline"
							@click="addTaxRow"
						>
							{{ __("+ Add row") }}
						</button>
					</div>
				</div>
				<div
					class="max-w-sm ms-auto mt-3 bg-white border border-ink-200 rounded-lg px-4 py-3 text-xs"
					data-po-totals
				>
					<div class="flex justify-between py-0.5">
						<span class="text-ink-500">{{ __("Net total") }}</span>
						<span class="tabular-nums text-ink-900">{{ fmtINR(total) }}</span>
					</div>
					<div v-if="taxes.tax" class="flex justify-between py-0.5">
						<span class="text-ink-500"
							>{{ __("Taxes")
							}}<span v-if="taxRatePct"> @ {{ taxRatePct }}%</span></span
						>
						<span class="tabular-nums text-ink-900">{{ fmtINR(taxes.tax) }}</span>
					</div>
					<div
						class="flex justify-between pt-1.5 mt-1 border-t border-ink-100 font-semibold text-sm"
					>
						<span class="text-ink-900">{{ __("Grand total") }}</span>
						<span class="tabular-nums text-ink-900">{{
							fmtINR(taxes.grandTotal)
						}}</span>
					</div>
				</div>
			</section>

			<DeskSection :title="__('Terms & conditions')" :cols="1" class="mt-6">
				<DeskField
					:label="__('Import from template')"
					:hint="
						__(
							'Pick a standard template to fill the box below. You can edit the text after importing.'
						)
					"
				>
					<DeskLinkPicker
						:model-value="form.tc_name"
						doctype="Terms and Conditions"
						label-field="name"
						value-field="name"
						:filters="{ custom_applicable_for: 'Purchase Order' }"
						:placeholder="__('— Choose a terms template —')"
						@update:model-value="onPickTerms"
					/>
				</DeskField>
				<DeskField
					:label="__('Terms & conditions')"
					:hint="
						form.tc_name
							? __(
									'Pulled from a template. Editing it here does not change the library.'
							  )
							: __(
									'Prints on the purchase order. Leave empty to print the standard delivery terms.'
							  )
					"
				>
					<RichTextEditor
						:key="editorKey"
						v-model="form.terms"
						min-height="10rem"
						@update:model-value="onTermsEdited"
					/>
				</DeskField>
			</DeskSection>
		</DeskForm>

		<ItemFormModal
			:open="itemModalOpen"
			:initial-code="itemModalInitial"
			@close="itemModalOpen = false"
			@saved="onItemCreated"
		/>
	</DeskPage>
</template>
