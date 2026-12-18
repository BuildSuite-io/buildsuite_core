<script setup>
// The Edit stage modal: name, planned dates, description and the dependency checkboxes. The
// page owns the form, its errors and the save.
import { __ } from "@/utils/translate";
import DeskSection from "@/components/desk/DeskSection.vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskInput from "@/components/desk/DeskInput.vue";
import DeskTextarea from "@/components/desk/DeskTextarea.vue";

const props = defineProps({
	open: { type: Boolean, default: false },
	stage: { type: Object, required: true },
	project: { type: Object, default: null },
	// The page's edit form (stageName, plannedStart, plannedEnd, description, dependencies),
	// edited in place.
	form: { type: Object, required: true },
	errors: { type: Object, default: () => ({}) },
	// The project's other stages, offered as dependencies.
	siblingStages: { type: Array, default: () => [] },
	saving: { type: Boolean, default: false },
});
// clear-error(field): a field with an error was edited.
const emit = defineEmits(["cancel", "save", "clear-error"]);

function toggleDependency(depId) {
	const list = [...(props.form.dependencies || [])];
	const i = list.indexOf(depId);
	if (i === -1) list.push(depId);
	else list.splice(i, 1);
	props.form.dependencies = list;
}
</script>

<template>
	<!-- Edit modal -->
	<Teleport to="body">
		<div
			v-if="open"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
			@click.self="emit('cancel')"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-3xl shadow-fp-lg flex flex-col dark:bg-[#242424] dark:border-ink-700"
				style="border-radius: 12px; max-height: calc(100vh - 3rem)"
				@click.stop
			>
				<header
					class="px-5 py-3 border-b border-ink-200 flex items-center justify-between flex-shrink-0 bg-white dark:bg-[#242424] dark:border-ink-700"
					style="border-radius: 12px 12px 0 0"
				>
					<div class="min-w-0 flex-1">
						<h2 class="text-sm font-semibold text-ink-900 dark:text-[#F5F5F5]">
							{{ __("Edit stage") }}
						</h2>
						<p class="text-[11px] text-ink-500 mt-0.5 truncate">
							{{ stage.stageName
							}}<template v-if="project"> · {{ project.name }}</template>
						</p>
					</div>
					<button
						type="button"
						class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3 dark:text-ink-400 dark:hover:text-ink-200"
						:aria-label="__('Close')"
						@click="emit('cancel')"
					>
						×
					</button>
				</header>

				<div class="p-5 overflow-y-auto flex-1">
					<DeskSection id="stage-details" :title="__('Stage details')">
						<DeskField :label="__('Stage name')" required :error="errors.stageName">
							<DeskInput
								v-model="form.stageName"
								@input="emit('clear-error', 'stageName')"
							/>
						</DeskField>
						<DeskField
							:label="__('Project')"
							:hint="
								__(
									'Locked after create — move tasks instead of reparenting a stage.'
								)
							"
						>
							<DeskInput
								:model-value="project ? project.name : form.project"
								disabled
							/>
						</DeskField>
						<DeskField :label="__('Planned start')" :error="errors.plannedStart">
							<DeskInput
								v-model="form.plannedStart"
								type="date"
								@input="emit('clear-error', 'plannedStart')"
							/>
						</DeskField>
						<DeskField :label="__('Planned end')" :error="errors.plannedEnd">
							<DeskInput
								v-model="form.plannedEnd"
								type="date"
								@input="emit('clear-error', 'plannedEnd')"
							/>
						</DeskField>
						<DeskField :label="__('Description')">
							<DeskTextarea v-model="form.description" :rows="3" />
						</DeskField>
					</DeskSection>

					<DeskSection id="dependencies-2" :title="__('Dependencies')">
						<div class="md:col-span-2">
							<div v-if="siblingStages.length" class="flex flex-wrap gap-2">
								<label
									v-for="sib in siblingStages"
									:key="sib.id"
									class="inline-flex items-center gap-1.5 text-xs text-ink-800 cursor-pointer px-2 py-1 border border-ink-200 hover:bg-ink-50 dark:border-ink-700 dark:hover:bg-ink-800"
									style="border-radius: 6px"
								>
									<input
										type="checkbox"
										:checked="(form.dependencies || []).includes(sib.id)"
										class="accent-brand-600"
										@change="toggleDependency(sib.id)"
									/>
									<span class="font-mono text-[10px] text-ink-500">{{
										sib.id
									}}</span>
									<span>{{ sib.stageName }}</span>
								</label>
							</div>
							<div v-else class="text-xs text-ink-400 italic">
								{{
									__(
										"No other stages on this project yet · add one to create a dependency."
									)
								}}
							</div>
							<div class="text-[11px] text-ink-500 mt-1.5">
								{{
									__(
										"Pick the stages that must complete before this one can start."
									)
								}}
							</div>
						</div>
					</DeskSection>

					<DeskSection id="tasks" :title="__('Tasks')">
						<div class="md:col-span-2 text-xs text-ink-500">
							{{
								(stage.stagePlanningTasks || []).length === 1
									? __("{0} task linked · manage via the", [
											(stage.stagePlanningTasks || []).length,
									  ])
									: __("{0} tasks linked · manage via the", [
											(stage.stagePlanningTasks || []).length,
									  ])
							}}
							<span class="font-medium text-ink-700 dark:text-ink-300">{{
								__("Add/Remove Tasks")
							}}</span>
							{{ __("button on the page.") }}
						</div>
					</DeskSection>
				</div>

				<footer
					class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2 flex-shrink-0 bg-white dark:bg-[#242424] dark:border-ink-700"
					style="border-radius: 0 0 12px 12px"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 dark:bg-ink-800 dark:border-ink-700 dark:text-ink-100 dark:hover:bg-ink-700"
						style="border-radius: 6px"
						:disabled="saving"
						@click="emit('cancel')"
					>
						{{ __("Cancel") }}
					</button>
					<button
						type="button"
						class="desk-save-btn"
						:disabled="saving"
						@click="emit('save')"
					>
						{{ saving ? __("Saving…") : __("Save") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
