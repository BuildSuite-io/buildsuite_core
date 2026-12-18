<script setup>
// New Work Package — Desk-styled. Accepts `?projectId=` on the route query to
// pre-fill the project (the entry point from Project Detail's Work Packages
// tab). When no projectId is supplied, the first project is selected as a
// default.

import { reactive, ref, computed, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import { useDataStore } from "@/stores";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import DeskPage from "@/components/desk/DeskPage.vue";
import DeskForm from "@/components/desk/DeskForm.vue";
import DeskActionBar from "@/components/desk/DeskActionBar.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { createDataAdapter } from "@/data/adapters";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { fetchProjectBounds } from "@/utils/projectBounds";
import { currencySymbol } from "@/utils/format";

const router = useRouter();
const route = useRoute();
const store = useDataStore();
const { canCreate } = usePermissions();
const adapter = createDataAdapter(store);

const form = reactive({
	projectId: route.query.projectId || "",
	code: "",
	name: "",
	description: "",
	status: "Planned",
	budget: "",
	startDate: new Date().toISOString().slice(0, 10),
	endDate: "",
});
const ext = useExtensionFields("Work Package", form);
ext.defaults();
const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	project: "projectId",
	work_package_name: "name",
	end_date: "endDate",
	start_date: "startDate",
});
const saving = ref(false);

const lockedProject = computed(() => !!route.query.projectId);
// The chosen project, read from the backend for the breadcrumb and subtitle.
const projectResource = ref(null);
watch(
	() => form.projectId,
	(id) => {
		projectResource.value = id
			? adapter.read("Project", id, {
					transform: (rows) =>
						rows.map((r) => ({ id: r?.name, name: r?.project_name || r?.name || "" })),
			  })
			: null;
	},
	{ immediate: true }
);
const parentProject = computed(() => projectResource.value?.doc || null);

function validate() {
	const e = {};
	if (!form.name.trim()) e.name = __("Work package name is required");
	if (!form.projectId) e.projectId = __("Project is required");
	const endErr = endBeforeStartError(form.startDate, form.endDate);
	if (endErr) e.endDate = endErr;
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function save() {
	if (!validate()) return;
	const b = await fetchProjectBounds(form.projectId);
	const boundsErr = outOfParentBoundsError(
		form.startDate,
		form.endDate,
		b.start,
		b.end,
		"project"
	);
	if (boundsErr) {
		setErrors(
			boundsErr.startsWith("Start") ? { startDate: boundsErr } : { endDate: boundsErr }
		);
		showToast(boundsErr, "error");
		return;
	}
	saving.value = true;
	try {
		const payload = {
			project: form.projectId,
			code: form.code.trim(),
			work_package_name: form.name.trim(),
			description: form.description,
			status: form.status,
			budget: Number(form.budget) || 0,
			start_date: form.startDate,
			end_date: form.endDate,
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form);
		const res = await adapter.create("Work Package", payload);
		await ext.afterSave(res, { isNew: true });
		router.push(`/work-packages/${res.name}`);
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to create work package"), "error");
	} finally {
		saving.value = false;
	}
}
function cancel() {
	router.back();
}

const breadcrumbs = computed(() => {
	const out = [
		{ label: __("BuildSuite Core"), to: "/" },
		{ label: __("Work Package"), to: "/work-packages" },
	];
	if (parentProject.value) {
		out.push({ label: parentProject.value.name, to: `/projects/${parentProject.value.id}` });
	}
	out.push({ label: __("New") });
	return out;
});

const subtitle = computed(() =>
	parentProject.value
		? __("Under {0}", [parentProject.value.name])
		: __("Cost / control boundary inside a project")
);
</script>

<template>
	<DeskPage :title="__('New Work Package')" :subtitle="subtitle" :breadcrumbs="breadcrumbs">
		<div
			v-if="!canCreate('workPackage')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to create a work package.") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar
					:save-label="saving ? __('Creating…') : __('Create work package')"
					:saving="saving"
					@save="save"
					@cancel="cancel"
				/>
			</template>

			<div class="max-w-3xl mx-auto">
				<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />
				<DeskSection id="basic-information" :title="__('Basic information')">
					<DeskField
						name="project_id"
						:label="__('Project')"
						required
						:error="errors.projectId"
						:hint="
							lockedProject
								? __('Pre-selected from where you came in — locked.')
								: ''
						"
					>
						<DeskLinkPicker
							v-model="form.projectId"
							doctype="Project"
							:placeholder="__('Select project')"
							label-field="project_name"
							value-field="name"
							:search-fields="['project_name', 'name', 'custom_project_id']"
							order-by="modified desc"
							:page-length="20"
							:disabled="lockedProject"
							:error="errors.projectId"
							@change="clearError('projectId')"
						/>
					</DeskField>
					<DeskField
						name="name"
						:label="__('Work Package name')"
						required
						:error="errors.name"
					>
						<DeskInput
							v-model="form.name"
							:placeholder="__('e.g. Foundation Works')"
						/>
					</DeskField>
					<DeskField
						name="code"
						:label="__('Code')"
						:hint="__('Short identifier — auto-generated if left blank.')"
					>
						<DeskInput v-model="form.code" :placeholder="__('e.g. WP-FND')" />
					</DeskField>
					<DeskField name="description" :label="__('Description')">
						<DeskTextarea
							v-model="form.description"
							:rows="3"
							:placeholder="__('What this work package covers.')"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="schedule-cost" :title="__('Schedule & cost')">
					<DeskField name="start_date" :label="__('Start date')">
						<DeskInput v-model="form.startDate" type="date" />
					</DeskField>
					<DeskField
						name="end_date"
						:label="__('Expected end date')"
						:error="errors.endDate"
					>
						<DeskInput v-model="form.endDate" type="date" />
					</DeskField>
					<DeskField name="budget" :label="`${__('Budget')} (${currencySymbol()})`">
						<DeskInput v-model="form.budget" type="number" placeholder="0" />
					</DeskField>
					<DeskField name="status" :label="__('Status')">
						<DeskSelect v-model="form.status">
							<option value="Planned">{{ __("Planned") }}</option>
							<option value="In Progress">{{ __("In Progress") }}</option>
							<option value="On Hold">{{ __("On Hold") }}</option>
							<option value="Completed">{{ __("Completed") }}</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>
				<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
			</div>
		</DeskForm>
	</DeskPage>
</template>
