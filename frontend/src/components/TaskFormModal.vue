<script setup>
// Reusable "+ Add Task" modal. Opens with v-model:open and a pre-filled
// project (+ optional work package). On save creates the Task and emits
// `created` with the new record so the parent can react (refresh list,
// route, etc). Pure presentational — no routing.

import { reactive, ref, computed, watch } from "vue";
import { showToast } from "@/utils/appToast";
import { endBeforeStartError, outOfParentBoundsError } from "@/utils/dateBounds";
import { useFormErrors } from "@/composables/useFormErrors";
import { useTaskTypes } from "@/composables/useTaskTypes";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import ProgressMeasureFields from "@/components/task/ProgressMeasureFields.vue";
import { measureDraftOf, measureFields, measureDraftErrors } from "@/utils/progressMeasure";
import { createDataAdapter } from "@/data/adapters";
import { setTaskAssignee } from "@/data/taskAssignmentApi";
import { __ } from "@/utils/translate";

const props = defineProps({
	open: { type: Boolean, default: false },
	projectId: { type: String, default: "" },
	workPackageId: { type: String, default: "" },
});
const emit = defineEmits(["update:open", "created"]);
const adapter = createDataAdapter();
const saving = ref(false);

const { taskTypes } = useTaskTypes();
// How the new task's progress is measured: a percentage, or a unit and total (Activity only).
const measureDraft = ref(measureDraftOf(null));
const { errors, applyServerErrors, setErrors, clearError } = useFormErrors({
	subject: "name",
	project: "projectId",
	exp_end_date: "endDate",
});

const projectsResource = adapter.list("Project", {
	fields: [
		"name",
		"project_name",
		"project_category",
		"expected_start_date",
		"expected_end_date",
	],
	orderBy: "modified desc",
	pageLength: 200,
});
const wpsResource = adapter.list("Work Package", {
	fields: ["name", "work_package_name", "project"],
	orderBy: "modified desc",
	pageLength: 500,
});

const form = reactive({
	projectId: "",
	workPackageId: null,
	task_type: "Activity",
	name: "",
	description: "",
	status: "Yet To Start",
	priority: "Medium",
	assignee: "",
	startDate: new Date().toISOString().slice(0, 10),
	endDate: "",
});

// Reset the form whenever the modal opens. Pre-fill from props.
watch(
	() => props.open,
	(isOpen) => {
		if (!isOpen) return;
		form.projectId = props.projectId || projectsResource.data[0]?.name || "";
		form.workPackageId = props.workPackageId || null;
		form.task_type = "Activity";
		form.name = "";
		form.description = "";
		form.status = "Yet To Start";
		form.priority = "Medium";
		form.assignee = "";
		form.startDate = new Date().toISOString().slice(0, 10);
		form.endDate = "";
		measureDraft.value = measureDraftOf(null);
		setErrors({});
	}
);

const selectedProject = computed(() =>
	projectsResource.data.find((p) => p.name === form.projectId)
);
const selectedWP = computed(() => wpsResource.data.find((wp) => wp.name === form.workPackageId));
const availableWPs = computed(() =>
	wpsResource.data.filter((wp) => wp.project === form.projectId)
);
// Project is locked when the parent supplied it. WP is locked when both
// project + WP are supplied (work-package-scoped entry). When the parent
// supplies only the project (Tasks tab on Project Detail), WP is still
// editable.
const projectLocked = computed(() => !!props.projectId);
const wpLocked = computed(() => !!props.workPackageId);

watch(
	() => form.projectId,
	() => {
		if (
			!wpLocked.value &&
			form.workPackageId &&
			!availableWPs.value.find((wp) => wp.name === form.workPackageId)
		) {
			form.workPackageId = null;
		}
	}
);

function close() {
	emit("update:open", false);
}

function validate() {
	const e = {};
	if (!form.name.trim()) e.name = "Task name is required";
	if (!form.projectId) e.projectId = "Project is required";
	const endErr = endBeforeStartError(form.startDate, form.endDate);
	if (endErr) e.endDate = endErr;
	const boundsErr = outOfParentBoundsError(
		form.startDate,
		form.endDate,
		selectedProject.value?.expected_start_date,
		selectedProject.value?.expected_end_date,
		"project"
	);
	if (boundsErr) {
		if (boundsErr.startsWith("Start")) e.startDate = boundsErr;
		else e.endDate = boundsErr;
	}
	if (form.task_type === "Activity") Object.assign(e, measureDraftErrors(measureDraft.value));
	setErrors(e);
	return Object.keys(e).length === 0;
}

async function save() {
	// Guard against a rapid double-click creating duplicate tasks: the disabled-button state
	// updates a tick late, so a second click can re-enter before it takes effect.
	if (saving.value) return;
	if (!validate()) return;
	saving.value = true;
	try {
		const task = await adapter.create("Task", {
			project: form.projectId,
			work_package: form.workPackageId,
			type: form.task_type,
			subject: form.name,
			description: form.description,
			task_status: form.status,
			priority: form.priority,
			exp_start_date: form.task_type === "Milestone" ? form.endDate : form.startDate,
			exp_end_date: form.endDate,
			...(form.task_type === "Activity" ? measureFields(measureDraft.value) : {}),
		});
		// Assignee is Frappe-native `_assign`, set after insert (single-assignee).
		if (form.assignee && task?.name) {
			try {
				await setTaskAssignee(task.name, form.assignee);
			} catch {
				/* non-fatal */
			}
		}
		emit("created", task);
		close();
	} catch (err) {
		const summary = applyServerErrors(err);
		showToast(summary ?? __("Failed to create task"), "error");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="close"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
				style="border-radius: 12px; max-height: calc(100vh - 3rem)"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 bg-white"
					style="border-radius: 12px 12px 0 0"
				>
					<div class="min-w-0 flex-1">
						<h2 class="text-sm font-semibold text-ink-900">{{ __("New task") }}</h2>
						<p v-if="selectedProject" class="text-[11px] text-ink-500 mt-0.5 truncate">
							{{ selectedProject.project_name
							}}<template v-if="selectedWP">
								· {{ selectedWP.work_package_name }}</template
							>
						</p>
					</div>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
						:aria-label="__('Close')"
						@click="close"
					>
						×
					</button>
				</header>

				<div class="p-5 overflow-y-auto flex-1">
					<DeskSection id="task-details" :title="__('Task details')">
						<DeskField :label="__('Task name')" required :error="errors.name">
							<DeskInput
								v-model="form.name"
								:placeholder="__('e.g. Level 5 column casting')"
								@input="clearError('name')"
							/>
						</DeskField>
						<DeskField
							:label="__('Task Type')"
							required
							hint="Activity = standard work with progress entries; Milestone = checkpoint; Inspection = pass/fail gate."
						>
							<DeskSelect v-model="form.task_type">
								<option v-for="tt in taskTypes" :key="tt" :value="tt">
									{{ tt }}
								</option>
							</DeskSelect>
						</DeskField>
						<DeskField :label="__('Description')">
							<DeskTextarea
								v-model="form.description"
								:rows="3"
								:placeholder="__('Optional context for this task')"
							/>
						</DeskField>
					</DeskSection>

					<DeskSection id="hierarchy" :title="__('Hierarchy')">
						<DeskField
							:label="__('Project')"
							required
							:error="errors.projectId"
							:hint="
								projectLocked
									? 'Pre-selected from where you came in — locked.'
									: ''
							"
						>
							<DeskSelect
								v-model="form.projectId"
								:disabled="projectLocked"
								@change="clearError('projectId')"
							>
								<option value="">{{ __("— Select project —") }}</option>
								<option
									v-for="p in projectsResource.data"
									:key="p.name"
									:value="p.name"
								>
									{{ p.project_name }}
								</option>
							</DeskSelect>
						</DeskField>
						<DeskField
							:label="__('Work Package')"
							:hint="
								wpLocked
									? 'Pre-selected — locked.'
									: 'Optional — leave blank to attach directly to the project.'
							"
						>
							<DeskSelect v-model="form.workPackageId" :disabled="wpLocked">
								<option :value="null">{{ __("— None —") }}</option>
								<option v-for="wp in availableWPs" :key="wp.name" :value="wp.name">
									{{ wp.work_package_name }}
								</option>
							</DeskSelect>
						</DeskField>
					</DeskSection>

					<DeskSection id="schedule" :title="__('Schedule')">
						<!-- Milestone = a point in time: only a Due date, no start. -->
						<DeskField
							v-if="form.task_type !== 'Milestone'"
							:label="__('Start date')"
							:error="errors.startDate"
						>
							<DeskInput
								v-model="form.startDate"
								type="date"
								@change="clearError('startDate')"
							/>
						</DeskField>
						<DeskField
							:label="form.task_type === 'Milestone' ? 'Due date' : 'End date'"
							:error="errors.endDate"
						>
							<DeskInput
								v-model="form.endDate"
								type="date"
								@change="clearError('endDate')"
							/>
						</DeskField>
					</DeskSection>

					<DeskSection
						v-if="form.task_type === 'Activity'"
						id="progress-measure"
						:title="__('Progress measure')"
					>
						<ProgressMeasureFields v-model="measureDraft" :errors="errors" />
					</DeskSection>

					<DeskSection id="assignment-status" :title="__('Assignment & status')">
						<DeskField :label="__('Assignee')">
							<DeskLinkPicker
								v-model="form.assignee"
								doctype="User"
								:placeholder="__('Select assignee')"
								label-field="full_name"
								value-field="name"
								:search-fields="['full_name', 'name', 'email']"
								:filters="[['enabled', '=', 1]]"
								order-by="full_name asc"
								:page-length="20"
							/>
						</DeskField>
						<DeskField :label="__('Status')">
							<DeskSelect v-model="form.status">
								<option value="Yet To Start">{{ __("Yet To Start") }}</option>
								<option value="In Progress">{{ __("In Progress") }}</option>
								<option value="In Delay">{{ __("In Delay") }}</option>
								<option value="Completed">{{ __("Completed") }}</option>
								<option value="Blocked">{{ __("Blocked") }}</option>
							</DeskSelect>
						</DeskField>
						<DeskField :label="__('Priority')">
							<DeskSelect v-model="form.priority">
								<option value="Low">{{ __("Low") }}</option>
								<option value="Medium">{{ __("Medium") }}</option>
								<option value="High">{{ __("High") }}</option>
							</DeskSelect>
						</DeskField>
					</DeskSection>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 bg-white"
					style="border-radius: 0 0 12px 12px"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						@click="close"
					>
						{{ __("Cancel") }}
					</button>
					<button type="button" class="desk-save-btn" :disabled="saving" @click="save">
						{{ saving ? "Creating…" : "Create task" }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
