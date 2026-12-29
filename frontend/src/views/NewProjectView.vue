<script setup>
// New Project — Desk-styled (CLAUDE.md §12.4). Creates the Project through the data
// adapter; parentId is pre-filled from the route query for the "+ Add Subproject"
// entry point.

import { reactive, ref, computed, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { showToast } from "@/utils/appToast";
import { __, flowArrow } from "@/utils/translate";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import { createDataAdapter } from "@/data/adapters";
import { getProjectNaming } from "@/data/coreSettingsApi";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import CustomerCreateModal from "@/components/CustomerCreateModal.vue";
import { currencySymbol } from "@/utils/format";
import { billingMethod, billingMethods } from "@/utils/projectBilling";

const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();
const adapter = createDataAdapter();

// Inline customer create from the Client picker. customerPickerKey is bumped on
// create so the DeskLinkPicker re-instantiates and can resolve the new value.
const customerModalOpen = ref(false);
const customerPickerKey = ref(0);
function onCustomerCreated(name) {
	form.client = name;
	clearError("client");
	customerPickerKey.value++;
}

function firstResourceRow(resource) {
	if (resource?.doc) return resource.doc;
	const raw = resource?.data;
	if (Array.isArray(raw)) return raw[0] || null;
	if (Array.isArray(raw?.value)) return raw.value[0] || null;
	if (raw && typeof raw === "object" && "value" in raw) return raw.value || null;
	return raw || null;
}

// §14 — Company is always shown on this form. For a top-level project it defaults
// to the site's default company and stays editable; for a subproject it inherits
// the parent's company and is shown read-only (locked). The parent is fetched from
// the backend for the breadcrumb / subtitle / subproject template note + the
// inherited company (the local Pinia store is empty in remote mode).
const parentId = route.query.parentId || null;
const parentResource = parentId
	? adapter.read("Project", parentId, {
			nameField: "name",
			fields: ["name", "project_name", "company"],
			cache: `buildsuite-new-project-parent:${parentId}`,
			transform: (rows) =>
				rows.map((r) => ({
					id: r?.name,
					name: r?.project_name || r?.name || "",
					company: r?.company || "",
				})),
		})
	: null;
const fetchedParent = computed(() => firstResourceRow(parentResource));

const form = reactive({
	code: "",
	name: "",
	client: "",
	company: "",
	status: "New",
	priority: "Medium",
	type: "",
	// Native ERPNext Project Type (Internal / External) — distinct from Category.
	projectType: "",
	// Naming series (only used/sent when the org's naming mode is "Name Series").
	namingSeries: "",
	startDate: new Date().toISOString().slice(0, 10),
	endDate: "",
	budget: "",
	// Blank: chosen later on the Billing tab.
	billingMethod: "",
	// When material cost is booked; the site's default until changed. A subproject follows its parent.
	expenseBooking: "",
	pm: "",
	location: "",
	description: "",
	parentId: route.query.parentId || null,
	// Sub-project capability is opt-in: off by default so a new project is a leaf
	// unless the user deliberately allows children (is_group = 1).
	allowSubprojects: false,
	// Template import toggles — kept consistent with each other: all default ON for
	// top-level projects and OFF for subprojects (the parent owns the breakdown).
	seedDefaultStages: !route.query.parentId,
	seedDefaultTasks: !route.query.parentId,
	seedDefaultWorkPackages: !route.query.parentId,
});
const ext = useExtensionFields("Project", form);
ext.defaults();
const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	project_name: "name",
	custom_project_id: "code",
	customer: "client",
	company: "company",
	project_category: "type",
	expected_end_date: "endDate",
	expected_start_date: "startDate",
	project_manager: "pm",
});
const saving = ref(false);

// §14 — Company is chosen once, on create. Default to the site's default company.
// Subprojects inherit the parent's company, so the field is hidden for them and
// the value isn't sent. Company is locked after create. Uses a BuildSuite helper
// rather than get_value on the Global Defaults Single (which 403s for non-admins).
// Project naming mode (from BuildSuite Core Settings). When it's "Name Series", the
// New Project form shows a naming-series select (default series pre-selected) and the
// project's record ID comes from that series instead of the entered Project ID.
const namingMode = ref("Project ID");
const seriesOptions = ref([]);
const expenseBookingModes = ref([]);
async function loadProjectNaming() {
	try {
		const res = await getProjectNaming();
		namingMode.value = res.project_naming || "Project ID";
		seriesOptions.value = res.series_options || [];
		expenseBookingModes.value = res.expense_booking_modes || [];
		form.expenseBooking = form.expenseBooking || res.expense_booking || "";
		if (namingMode.value === "Name Series") {
			form.namingSeries = res.default_series || seriesOptions.value[0] || "";
		}
	} catch {
		/* default to Project ID mode */
	}
}
loadProjectNaming();

async function loadDefaultCompany() {
	if (route.query.parentId) {
		// Subproject — inherit the parent's company (shown read-only). Prefill as
		// soon as the parent resolves from the backend.
		watch(
			fetchedParent,
			(p) => {
				if (p?.company) form.company = p.company;
			},
			{ immediate: true },
		);
		return;
	}
	try {
		const res = await fetch("/api/method/buildsuite_core.api.company.get_default_company", {
			credentials: "include",
			headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
		});
		const data = await res.json();
		form.company = data?.message || "";
	} catch (err) {
		console.warn("[NewProjectView] Failed to load default company", err);
	}
}
loadDefaultCompany();

const parentProject = computed(() => fetchedParent.value);

// The "Allow subprojects" toggle only controls is_group on a top-level project —
// it no longer touches parentId (subprojects come solely from the ?parentId=
// route) nor template seeding (the user controls that via the preview checkbox).

// Template preview — fetches the matching BuildSuite Project Template for the
// selected Project Type. Since Stage Plan Template is autonamed by stage_name,
// each stage_plans row's `stage_plan` field value IS the stage name.
const templateLoading = ref(false);
// Summary from the backend: { exists, stage_names, stage_count, task_count }.
// task_count is the TOTAL — project-level tasks PLUS tasks nested in every
// stage plan — which is exactly what "Import default tasks" seeds.
const templateSummary = ref(null);

const templateStageNames = computed(() => templateSummary.value?.stage_names || []);
const templateTaskCount = computed(() => templateSummary.value?.task_count || 0);
const templateWorkPackageCount = computed(() => templateSummary.value?.work_package_count || 0);

async function loadTemplateForCategory(category) {
	templateSummary.value = null;
	if (!category) return;
	templateLoading.value = true;
	try {
		const res = await fetch(
			"/api/method/buildsuite_core.utils.project.get_project_template_summary?" +
				new URLSearchParams({ project_category: category }),
			{
				credentials: "include",
				headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
			},
		);
		const data = await res.json();
		const summary = data?.message || null;
		templateSummary.value = summary && summary.exists ? summary : null;
	} catch (err) {
		console.warn(
			"[NewProjectView] Failed to load template summary for category",
			category,
			err,
		);
	} finally {
		templateLoading.value = false;
	}
}

watch(
	() => form.type,
	(category) => loadTemplateForCategory(category),
);

function validate() {
	const e = {};
	if (!form.name) e.name = __("Project name is required");
	// Project ID is optional — when blank, the record ID comes from the naming series.
	const endErr = endBeforeStartError(form.startDate, form.endDate);
	if (endErr) e.endDate = endErr;
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function save() {
	if (!validate()) return;
	if (form.parentId) {
		const b = await fetchProjectBounds(form.parentId);
		const boundsErr = outOfParentBoundsError(
			form.startDate,
			form.endDate,
			b.start,
			b.end,
			"parent project",
		);
		if (boundsErr) {
			setErrors(
				boundsErr.startsWith("Start") ? { startDate: boundsErr } : { endDate: boundsErr },
			);
			return;
		}
	}
	saving.value = true;
	try {
		const payload = {
			project_name: form.name,
			custom_project_id: form.code,
			// parent_project only ever comes from the ?parentId= route (the "+ Add
			// Subproject" entry on a parent). A subproject is always a leaf (is_group=0);
			// a top-level project is a group iff "Allow subprojects" is on.
			parent_project: form.parentId || null,
			is_group: form.parentId ? 0 : form.allowSubprojects ? 1 : 0,
			project_status: form.status,
			priority: form.priority,
			location: form.location || null,
			// Company is chosen on the form for top-level projects; subprojects omit it
			// and inherit the parent's company server-side (enforce_company_rules).
			company: form.parentId ? null : form.company || null,
			expected_start_date: form.startDate,
			expected_end_date: form.endDate,
			customer: form.client,
			project_category: form.type,
			project_type: form.projectType || null,
			// Only meaningful in Name Series mode; the backend autoname uses it.
			naming_series: namingMode.value === "Name Series" ? form.namingSeries || null : null,
			estimated_costing: Number(form.budget),
			custom_billing_method: form.billingMethod || null,
			custom_expense_booking: form.parentId ? null : form.expenseBooking || null,
			project_manager: form.pm || null,
			notes: form.description,
			custom_seed_default_stages: form.seedDefaultStages ? 1 : 0,
			custom_seed_default_tasks: form.seedDefaultTasks ? 1 : 0,
			custom_seed_default_work_packages: form.seedDefaultWorkPackages ? 1 : 0,
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form);
		const res = await adapter.create("Project", payload);
		await ext.afterSave(res, { isNew: true });
		showToast(__("Project created"));
		router.push(`/projects/${res.name}`);
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to create project"), "error");
	} finally {
		saving.value = false;
	}
}
function cancel() {
	router.back();
}

const subtitle = computed(() =>
	parentProject.value
		? __("Subproject under {0}", [parentProject.value.name])
		: __("Top-level project"),
);

const breadcrumbs = computed(() => {
	const out = [
		{ label: "BuildSuite Core", to: "/" },
		{ label: __("Project"), to: "/projects" },
	];
	if (parentProject.value)
		out.push({ label: parentProject.value.name, to: `/projects/${parentProject.value.id}` });
	out.push({ label: __("New") });
	return out;
});
</script>

<template>
	<DeskPage :title="__('New Project')" :subtitle="subtitle" :breadcrumbs="breadcrumbs">
		<div
			v-if="!canCreate('project')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to create a project.") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="saving ? __('Creating…') : __('Create project')"
					:saving="saving"
					@save="save"
					@cancel="cancel"
				/>
			</template>

			<!-- Narrow centered column so the form doesn't feel sprawling. Save bar
           above stays full-width (matches Frappe Desk's form layout). Same
           pattern as NewTaskView and NewTaskProgressEntryView. -->
			<div class="max-w-3xl mx-auto">
				<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />
				<DeskSection id="basic-information" :title="__('Basic information')">
					<DeskField
						name="name"
						:label="__('Project name')"
						required
						:error="errors.name"
					>
						<DeskInput
							v-model="form.name"
							data-test="field-name"
							:placeholder="__('e.g. Bangalore Tech Park Phase 2')"
						/>
					</DeskField>
					<DeskField
						name="code"
						:label="__('Project ID')"
						:error="errors.code"
						:hint="
							__(
								'Optional. If given, it becomes the project\'s record ID; otherwise the naming series is used.',
							)
						"
					>
						<DeskInput
							v-model="form.code"
							data-test="field-code"
							:placeholder="__('e.g. BTP-P2 (optional)')"
						/>
					</DeskField>
					<!-- Shown only when the org's project naming mode is "Name Series":
					     the record ID is generated from the chosen series. -->
					<DeskField
						name="naming_series"
						v-if="namingMode === 'Name Series'"
						:label="__('Name series')"
						:hint="__('The naming series used to generate this project\'s record ID.')"
					>
						<DeskSelect v-model="form.namingSeries">
							<option v-for="s in seriesOptions" :key="s" :value="s">{{ s }}</option>
						</DeskSelect>
					</DeskField>
					<!-- Session 40: Client is now a Link field onto the Customer master
             (ERPNext-native Customer DocType). The stored value is the
             customer's `name` so existing project records (whose client was
             plain text) still resolve. -->
					<DeskField
						name="client"
						:label="__('Client')"
						:error="errors.client"
						:hint="errors.client ? '' : __('Pick a customer, or create one inline.')"
					>
						<div class="flex items-center gap-2">
							<div class="flex-1 min-w-0">
								<DeskLinkPicker
									:key="customerPickerKey"
									v-model="form.client"
									data-test="pick-customer"
									doctype="Customer"
									:placeholder="__('Select customer')"
									label-field="customer_name"
									value-field="name"
									:search-fields="['customer_name', 'name']"
									order-by="modified desc"
									:page-length="20"
									:error="errors.client"
									@change="clearError('client')"
								/>
							</div>
							<button
								v-if="canCreate('customer')"
								type="button"
								class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 whitespace-nowrap"
								style="border-radius: 6px"
								@click="customerModalOpen = true"
							>
								{{ __("+ New") }}
							</button>
						</div>
					</DeskField>
					<DeskField
						name="project_type"
						:label="__('Project type')"
						:hint="__('Internal or External (ERPNext).')"
					>
						<DeskLinkPicker
							v-model="form.projectType"
							data-test="pick-project-type"
							doctype="Project Type"
							:placeholder="__('Select project type')"
							label-field="name"
							value-field="name"
							:search-fields="['name']"
							:page-length="20"
						/>
					</DeskField>
					<DeskField name="type" :label="__('Project category')" :error="errors.type">
						<DeskLinkPicker
							v-model="form.type"
							data-test="pick-project-category"
							doctype="Project Category"
							:placeholder="__('Select project category')"
							label-field="name"
							value-field="name"
							:search-fields="['category_name', 'name']"
							order-by="sort_order asc"
							:page-length="20"
							:error="errors.type"
							@change="clearError('type')"
						/>
						<!-- Template preview: fetched from BuildSuite Project Template where
               project_type matches the selected type. Reacts as type changes. -->
						<div
							v-if="templateLoading"
							class="mt-1.5 px-2 py-1.5 bg-ink-50 border border-ink-200 text-[11px] text-ink-500 italic"
							style="border-radius: 6px"
						>
							{{ __("Loading template…") }}
						</div>
						<div
							v-else-if="templateSummary"
							class="mt-1.5 px-2 py-1.5 bg-ink-50 border border-ink-200 text-[11px] text-ink-700 space-y-1.5"
							style="border-radius: 6px"
						>
							<div class="flex items-center justify-between gap-2 flex-wrap">
								<div>
									{{ __("Template seeds") }}
									<span class="font-medium text-ink-900"
										>{{ templateStageNames.length }}
										{{ __("default stages") }}</span
									>:
									<span class="text-ink-600">{{
										templateStageNames.join(` ${flowArrow()} `)
									}}</span>
								</div>
								<label
									class="inline-flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
								>
									<input
										type="checkbox"
										v-model="form.seedDefaultStages"
										class="accent-brand-600"
									/>
									<span class="text-ink-700">{{
										__("Seed default stages")
									}}</span>
								</label>
							</div>
							<div
								v-if="templateWorkPackageCount > 0"
								class="flex items-center justify-between gap-2 flex-wrap pt-1.5 border-t border-ink-100"
							>
								<div>
									<span class="font-medium text-ink-900"
										>{{ templateWorkPackageCount }}
										{{ __("work packages") }}</span
									>
									{{ __("from this template can be imported.") }}
								</div>
								<label
									class="inline-flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
								>
									<input
										type="checkbox"
										v-model="form.seedDefaultWorkPackages"
										class="accent-brand-600"
									/>
									<span class="text-ink-700">{{
										__("Import work packages")
									}}</span>
								</label>
							</div>
							<div
								v-if="templateTaskCount > 0"
								class="flex items-center justify-between gap-2 flex-wrap pt-1.5 border-t border-ink-100"
							>
								<div>
									<span class="font-medium text-ink-900"
										>{{ templateTaskCount }} {{ __("tasks") }}</span
									>
									{{ __("from this template can also be imported.") }}
								</div>
								<label
									class="inline-flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
								>
									<input
										type="checkbox"
										v-model="form.seedDefaultTasks"
										class="accent-brand-600"
									/>
									<span class="text-ink-700">{{
										__("Import default tasks")
									}}</span>
								</label>
							</div>
						</div>
						<div
							v-else-if="form.type"
							class="mt-1.5 px-2 py-1.5 bg-ink-50 border border-ink-200 text-[11px] text-ink-500 italic"
							style="border-radius: 6px"
						>
							{{ __("No template configured for") }}
							<span class="font-medium text-ink-700">{{ form.type }}</span
							>. {{ __("You'll plan stages manually after create.") }}
						</div>
					</DeskField>
					<!-- §14 — Company is always shown. Top-level: defaults to the site's
             default company (Global Defaults) and stays editable. Subproject:
             inherits the parent's company, shown read-only. Locked after create. -->
					<DeskField
						name="company"
						:label="__('Company')"
						:error="errors.company"
						:hint="
							parentProject
								? __('Inherited from the parent project — locked.')
								: errors.company
									? ''
									: __(
											'Defaults to your default company. This is locked after the project is created.',
										)
						"
					>
						<DeskLinkPicker
							v-model="form.company"
							data-test="pick-company"
							doctype="Company"
							:placeholder="__('Select company')"
							label-field="company_name"
							value-field="name"
							:search-fields="['company_name', 'abbr', 'name']"
							order-by="company_name asc"
							:page-length="20"
							:disabled="!!parentProject"
							:error="errors.company"
							@change="clearError('company')"
						/>
					</DeskField>
					<DeskField name="location" :label="__('Location')">
						<DeskInput v-model="form.location" :placeholder="__('Site address')" />
					</DeskField>
					<DeskField name="description" :label="__('Description')">
						<DeskTextarea
							v-model="form.description"
							:rows="3"
							:placeholder="__('Brief description of project scope')"
						/>
					</DeskField>
					<DeskField
						name="allow_subprojects"
						v-if="!route.query.parentId"
						:label="__('Subprojects')"
						:hint="
							__(
								'Turn on to break this project into subprojects (e.g. Block A / Block B / Tower 1).',
							)
						"
					>
						<label class="inline-flex items-center gap-2 cursor-pointer select-none">
							<input
								type="checkbox"
								v-model="form.allowSubprojects"
								class="accent-brand-600"
							/>
							<span class="text-sm text-ink-700">{{
								__("Allow subprojects under this project")
							}}</span>
						</label>
					</DeskField>
				</DeskSection>

				<DeskSection id="schedule-cost" :title="__('Schedule & cost')">
					<DeskField
						name="start_date"
						:label="__('Start date')"
						:error="errors.startDate"
					>
						<DeskInput v-model="form.startDate" type="date" />
					</DeskField>
					<DeskField
						name="end_date"
						:label="__('Expected end date')"
						:error="errors.endDate"
					>
						<DeskInput v-model="form.endDate" type="date" />
					</DeskField>
					<DeskField
						name="budget"
						:label="`${__('Project budget')} (${currencySymbol()})`"
					>
						<DeskInput v-model="form.budget" type="number" placeholder="0" />
					</DeskField>
					<DeskField name="priority" :label="__('Priority')">
						<DeskSelect v-model="form.priority">
							<option value="Low">{{ __("Low") }}</option>
							<option value="Medium">{{ __("Medium") }}</option>
							<option value="High">{{ __("High") }}</option>
						</DeskSelect>
					</DeskField>
					<DeskField
						name="billing_method"
						:label="__('How it is billed')"
						:hint="
							billingMethod(form.billingMethod)?.sub ||
							__('Can be chosen later on the Billing tab.')
						"
					>
						<DeskSelect v-model="form.billingMethod">
							<option value="">{{ __("Decide later") }}</option>
							<option v-for="m in billingMethods()" :key="m.key" :value="m.key">
								{{ m.label }}
							</option>
						</DeskSelect>
					</DeskField>
					<DeskField
						v-if="!form.parentId && expenseBookingModes.length"
						name="expense_booking"
						:label="__('Book material cost')"
						:hint="
							form.expenseBooking === 'On Purchase Invoice'
								? __(
										'When the supplier\'s bill is submitted. No consumption is recorded. Fixed once material moves.'
								  )
								: __(
										'When a material issue records its use. Fixed once material moves.'
								  )
						"
					>
						<DeskSelect v-model="form.expenseBooking">
							<option v-for="m in expenseBookingModes" :key="m" :value="m">
								{{ __(m) }}
							</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>

				<DeskSection id="team-status" :title="__('Team & status')">
					<DeskField name="pm" :label="__('Project Manager')" :error="errors.pm">
						<DeskLinkPicker
							v-model="form.pm"
							doctype="User"
							:placeholder="__('Select project manager')"
							label-field="full_name"
							value-field="name"
							:search-fields="['full_name', 'name', 'email']"
							:filters="[['enabled', '=', 1]]"
							order-by="full_name asc"
							:page-length="20"
							:error="errors.pm"
							@change="clearError('pm')"
						/>
					</DeskField>
					<DeskField name="status" :label="__('Initial status')">
						<DeskSelect v-model="form.status">
							<option value="New">{{ __("New") }}</option>
							<option value="Ongoing">{{ __("Ongoing") }}</option>
							<option value="Delayed">{{ __("Delayed") }}</option>
							<option value="Completed">{{ __("Completed") }}</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>

				<!-- Hierarchy section removed (Session 38). New projects created from the
           main Projects list are always top-level. Subprojects are created via
           the "+ Add Subproject" entry inside Project Detail, which passes
           ?parentId= on the route — form.parentId picks that up from the route
           query during init and the subproject path still works. -->
				<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
			</div>
		</DeskForm>

		<CustomerCreateModal
			:open="customerModalOpen"
			@close="customerModalOpen = false"
			@created="onCustomerCreated"
		/>
	</DeskPage>
</template>
