<script setup>
// Camera-first photos (prototype SitePhotoStrip): a big capture button, thumbnails after, the x to
// remove one. Photos stay on the phone (resized) until the record is saved; then the screen
// uploads them with uploadSitePhotos (field/photos.js).
// `saved`: the photos already on the record ([{ name, file_url, file_name, can_remove }]), shown
// first; one with can_remove has the x too, which removes the File after a confirm sheet
// (api.field_documents.remove_file) and emits "removed".
import { computed, ref } from "vue";
import WorkspaceIcon from "@/components/WorkspaceIcon.vue";
import FieldRemoveFileSheet from "./FieldRemoveFileSheet.vue";
import { fileHref } from "@/data/fieldDocumentsApi";
import { readSitePhoto } from "../photos";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

const props = defineProps({
	modelValue: { type: Array, default: () => [] }, // [{ id, url, fileName, mime, size }]
	label: { type: String, default: "" },
	saved: { type: Array, default: () => [] },
});
const emit = defineEmits(["update:modelValue", "removed"]);
const savedPhotos = computed(() => props.saved.filter((f) => f?.name && f?.file_url));
const removing = ref(null);
function onRemoved(name) {
	removing.value = null;
	emit("removed", name);
}

const REASONS = {
	"not-image": "That file is not a photo.",
	"too-big": "That photo is too large (over 20 MB).",
	unreadable: "That photo could not be read.",
};

const input = ref(null);
let seq = 0;

async function onPick(e) {
	const files = [...(e.target.files || [])];
	e.target.value = "";
	if (!files.length) return;
	const next = [...props.modelValue];
	for (const f of files) {
		const r = await readSitePhoto(f, `ph-${Date.now()}-${++seq}`);
		if (!r.ok) {
			showToast(__(REASONS[r.reason]), "error");
			continue;
		}
		next.push(r.photo);
	}
	emit("update:modelValue", next);
}
function remove(id) {
	emit(
		"update:modelValue",
		props.modelValue.filter((p) => p.id !== id)
	);
}
</script>

<template>
	<div>
		<button
			type="button"
			class="w-full h-14 rounded-2xl border-2 border-dashed border-ink-200 flex items-center justify-center gap-2 text-base text-ink-600 active:bg-ink-50"
			data-field-photo-add
			@click="input.click()"
		>
			<WorkspaceIcon slug="camera" :size="20" />
			{{ label || __("Add photo") }}
		</button>
		<input
			ref="input"
			type="file"
			accept="image/*"
			capture="environment"
			multiple
			class="hidden"
			@change="onPick"
		/>

		<div v-if="savedPhotos.length" class="flex gap-2 flex-wrap mt-3" data-field-photo-saved>
			<div v-for="f in savedPhotos" :key="f.name" class="relative w-16 h-16">
				<img
					:src="fileHref(f.file_url)"
					:alt="f.file_name"
					class="w-16 h-16 rounded-xl object-cover border border-ink-200"
				/>
				<button
					v-if="f.can_remove"
					type="button"
					class="absolute -top-1.5 -right-1.5 w-6 h-6 rounded-full bg-ink-900 text-white text-xs flex items-center justify-center"
					:aria-label="__('Remove photo')"
					@click="removing = f"
				>
					✕
				</button>
			</div>
		</div>
		<div v-if="modelValue.length" class="flex gap-2 flex-wrap mt-3">
			<div v-for="p in modelValue" :key="p.id" class="relative w-16 h-16">
				<img
					:src="p.url"
					:alt="p.fileName"
					class="w-16 h-16 rounded-xl object-cover border border-ink-200"
				/>
				<button
					type="button"
					class="absolute -top-1.5 -right-1.5 w-6 h-6 rounded-full bg-ink-900 text-white text-xs flex items-center justify-center"
					:aria-label="__('Remove photo')"
					@click="remove(p.id)"
				>
					✕
				</button>
			</div>
		</div>
		<FieldRemoveFileSheet
			v-if="removing"
			:file="removing"
			@removed="onRemoved"
			@close="removing = null"
		/>
	</div>
</template>
