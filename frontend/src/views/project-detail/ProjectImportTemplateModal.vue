<script setup>
// ⋯ menu > Import project template: append the category template's Work Packages / Stages / Tasks
// onto this EXISTING project. Existing data is kept (see import_project_template). Reuses the
// page's `templateSummary` (loaded from the project's category).
import { ref, computed, watch } from "vue";
import { importProjectTemplate } from "@/data/projectTemplateApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	project: { type: Object, required: true },
	resolvedProjectId: { type: String, default: "" },
	templateSummary: { type: Object, default: null },
});
const emit = defineEmits(["imported"]);
const importOpen = defineModel("importOpen", { type: Boolean, default: false });

const importSaving = ref(false);
const importOpts = ref({ workPackages: true, stages: true, tasks: true });

// Each time the dialog opens, every layer starts ticked.
watch(importOpen, (open) => {
	if (open) importOpts.value = { workPackages: true, stages: true, tasks: true };
});
const importDisabled = computed(
	() =>
		importSaving.value ||
		!(importOpts.value.workPackages || importOpts.value.stages || importOpts.value.tasks)
);
async function runImportTemplate() {
	importSaving.value = true;
	try {
		const r = await importProjectTemplate(props.resolvedProjectId, importOpts.value);
		importOpen.value = false;
		showToast(
			__("Imported {0} work packages, {1} tasks and {2} stages.", [
				r.work_packages,
				r.tasks,
				r.stages,
			])
		);
		// The page refreshes the affected lists so the imported records appear straight away.
		emit("imported");
	} catch (err) {
		showToast(parseFrappeError(err).summary || __("Failed to import template"), "error");
	} finally {
		importSaving.value = false;
	}
}
</script>

<template>
	<Teleport to="body">
		<div
			v-if="importOpen"
			class="fixed inset-0 bg-ink-900/40 z-[60] flex items-start justify-center p-6"
			@click.self="importOpen = false"
		>
			<div
				class="bg-white border border-ink-200 w-full max-w-md shadow-xl flex flex-col"
				style="border-radius: 12px"
				@click.stop
			>
				<header
					class="px-4 py-3 border-b border-ink-200 flex items-center justify-between"
				>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Import project template") }}
					</h2>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900"
						:aria-label="__('Close')"
						@click="importOpen = false"
					>
						✕
					</button>
				</header>

				<div class="px-4 py-4 space-y-3">
					<template v-if="templateSummary">
						<p class="text-xs text-ink-600">
							{{ __("From the") }} <strong>{{ project.type }}</strong>
							{{
								__(
									"template. Your existing tasks, stages and work packages are kept — the template is added on top."
								)
							}}
						</p>
						<label class="flex items-center gap-2 text-sm text-ink-800">
							<input v-model="importOpts.workPackages" type="checkbox" />
							{{ __("Work Packages") }}
							<span class="text-ink-400"
								>({{ templateSummary.work_package_count }})</span
							>
						</label>
						<label class="flex items-center gap-2 text-sm text-ink-800">
							<input v-model="importOpts.stages" type="checkbox" />
							{{ __("Stages") }}
							<span class="text-ink-400">({{ templateSummary.stage_count }})</span>
						</label>
						<label class="flex items-center gap-2 text-sm text-ink-800">
							<input v-model="importOpts.tasks" type="checkbox" />
							{{ __("Tasks") }}
							<span class="text-ink-400">({{ templateSummary.task_count }})</span>
						</label>
					</template>
					<p v-else class="text-sm text-ink-500">
						{{ __("No template is configured for this project's category")
						}}<template v-if="project?.type"> ("{{ project.type }}")</template>.
					</p>
				</div>

				<footer
					class="px-4 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				>
					<button
						type="button"
						class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md"
						@click="importOpen = false"
					>
						{{ __("Cancel") }}
					</button>
					<button
						v-if="templateSummary"
						type="button"
						class="text-xs desk-save-btn"
						:disabled="importDisabled"
						:class="{ 'opacity-50 cursor-not-allowed': importDisabled }"
						@click="runImportTemplate"
					>
						{{ importSaving ? __("Importing…") : __("Import") }}
					</button>
				</footer>
			</div>
		</div>
	</Teleport>
</template>
