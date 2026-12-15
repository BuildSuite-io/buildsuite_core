<script setup>
// Company detail / edit — Settings sub-page. Admin-only mutations (Edit / Save
// / Delete buttons hidden for non-admin).
// Delete is reference-guarded — the server refuses while any record still links to the company.
// Renaming changes the company's id (it is named after its name), so the page follows it.

import { ref, computed, watch } from "vue";
import { useRouter, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import { useConfirm } from "@/composables/useConfirm";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import {
	getCompanyBranding,
	updateCompanyBranding,
	uploadCompanyLogo,
	setCompanyFullDayHours,
} from "@/data/companyApi";
import { showToast } from "@/utils/appToast";
import { COMPANY_COLOUR_OPTIONS, colourClass } from "@/utils/companyColours";
import { isValidFullDayHours, FULL_DAY_HOURS_RULE } from "@/utils/fullDay";
import { __ } from "@/utils/translate";

const props = defineProps({ id: String });
const router = useRouter();
const store = useDataStore();
const confirmDialog = useConfirm();

const COLOR_OPTIONS = [
	{ value: "bg-brand-600", label: __("Green") },
	{ value: "bg-blue-600", label: __("Blue") },
	{ value: "bg-violet-600", label: __("Violet") },
	{ value: "bg-amber-600", label: __("Amber") },
	{ value: "bg-emerald-600", label: __("Emerald") },
	{ value: "bg-rose-600", label: __("Rose") },
	{ value: "bg-cyan-600", label: __("Cyan") },
	{ value: "bg-ink-600", label: __("Slate") },
];

const company = computed(() => store.companyById(props.id));
const editing = ref(false);
const form = ref({});

watch(
	company,
	(c) => {
		if (c) form.value = JSON.parse(JSON.stringify(c));
	},
	{ immediate: true }
);

// Labour costing: the hours in a full day for this company's projects. Shown to everyone who can
// open the page, editable by an admin in the same view / edit pattern as the identity fields.
const fullDayError = computed(() =>
	editing.value && !isValidFullDayHours(form.value.fullDayHours) ? __(FULL_DAY_HOURS_RULE) : ""
);

function startEdit() {
	if (!store.isAdmin) return;
	form.value = JSON.parse(JSON.stringify(company.value));
	editing.value = true;
}
function cancelEdit() {
	form.value = JSON.parse(JSON.stringify(company.value));
	editing.value = false;
}
async function saveEdit() {
	if (!store.isAdmin) return;
	if (fullDayError.value) return;
	// Read the choice before the first await: saving reloads the companies, and the form is reset
	// from the reloaded company, which would make the chosen colour look unchanged.
	const wantedColour = form.value.colourName;
	const colourChanged = wantedColour !== company.value.colourName;
	const wantedFullDay = Number(form.value.fullDayHours);
	const fullDayChanged = wantedFullDay !== company.value.fullDayHours;
	// Name (company_name) is the editable identity field: changing it renames the company, and its
	// ID follows. Short name (abbr) is set once, so it isn't sent. The brand colour is saved on the
	// Company too (only when changed, so a derived default isn't pinned). Description isn't a
	// Company field, so it doesn't persist.
	try {
		const saved = await store.updateCompany(props.id, { name: form.value.name });
		// A rename changes the id: carry on from the renamed company.
		const id = saved?.id || props.id;
		if (fullDayChanged) {
			await setCompanyFullDayHours(id, wantedFullDay);
			await store.loadCompanies();
		}
		if (colourChanged) {
			await updateCompanyBranding({ company: id, brand_colour: wantedColour });
			await store.loadCompanies(); // the top-bar pill picks the new colour up
		}
		editing.value = false;
		if (id !== props.id) {
			showToast(__("Company renamed. Its ID is now {0}.", [id]));
			router.replace(`/settings/companies/${encodeURIComponent(id)}`);
		} else {
			showToast(__("Saved."));
		}
	} catch (err) {
		showToast(onScreenLabels(err.message) || __("Could not save the company."), "error");
	}
}
// ERPNext's errors name Company fields by its own labels; say them as this screen does.
const SCREEN_LABELS = {
	"Company Name": __("Name"),
	Abbr: __("Short name"),
	abbr: __("Short name"),
};
function onScreenLabels(message) {
	return Object.entries(SCREEN_LABELS).reduce(
		(m, [field, label]) => m.replace(new RegExp(`\\b${field}\\b`, "g"), label),
		message || ""
	);
}

function onPrimary() {
	editing.value ? saveEdit() : startEdit();
}

// The site's only company can't be deleted: every project, account and document hangs off it
// (the server refuses too, see utils.company_guard).
const isLastCompany = computed(() => (store.companies || []).length <= 1);

async function deleteCompany() {
	if (!store.isAdmin || isLastCompany.value) return;
	// The backend is the authority on whether the company is still referenced (Frappe
	// LinkExistsError across every doctype) — don't pre-judge from the local projects slice,
	// which can't see every real link and would give a false "safe to delete".
	if (
		!(await confirmDialog({
			title: __("Delete company"),
			message: __(
				'Delete company "{0}"?\n\nThis is permanent and only succeeds if no record still references this company.',
				[company.value.name]
			),
			confirmLabel: __("Delete"),
			destructive: true,
			requireText: company.value.name,
		}))
	)
		return;
	const result = await store.deleteCompany(props.id);
	if (result.ok) {
		router.push("/settings/companies");
	} else {
		showToast(
			__(
				'Can\'t delete "{0}" — records still reference it. Reassign or remove them first.',
				[company.value.name]
			),
			"error"
		);
	}
}

const breadcrumbs = computed(() => [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Settings"), to: "/settings" },
	{ label: __("Companies"), to: "/settings/companies" },
]);

const titleStatus = computed(() => {
	const out = [];
	if (company.value && company.value.id === store.activeCompany) out.push(__("Active"));
	return out;
});

// --- Branding & Letter Head -------------------------------------------------
// The brand (logo + subtext) is a REAL ERPNext Company field, materialised into the
// shared letter head server-side (Company.on_update → rebuild_letter_head), so saving
// re-brands every print format. Single-company seam: only the default company drives the
// (single) letter head today, so the section shows on the active company; per-company
// branding falls out when multi-company support lands (the backend is already keyed by
// company). Wired to the real backend independent of the prototype's mock company store.
const isActiveCompany = computed(() => company.value && company.value.id === store.activeCompany);
const brandFileInput = ref(null);
const brand = ref({ loading: false, saving: false, uploading: false });
const brandCompanyName = ref("");
const letterHeadName = ref("");
const brandLoaded = ref({ logo: "", subtext: "" });
const brandForm = ref({ logo: "", subtext: "" });
const brandDirty = computed(
	() =>
		brandForm.value.logo !== brandLoaded.value.logo ||
		brandForm.value.subtext !== brandLoaded.value.subtext
);

// Initials for the no-logo placeholder — mirrors the backend letter head (legal suffixes dropped).
const monogram = computed(() => {
	const words = String(brandCompanyName.value || company.value?.name || "")
		.split(/\s+/)
		.filter((w) => w && !/^(pvt|private|ltd|limited|llp|inc|co|and|&)$/i.test(w))
		.map((w) => w.replace(/[^A-Za-z0-9]/g, ""))
		.filter(Boolean);
	return (
		words
			.slice(0, 2)
			.map((w) => w[0].toUpperCase())
			.join("") || "BS"
	);
});

async function loadBrand() {
	brand.value.loading = true;
	try {
		const b = await getCompanyBranding(props.id);
		brandCompanyName.value = b.company_name || b.company || "";
		letterHeadName.value = b.letter_head || "";
		brandLoaded.value = { logo: b.logo || "", subtext: b.letter_head_subtext || "" };
		brandForm.value = { ...brandLoaded.value };
	} catch (err) {
		showToast(err.message || __("Failed to load branding"), "error");
	} finally {
		brand.value.loading = false;
	}
}
function pickLogo() {
	if (store.isAdmin) brandFileInput.value?.click();
}
async function onLogoSelected(e) {
	const file = e.target.files?.[0];
	e.target.value = ""; // allow re-selecting the same file
	if (!file) return;
	if (!file.type.startsWith("image/")) {
		showToast(__("Please choose an image file."), "error");
		return;
	}
	brand.value.uploading = true;
	try {
		const url = await uploadCompanyLogo(file);
		if (!url) throw new Error(__("Upload returned no file URL."));
		brandForm.value.logo = url;
		showToast(__("Logo uploaded — Save branding to apply."), "success");
	} catch (err) {
		showToast(err.message || __("Upload failed"), "error");
	} finally {
		brand.value.uploading = false;
	}
}
function removeLogo() {
	brandForm.value.logo = "";
}
async function saveBrand() {
	if (!store.isAdmin || !brandDirty.value) return;
	brand.value.saving = true;
	try {
		const b = await updateCompanyBranding({
			company: props.id,
			logo: brandForm.value.logo,
			letter_head_subtext: brandForm.value.subtext,
		});
		brandLoaded.value = { logo: b.logo || "", subtext: b.letter_head_subtext || "" };
		brandForm.value = { ...brandLoaded.value };
		showToast(__("Branding saved — this company's letter head updated."), "success");
	} catch (err) {
		showToast(err.message || __("Save failed"), "error");
	} finally {
		brand.value.saving = false;
	}
}

// Branding is per-company — (re)load for whichever company is being viewed.
watch(
	() => props.id,
	(id) => {
		if (!id) return;
		loadBrand();
	},
	{ immediate: true }
);
</script>

<template>
	<DeskPage
		v-if="company"
		:title="company.name"
		:subtitle="company.id"
		:breadcrumbs="breadcrumbs"
		:status="titleStatus"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					v-if="store.isAdmin"
					:save-label="editing ? __('Save') : __('Edit')"
					:show-cancel="editing"
					:cancel-label="__('Cancel')"
					@save="onPrimary"
					@cancel="cancelEdit"
				>
					<template #menu>
						<button
							type="button"
							class="text-xs px-2 py-1 border border-ink-200 bg-white hover:bg-ink-50 disabled:opacity-40 disabled:cursor-not-allowed"
							style="border-radius: 2px; color: #b91c1c"
							:disabled="isLastCompany"
							:title="
								isLastCompany
									? __(
											'The only company can\'t be deleted: every project, account and document belongs to it.'
									  )
									: ''
							"
							@click="deleteCompany"
						>
							{{ __("Delete") }}
						</button>
					</template>
				</DeskActionBar>
				<!-- Non-admin: no action bar; show a read-only marker instead. -->
				<div
					v-else
					class="px-3 py-2 bg-warning-50 border-b border-warning-100 text-xs text-warning-700"
				>
					{{ __("Read-only view. Editing requires the System Manager role.") }}
				</div>
			</template>

			<div class="max-w-3xl mx-auto">
				<!-- Identity -->
				<DeskSection id="identity" :title="__('Identity')" v-if="!editing">
					<DeskField :label="__('Name')">
						<div class="text-sm text-ink-900 py-1">{{ company.name }}</div>
					</DeskField>
					<DeskField :label="__('Short name')" :hint="__('Topbar pill text.')">
						<div class="text-sm text-ink-900 py-1">{{ company.shortName }}</div>
					</DeskField>
					<DeskField
						:label="__('ID')"
						:hint="__('Follows the name: renaming the company changes it.')"
					>
						<div class="text-sm text-ink-500 py-1 font-mono">{{ company.id }}</div>
					</DeskField>
					<DeskField :label="__('Description')">
						<div class="text-sm text-ink-700 py-1">
							{{ company.description || "—" }}
						</div>
					</DeskField>
				</DeskSection>
				<DeskSection id="identity-2" :title="__('Identity')" v-else>
					<DeskField :label="__('Name')" required>
						<DeskInput v-model="form.name" />
					</DeskField>
					<!-- Set once: ERPNext puts it in the company's account, cost centre and warehouse names
					     ("Cash - XC") and refuses to change it after the company is created. -->
					<DeskField
						:label="__('Short name')"
						:hint="__('Set when the company was created; it can\'t be changed.')"
					>
						<div class="text-sm text-ink-500 py-1">{{ company.shortName }}</div>
					</DeskField>
					<DeskField
						:label="__('ID')"
						:hint="__('Follows the name: renaming the company changes it.')"
					>
						<DeskInput :model-value="company.id" disabled class="font-mono" />
					</DeskField>
				</DeskSection>

				<!-- Brand colour — a selector, saved on the Company -->
				<DeskSection
					id="brand-colour"
					:title="__('Brand colour')"
					v-if="!editing"
					:cols="2"
				>
					<DeskField :label="__('Pill colour')">
						<div class="flex items-center gap-2 py-1">
							<span
								:class="company.color"
								class="w-4 h-4"
								style="border-radius: 4px"
							></span>
							<span class="text-sm text-ink-900">{{ __(company.colourName) }}</span>
						</div>
					</DeskField>
				</DeskSection>
				<DeskSection id="brand-colour-2" :title="__('Brand colour')" v-else :cols="2">
					<DeskField
						:label="__('Pill colour')"
						:hint="__('The company\'s pill in the topbar and on lists.')"
					>
						<div class="flex items-center gap-2">
							<span
								:class="colourClass(form.colourName)"
								class="w-6 h-6 flex-shrink-0"
								style="border-radius: 6px"
								aria-hidden="true"
							></span>
							<DeskSelect v-model="form.colourName" class="flex-1">
								<option
									v-for="opt in COMPANY_COLOUR_OPTIONS"
									:key="opt.value"
									:value="opt.value"
								>
									{{ __(opt.value) }}
								</option>
							</DeskSelect>
						</div>
					</DeskField>
				</DeskSection>
				<!-- Branding & Letter Head — real Company fields; drives print letter heads -->
				<DeskSection id="branding-letter-head" :title="__('Branding & Letter Head')">
					<div class="md:col-span-2 space-y-4">
						<p class="text-[11px] text-ink-500">
							{{ __("Logo and subtext for") }}
							<b>{{ brandCompanyName || company.name }}</b
							>{{ __(", shown in the") }}
							<span class="font-mono">{{
								letterHeadName || __("letter head")
							}}</span>
							{{
								__(
									"that fronts every print of this company's documents (Work Order, Purchase Order, Invoice…). No logo? The letter head shows the company's initials."
								)
							}}
						</p>

						<!-- Logo -->
						<div class="flex items-center gap-4">
							<div
								class="w-24 h-24 border border-ink-200 rounded flex items-center justify-center bg-ink-50 overflow-hidden flex-shrink-0"
							>
								<img
									v-if="brandForm.logo"
									:src="brandForm.logo"
									:alt="__('Company logo')"
									class="max-w-full max-h-full object-contain"
								/>
								<span v-else class="text-[10px] text-ink-400">{{
									__("No logo")
								}}</span>
							</div>
							<div v-if="store.isAdmin" class="flex flex-col gap-2">
								<button
									type="button"
									class="text-xs px-3 py-1.5 rounded bg-ink-900 text-white hover:bg-ink-800 disabled:opacity-50"
									:disabled="brand.uploading"
									@click="pickLogo"
								>
									{{
										brand.uploading
											? __("Uploading…")
											: brandForm.logo
											? __("Replace logo")
											: __("Upload logo")
									}}
								</button>
								<button
									v-if="brandForm.logo"
									type="button"
									class="text-xs px-3 py-1.5 rounded border border-ink-200 hover:bg-ink-50"
									@click="removeLogo"
								>
									{{ __("Remove") }}
								</button>
								<input
									ref="brandFileInput"
									type="file"
									accept="image/*"
									class="hidden"
									@change="onLogoSelected"
								/>
							</div>
						</div>

						<!-- Subtext -->
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500 mb-1">
								{{ __("Letter head subtext") }}
							</div>
							<DeskTextarea
								v-model="brandForm.subtext"
								:rows="3"
								:disabled="!store.isAdmin"
								:placeholder="__('Registered address · GSTIN · phone / email')"
							/>
							<p class="text-[11px] text-ink-500 mt-1">
								{{
									__(
										"Shown under the company name in the letter head; line breaks preserved."
									)
								}}
							</p>
						</div>

						<!-- Live preview -->
						<div>
							<div class="text-[10px] uppercase tracking-wider text-ink-500 mb-1">
								{{ __("Preview") }}
							</div>
							<div class="border border-ink-200 rounded p-4 bg-white">
								<div class="flex items-center gap-3">
									<img
										v-if="brandForm.logo"
										:src="brandForm.logo"
										alt=""
										style="height: 44px; width: auto; object-fit: contain"
									/>
									<div
										v-else
										class="rounded-lg bg-brand-600 text-white flex items-center justify-center font-semibold flex-shrink-0"
										style="height: 44px; width: 44px; font-size: 18px"
									>
										{{ monogram }}
									</div>
									<div>
										<div class="text-base font-semibold text-ink-900">
											{{ brandCompanyName || company.name }}
										</div>
										<div
											v-if="brandForm.subtext"
											class="text-[11px] text-ink-500 mt-0.5 whitespace-pre-line"
										>
											{{ brandForm.subtext }}
										</div>
									</div>
								</div>
							</div>
						</div>

						<!-- Save (independent of the identity Edit/Save above) -->
						<div v-if="store.isAdmin" class="flex items-center gap-3">
							<button
								type="button"
								class="text-xs px-3 py-1.5 rounded bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50"
								:disabled="!brandDirty || brand.saving"
								@click="saveBrand"
							>
								{{ brand.saving ? __("Saving…") : __("Save branding") }}
							</button>
							<span v-if="brandDirty" class="text-[11px] text-warning-700">{{
								__("Unsaved branding changes")
							}}</span>
						</div>
					</div>
				</DeskSection>

				<!-- Labour costing — below the letter head; same view / edit pattern. -->
				<DeskSection :title="__('Labour costing')" :cols="1">
					<DeskField
						:label="__('Full day hours')"
						:required="editing"
						:error="fullDayError"
						:hint="
							__(
								'A Present worker is this many hours and one man-day; hours beyond it are overtime. A project can set its own.'
							)
						"
					>
						<DeskInput
							v-if="editing && store.isAdmin"
							v-model.number="form.fullDayHours"
							type="number"
							min="0.5"
							max="24"
							step="0.5"
							class="!w-32"
							:aria-label="__('Full day hours')"
						/>
						<div
							v-else
							class="text-sm text-ink-900 py-1 tabular-nums"
							data-company-full-day
						>
							{{ company.fullDayHours ? company.fullDayHours + " h" : "—" }}
						</div>
					</DeskField>
				</DeskSection>
			</div>
		</DeskForm>
	</DeskPage>

	<div v-else class="px-6 py-20 text-center text-sm text-ink-400">
		{{ __("Company not found ·") }}
		<RouterLink to="/settings/companies" class="desk-link">{{
			__("Back to list →")
		}}</RouterLink>
	</div>
</template>
