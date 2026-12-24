<script setup>
import { computed, defineAsyncComponent, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { createDataAdapter } from "@/data/adapters";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import DeskSearchableSelect from "@/components/desk/DeskSearchableSelect.vue";
import DeskSegmented from "@/components/desk/DeskSegmented.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import { useCustomerOptions } from "@/composables/useCustomerOptions";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import { useProjectOptions } from "@/composables/useProjectOptions";
import LeadFormModal from "@/components/LeadFormModal.vue";
import QuotationLineModal from "@/components/QuotationLineModal.vue";
import StatusBadge from "@/components/StatusBadge.vue";
import { showToast } from "@/utils/appToast";
import { uploadFile } from "@/data/fileUploadApi";
// A terms template is the same record whoever pulls it in; invoice.py owns the reader.
import { getInvoiceTerms } from "@/data/invoiceApi";
import { daysBetween, fmtCurrency } from "@/utils/format";
import { __ } from "@/utils/translate";
// Custom Fields, sections and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
// Rich text (Text Editor) is heavy (TipTap) — load it only when this form is opened.
const RichTextEditor = defineAsyncComponent(() => import("@/components/RichTextEditor.vue"));

// Same form for both: with an id it edits that draft, without one it creates.
const props = defineProps({ id: { type: String, default: "" } });
const router = useRouter();
const route = useRoute();
const editing = computed(() => !!props.id);
const { canCreate } = usePermissions();

function isoDaysFromNow(days) {
	const date = new Date();
	date.setDate(date.getDate() + days);
	return date.toISOString().slice(0, 10);
}

// A yyyy-mm-dd string parses as UTC midnight, so adding whole days and reading the date back
// out in UTC never drifts. `daysBetween` parses the same way, which makes the two a matched
// pair — days in on save, days back out on edit.
function isoPlusDays(iso, days) {
	if (!iso) return "";
	const date = new Date(iso);
	date.setTime(date.getTime() + (Number(days) || 0) * 86400000);
	return date.toISOString().slice(0, 10);
}

// A line is a scope of work, not a stock item. `source` records which button added it.
// `price_list_rate` is the COST; ERPNext derives the rate from it plus the margin on save.
function blankLine() {
	return {
		description: "",
		uom: "Nos",
		qty: 1,
		price_list_rate: 0,
		source: "Manual",
		photo: "",
	};
}

// Field names match the doctype bar one: the offer is made in days ("this price holds 30
// days"), so that is what the form asks for. The doctype's `valid_till` date is worked out
// from it on save — which also makes an expiry before the issue date impossible to enter.
// Who it goes to: a Lead (someone who is not a customer yet) or a Customer — ERPNext's own
// `quotation_to` + `party_name`. Each kind keeps its own pick (`lead` / `party_name`), so flipping
// the switch back and forth loses neither; the one the switch shows is what saves.
const form = reactive({
	title: "",
	transaction_date: isoDaysFromNow(0),
	validity_days: 30,
	quotation_to: "Lead",
	lead: "",
	party_name: "",
	customer_type: "",
	project: "",
	margin_percent: 10,
	tax_percent: 18,
	items: [blankLine()],
	tc_name: "",
	terms: "",
	internal_note: "",
});

// Remount the rich-text editor when the terms are set for us, so it initialises with that
// body rather than reporting it as an edit and dropping the template link.
const editorKey = ref(0);

const ext = useExtensionFields("Quotation", form);
// An installed app that picks terms for the quotation sets them through this, so the editor
// below is remounted with the new body.
ext.context.setTerms = (text) => {
	form.terms = text;
	editorKey.value += 1;
};
if (!props.id) ext.defaults();

// Read straight off the doctype — no endpoint. Only the line text needs translating: the form
// calls it `description`, and on a Quotation Item that text lives in `item_name`.
const adapter = createDataAdapter();
const resource = props.id ? adapter.read("Quotation", props.id) : null;
watch(
	() => resource?.doc,
	(doc) => {
		if (!doc) return;
		for (const k of Object.keys(form)) {
			if (k === "items" || doc[k] == null) continue;
			form[k] = doc[k];
		}
		// A quotation to a lead carries the lead in `party_name`; the form keeps it apart.
		if (doc.quotation_to === "Lead") {
			form.lead = doc.party_name || "";
			form.party_name = "";
		}
		// `validity_days` is the form's own field, not the doctype's — read it back off the
		// two dates. A quotation saved with no expiry keeps none.
		form.validity_days = doc.valid_till
			? daysBetween(doc.transaction_date, doc.valid_till)
			: "";
		// Copied, not aliased: `doc` lives in the shared document cache and the grid below
		// writes cells in place.
		form.items = (doc.items || []).map((l) => ({
			description: l.item_name || "",
			uom: l.uom,
			qty: l.qty,
			// A line saved before the margin change has a rate and no cost — its rate IS the
			// cost. Reading the cost alone would load zero and wipe the line on the next save.
			price_list_rate: l.price_list_rate || l.rate,
			source: l.source || "Manual",
			code: l.code,
			source_ref: l.source_ref,
			photo: l.custom_photo || "",
		}));
		// The margin is stored per line, which is where ERPNext keeps it; the form shows one
		// figure for the document, so read it back off the lines.
		if (doc.items?.length)
			form.margin_percent = Number(doc.items[0].margin_rate_or_amount) || 0;
		if (!form.items.length) form.items = [blankLine()];
		// A quotation saved before Tax % existed has none recorded, so it reads as 0.
		form.tax_percent = doc.custom_tax_percent ?? 18;
		editorKey.value += 1;
		ext.load(doc);
	},
	{ immediate: true }
);

const { customerOptions } = useCustomerOptions();
const { projectOptions } = useProjectOptions();

// Opened from a lead's page ("New quotation"): ?lead=<id>, or ?customer=<name> once converted.
if (!props.id) {
	if (route.query.customer) {
		form.quotation_to = "Customer";
		form.party_name = String(route.query.customer);
	} else if (route.query.lead) {
		form.quotation_to = "Lead";
		form.lead = String(route.query.lead);
	}
}

const PARTY_KINDS = [
	{ value: "Lead", label: __("Lead") },
	{ value: "Customer", label: __("Customer") },
];
const partyHint = computed(() =>
	form.quotation_to === "Lead"
		? __("Someone who is not a customer yet. Convert the lead when they accept.")
		: __("An existing customer.")
);
// The lead picker only offers leads that are not customers yet (a converted lead's quotations go
// to its customer). Re-keyed after "+ New lead" so it re-reads the label of the lead just added.
const LEAD_FILTERS = [["status", "!=", "Converted"]];
const leadPickerKey = ref(0);
const leadModalOpen = ref(false);

function onLeadSaved(lead) {
	form.quotation_to = "Lead";
	form.lead = lead.name;
	leadPickerKey.value += 1;
	leadModalOpen.value = false;
}

// "Use this lead / customer" from the New lead form's same-mobile warning.
function onUseMatch(match) {
	if (match.kind === "Lead") {
		form.quotation_to = "Lead";
		form.lead = match.id;
		leadPickerKey.value += 1;
	} else {
		form.quotation_to = "Customer";
		form.party_name = match.id;
	}
	leadModalOpen.value = false;
}

// Photos: one optional picture per line, uploaded privately and shown in the Photo column.
const photoBusy = ref(-1);
async function onPhoto(i, event) {
	const file = event.target.files?.[0];
	event.target.value = "";
	if (!file) return;
	if (!file.type.startsWith("image/")) {
		showToast(__("Pick an image file."), "error");
		return;
	}
	photoBusy.value = i;
	try {
		form.items[i].photo = await uploadFile(file);
	} catch (err) {
		showToast(err.message || __("Upload failed."), "error");
	} finally {
		photoBusy.value = -1;
	}
}
function removePhoto(i) {
	form.items[i].photo = "";
}

function addLine() {
	form.items.push(blankLine());
}

function removeLine(i) {
	form.items.splice(i, 1);
}

const marginPct = computed(() => Number(form.margin_percent) || 0);
// A margin of nothing has no sell rate worth a column — the rate IS the rate.
const hasMargin = computed(() => marginPct.value !== 0);
// Source · Description · Unit · Qty · Rate [· Sell rate] · Amount · remove
const cols = computed(() => 8 + (hasMargin.value ? 1 : 0));

// Mirrors ERPNext's calculate_margin, so the grid shows what the save will store.
function sellRate(l) {
	return (Number(l.price_list_rate) || 0) * (1 + marginPct.value / 100);
}

function lineAmount(l) {
	return (Number(l.qty) || 0) * sellRate(l);
}

// Summed from the rounded line amounts, so the rows add up to the figure under them.
const taxPct = computed(() => Number(form.tax_percent) || 0);
// Tax on the subtotal plus margin (the lines already carry the margin), to the cent.
const taxAmount = computed(() => Math.round(subtotal.value * taxPct.value) / 100);
const subtotal = computed(() =>
	form.items.reduce((a, l) => a + Math.round(lineAmount(l) * 100) / 100, 0)
);

// A template copies its text in; editing afterwards makes the terms ours, so the link drops.
async function onPickTerms(name) {
	form.tc_name = name || "";
	if (!name) return;
	try {
		form.terms = (await getInvoiceTerms(name)).terms || "";
		editorKey.value += 1;
	} catch {
		showToast(__("Could not read that terms template."), "error");
	}
}

function onTermsEdited() {
	form.tc_name = "";
}

const pickerOpen = ref(false);

function addFromLibrary(line) {
	form.items.push(line);
}

const { errors, applyServerErrors, setErrors } = useFormErrors({
	party_name: "party_name",
	title: "title",
	transaction_date: "transaction_date",
	valid_till: "validity_days",
	margin_percent: "margin_percent",
});
const saving = ref(false);

function validate() {
	const found = {};
	if (!(form.quotation_to === "Lead" ? form.lead : form.party_name))
		found.party_name = __("Who is it going to?");
	if (!form.title.trim()) found.title = __("Say what the quotation is for.");
	if (!form.transaction_date) found.transaction_date = __("An issue date is required.");
	if (form.validity_days !== "" && Number(form.validity_days) < 0)
		found.validity_days = __(
			"Cannot be negative — a price cannot expire before it is offered."
		);
	if (Number(form.margin_percent) < 0)
		found.margin_percent = __("Cannot be negative — that would quote below cost.");
	if (taxPct.value < 0 || taxPct.value > 100)
		found.tax_percent = __("Enter a tax between 0 and 100.");
	// Rows with no description are dropped on save, so only the ones that will be sent count.
	const lines = form.items.filter((l) => l.description.trim());
	if (!lines.length) {
		found.items = __("Add at least one line with a description.");
	} else if (lines.some((l) => !(Number(l.qty) > 0))) {
		// The library modal already refuses this; a typed row would otherwise save a line
		// priced at nothing, which reads as an offer to do the work free.
		found.items = __("Every line needs a quantity above zero.");
	}
	setErrors(found);
	return Object.keys(found).length === 0;
}

// Every ERPNext sales line hangs off an Item. A quotation line is a scope of work, not stock,
// so they all point at one generic service item and the description carries the real text.
const SERVICE_ITEM = "Professional Services";

async function onSave() {
	if (!validate()) return;
	saving.value = true;
	const payload = {
		quotation_to: form.quotation_to,
		party_name: form.quotation_to === "Lead" ? form.lead : form.party_name,
		title: form.title.trim(),
		customer_type: form.customer_type || null,
		project: form.project || null,
		transaction_date: form.transaction_date,
		valid_till:
			form.validity_days === ""
				? null
				: isoPlusDays(form.transaction_date, form.validity_days),
		tc_name: form.tc_name || null,
		terms: form.terms || null,
		internal_note: form.internal_note || null,
		custom_tax_percent: taxPct.value,
		items: form.items
			.filter((l) => l.description.trim())
			.map((l) => ({
				item_code: SERVICE_ITEM,
				item_name: l.description.trim().slice(0, 140),
				description: l.description.trim(),
				uom: l.uom || "Nos",
				qty: Number(l.qty) || 1,
				// Cost and margin only. ERPNext derives `rate` from the two
				// (taxes_and_totals.calculate_margin), so sending one would just be overwritten.
				price_list_rate: Number(l.price_list_rate) || 0,
				margin_type: "Percentage",
				margin_rate_or_amount: marginPct.value,
				source: l.source || "Manual",
				code: l.code || null,
				source_ref: l.source_ref || null,
				custom_photo: l.photo || null,
			})),
		// An installed app's Custom Fields ride along with the document.
		...ext.payload(),
	};
	try {
		await ext.beforeSave(payload, form);
		// Sending the whole `items` array replaces the child table, so an edit never appends.
		const isNew = !editing.value;
		const doc = isNew
			? await adapter.create("Quotation", payload)
			: await adapter.update("Quotation", props.id, payload);
		await ext.afterSave(doc, { isNew });
		router.push(`/quotations/${encodeURIComponent(doc?.name || props.id)}`);
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Could not save the quotation."), "error");
	} finally {
		saving.value = false;
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Sales"), to: "/sales" },
	{ label: __("Quotations"), to: "/quotations" },
	{ label: editing.value ? props.id : __("New") },
]);
</script>

<template>
	<DeskPage
		:title="editing ? __('Edit {0}', [id]) : __('New Quotation')"
		:subtitle="__('Type the items straight in, or pull them from an assembly.')"
		:breadcrumbs="breadcrumbs"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					:save-label="editing ? __('Save changes') : __('Create quotation')"
					:saving-label="editing ? __('Saving…') : __('Creating…')"
					:saving="saving"
					@save="onSave"
					@cancel="router.back()"
				/>
			</template>

			<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />

			<DeskSection id="who-and-what" :title="__('Who and what')" :cols="2">
				<div class="md:col-span-2">
					<DeskField name="title" :label="__('For')" required :error="errors.title">
						<DeskInput
							v-model="form.title"
							:placeholder="
								__('e.g. Interior fit-out — Level 8, Brigade Tech Gardens')
							"
						/>
					</DeskField>
				</div>

				<div class="md:col-span-2">
					<DeskField
						name="party_name"
						:label="__('Quotation to')"
						required
						:hint="partyHint"
						:error="errors.party_name"
					>
						<div class="flex flex-col sm:flex-row sm:items-center gap-2">
							<DeskSegmented
								v-model="form.quotation_to"
								:options="PARTY_KINDS"
								:aria-label="__('Quotation to')"
							/>
							<div class="flex-1 min-w-0">
								<DeskLinkPicker
									v-if="form.quotation_to === 'Lead'"
									:key="leadPickerKey"
									v-model="form.lead"
									doctype="Lead"
									label-field="title"
									:search-fields="[
										'lead_name',
										'company_name',
										'mobile_no',
										'city',
										'name',
									]"
									:filters="LEAD_FILTERS"
									order-by="creation desc"
									:page-length="20"
									:placeholder="__('Pick a lead…')"
								/>
								<DeskSearchableSelect
									v-else
									v-model="form.party_name"
									:options="customerOptions"
									:placeholder="__('Pick a customer…')"
									:search-placeholder="__('Search customers…')"
								/>
							</div>
							<button
								v-if="form.quotation_to === 'Lead' && canCreate('lead')"
								type="button"
								class="text-xs px-3 h-8 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 shrink-0"
								style="border-radius: 6px"
								@click="leadModalOpen = true"
							>
								{{ __("+ New lead") }}
							</button>
						</div>
					</DeskField>
				</div>

				<DeskField name="customer_type" :label="__('Customer type')">
					<DeskSelect v-model="form.customer_type">
						<option value="">{{ __("— Select —") }}</option>
						<option value="Homebuyer">{{ __("Homebuyer") }}</option>
						<option value="Private Client">{{ __("Private Client") }}</option>
						<option value="Main Contractor">{{ __("Main Contractor") }}</option>
					</DeskSelect>
				</DeskField>

				<DeskField
					name="project"
					:label="__('Project')"
					:hint="
						__('Optional — a quotation usually goes out before there is a project.')
					"
				>
					<DeskSearchableSelect
						v-model="form.project"
						:options="projectOptions"
						allow-clear
						:placeholder="__('Not linked to a project')"
						:search-placeholder="__('Search projects…')"
					/>
				</DeskField>
			</DeskSection>

			<DeskSection id="dates-and-pricing" :title="__('Dates and pricing')" :cols="4">
				<DeskField
					name="transaction_date"
					:label="__('Date issued')"
					required
					:error="errors.transaction_date"
				>
					<DeskInput v-model="form.transaction_date" type="date" />
				</DeskField>

				<DeskField
					name="validity_days"
					:label="__('Valid for (days)')"
					:error="errors.validity_days"
					:hint="__('Counted from the issue date. Leave blank for no expiry.')"
				>
					<DeskInput v-model="form.validity_days" type="number" min="0" />
				</DeskField>

				<DeskField
					name="margin_percent"
					:label="__('Margin %')"
					:error="errors.margin_percent"
					:hint="__('Added to every line, so the rate quoted is the rate charged.')"
				>
					<DeskInput v-model="form.margin_percent" type="number" min="0" step="any" />
				</DeskField>

				<DeskField
					name="tax_percent"
					:label="__('Tax %')"
					:error="errors.tax_percent"
					:hint="__('Charged on subtotal plus margin.')"
				>
					<DeskInput
						v-model="form.tax_percent"
						type="number"
						min="0"
						max="100"
						step="any"
					/>
				</DeskField>
			</DeskSection>

			<DeskSection id="items" :title="__('Items')" :cols="1">
				<div class="border border-ink-200 overflow-hidden" style="border-radius: 8px">
					<div class="overflow-x-auto">
						<table class="w-full text-sm" style="min-width: 780px">
							<thead>
								<tr
									class="bg-ink-50 border-b border-ink-200 text-[11px] uppercase tracking-wider text-ink-500"
								>
									<th class="text-start font-medium px-3 py-2 w-24">
										{{ __("Source") }}
									</th>
									<th class="text-start font-medium px-3 py-2 w-28">
										{{ __("Photo") }}
										<span
											class="block normal-case tracking-normal text-[10px] text-ink-400 font-normal"
										>
											{{ __("optional") }}
										</span>
									</th>
									<th class="text-start font-medium px-3 py-2">
										{{ __("Description") }}
									</th>
									<th class="text-start font-medium px-3 py-2 w-32">
										{{ __("Unit") }}
									</th>
									<th class="text-end font-medium px-3 py-2 w-24">
										{{ __("Qty") }}
									</th>
									<th class="text-end font-medium px-3 py-2 w-32">
										{{ __("Rate") }}
									</th>
									<th
										v-if="hasMargin"
										class="text-end font-medium px-3 py-2 w-32"
									>
										{{ __("Sell rate") }}
										<span
											class="block normal-case tracking-normal text-[10px] text-ink-400 font-normal"
										>
											+{{ marginPct }}% {{ __("margin") }}
										</span>
									</th>
									<th class="text-end font-medium px-3 py-2 w-36">
										{{ __("Amount") }}
									</th>
									<th class="w-10"></th>
								</tr>
							</thead>

							<tbody>
								<tr
									v-for="(l, i) in form.items"
									:key="i"
									class="border-b border-ink-100"
								>
									<td class="px-3 py-2">
										<StatusBadge :status="l.source" size="xs" />
									</td>
									<td class="px-3 py-2">
										<div v-if="l.photo" class="flex items-center gap-2">
											<img
												:src="l.photo"
												alt=""
												class="h-10 w-10 object-cover border border-ink-200"
												style="border-radius: 4px"
											/>
											<button
												type="button"
												class="text-[11px] text-ink-500 hover:text-danger-700"
												@click="removePhoto(i)"
											>
												{{ __("Remove") }}
											</button>
										</div>
										<label
											v-else
											class="inline-flex cursor-pointer text-[11px] font-medium text-brand-700 hover:underline"
										>
											{{
												photoBusy === i ? __("Uploading…") : __("+ Photo")
											}}
											<input
												type="file"
												accept="image/*"
												class="hidden"
												:disabled="photoBusy === i"
												@change="onPhoto(i, $event)"
											/>
										</label>
									</td>
									<td class="px-3 py-2">
										<input
											v-model="l.description"
											class="w-full bg-transparent text-sm text-ink-900 py-1 focus:outline-none"
											:placeholder="__('What the line is for')"
										/>
									</td>
									<td class="px-3 py-2">
										<DeskLinkPicker
											v-model="l.uom"
											doctype="UOM"
											label-field="name"
											value-field="name"
											:placeholder="__('Unit')"
										/>
									</td>
									<td class="px-3 py-2">
										<input
											v-model.number="l.qty"
											type="number"
											min="0"
											step="any"
											class="w-full bg-transparent text-sm text-end tabular-nums py-1 focus:outline-none"
										/>
									</td>
									<td class="px-3 py-2">
										<input
											v-model.number="l.price_list_rate"
											type="number"
											min="0"
											step="any"
											class="w-full bg-transparent text-sm text-end tabular-nums py-1 focus:outline-none"
										/>
									</td>
									<!-- Not editable: it is the rate plus the margin, and typing over it
										 would only be recomputed on save. -->
									<td
										v-if="hasMargin"
										class="px-3 py-2 text-end tabular-nums text-ink-600"
									>
										{{ fmtCurrency(sellRate(l)) }}
									</td>
									<td class="px-3 py-2 text-end tabular-nums text-ink-900">
										{{ fmtCurrency(lineAmount(l)) }}
									</td>
									<td class="px-2 py-2 text-center">
										<button
											type="button"
											class="text-ink-400 hover:text-danger-700"
											:title="__('Remove line')"
											@click="removeLine(i)"
										>
											&times;
										</button>
									</td>
								</tr>
							</tbody>

							<tfoot>
								<tr class="border-t border-ink-100">
									<td :colspan="cols" class="px-3 py-2">
										<div class="flex items-center gap-3">
											<button
												type="button"
												class="text-xs text-brand-700 hover:underline font-medium"
												@click="addLine"
											>
												{{ __("+ Add row") }}
											</button>
											<span class="text-ink-300 text-xs">·</span>
											<button
												type="button"
												class="text-xs text-ink-600 hover:text-brand-700 hover:underline"
												@click="pickerOpen = true"
											>
												{{ __("+ Add from library") }}
											</button>
											<span class="text-[11px] text-ink-400">{{
												__("an assembly")
											}}</span>
										</div>
									</td>
								</tr>
								<tr
									v-if="form.items.length"
									class="border-t-2 border-ink-200 bg-ink-50"
								>
									<td
										:colspan="cols - 2"
										class="px-3 py-2 text-end text-[11px] font-semibold text-ink-600 uppercase tracking-wider"
									>
										{{ __("Subtotal") }}
									</td>
									<td
										class="px-3 py-2 text-end tabular-nums text-sm font-semibold text-ink-900"
									>
										{{ fmtCurrency(subtotal) }}
									</td>
									<td></td>
								</tr>
								<tr v-if="form.items.length" class="bg-ink-50">
									<td
										:colspan="cols - 2"
										class="px-3 py-1 text-end text-[11px] font-semibold text-ink-600 uppercase tracking-wider"
									>
										{{ __("Tax @ {0}%", [taxPct]) }}
									</td>
									<td
										class="px-3 py-1 text-end tabular-nums text-sm text-ink-900"
									>
										{{ fmtCurrency(taxAmount) }}
									</td>
									<td></td>
								</tr>
								<tr v-if="form.items.length" class="bg-ink-50">
									<td
										:colspan="cols - 2"
										class="px-3 py-1 text-end text-[11px] font-semibold text-ink-600 uppercase tracking-wider"
									>
										{{ __("Total incl. tax") }}
									</td>
									<td
										class="px-3 py-1 text-end tabular-nums text-sm font-semibold text-ink-900"
									>
										{{ fmtCurrency(subtotal + taxAmount) }}
									</td>
									<td></td>
								</tr>
							</tfoot>
						</table>
					</div>
				</div>
				<p v-if="errors.items" class="text-xs text-danger-700 mt-2">{{ errors.items }}</p>
			</DeskSection>

			<DeskSection id="terms" :title="__('Terms')" :cols="1">
				<DeskField
					name="tc_name"
					:label="__('Start from a template')"
					:hint="
						__(
							'Pulls the clause in as editable text — change it afterwards and it stays yours.'
						)
					"
				>
					<DeskLinkPicker
						:model-value="form.tc_name"
						doctype="Terms and Conditions"
						label-field="name"
						value-field="name"
						:filters="{ custom_applicable_for: 'Quotation' }"
						:placeholder="__('Load standard terms from the library…')"
						@update:model-value="onPickTerms"
					/>
				</DeskField>

				<DeskField
					name="terms"
					:label="__('Terms & conditions')"
					:hint="
						form.tc_name
							? __(
									'Pulled from a template. Editing it here does not change the library.'
							  )
							: __('Typed for this quotation.')
					"
				>
					<RichTextEditor
						:key="editorKey"
						v-model="form.terms"
						@update:model-value="onTermsEdited"
					/>
				</DeskField>
			</DeskSection>

			<DeskSection id="internal-notes" :title="__('Internal notes')" :cols="1">
				<DeskField
					name="internal_note"
					:label="__('Notes')"
					:hint="__('Not printed — for whoever picks this up next.')"
				>
					<DeskTextarea v-model="form.internal_note" :rows="3" />
				</DeskField>
			</DeskSection>

			<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
		</DeskForm>

		<QuotationLineModal
			v-model:open="pickerOpen"
			:margin-percent="form.margin_percent"
			@add="addFromLibrary"
		/>
		<LeadFormModal
			:open="leadModalOpen"
			offer-use
			@close="leadModalOpen = false"
			@saved="onLeadSaved"
			@use="onUseMatch"
		/>
	</DeskPage>
</template>
