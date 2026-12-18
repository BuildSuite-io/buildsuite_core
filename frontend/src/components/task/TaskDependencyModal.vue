<script setup>
// The Task page's add / edit dependency dialog. The page owns the form and the save
// (useTaskDependencies); its <ExtensionFormScope> is exposed as `scope` so the save can run the
// Task Depends On hooks.
import { ref } from "vue";
import ExtensionFormScope from "@/components/ExtensionFormScope.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskSelect from "@/components/desk/DeskSelect.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import { __ } from "@/utils/translate";

defineProps({
	depModalOpen: { type: Boolean, default: false },
	depForm: { type: Object, required: true },
	depSaving: { type: Boolean, default: false },
	depPickerFilters: { type: Array, default: () => [] },
});
const emit = defineEmits(["close", "save"]);

const depScope = ref(null);
defineExpose({ scope: depScope });

function closeDepModal() {
	emit("close");
}
function saveDep() {
	emit("save");
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="depModalOpen"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="closeDepModal"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-md shadow-fp-lg"
				style="border-radius: 12px"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-sm font-semibold text-ink-900">
						{{
							depForm.mode === "edit"
								? __("Edit dependency")
								: depForm.mode === "add-pred"
								? __("Add predecessor")
								: __("Add successor")
						}}
					</h2>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none"
						:aria-label="__('Close')"
						@click="closeDepModal"
					>
						×
					</button>
				</header>
				<div class="p-5 space-y-3">
					<ExtensionFormScope ref="depScope" doctype="Task Depends On" :form="depForm">
						<DeskField
							name="other_task_id"
							:label="
								depForm.role === 'pred'
									? __('Predecessor task')
									: __('Successor task')
							"
							:hint="
								depForm.role === 'pred'
									? __('Must finish/start before this task.')
									: __('Waits on this task.')
							"
						>
							<div v-if="depForm.mode === 'edit'" class="text-sm text-ink-900 py-1">
								{{ depForm.otherSubject }}
							</div>
							<DeskLinkPicker
								v-else
								v-model="depForm.otherTaskId"
								doctype="Task"
								label-field="subject"
								value-field="name"
								:search-fields="['subject', 'name']"
								:filters="depPickerFilters"
								:placeholder="__('Pick a task')"
							/>
						</DeskField>
						<div class="grid grid-cols-2 gap-3">
							<DeskField
								name="dependency_type"
								:label="__('Type')"
								hint="FS / SS / FF"
							>
								<DeskSelect v-model="depForm.dependency_type">
									<option>FS</option>
									<option>SS</option>
									<option>FF</option>
								</DeskSelect>
							</DeskField>
							<DeskField
								name="lag"
								:label="__('Lag (days)')"
								:hint="__('− = lead / overlap')"
							>
								<DeskInput v-model="depForm.lag" type="number" />
							</DeskField>
						</div>
						<p v-if="depForm.error" class="text-xs text-danger-700">
							{{ depForm.error }}
						</p>
					</ExtensionFormScope>
				</div>
				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				>
					<button
						type="button"
						class="text-xs px-2.5 py-1 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
						style="border-radius: 6px"
						@click="closeDepModal"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="desk-save-btn"
						:disabled="depSaving"
						@click="saveDep"
					>
						{{ depSaving ? __("Saving…") : __("Save") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
