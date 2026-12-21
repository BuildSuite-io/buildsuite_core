<script setup>
// New Task — Desk-styled (CLAUDE.md §12.4). Project→WorkPackage cascade is preserved
// exactly: the watch on form.projectId clears the workPackageId when the new project
// doesn't include the previously-selected WP. Validate / save behavior unchanged.

import { reactive, ref, computed, watch, nextTick } from "vue";
import { useRouter, useRoute } from "vue-router";
// Custom Fields, controls and save hooks an installed app adds to this form (sdk/useExtensionFields).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import { useExtensionFields } from "@/sdk/useExtensionFields";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";
import { useFormErrors } from "@/composables/useFormErrors";
import { usePermissions } from "@/composables/usePermissions";
import { useTaskTypes } from "@/composables/useTaskTypes";
import { createDataAdapter } from "@/data/adapters";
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
import ProgressMeasureFields from "@/components/task/ProgressMeasureFields.vue";
import { measureDraftOf, measureFields, measureDraftErrors } from "@/utils/progressMeasure";

const router = useRouter();
const route = useRoute();
const { canCreate } = usePermissions();
const { taskTypes } = useTaskTypes();
const adapter = createDataAdapter();

const form = reactive({
	projectId: route.query.projectId || "",
	workPackageId: route.query.workPackageId || "",
	taskType: "Activity",
	name: "",
	description: "",
	status: "Yet To Start",
	priority: "Medium",
	assignee: "",
	startDate: new Date().toISOString().slice(0, 10),
	endDate: "",
	estimatedHours: 0,
});
const ext = useExtensionFields("Task", form);
ext.defaults();
const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	subject: "name",
	project: "projectId",
	exp_start_date: "startDate",
	exp_end_date: "endDate",
	work_package: "workPackageId",
	owner: "assignee",
});
const saving = ref(false);
// How the new task's progress is measured: a percentage, or a unit and total (Activity only).
const measureDraft = ref(measureDraftOf(null));

const lockedProject = computed(() => !!route.query.projectId);
const lockedWP = computed(() => !!route.query.workPackageId);

watch(
	() => form.projectId,
	(newVal, oldVal) => {
		if (lockedWP.value) return;
		if (newVal !== oldVal) form.workPackageId = "";
	}
);

function validate() {
	const e = {};
	if (!form.name) e.name = __("Task name is required");
	if (!form.projectId) e.projectId = __("Project is required");
	const endErr = endBeforeStartError(form.startDate, form.endDate);
	if (endErr) e.endDate = endErr;
	if (form.taskType === "Activity") Object.assign(e, measureDraftErrors(measureDraft.value));
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function save() {
	// Guard against a rapid double-click creating duplicate tasks. Set `saving` BEFORE the first
	// await (the project-bounds fetch), so a second click sees it and returns rather than slipping
	// through the async gap and creating a second Task.
	if (saving.value) return;
	if (!validate()) return;
	saving.value = true;
	try {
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
			return;
		}
		const payload = {
			subject: form.name,
			project: form.projectId,
			work_package: form.workPackageId || null,
			type: form.taskType || "Activity",
			description: form.description,
			task_status: form.status,
			priority: form.priority,
			exp_start_date: form.taskType === "Milestone" ? form.endDate : form.startDate,
			exp_end_date: form.endDate,
			expected_time: Number(form.estimatedHours) || 0,
			owner: form.assignee, // Map to owner for the adapter/Frappe consistency
			...(form.taskType === "Activity" ? measureFields(measureDraft.value) : {}),
			...ext.payload(), // an installed app's Custom Fields
		};
		await ext.beforeSave(payload, form);
		const res = await adapter.create("Task", payload);
		await ext.afterSave(res, { isNew: true });

		const createdTaskId =
			res?.name ||
			res?.id ||
			res?.message?.name ||
			res?.message?.id ||
			res?.data?.name ||
			res?.data?.id ||
			"";

		if (!createdTaskId) {
			showToast(__("Task created, but could not resolve its ID for navigation"), "error");
			await router.push("/tasks");
			return;
		}

		await router.push(`/tasks/${createdTaskId}`);
		await nextTick();
		showToast(__("Task created"));
	} catch (err) {
		showToast(applyServerErrors(err) ?? __("Failed to create task"), "error");
	} finally {
		saving.value = false;
	}
}
function cancel() {
	router.back();
}

const breadcrumbs = [
	{ label: __("BuildSuite Core"), to: "/" },
	{ label: __("Task"), to: "/tasks" },
	{ label: __("New") },
];
</script>

<template>
	<DeskPage
		:title="__('New Task')"
		:subtitle="__('Create a task and assign it to a project or work package')"
		:breadcrumbs="breadcrumbs"
	>
		<div
			v-if="!canCreate('task')"
			class="px-3 py-2 bg-warning-50 border border-warning-100 text-xs text-warning-700 dark:bg-ink-800 dark:border-ink-700"
			style="border-radius: 6px"
		>
			{{ __("You don't have permission to create a task.") }}
		</div>
		<DeskForm v-else>
			<template #action-bar>
				<DeskActionBar :save-label="__('Create task')" @save="save" @cancel="cancel" />
			</template>

			<!-- Narrow centered column so the form doesn't feel sprawling. Save bar
           above stays full-width (matches Frappe Desk's form layout). -->
			<div class="max-w-3xl mx-auto">
				<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />
				<DeskSection id="task-details" :title="__('Task details')" :cols="1">
					<DeskField name="name" :label="__('Task name')" required :error="errors.name">
						<DeskInput
							v-model="form.name"
							data-test="field-task-name"
							:placeholder="__('e.g. Block A — Level 6 column casting')"
						/>
					</DeskField>
					<DeskField
						name="task_type"
						:label="__('Task Type')"
						:hint="__('Drives workflow + Gantt rendering. Milestone = zero-duration.')"
					>
						<DeskSelect v-model="form.taskType">
							<option v-for="tt in taskTypes" :key="tt" :value="tt">
								{{ __(tt) }}
							</option>
						</DeskSelect>
					</DeskField>
					<DeskField name="description" :label="__('Description')">
						<DeskTextarea
							v-model="form.description"
							:rows="3"
							:placeholder="__('Details about the task, location, scope…')"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="hierarchy" :title="__('Hierarchy')">
					<DeskField
						name="project_id"
						:label="__('Project')"
						required
						:error="errors.projectId"
						:hint="lockedProject ? __('Pre-selected — locked.') : ''"
					>
						<DeskLinkPicker
							v-model="form.projectId"
							data-test="pick-project"
							doctype="Project"
							label-field="project_name"
							value-field="name"
							:search-fields="['project_name', 'custom_project_id', 'name']"
							:page-length="20"
							:placeholder="__('— Select project —')"
							:disabled="lockedProject"
							:error="errors.projectId"
							@change="clearError('projectId')"
						/>
					</DeskField>
					<DeskField
						name="work_package_id"
						:label="__('Work Package')"
						:hint="
							lockedWP
								? __('Pre-selected — locked.')
								: __('Optional · direct project tasks leave blank')
						"
					>
						<DeskLinkPicker
							v-model="form.workPackageId"
							data-test="pick-wp"
							doctype="Work Package"
							label-field="work_package_name"
							value-field="name"
							:search-fields="['work_package_name', 'code', 'name']"
							:filters="
								lockedWP
									? []
									: form.projectId
									? [['project', '=', form.projectId]]
									: []
							"
							:page-length="20"
							:placeholder="__('— None · Direct project task —')"
							:disabled="lockedWP"
							:error="errors.workPackageId"
							@change="clearError('workPackageId')"
						/>
					</DeskField>
				</DeskSection>

				<DeskSection id="schedule" :title="__('Schedule')" :cols="3">
					<!-- A Milestone is a point in time: only a Due date, no start (the due
					     date is the end date behind the scenes, used for delay). -->
					<DeskField
						name="start_date"
						v-if="form.taskType !== 'Milestone'"
						:label="__('Start date')"
						:error="errors.startDate"
					>
						<DeskInput v-model="form.startDate" type="date" />
					</DeskField>
					<DeskField name="end_date" :label="__('Due date')" :error="errors.endDate">
						<DeskInput v-model="form.endDate" type="date" />
					</DeskField>
					<DeskField name="estimated_hours" :label="__('Estimated hours')">
						<DeskInput v-model="form.estimatedHours" type="number" />
					</DeskField>
				</DeskSection>

				<!-- How progress is measured on this task. -->
				<DeskSection
					v-if="form.taskType === 'Activity'"
					id="progress-measure"
					:title="__('Progress measure')"
					:cols="3"
				>
					<ProgressMeasureFields v-model="measureDraft" :errors="errors" />
				</DeskSection>

				<DeskSection id="assignment" :title="__('Assignment')" :cols="3">
					<DeskField name="assignee" :label="__('Assignee')">
						<DeskLinkPicker
							v-model="form.assignee"
							doctype="User"
							label-field="full_name"
							value-field="name"
							:search-fields="['full_name', 'name', 'email']"
							:page-length="20"
							:placeholder="__('— Select assignee —')"
						/>
					</DeskField>
					<DeskField name="status" :label="__('Status')">
						<DeskSelect v-model="form.status">
							<option value="Yet To Start">{{ __("Yet To Start") }}</option>
							<option value="In Progress">{{ __("In Progress") }}</option>
							<option value="In Delay">{{ __("In Delay") }}</option>
							<option value="Completed">{{ __("Completed") }}</option>
							<option value="Blocked">{{ __("Blocked") }}</option>
						</DeskSelect>
					</DeskField>
					<DeskField name="priority" :label="__('Priority')">
						<DeskSelect v-model="form.priority">
							<option value="Low">{{ __("Low") }}</option>
							<option value="Medium">{{ __("Medium") }}</option>
							<option value="High">{{ __("High") }}</option>
							<option value="Urgent">{{ __("Urgent") }}</option>
						</DeskSelect>
					</DeskField>
				</DeskSection>
				<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
			</div>
		</DeskForm>
	</DeskPage>
</template>
