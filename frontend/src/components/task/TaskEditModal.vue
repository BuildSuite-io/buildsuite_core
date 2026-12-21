<script setup>
// The Task page's Edit dialog. The page owns the working copy (`form`), its errors and the save;
// `ext` is the page's Task extension-fields binding (sdk/useExtensionFields), whose slots sit at the top
// and bottom.
// The fields belong to the Task form of TaskDetailView (frontend/sdk-kit/form_fields.py PARTS).
import ExtensionSlot from "@/components/ExtensionSlot.vue";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import ProgressMeasureFields from "@/components/task/ProgressMeasureFields.vue";
import { __ } from "@/utils/translate";

defineProps({
	editing: { type: Boolean, default: false },
	task: { type: Object, required: true },
	form: { type: Object, required: true },
	editErrors: { type: Object, default: () => ({}) },
	ext: { type: Object, required: true },
	taskTypes: { type: Array, default: () => [] },
	// How progress is measured (ProgressMeasureFields): the draft, its errors, and whether progress
	// is already recorded (percentage or unit are then fixed).
	measure: { type: Object, required: true },
	measureErrors: { type: Object, default: () => ({}) },
	measureLocked: { type: Boolean, default: false },
});
const emit = defineEmits(["cancel", "save", "clear-error", "update:measure"]);

function cancelEdit() {
	emit("cancel");
}
function saveEdit() {
	emit("save");
}
function clearEditError(key) {
	emit("clear-error", key);
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="editing"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="cancelEdit"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-2xl shadow-fp-lg flex flex-col"
				style="border-radius: 12px; max-height: calc(100vh - 3rem)"
				@click.stop
			>
				<!-- Modal header (pinned) -->
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 bg-white"
					style="border-radius: 12px 12px 0 0"
				>
					<div class="min-w-0 flex-1">
						<h2 class="text-sm font-semibold text-ink-900">
							{{ __("Edit task") }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5 truncate">{{ task.name }}</p>
					</div>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
						:aria-label="__('Close')"
						@click="cancelEdit"
					>
						×
					</button>
				</header>

				<!-- Modal body — the only scrolling region -->
				<div class="p-5 overflow-y-auto flex-1">
					<ExtensionSlot :name="ext.slot('top')" :context="ext.context" />
					<DeskSection id="details-2" :title="__('Details')">
						<DeskField
							name="name"
							:label="__('Name')"
							required
							:error="editErrors.name"
						>
							<DeskInput v-model="form.name" @input="clearEditError('name')" />
						</DeskField>
						<DeskField
							name="task_type"
							:label="__('Task Type')"
							required
							:hint="
								__(
									'Activity = standard work with progress entries; Milestone = checkpoint with no qty progress; Inspection = pass/fail gate.'
								)
							"
						>
							<DeskSelect
								v-model="form.task_type"
								@change="clearEditError('task_type')"
							>
								<option v-for="tt in taskTypes" :key="tt" :value="tt">
									{{ __(tt) }}
								</option>
							</DeskSelect>
						</DeskField>
						<DeskField
							name="work_package_id"
							:label="__('Work Package')"
							:hint="__('Optional — leave blank for a direct project task.')"
						>
							<DeskLinkPicker
								v-model="form.workPackageId"
								doctype="Work Package"
								label-field="work_package_name"
								value-field="name"
								:search-fields="['work_package_name', 'code', 'name']"
								:filters="task.projectId ? [['project', '=', task.projectId]] : []"
								:page-length="20"
								:placeholder="__('— None · Direct project task —')"
							/>
						</DeskField>
						<DeskField name="description" :label="__('Description')">
							<DeskTextarea v-model="form.description" :rows="4" />
						</DeskField>
						<DeskField
							name="start_date"
							v-if="form.task_type !== 'Milestone'"
							:label="__('Start')"
							:error="editErrors.startDate"
						>
							<DeskInput
								v-model="form.startDate"
								type="date"
								@change="clearEditError('startDate')"
							/>
						</DeskField>
						<DeskField name="end_date" :label="__('Due')" :error="editErrors.endDate">
							<DeskInput
								v-model="form.endDate"
								type="date"
								@change="clearEditError('endDate')"
							/>
						</DeskField>
					</DeskSection>

					<!-- How progress is measured on this task. Everywhere else (lists, roll-ups,
					     reports) it is still shown in percent. -->
					<DeskSection
						v-if="form.task_type === 'Activity'"
						id="progress-measure"
						:title="__('Progress measure')"
					>
						<ProgressMeasureFields
							:model-value="measure"
							:locked="measureLocked"
							:errors="measureErrors"
							@update:model-value="(v) => emit('update:measure', v)"
						/>
					</DeskSection>

					<DeskSection id="assignment-status" :title="__('Assignment & status')">
						<DeskField
							name="assignee"
							:label="__('Assignee')"
							:error="editErrors.assignee"
						>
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
								@change="clearEditError('assignee')"
							/>
						</DeskField>
						<DeskField name="status" :label="__('Status')" :error="editErrors.status">
							<DeskSelect v-model="form.status" @change="clearEditError('status')">
								<option value="Yet To Start">{{ __("Yet To Start") }}</option>
								<option value="In Progress">{{ __("In Progress") }}</option>
								<option value="In Delay">{{ __("In Delay") }}</option>
								<option value="Completed">{{ __("Completed") }}</option>
								<option value="Blocked">{{ __("Blocked") }}</option>
							</DeskSelect>
						</DeskField>
						<DeskField
							name="priority"
							:label="__('Priority')"
							:error="editErrors.priority"
						>
							<DeskSelect
								v-model="form.priority"
								@change="clearEditError('priority')"
							>
								<option value="Low">{{ __("Low") }}</option>
								<option value="Medium">{{ __("Medium") }}</option>
								<option value="High">{{ __("High") }}</option>
							</DeskSelect>
						</DeskField>
					</DeskSection>
					<ExtensionSlot :name="ext.slot('bottom')" :context="ext.context" />
				</div>

				<!-- Modal footer (pinned) -->
				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 bg-white"
					style="border-radius: 0 0 12px 12px"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						@click="cancelEdit"
					>
						{{ __("Cancel") }}
					</button>
					<button type="button" class="desk-save-btn" @click="saveEdit">
						{{ __("Save") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
