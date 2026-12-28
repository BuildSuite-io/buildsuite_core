<script setup>
// Import an Estimate Template onto a Draft BOQ: its size, copies and name, with what it adds shown
// before it is added (TemplateImportForm).
import { ref } from "vue";
import TemplateImportForm from "@/components/estimation/TemplateImportForm.vue";
import { usePermissions } from "@/composables/usePermissions";
import { showToast } from "@/utils/appToast";
import * as boqApi from "@/utils/boqApi";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	boqId: { type: String, required: true },
	projectCategory: { type: String, default: "" },
});
// imported: the page reloads the tree.
const emit = defineEmits(["close", "imported"]);
const { canEdit } = usePermissions();

const picked = ref({ templateId: "", options: {} });
const plan = ref(null);
const saving = ref(false);
async function doImport() {
	if (saving.value || !plan.value || plan.value.issue) return;
	saving.value = true;
	try {
		await boqApi.importTemplate(props.boqId, picked.value.templateId, picked.value.options);
		emit("close");
		emit("imported");
		showToast(__("Template imported"));
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Failed to import template"), "error");
	} finally {
		saving.value = false;
	}
}
</script>

<template>
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-4 sm:p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-3xl shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100vh - 3rem)"
			role="dialog"
			:aria-label="__('Import from Template')"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<div>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Import from Template") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{ __("Adds the template's lines to this draft. Existing lines stay.") }}
					</p>
				</div>
				<button
					type="button"
					class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
					:aria-label="__('Close')"
					@click="emit('close')"
				>
					×
				</button>
			</header>
			<div class="p-5 overflow-y-auto flex-1">
				<TemplateImportForm
					v-model="picked"
					v-model:plan="plan"
					:boq-id="boqId"
					:project-category="projectCategory"
				/>
			</div>
			<footer
				class="px-5 py-3 border-t border-ink-200 flex items-center justify-end gap-2"
				style="border-radius: 0 0 12px 12px"
			>
				<button
					type="button"
					class="text-xs px-3 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700"
					style="border-radius: 6px"
					@click="emit('close')"
				>
					{{ __("Cancel") }}
				</button>
				<button
					v-if="canEdit('boqItem')"
					type="button"
					class="desk-save-btn"
					data-test="import-template-confirm"
					:disabled="saving || !plan || !!plan.issue"
					@click="doImport"
				>
					{{
						saving
							? __("Importing…")
							: plan?.lines
							? __("Import {0} line(s)", [plan.lines])
							: __("Import")
					}}
				</button>
			</footer>
		</div>
	</div>
</template>
