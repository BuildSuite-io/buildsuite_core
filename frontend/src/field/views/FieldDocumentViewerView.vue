<script setup>
// /p/:projectId/documents/:docId (prototype SiteDocumentViewerView, S231): one of the project's
// documents (docId is the File's name) with its details and zoom.
//
// Not ported: the superseded banner and revision history (a File has no revisions in the live
// app) and the "Available offline" badge (simulated in the prototype; there is no offline store).
// A photo shows here with zoom; a PDF shows in the page; any other file has Open file. Every
// document has Download (a link with the download attribute: the PWA runs in a normal browser), and
// Remove for the person who added it or who may change its record.
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import FieldRemoveFileSheet from "../components/FieldRemoveFileSheet.vue";
import {
	fileHref,
	fileIcon,
	formatFileSize,
	getFieldDocument,
	isPdf,
} from "@/data/fieldDocumentsApi";
import { fmtDate } from "@/utils/format";

const props = defineProps({
	projectId: { type: String, required: true },
	docId: { type: String, required: true },
});

const doc = ref(null);
const loading = ref(true);
async function load() {
	loading.value = true;
	try {
		doc.value = await getFieldDocument(props.projectId, props.docId);
	} catch {
		doc.value = null;
	} finally {
		loading.value = false;
	}
}
watch(() => [props.projectId, props.docId], load, { immediate: true });

const href = computed(() => fileHref(doc.value?.file_url));

// Remove: the person who added it, or who may change its record (can_remove).
const router = useRouter();
const removing = ref(false);
function onRemoved() {
	removing.value = false;
	router.replace(`/p/${encodeURIComponent(props.projectId)}/documents`);
}
const pdf = computed(() => !!doc.value && !doc.value.is_image && isPdf(doc.value));

const zoom = ref(1);
function zoomIn() {
	zoom.value = Math.min(3, +(zoom.value + 0.25).toFixed(2));
}
function zoomOut() {
	zoom.value = Math.max(0.5, +(zoom.value - 0.25).toFixed(2));
}
</script>

<template>
	<p v-if="loading && !doc" class="px-4 py-10 text-center text-base text-ink-500">
		{{ __("Loading…") }}
	</p>
	<div v-else-if="doc" class="pb-8" data-field-document>
		<!-- doc meta -->
		<div class="px-4 pt-4">
			<h2 class="text-lg font-semibold text-ink-900 leading-snug break-all">
				{{ doc.file_name }}
			</h2>
			<p class="text-sm text-ink-500 mt-1">
				{{ doc.task_subject || __("Document") }} · {{ formatFileSize(doc.file_size) }} ·
				{{ fmtDate(doc.creation)
				}}<template v-if="doc.owner_name"> · {{ doc.owner_name }}</template>
			</p>
		</div>

		<!-- viewer -->
		<div class="mt-4 mx-4 bg-ink-50 rounded-2xl overflow-hidden">
			<template v-if="doc.is_image">
				<div class="overflow-auto max-h-[60vh] flex items-start justify-center p-4">
					<img
						:src="href"
						:alt="doc.file_name"
						class="rounded-lg origin-top transition-transform"
						:style="{ transform: `scale(${zoom})` }"
					/>
				</div>
				<div
					class="flex items-center justify-center gap-3 border-t border-ink-200 bg-white py-2"
				>
					<button
						type="button"
						class="w-11 h-11 rounded-xl border border-ink-200 text-xl text-ink-700 active:bg-ink-50"
						:aria-label="__('Zoom out')"
						@click="zoomOut"
					>
						−
					</button>
					<span class="text-sm text-ink-500 tabular-nums w-12 text-center"
						>{{ Math.round(zoom * 100) }}%</span
					>
					<button
						type="button"
						class="w-11 h-11 rounded-xl border border-ink-200 text-xl text-ink-700 active:bg-ink-50"
						:aria-label="__('Zoom in')"
						@click="zoomIn"
					>
						+
					</button>
				</div>
			</template>
			<iframe
				v-else-if="pdf"
				:src="href"
				:title="doc.file_name"
				class="w-full h-[60vh] bg-white"
			></iframe>
			<div v-else class="px-4 py-10 text-center">
				<span class="text-5xl">{{ fileIcon(doc) }}</span>
			</div>
			<div class="border-t border-ink-200 bg-white p-3 flex gap-2">
				<a
					v-if="!doc.is_image"
					:href="href"
					target="_blank"
					rel="noopener"
					class="flex-1 h-12 rounded-xl border border-ink-200 text-base font-medium text-brand-700 flex items-center justify-center active:bg-ink-50"
					data-field-document-open
					>{{ __("Open file") }}</a
				>
				<a
					:href="href"
					:download="doc.file_name"
					class="flex-1 h-12 rounded-xl bg-brand-600 text-white text-base font-semibold flex items-center justify-center active:bg-brand-700"
					data-field-document-download
					>{{ __("Download") }}</a
				>
			</div>
		</div>
		<div v-if="doc.can_remove" class="px-4 mt-3">
			<button
				type="button"
				class="w-full h-12 rounded-xl border border-danger-200 text-base font-medium text-danger-700 active:bg-danger-50"
				data-field-document-remove
				@click="removing = true"
			>
				{{ __("Remove") }}
			</button>
		</div>
		<FieldRemoveFileSheet
			v-if="removing"
			:file="doc"
			@removed="onRemoved"
			@close="removing = false"
		/>
	</div>
	<div v-else class="px-4 py-10 text-center text-base text-ink-500">
		{{ __("Document not found.") }}
	</div>
</template>
