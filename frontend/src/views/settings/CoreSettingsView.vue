<script setup>
// BuildSuite Core Settings — Single DocType. Org-wide BuildSuite-product
// toggles. Session 34, M1 scope. Admin or BSA gated. Read and saved through
// data/coreSettingsApi.

import { ref, onMounted } from "vue";
import { useRouter, RouterLink } from "vue-router";
import { useDataStore } from "@/stores";
import {
	getCoreSettings,
	setProjectNaming,
	setPettyCashAccount,
	setMultiCompanyEnabled,
	setReviewThresholds,
	setClientClaimLabel,
	setExpenseBooking,
} from "@/data/coreSettingsApi";
import { setCompanyAwareness } from "@/composables/useActiveCompany";
import { useConfirm } from "@/composables/useConfirm";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";
import {
	restoreDefaultRolePermissions,
	exportRolePermissions,
	setupAppData,
} from "@/data/rolePermissionsApi";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskInput from "@/components/desk/DeskInput.vue";

const router = useRouter();
const store = useDataStore();
const confirmDialog = useConfirm();

const editing = ref(false);
const form = ref({});
const saving = ref(false);

// --- Role permissions (admin actions) ------------------------------------------------
// The default DocPerm matrix is no longer re-applied on app update, so a client's in-Desk
// permission tuning survives an upgrade. Restoring the shipped defaults is now an explicit
// action; exporting the current perms lets a client's customizations be folded back into
// the defaults.
const permBusy = ref("");

async function onRestoreDefaults() {
	const ok = await confirmDialog({
		title: __("Restore default permissions?"),
		message: __(
			"This overwrites ALL BuildSuite role permissions on this site back to the shipped defaults. Any permission changes made in Desk will be lost. This cannot be undone — export the current permissions first if you want to keep them."
		),
		confirmLabel: __("Restore defaults"),
		destructive: true,
	});
	if (!ok) return;
	permBusy.value = "restore";
	try {
		await restoreDefaultRolePermissions();
		showToast(
			__(
				"Restore started — default permissions are being re-applied in the background. This can take a few minutes; refresh once it completes."
			)
		);
	} catch (err) {
		showToast(err.message || __("Failed to restore default permissions"), "error");
	} finally {
		permBusy.value = "";
	}
}

async function onSetupAppData() {
	const ok = await confirmDialog({
		title: __("Set up app data?"),
		message: __(
			"Seeds the BuildSuite roles, personas, workspaces, approval workflows and report tiles, and re-applies the default permission matrix. Use this on a new site whose persona list or roles are empty. Re-running it backfills anything missing, but it will overwrite any BuildSuite role-permission changes made in Desk back to the shipped defaults."
		),
		confirmLabel: __("Set up app data"),
	});
	if (!ok) return;
	permBusy.value = "setup";
	try {
		await setupAppData();
		showToast(
			__(
				"Setup started — roles, personas and workspaces are being seeded in the background. This can take a few minutes; refresh once it completes."
			)
		);
	} catch (err) {
		showToast(err.message || __("Failed to set up app data"), "error");
	} finally {
		permBusy.value = "";
	}
}

async function onExportPermissions() {
	permBusy.value = "export";
	try {
		const data = await exportRolePermissions();
		const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
		const url = URL.createObjectURL(blob);
		const stamp = new Date().toISOString().slice(0, 10);
		const a = document.createElement("a");
		a.href = url;
		a.download = `buildsuite-role-permissions-${data.site || "site"}-${stamp}.json`;
		document.body.appendChild(a);
		a.click();
		a.remove();
		URL.revokeObjectURL(url);
		showToast(__("Role permissions exported."));
	} catch (err) {
		showToast(err.message || __("Failed to export permissions"), "error");
	} finally {
		permBusy.value = "";
	}
}

// Project naming MODE is server-persisted (BuildSuite Core Settings Single). It's
// just the mode here ("Project ID" | "Name Series"); the specific series, when Name
// Series, is chosen per-project on the New Project form.
const PROJECT_ID_MODE = "Project ID";
const projectNaming = ref(PROJECT_ID_MODE);
const namingModes = ref([PROJECT_ID_MODE, "Name Series"]);

// Petty Cash Account — the configurable Cash/Bank float that petty cash and expenses post
// to/from (server-persisted on BuildSuite Core Settings). Loaded like project naming.
const pettyCashAccount = ref("");
const pettyCashOptions = ref([]);
// When a new project books material cost (On Consumption | On Purchase Invoice).
const expenseBooking = ref("");
const expenseBookingModes = ref([]);
// The name on claims to the client and on their print.
const claimLabel = ref("");
const claimLabels = ref([]);

// Company-awareness master switch (server-persisted). Off = single-company UX.
const multiCompanyEnabled = ref(false);
// The real default company (from the backend / Global Defaults) — shown read-only. New records
// default to it; in single-company mode it's the one company the app runs on.
const defaultCompany = ref("");

// Review thresholds (%) on BuildSuite Core Settings, the same two fields as in Desk. Empty or 0
// means the 5% default; the server's validate rejects anything else that is wrong.
const REVIEW_THRESHOLDS = [
	{
		key: "review_rate_tolerance",
		label: __("Review Rate Tolerance (%)"),
		hint: __(
			"In Review, a material request line priced more than this over its Rate Master is flagged."
		),
	},
	{
		key: "review_scope_change_share",
		label: __("Review Scope Change Share (%)"),
		hint: __(
			"In Review, a scope change order adding more than this share to the approved estimate is flagged."
		),
	},
];
const reviewThresholds = ref({ review_rate_tolerance: 0, review_scope_change_share: 0 });
// Until the server's values arrive the fields show "—" and aren't editable, so an early Save can't
// write the placeholder 0s over the real thresholds.
const thresholdsLoaded = ref(false);

onMounted(async () => {
	try {
		const res = await getCoreSettings();
		projectNaming.value = res.project_naming || PROJECT_ID_MODE;
		namingModes.value = res.project_naming_modes || namingModes.value;
		pettyCashAccount.value = res.petty_cash_account || "";
		pettyCashOptions.value = res.petty_cash_options || [];
		expenseBooking.value = res.expense_booking || "";
		expenseBookingModes.value = res.expense_booking_modes || [];
		claimLabel.value = res.client_claim_label || "";
		claimLabels.value = res.client_claim_labels || [];
		multiCompanyEnabled.value = !!res.multi_company_enabled;
		defaultCompany.value = res.default_company || "";
		if (res.review_thresholds) {
			reviewThresholds.value = { ...reviewThresholds.value, ...res.review_thresholds };
			thresholdsLoaded.value = true;
		}
	} catch {
		/* leave defaults; non-admins can't read it */
	}
});

function startEdit() {
	form.value = {
		naming_mode: projectNaming.value,
		petty_cash_account: pettyCashAccount.value,
		expense_booking: expenseBooking.value,
		client_claim_label: claimLabel.value,
		multi_company_enabled: multiCompanyEnabled.value,
		review_thresholds: { ...reviewThresholds.value },
	};
	editing.value = true;
}
function cancelEdit() {
	form.value = {};
	editing.value = false;
}
async function saveEdit() {
	if (!store.isAdmin) return;
	saving.value = true;
	try {
		if (form.value.naming_mode && form.value.naming_mode !== projectNaming.value) {
			await setProjectNaming(form.value.naming_mode);
			projectNaming.value = form.value.naming_mode;
		}
		if (form.value.petty_cash_account !== pettyCashAccount.value) {
			const res = await setPettyCashAccount(form.value.petty_cash_account || "");
			pettyCashAccount.value = res.petty_cash_account || "";
		}
		if (form.value.expense_booking !== expenseBooking.value) {
			await setExpenseBooking(form.value.expense_booking);
			expenseBooking.value = form.value.expense_booking;
		}
		if (form.value.client_claim_label !== claimLabel.value) {
			await setClientClaimLabel(form.value.client_claim_label);
			claimLabel.value = form.value.client_claim_label;
		}
		if (!!form.value.multi_company_enabled !== multiCompanyEnabled.value) {
			const res = await setMultiCompanyEnabled(form.value.multi_company_enabled);
			multiCompanyEnabled.value = !!res.multi_company_enabled;
			// Reflect it live — the topbar switcher and every company-scoped list/picker follow.
			store.multiCompanyEnabled = multiCompanyEnabled.value;
			setCompanyAwareness(multiCompanyEnabled.value);
		}
		const thresholds = form.value.review_thresholds || {};
		if (
			thresholdsLoaded.value &&
			REVIEW_THRESHOLDS.some(
				(t) => thresholdValue(thresholds[t.key]) !== reviewThresholds.value[t.key]
			)
		) {
			const payload = {};
			for (const t of REVIEW_THRESHOLDS) payload[t.key] = thresholdValue(thresholds[t.key]);
			const res = await setReviewThresholds(payload);
			reviewThresholds.value = {
				...reviewThresholds.value,
				...(res.review_thresholds || {}),
			};
		}
		editing.value = false;
	} catch (err) {
		showToast(err.message || __("Failed to save settings"), "error");
	} finally {
		saving.value = false;
	}
}
// An emptied number input gives "" — send 0, which the server reads as the 5% default.
function thresholdValue(v) {
	const n = Number(v);
	return v === "" || v == null || Number.isNaN(n) ? 0 : n;
}
function onPrimary() {
	editing.value ? saveEdit() : startEdit();
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Settings"), to: "/settings" },
	{ label: __("BuildSuite Core Settings") },
];
</script>

<template>
	<DeskPage
		:title="__('BuildSuite Core Settings')"
		:subtitle="__('Org-wide BuildSuite toggles')"
		:breadcrumbs="breadcrumbs"
	>
		<DeskForm>
			<template #action-bar>
				<DeskActionBar
					v-if="store.isAdmin"
					:save-label="editing ? (saving ? __('Saving…') : __('Save')) : __('Edit')"
					:show-cancel="editing"
					:saving="saving"
					:cancel-label="__('Cancel')"
					@save="onPrimary"
					@cancel="cancelEdit"
				/>
				<div
					v-else
					class="px-3 py-2 bg-warning-50 border-b border-warning-100 text-xs text-warning-700"
				>
					{{ __("Read-only. Editing requires Admin or BuildSuite Administrator role.") }}
				</div>
			</template>

			<div class="max-w-3xl mx-auto">
				<DeskSection id="multi-company" :title="__('Multi-company')">
					<DeskField
						:label="__('Enable company awareness')"
						:hint="
							__(
								'Master switch. Off → single-company UX: the topbar company switcher is hidden and lists/pickers are not company-scoped. On → the switcher scopes every list, dropdown, and new-record company default to the selected company.'
							)
						"
					>
						<div v-if="!editing" class="text-sm text-ink-900 py-1">
							{{ multiCompanyEnabled ? __("Enabled") : __("Disabled") }}
						</div>
						<label v-else class="flex items-center gap-2 py-1 text-sm cursor-pointer">
							<input
								type="checkbox"
								v-model="form.multi_company_enabled"
								class="accent-brand-600"
							/>
							<span>{{
								form.multi_company_enabled ? __("Enabled") : __("Disabled")
							}}</span>
						</label>
					</DeskField>
					<DeskField
						:label="__('Default company')"
						:hint="
							__(
								'The company new records use unless you choose another — your system\'s default company. Read-only here while the app runs single-company.'
							)
						"
					>
						<div class="text-sm text-ink-900 py-1">
							{{ store.companyById(defaultCompany)?.name || defaultCompany || "—" }}
						</div>
					</DeskField>
				</DeskSection>

				<!-- "Default project type" went: it said it pre-filled new projects, and nothing ever
				     read it. -->
				<DeskSection id="project-defaults" :title="__('Project defaults')">
					<DeskField
						:label="__('Project naming')"
						:hint="
							__(
								'How a new project\'s record ID is generated. \'Project ID\' uses the entered Project ID as the record name; \'Name Series\' lets the creator pick a naming series on the New Project form.'
							)
						"
					>
						<div v-if="!editing" class="text-sm text-ink-900 py-1">
							{{ __(projectNaming) }}
						</div>
						<DeskSelect v-else v-model="form.naming_mode">
							<option v-for="m in namingModes" :key="m" :value="m">
								{{ __(m) }}
							</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>

				<DeskSection id="accounting" :title="__('Accounting')">
					<DeskField
						:label="__('Book project material cost')"
						:hint="
							__(
								'For new projects. On Consumption: when a material issue records its use. On Purchase Invoice: when the supplier\'s bill is submitted, with no consumption entry; site stock and usage against the BOQ are then not tracked. Existing projects keep their own setting.'
							)
						"
					>
						<div v-if="!editing" class="text-sm text-ink-900 py-1">
							{{ expenseBooking ? __(expenseBooking) : "—" }}
						</div>
						<DeskSelect
							v-else
							v-model="form.expense_booking"
							data-test="expense-booking"
						>
							<option v-for="m in expenseBookingModes" :key="m" :value="m">
								{{ __(m) }}
							</option>
						</DeskSelect>
					</DeskField>
					<DeskField
						:label="__('Petty Cash Account')"
						:hint="
							__(
								'The Cash / Bank ledger that petty cash is disbursed into and expenses are paid from. Defaults to the seeded \'Petty Cash\' account; change it to post to a different float.'
							)
						"
					>
						<div v-if="!editing" class="text-sm text-ink-900 py-1">
							{{ pettyCashAccount || "—" }}
						</div>
						<DeskSelect v-else v-model="form.petty_cash_account">
							<option value="">{{ __("— None —") }}</option>
							<option v-for="a in pettyCashOptions" :key="a.name" :value="a.name">
								{{ a.name }} ({{ a.account_type }})
							</option>
						</DeskSelect>
					</DeskField>
					<DeskField
						:label="__('Claims to the client are called')"
						:hint="
							__(
								'The name on a claim and on its print: RA Bill in India, Payment Application in the US.'
							)
						"
					>
						<div v-if="!editing" class="text-sm text-ink-900 py-1">
							{{ claimLabel ? __(claimLabel) : "—" }}
						</div>
						<DeskSelect
							v-else
							v-model="form.client_claim_label"
							data-test="claim-label"
						>
							<option v-for="l in claimLabels" :key="l" :value="l">
								{{ __(l) }}
							</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>

				<DeskSection id="review-thresholds" :title="__('Review thresholds')">
					<DeskField
						v-for="t in REVIEW_THRESHOLDS"
						:key="t.key"
						:label="t.label"
						:hint="t.hint"
					>
						<div
							v-if="!editing || !thresholdsLoaded"
							class="text-sm text-ink-900 py-1"
							:data-test="`threshold-${t.key}`"
						>
							{{ reviewThresholds[t.key] ? `${reviewThresholds[t.key]}%` : "—" }}
						</div>
						<DeskInput
							v-else
							v-model="form.review_thresholds[t.key]"
							type="number"
							min="0"
							step="any"
							:name="t.key"
							:data-test="`threshold-input-${t.key}`"
							class="max-w-[8rem]"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="app-setup" v-if="store.isAdmin" :title="__('App setup')">
					<DeskField
						:label="__('Set up app data')"
						:hint="
							__(
								'Seeds the BuildSuite roles, personas, workspaces, approval workflows and report tiles for this site (and re-applies the default permission matrix). Run this on a new site whose Persona list or roles are empty — a fresh install seeds master data but not these registries. Safe to re-run: it backfills anything missing.'
							)
						"
					>
						<div class="flex flex-wrap items-center gap-2 py-1">
							<button
								type="button"
								class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 font-medium disabled:opacity-60"
								style="border-radius: 6px"
								:disabled="!!permBusy"
								@click="onSetupAppData"
							>
								{{
									permBusy === "setup"
										? __("Setting up…")
										: __("Set up app data")
								}}
							</button>
						</div>
					</DeskField>
				</DeskSection>

				<DeskSection
					id="role-permissions"
					v-if="store.isAdmin"
					:title="__('Role permissions')"
				>
					<DeskField
						:label="__('Default permission matrix')"
						:hint="
							__(
								'App updates no longer reset permissions, so any changes you make to BuildSuite role permissions in Desk are preserved across upgrades. Export the current permissions to hand back for aligning the defaults, or restore the shipped defaults to discard local changes.'
							)
						"
					>
						<div class="flex flex-wrap items-center gap-2 py-1">
							<button
								type="button"
								class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 font-medium disabled:opacity-60"
								style="border-radius: 6px"
								:disabled="!!permBusy"
								@click="onExportPermissions"
							>
								{{
									permBusy === "export"
										? __("Exporting…")
										: __("Export permissions")
								}}
							</button>
							<button
								type="button"
								class="text-xs px-2.5 py-1.5 border border-danger-300 bg-danger-50 hover:bg-danger-100 text-danger-700 font-medium disabled:opacity-60"
								style="border-radius: 6px"
								:disabled="!!permBusy"
								@click="onRestoreDefaults"
							>
								{{
									permBusy === "restore"
										? __("Restoring…")
										: __("Restore defaults")
								}}
							</button>
						</div>
						<p class="text-[11px] text-warning-700 mt-1.5 flex items-start gap-1">
							<span aria-hidden="true">⚠</span>
							<span>{{
								__(
									"Restoring overwrites every BuildSuite role permission on this site back to the shipped defaults and cannot be undone."
								)
							}}</span>
						</p>
					</DeskField>
				</DeskSection>
			</div>
		</DeskForm>
	</DeskPage>
</template>
