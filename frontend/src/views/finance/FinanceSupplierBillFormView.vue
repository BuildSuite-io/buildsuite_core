<script setup>
// Project Finance › Bills › Supplier bill form — a full PAGE over ERPNext Purchase Invoice
// (money out), for create (/project-finance/supplier-bills/new) and edit of a Draft.
//   · From Purchase Order — pick a PO with something still to bill; the lines pre-fill from
//     the PO (item, remaining qty, PO rate) and stay linked so the PO's billed qty tracks.
//   · Direct — no PO: pick the supplier and enter Item-master lines manually.
// Item lines carry a real Item (qty × rate), then taxes & discount via templates + a live
// waterfall, and terms. Mirrors the customer-invoice form.
import { computed, defineAsyncComponent, onMounted, reactive, ref, nextTick, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { showToast } from "@/utils/appToast";
import {
	getSupplierBill,
	saveSupplierBill,
	getSupplierBillTaxRows,
	getSupplierBillTerms,
	getPoBillLines,
	getSupplierBillItemDetails,
	getSupplierWithholdingCategory,
} from "@/data/supplierBillApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import SupplierPicker from "@/components/procurement/SupplierPicker.vue";
import { useSupplierTrades } from "@/composables/useSupplierTrades";
import { activeCompanyFilter } from "@/composables/useActiveCompany";
import { usePermissions } from "@/composables/usePermissions";
import { useAutosave } from "@/composables/useAutosave";
import { fmtCurrency, currencySymbol, getDisplayCurrency } from "@/utils/format";
import { getExchangeRate } from "@/data/companyApi";
import { __ } from "@/utils/translate";

const props = defineProps({ id: { type: String, default: "" } });
// Heavy (TipTap) — loaded lazily, only when the terms section is opened.
const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

const router = useRouter();
const route = useRoute();
const companyFilter = activeCompanyFilter();
const accountFilters = computed(() => [["is_group", "=", 0], ...companyFilter.value]);
const isEdit = computed(() => !!props.id);
const { canEdit, canCreate } = usePermissions();
// Trade filter for the Direct bill's supplier pick.
const supplierTrades = useSupplierTrades();
onMounted(() => supplierTrades.load().catch(() => {}));
const canSaveBill = computed(() =>
	isEdit.value ? canEdit("supplierBill") : canCreate("supplierBill")
);

// 'po' | 'direct'. Locked once editing (the source can't change on a saved bill).
const mode = ref("po");
// Billable POs: submitted, still something to bill. docstatus=2 (Cancelled) is excluded by list.
const poFilters = computed(() => [
	["docstatus", "=", 1],
	["per_billed", "<", 100],
	...companyFilter.value,
]);

function blankLine() {
	return {
		item_code: "",
		description: "",
		qty: 1,
		uom: "",
		rate: null,
		purchase_order: "",
		po_detail: "",
	};
}
const form = reactive({
	purchase_order: "",
	supplier: "",
	supplier_name: "",
	project: "",
	bill_no: "",
	bill_date: "",
	date: new Date().toISOString().slice(0, 10),
	due_date: new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
	// The bill's own currency (defaults to the company currency) + the rate to company currency.
	// A domestic bill stays at the company currency, rate 1 — unchanged behaviour.
	currency: getDisplayCurrency(),
	conversion_rate: 1,
	lines: [blankLine()],
	taxes_and_charges: "",
	taxes: [],
	discount_on: "Net Total",
	// "amount" (a flat figure in the bill currency) | "percent". Was the literal glyph "₹" — a
	// real enum so it reads correctly under any currency.
	discount_type: "amount",
	discount_value: 0,
	tc_name: "",
	terms: "",
	// TDS (withholding): ERPNext works the amount out from the category when the bill is saved.
	apply_tds: false,
	tax_withholding_category: "",
});

// The company's base currency, and whether this bill is in a different one. Amounts on the form
// render in the bill's own currency; when it differs we also show the company-currency total.
const companyCurrency = getDisplayCurrency();
const isForeign = computed(() => !!form.currency && form.currency !== companyCurrency);
const fmtDoc = (v) => fmtCurrency(v, form.currency);

// Pre-fill the exchange rate from ERPNext when the bill currency changes (company currency → 1).
async function onCurrencyChange() {
	if (!isForeign.value) {
		form.conversion_rate = 1;
		return;
	}
	try {
		form.conversion_rate = await getExchangeRate(form.currency, companyCurrency, form.date);
	} catch {
		form.conversion_rate = form.conversion_rate || 1;
	}
}
const termsOpen = ref(false);
// Remount the editor when a template is pulled in, so it initialises with that body.
const editorKey = ref(0);
const errors = reactive({ supplier: "", po: "", lines: "" });
const saving = ref(false);
const loading = ref(isEdit.value);
// Auto-save only engages once an existing draft has finished loading into the form.
const ready = ref(false);

if (isEdit.value) {
	getSupplierBill(props.id)
		.then((b) => {
			if (b.docstatus !== 0) {
				router.replace(`/project-finance/supplier-bills/${props.id}`);
				return;
			}
			const poLinked = (b.items || []).some((l) => l.purchase_order);
			mode.value = poLinked ? "po" : "direct";
			Object.assign(form, {
				purchase_order:
					(b.items || []).find((l) => l.purchase_order)?.purchase_order || "",
				supplier: b.supplier,
				supplier_name: b.supplier_name || "",
				project: b.project || "",
				bill_no: b.bill_no || "",
				bill_date: b.bill_date || "",
				date: b.date,
				due_date: b.due_date || "",
				currency: b.currency || getDisplayCurrency(),
				conversion_rate: Number(b.conversion_rate) || 1,
				lines: (b.items || []).map((l) => ({
					item_code: l.item_code || "",
					description: l.description || "",
					qty: l.qty ?? 1,
					uom: l.uom || "",
					rate: l.rate,
					purchase_order: l.purchase_order || "",
					po_detail: l.po_detail || "",
				})),
				taxes_and_charges: b.taxes_and_charges || "",
				taxes: (b.taxes || []).map((t) => ({
					charge_type: t.charge_type,
					account_head: t.account_head,
					description: t.description,
					rate: t.rate,
				})),
				discount_on: b.additional_discount_on || "Net Total",
				discount_type: Number(b.discount_amount) > 0 ? "amount" : "percent",
				discount_value:
					Number(b.discount_amount) > 0
						? Number(b.discount_amount)
						: Number(b.additional_discount_percentage) || 0,
				tc_name: b.tc_name || "",
				terms: b.terms || "",
				apply_tds: !!b.tds?.apply_tds,
				tax_withholding_category: b.tds?.category || "",
			});
			if (!form.lines.length) form.lines = [blankLine()];
			termsOpen.value = !!b.terms;
			// Arm auto-save after the watcher has flushed the load-population.
			nextTick(() => {
				ready.value = true;
			});
		})
		.catch((err) => showToast(err.message || __("Failed to load bill"), "error"))
		.finally(() => (loading.value = false));
}

// --- From Purchase Order: everything the bill starts with comes from the PO ---
// Supplier, project, currency, the order's taxes, and one line per PO item with what is left to
// bill at the PO rate (api.supplier_bill.get_po_bill_lines). `poBasis` says which quantity that
// is: "receipt" (received, not yet billed) or "order" (nothing received: ordered, not yet billed).
const poBasis = ref("");
async function onPickPo(po) {
	form.purchase_order = po || "";
	poBasis.value = "";
	if (!po) return;
	try {
		const ctx = await getPoBillLines(po);
		poBasis.value = ctx.basis || "";
		form.supplier = ctx.supplier || "";
		form.supplier_name = ctx.supplier_name || "";
		form.project = ctx.project || "";
		if (ctx.currency && ctx.currency !== form.currency) {
			form.currency = ctx.currency;
			onCurrencyChange();
		}
		form.lines = (ctx.lines || []).map((l) => ({
			item_code: l.item_code || "",
			description: l.description || "",
			qty: l.qty ?? 1,
			max_qty: l.max_qty ?? null,
			uom: l.uom || "",
			rate: l.rate,
			purchase_order: l.purchase_order || po,
			po_detail: l.po_detail || "",
		}));
		if (!form.lines.length) form.lines = [blankLine()];
		// The bill starts with the order's taxes, as ERPNext copies them; change them here or on
		// the bill while it is a draft.
		form.taxes_and_charges = ctx.taxes_and_charges || "";
		form.taxes = (ctx.taxes || []).map((t) => ({
			charge_type: t.charge_type,
			account_head: t.account_head,
			description: t.description,
			rate: t.rate,
		}));
	} catch (err) {
		showToast(err.message || __("Failed to load PO lines"), "error");
	}
}
// A new bill starts with the supplier's own withholding category, TDS on, as ERPNext does in Desk.
watch(
	() => form.supplier,
	async (supplier) => {
		if (isEdit.value || !supplier) return;
		try {
			const category = await getSupplierWithholdingCategory(supplier);
			form.apply_tds = !!category;
			form.tax_withholding_category = category || "";
		} catch {
			// not readable here: leave TDS as it is
		}
	}
);

// Opened from a submitted PO's page ("+ Create supplier bill"): ?po=<name> starts the bill
// against that order, already filled in.
if (!isEdit.value && route.query.po) {
	mode.value = "po";
	onPickPo(String(route.query.po));
}
// A PO line may not be billed past what is left on the order (the server checks it too).
function overLimit(l) {
	return l.po_detail && l.max_qty != null && Number(l.qty) > Number(l.max_qty) + 1e-6;
}
function switchMode(m) {
	if (isEdit.value || mode.value === m) return;
	mode.value = m;
	form.purchase_order = "";
	form.lines = [blankLine()];
	if (m === "direct") {
		form.supplier = "";
		form.supplier_name = "";
		form.project = "";
	}
}

// --- Direct-mode Item lines: pick a real Item, default its UOM + rate ---
async function onPickItem(line) {
	if (!line.item_code) return;
	try {
		const d = await getSupplierBillItemDetails(line.item_code);
		line.description = d.description || line.description;
		line.uom = d.uom || line.uom;
		if (line.rate === null || line.rate === "" || Number(line.rate) === 0)
			line.rate = d.rate || null;
	} catch {
		/* ignore — leave the row for manual entry */
	}
}

function lineAmount(l) {
	return (Number(l.qty) || 0) * (Number(l.rate) || 0);
}
function addLine() {
	form.lines.push(blankLine());
}
function removeLine(idx) {
	form.lines.splice(idx, 1);
	if (!form.lines.length) form.lines.push(blankLine());
}
async function applyTemplate(tpl) {
	form.taxes_and_charges = tpl || "";
	if (!tpl) return;
	try {
		form.taxes = await getSupplierBillTaxRows(tpl);
	} catch (err) {
		showToast(err.message || __("Failed to load tax template"), "error");
	}
}
function addTaxRow() {
	form.taxes.push({ charge_type: "On Net Total", account_head: "", rate: 0 });
	form.taxes_and_charges = "";
}
function removeTaxRow(idx) {
	form.taxes.splice(idx, 1);
	form.taxes_and_charges = "";
}
async function onPickTerms(name) {
	form.tc_name = name || "";
	if (!name) return;
	try {
		form.terms = (await getSupplierBillTerms(name)).terms || "";
		editorKey.value += 1;
		termsOpen.value = true;
	} catch {
		/* ignore */
	}
}

const wf = computed(() => {
	const net = form.lines.reduce((a, l) => a + lineAmount(l), 0);
	const discBase = (base) =>
		form.discount_type === "percent"
			? (base * (Number(form.discount_value) || 0)) / 100
			: Number(form.discount_value) || 0;
	const netDiscount = form.discount_on === "Net Total" ? discBase(net) : 0;
	const taxable = Math.max(0, net - netDiscount);
	const taxRows = form.taxes.map((t) => ({
		...t,
		amount: (taxable * (Number(t.rate) || 0)) / 100,
	}));
	const tax = taxRows.reduce((a, r) => a + r.amount, 0);
	const grandTotal = taxable + tax;
	const grandDiscount = form.discount_on === "Grand Total" ? discBase(grandTotal) : 0;
	const billTotal = Math.max(0, grandTotal - grandDiscount);
	return { net, netDiscount, taxable, taxRows, tax, grandTotal, grandDiscount, billTotal };
});

const breadcrumbs = computed(() => [
	{ label: __("Project Finance"), to: "/project-finance" },
	{ label: __("Bills"), to: "/project-finance/bills" },
	{ label: isEdit.value ? __("Edit {0}", [props.id]) : __("New supplier bill") },
]);

// Payload shared by the explicit Save and the quiet auto-save.
function buildPayload() {
	const lines = form.lines.filter((l) => (l.item_code || l.description) && lineAmount(l) > 0);
	return {
		name: isEdit.value ? props.id : undefined,
		supplier: form.supplier,
		project: form.project || undefined,
		bill_no: form.bill_no || undefined,
		bill_date: form.bill_date || undefined,
		date: form.date,
		due_date: form.due_date || undefined,
		currency: form.currency || undefined,
		conversion_rate: Number(form.conversion_rate) || 1,
		items: lines.map((l) => ({
			item_code: l.item_code || undefined,
			description: (l.description || "").trim(),
			qty: Number(l.qty) || 1,
			uom: l.uom || undefined,
			rate: Number(l.rate),
			purchase_order: l.purchase_order || undefined,
			po_detail: l.po_detail || undefined,
		})),
		taxes_and_charges: form.taxes_and_charges || undefined,
		taxes: form.taxes
			.filter((t) => t.account_head)
			.map((t) => ({
				charge_type: t.charge_type,
				account_head: t.account_head,
				description: t.description,
				rate: Number(t.rate) || 0,
			})),
		additional_discount_on: form.discount_on,
		additional_discount_percentage:
			form.discount_type === "percent" ? Number(form.discount_value) || 0 : 0,
		discount_amount: form.discount_type === "amount" ? Number(form.discount_value) || 0 : 0,
		tc_name: form.tc_name || undefined,
		terms: form.terms || undefined,
		apply_tds: form.apply_tds && !!form.tax_withholding_category ? 1 : 0,
		tax_withholding_category: form.apply_tds
			? form.tax_withholding_category || undefined
			: undefined,
	};
}

// Silent validity gate for auto-save — mirrors save()'s checks WITHOUT mutating the `errors` UI.
function isSaveable() {
	return (
		!!form.supplier &&
		(mode.value !== "po" || !!form.purchase_order) &&
		form.lines.some((l) => (l.item_code || l.description) && lineAmount(l) > 0)
	);
}

async function save() {
	errors.supplier = "";
	errors.po = "";
	errors.lines = "";
	if (mode.value === "po" && !form.purchase_order) errors.po = __("Pick a purchase order.");
	if (!form.supplier) errors.supplier = __("Supplier is required.");
	const lines = form.lines.filter((l) => (l.item_code || l.description) && lineAmount(l) > 0);
	if (!lines.length) errors.lines = __("Add at least one item with a quantity and rate.");
	const over = lines.find(overLimit);
	if (over)
		errors.lines = __("Only {0} {1} of {2} is left to bill on {3}.", [
			over.max_qty,
			over.uom,
			over.description || over.item_code,
			over.purchase_order,
		]);
	if (errors.supplier || errors.po || errors.lines) return;

	saving.value = true;
	try {
		const res = await saveSupplierBill(buildPayload());
		showToast(isEdit.value ? __("Bill updated.") : __("Bill saved as draft."));
		router.push(`/project-finance/supplier-bills/${res.name}`);
	} catch (err) {
		showToast(err.message || __("Failed to save"), "error");
	} finally {
		saving.value = false;
	}
}

// Quiet background update of the existing draft. Gated on the SAME permission the Save button
// uses (canSaveBill), plus draft-exists / loaded / valid — never writes where Save is denied.
async function quietSave() {
	await saveSupplierBill(buildPayload());
}
const { status: autosaveStatus } = useAutosave(form, quietSave, {
	canAutosave: () => ready.value && isEdit.value && canSaveBill.value && isSaveable(),
});
</script>

<template>
	<DeskPage
		:title="isEdit ? __('Edit {0}', [id]) : __('New supplier bill')"
		:breadcrumbs="breadcrumbs"
		:subtitle="__('A supplier payable — Submit posts it; then pay from a Bank/Cash account.')"
	>
		<div
			v-if="!canSaveBill"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{
				isEdit
					? __("You don't have permission to edit this bill.")
					: __("You don't have permission to create a supplier bill.")
			}}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="__('Save')"
					:saving="saving"
					@save="save"
					@cancel="router.back()"
				>
					<template #left>
						<span
							v-if="isEdit && autosaveStatus !== 'idle'"
							class="text-xs text-ink-400"
						>
							{{ autosaveStatus === "saving" ? __("Saving…") : __("Saved") }}
						</span>
					</template>
				</DeskActionBar>
			</template>

			<div v-if="loading" class="py-16 text-center text-sm text-ink-400">
				{{ __("Loading…") }}
			</div>
			<template v-else>
				<!-- mode toggle (locked while editing — the source can't change) -->
				<div class="flex items-center gap-2 mb-4">
					<button
						type="button"
						class="text-xs px-3 py-1.5 border rounded-full transition-colors"
						:class="
							mode === 'po'
								? 'bg-brand-600 border-brand-600 text-white'
								: 'bg-white border-ink-200 text-ink-600 hover:bg-ink-50'
						"
						:disabled="isEdit"
						@click="switchMode('po')"
					>
						{{ __("From Purchase Order") }}
					</button>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border rounded-full transition-colors"
						:class="
							mode === 'direct'
								? 'bg-brand-600 border-brand-600 text-white'
								: 'bg-white border-ink-200 text-ink-600 hover:bg-ink-50'
						"
						:disabled="isEdit"
						@click="switchMode('direct')"
					>
						{{ __("Direct") }}
					</button>
					<span class="text-[11px] text-ink-400">{{
						mode === "po"
							? __("Lines pre-fill from the PO's unbilled quantities.")
							: __("No purchase order — enter charge lines manually.")
					}}</span>
				</div>

				<!-- PO mode header -->
				<DeskSection
					id="against-purchase-order"
					v-if="mode === 'po'"
					:title="__('Against purchase order')"
					:cols="2"
				>
					<DeskField :label="__('Purchase order')" required :error="errors.po">
						<DeskLinkPicker
							v-if="!isEdit"
							:model-value="form.purchase_order"
							doctype="Purchase Order"
							label-field="name"
							value-field="name"
							:filters="poFilters"
							:placeholder="__('Select a PO with something to bill…')"
							@update:model-value="onPickPo"
						/>
						<div v-else class="text-sm text-ink-900 pt-1.5 font-mono">
							{{ form.purchase_order }}
						</div>
					</DeskField>
					<DeskField v-if="form.supplier" :label="__('Supplier · project')">
						<div class="text-sm text-ink-900 pt-1.5">
							{{ form.supplier_name || form.supplier
							}}<span v-if="form.project" class="text-ink-500">
								· {{ form.project }}</span
							>
						</div>
					</DeskField>
					<p
						v-if="poBasis && !isEdit"
						class="md:col-span-2 text-[11px] text-ink-600 bg-info-50 border border-info-200 px-3 py-2"
						style="border-radius: 6px"
						data-test="po-bill-basis"
					>
						{{
							poBasis === "order"
								? __(
										"Nothing received yet: the lines are the ordered quantity not yet billed, at PO rates. Receipts that arrive later count as billed by this bill."
								  )
								: __(
										"The lines are what was received and not yet billed, at PO rates."
								  )
						}}
						<span v-if="form.taxes.length">{{
							__(
								"The order's taxes come across; change them below while the bill is a draft."
							)
						}}</span>
					</p>
				</DeskSection>

				<!-- Direct mode header -->
				<DeskSection
					id="supplier"
					v-if="mode === 'direct'"
					:title="__('Supplier')"
					:cols="2"
				>
					<DeskField :label="__('Trade')">
						<DeskSelect
							v-model="supplierTrades.selectedTrade.value"
							data-test="bill-trade-filter"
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
							:suppliers="supplierTrades.suppliers.value"
							:trade="supplierTrades.selectedTrade.value"
							:all-trades="supplierTrades.allTrades.value"
							:create-trade="supplierTrades.createTrade"
							:placeholder="__('Pick a supplier…')"
							data-test="bill-supplier-picker"
							@created="supplierTrades.load().catch(() => {})"
						/>
					</DeskField>
					<DeskField
						:label="__('Project')"
						:hint="__('Optional — ties the cost to a project\'s books.')"
					>
						<DeskLinkPicker
							v-model="form.project"
							doctype="Project"
							label-field="project_name"
							value-field="name"
							:filters="companyFilter"
							:placeholder="__('None')"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="bill-details" :title="__('Bill details')" :cols="4">
					<DeskField :label="__('Supplier invoice no.')"
						><DeskInput v-model="form.bill_no" :placeholder="__('Their reference')"
					/></DeskField>
					<DeskField :label="__('Supplier invoice date')"
						><DeskInput v-model="form.bill_date" type="date"
					/></DeskField>
					<DeskField :label="__('Bill date')"
						><DeskInput v-model="form.date" type="date"
					/></DeskField>
					<DeskField :label="__('Due date')"
						><DeskInput v-model="form.due_date" type="date"
					/></DeskField>
					<DeskField
						:label="__('Currency')"
						:hint="__('Supplier currency. Defaults to the company currency.')"
					>
						<DeskLinkPicker
							v-model="form.currency"
							doctype="Currency"
							:filters="[['enabled', '=', 1]]"
							:placeholder="__('Company currency')"
							@update:model-value="onCurrencyChange"
						/>
					</DeskField>
					<DeskField
						v-if="isForeign"
						:label="__('Exchange rate')"
						:hint="`1 ${form.currency} → ${companyCurrency}`"
					>
						<DeskInput
							v-model.number="form.conversion_rate"
							type="number"
							min="0"
							step="any"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="items" :title="__('Items')" :cols="1">
					<div>
						<div
							class="hidden md:grid grid-cols-[1fr_100px_120px_120px_120px_36px] gap-2 text-[10px] uppercase tracking-wider text-ink-500 font-medium px-1 mb-1"
						>
							<span>{{ __("Item") }}</span
							><span class="text-end">{{ __("Qty") }}</span
							><span>{{ __("UOM") }}</span
							><span class="text-end">{{ __("Rate") }}</span
							><span class="text-end">{{ __("Amount") }}</span
							><span></span>
						</div>
						<div
							v-for="(l, idx) in form.lines"
							:key="idx"
							class="grid grid-cols-2 md:grid-cols-[1fr_100px_120px_120px_120px_36px] gap-2 items-center mb-2"
						>
							<div class="col-span-2 md:col-span-1 min-w-0">
								<span v-if="mode === 'po'" class="text-xs text-ink-900">{{
									l.description
								}}</span>
								<DeskLinkPicker
									v-else
									v-model="l.item_code"
									doctype="Item"
									label-field="item_name"
									value-field="name"
									:search-fields="['item_name', 'item_code', 'name']"
									:placeholder="__('Pick an item…')"
									@update:model-value="onPickItem(l)"
								/>
							</div>
							<DeskInput
								v-model.number="l.qty"
								type="number"
								min="0"
								:max="l.po_detail && l.max_qty != null ? l.max_qty : undefined"
								:placeholder="__('Qty')"
								class="text-end"
								:class="{ '!border-danger-400': overLimit(l) }"
								:title="
									l.po_detail && l.max_qty != null
										? __('Up to {0} {1} left to bill on {2}', [
												l.max_qty,
												l.uom,
												l.purchase_order,
										  ])
										: ''
								"
							/>
							<span
								v-if="mode === 'po'"
								class="text-xs truncate"
								:class="overLimit(l) ? 'text-danger-700' : 'text-ink-500'"
								>{{ l.uom || "—"
								}}<template v-if="overLimit(l)">
									· {{ __("max {0}", [l.max_qty]) }}</template
								></span
							>
							<DeskLinkPicker
								v-else
								v-model="l.uom"
								doctype="UOM"
								label-field="name"
								value-field="name"
								:placeholder="__('UOM')"
							/>
							<DeskInput
								v-model.number="l.rate"
								type="number"
								min="0"
								:placeholder="__('Rate')"
								class="text-end"
							/>
							<div class="text-xs tabular-nums text-ink-700 text-end">
								{{ fmtDoc(lineAmount(l)) }}
							</div>
							<button
								type="button"
								class="text-ink-400 hover:text-danger-600 text-sm"
								:aria-label="__('Remove line')"
								@click="removeLine(idx)"
							>
								✕
							</button>
						</div>
						<p v-if="errors.lines" class="text-[11px] text-danger-600 mb-2">
							{{ errors.lines }}
						</p>
						<button
							v-if="mode === 'direct'"
							type="button"
							class="text-xs text-brand-700 hover:underline"
							@click="addLine"
						>
							{{ __("+ Add item") }}
						</button>
					</div>
				</DeskSection>

				<div class="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_340px] gap-6 mb-6">
					<div class="space-y-5 min-w-0">
						<div>
							<h3 class="desk-section-title">{{ __("Taxes & discount") }}</h3>
							<hr class="desk-divider" />
							<div class="flex items-center gap-2 mb-2 mt-2">
								<div class="w-64">
									<DeskLinkPicker
										:model-value="form.taxes_and_charges"
										doctype="Purchase Taxes and Charges Template"
										label-field="title"
										value-field="name"
										:filters="companyFilter"
										:placeholder="__('Tax template…')"
										@update:model-value="applyTemplate"
									/>
								</div>
								<button
									type="button"
									class="text-[11px] text-brand-700 hover:underline whitespace-nowrap"
									@click="addTaxRow"
								>
									{{ __("+ Add row") }}
								</button>
							</div>
							<div v-if="form.taxes.length" class="space-y-1.5">
								<div
									v-for="(row, idx) in form.taxes"
									:key="idx"
									class="flex items-center gap-2"
								>
									<div class="w-56">
										<DeskLinkPicker
											v-model="row.account_head"
											doctype="Account"
											label-field="name"
											value-field="name"
											:filters="accountFilters"
											:placeholder="__('Tax account…')"
										/>
									</div>
									<input
										v-model.number="row.rate"
										type="number"
										min="0"
										step="0.5"
										class="w-16 text-xs px-2 py-1.5 border border-ink-200 rounded-md text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200"
									/>
									<span class="text-[10px] text-ink-400">%</span>
									<button
										type="button"
										class="text-ink-400 hover:text-danger-600 text-xs"
										@click="removeTaxRow(idx)"
									>
										✕
									</button>
								</div>
							</div>
							<div class="flex items-center gap-2 flex-wrap mt-3">
								<span class="text-xs text-ink-500">{{ __("Discount") }}</span>
								<select
									v-model="form.discount_on"
									class="text-xs px-2 py-1.5 border border-ink-200 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-200"
								>
									<option value="Net Total">{{ __("On Net Total") }}</option>
									<option value="Grand Total">{{ __("On Grand Total") }}</option>
								</select>
								<input
									v-model.number="form.discount_value"
									type="number"
									min="0"
									class="w-24 text-xs px-2 py-1.5 border border-ink-200 rounded-md text-end tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-200"
								/>
								<div
									class="flex rounded-md border border-ink-200 overflow-hidden text-[11px]"
								>
									<button
										type="button"
										class="px-2 py-1"
										:class="
											form.discount_type === 'amount'
												? 'bg-ink-900 text-white'
												: 'text-ink-600'
										"
										@click="form.discount_type = 'amount'"
									>
										{{ currencySymbol() }}
									</button>
									<button
										type="button"
										class="px-2 py-1"
										:class="
											form.discount_type === 'percent'
												? 'bg-ink-900 text-white'
												: 'text-ink-600'
										"
										@click="form.discount_type = 'percent'"
									>
										%
									</button>
								</div>
							</div>
						</div>

						<div>
							<h3 class="desk-section-title">{{ __("TDS") }}</h3>
							<hr class="desk-divider" />
							<label class="flex items-center gap-2 mt-2 text-xs text-ink-800">
								<input
									v-model="form.apply_tds"
									type="checkbox"
									class="accent-brand-600"
								/>
								{{ __("Apply TDS (withholding)") }}
							</label>
							<div v-if="form.apply_tds" class="mt-2 w-80 max-w-full">
								<DeskLinkPicker
									v-model="form.tax_withholding_category"
									doctype="Tax Withholding Category"
									:placeholder="__('TDS category…')"
								/>
								<p class="text-[10px] text-ink-400 mt-1">
									{{
										__(
											"ERPNext works the TDS out from the category when the bill is saved, thresholds included."
										)
									}}
								</p>
							</div>
						</div>

						<div>
							<button
								type="button"
								class="w-full flex items-center gap-2 text-start"
								@click="termsOpen = !termsOpen"
							>
								<h3 class="desk-section-title">{{ __("Terms & conditions") }}</h3>
								<span
									v-if="form.terms && !termsOpen"
									class="text-[10px] px-1.5 py-0.5 bg-brand-50 text-brand-700 rounded-full"
									>{{ __("set") }}</span
								>
								<svg
									width="14"
									height="14"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									class="text-ink-400 transition-transform rtl:-scale-x-100"
									:class="termsOpen ? 'rotate-90 rtl:-rotate-90' : ''"
								>
									<path d="M9 18l6-6-6-6" />
								</svg>
							</button>
							<hr class="desk-divider" />
							<div v-if="termsOpen" class="mt-2">
								<div class="w-64 mb-2">
									<DeskLinkPicker
										:model-value="form.tc_name"
										doctype="Terms and Conditions"
										label-field="name"
										value-field="name"
										:placeholder="__('Import from template…')"
										@update:model-value="onPickTerms"
									/>
								</div>
								<RichTextEditor
									:key="editorKey"
									v-model="form.terms"
									min-height="8rem"
								/>
							</div>
						</div>
					</div>

					<div class="bg-ink-50 rounded-lg px-4 py-3 text-sm space-y-1 self-start">
						<div class="flex justify-between text-ink-600">
							<span>{{ __("Net total") }}</span
							><span class="tabular-nums">{{ fmtDoc(wf.net) }}</span>
						</div>
						<div v-if="wf.netDiscount > 0" class="flex justify-between text-ink-600">
							<span>{{ __("Discount (on net)") }}</span
							><span class="tabular-nums text-danger-700"
								>− {{ fmtDoc(wf.netDiscount) }}</span
							>
						</div>
						<div
							v-if="wf.taxable !== wf.net"
							class="flex justify-between text-ink-600"
						>
							<span>{{ __("Taxable value") }}</span
							><span class="tabular-nums">{{ fmtDoc(wf.taxable) }}</span>
						</div>
						<div
							v-for="(row, idx) in wf.taxRows"
							:key="idx"
							class="flex justify-between text-ink-600"
						>
							<span>{{ row.account_head || __("Tax") }} ({{ row.rate }}%)</span
							><span class="tabular-nums">{{ fmtDoc(row.amount) }}</span>
						</div>
						<div v-if="wf.grandDiscount > 0" class="flex justify-between text-ink-600">
							<span>{{ __("Discount (on grand total)") }}</span
							><span class="tabular-nums text-danger-700"
								>− {{ fmtDoc(wf.grandDiscount) }}</span
							>
						</div>
						<div
							class="flex justify-between font-semibold text-ink-900 border-t border-ink-200 pt-1.5"
						>
							<span>{{ __("Bill total") }}</span
							><span class="tabular-nums">{{ fmtDoc(wf.billTotal) }}</span>
						</div>
						<div v-if="isForeign" class="flex justify-between text-xs text-ink-500">
							<span>{{ __("In company currency") }}</span
							><span class="tabular-nums">{{
								fmtCurrency(
									wf.billTotal * (Number(form.conversion_rate) || 1),
									companyCurrency
								)
							}}</span>
						</div>
					</div>
				</div>
			</template>
		</DeskForm>
	</DeskPage>
</template>
