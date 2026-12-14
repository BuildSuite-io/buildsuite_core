<script setup>
// Confirm removing a saved file (a project document, a progress photo, an expense receipt) and
// remove it (api.field_documents.remove_file, which checks who may: the person who added it or
// who may change its record, while that record is not submitted). Emits "removed" with the File
// name once it is gone, "close" otherwise.
import { ref } from "vue";
import FieldSheet from "./FieldSheet.vue";
import { removeFieldFile } from "@/data/fieldDocumentsApi";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	file: { type: Object, required: true }, // { name, file_name }
});
const emit = defineEmits(["removed", "close"]);
const busy = ref(false);

async function remove() {
	if (busy.value) return;
	busy.value = true;
	try {
		await removeFieldFile(props.file.name);
		showToast(__("{0} removed", [props.file.file_name || __("File")]));
		emit("removed", props.file.name);
	} catch (err) {
		showToast(err.message, "error");
		emit("close");
	} finally {
		busy.value = false;
	}
}
</script>

<template>
	<FieldSheet
		:title="__('Remove this file?')"
		:sub="file.file_name || ''"
		@close="$emit('close')"
	>
		<p class="px-4 py-4 text-sm text-ink-600">
			{{ __("It is removed for everyone. This cannot be undone.") }}
		</p>
		<template #footer>
			<button
				type="button"
				class="w-full h-12 rounded-xl text-base font-semibold bg-danger-600 text-white disabled:opacity-40"
				:disabled="busy"
				data-field-remove-confirm
				@click="remove"
			>
				{{ busy ? __("Working…") : __("Remove") }}
			</button>
		</template>
	</FieldSheet>
</template>
