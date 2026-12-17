<script setup>
// Attach a project-less estimate (and all its revisions) to a project once the work is won.
import { ref } from "vue";
import DeskField from "@/components/desk/DeskField.vue";
import DeskLinkPicker from "@/components/desk/DeskLinkPicker.vue";
import * as boqApi from "@/utils/boqApi";
import { showToast } from "@/utils/appToast";
import { parseFrappeError } from "@/utils/frappeError";
import { __ } from "@/utils/translate";

const props = defineProps({
	boqId: { type: String, required: true },
});
// attached: the page reloads the BOQ.
const emit = defineEmits(["close", "attached"]);

const target = ref("");
const busy = ref(false);
async function confirmAttach() {
	if (!target.value || busy.value) return;
	busy.value = true;
	try {
		const res = await boqApi.attachEstimateToProject(props.boqId, target.value);
		emit("close");
		showToast(__("Attached to the project ({0} revision(s) moved).", [res.moved]));
		emit("attached");
	} catch (err) {
		showToast(parseFrappeError(err).summary ?? __("Could not attach to the project"), "error");
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<!-- ========== Attach-to-project modal (estimate → project) ========== -->
	<div
		class="fixed inset-0 bg-ink-900/40 z-[60] flex items-center justify-center p-6"
		@click.self="emit('close')"
	>
		<div
			class="bg-white border border-ink-200 w-full max-w-lg shadow-fp-lg flex flex-col"
			style="border-radius: 12px; max-height: calc(100vh - 3rem)"
			@click.stop
		>
			<header
				class="px-5 py-3 border-b border-ink-200 flex items-center justify-between"
				style="border-radius: 12px 12px 0 0"
			>
				<div>
					<h2 class="text-sm font-semibold text-ink-900">
						{{ __("Attach to a project") }}
					</h2>
					<p class="text-[11px] text-ink-500 mt-0.5">
						{{
							__(
								"Moves this estimate and all its revisions onto the project as its baseline. The project carries one baseline, so it must not already have an approved BOQ."
							)
						}}
					</p>
				</div>
				<button
					type="button"
					class="text-ink-500 hover:text-ink-900 text-lg leading-none flex-shrink-0 ms-3"
					@click="emit('close')"
				>
					×
				</button>
			</header>
			<div class="p-5 overflow-y-auto flex-1 space-y-4">
				<DeskField :label="__('Project')" required>
					<DeskLinkPicker
						v-model="target"
						doctype="Project"
						label-field="project_name"
						value-field="name"
						:search-fields="['project_name', 'custom_project_id', 'name']"
						order-by="creation desc"
						:placeholder="__('Search projects…')"
					/>
				</DeskField>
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
					type="button"
					class="desk-save-btn"
					:disabled="!target || busy"
					@click="confirmAttach"
				>
					{{ busy ? __("Attaching…") : __("Attach") }}
				</button>
			</footer>
		</div>
	</div>
</template>
