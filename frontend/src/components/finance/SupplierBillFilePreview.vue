<script setup>
// Supplier bill attachment preview (lightbox): images inline, PDFs embedded. Escape closes it.
import { onMounted, onUnmounted } from "vue";
import { __ } from "@/utils/translate";
import { fileIcon, formatFileSize, isImage, isPdf } from "./billFiles";

defineProps({
	// The File row being previewed (file_name, file_url, file_size).
	preview: { type: Object, required: true },
});
const emit = defineEmits(["close"]);

const closePreview = () => emit("close");
function onPreviewKey(e) {
	if (e.key === "Escape") closePreview();
}
onMounted(() => window.addEventListener("keydown", onPreviewKey));
onUnmounted(() => window.removeEventListener("keydown", onPreviewKey));
</script>

<template>
	<!-- Attachment preview (lightbox) — images inline, PDFs embedded -->
	<div
		class="fixed inset-0 bg-ink-900/70 z-[70] flex items-center justify-center p-4 sm:p-8"
		@click.self="closePreview"
	>
		<div
			class="bg-white rounded-xl shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden"
			@click.stop
		>
			<header
				class="px-4 py-3 border-b border-ink-200 flex items-center justify-between gap-3 flex-shrink-0"
			>
				<div class="min-w-0 flex items-center gap-2">
					<span class="text-base flex-shrink-0">{{ fileIcon(preview) }}</span>
					<div class="min-w-0">
						<h2
							class="text-sm font-semibold text-ink-900 truncate"
							:title="preview.file_name"
						>
							{{ preview.file_name }}
						</h2>
						<div class="text-[11px] text-ink-400 tabular-nums">
							{{ formatFileSize(preview.file_size) }}
						</div>
					</div>
				</div>
				<div class="flex items-center gap-1.5 flex-shrink-0">
					<a
						:href="preview.file_url"
						target="_blank"
						rel="noopener"
						download
						class="text-xs px-2.5 py-1.5 border border-ink-200 bg-white hover:bg-ink-50 text-ink-700 rounded-md flex items-center gap-1.5"
					>
						<svg
							class="w-3.5 h-3.5"
							fill="none"
							stroke="currentColor"
							viewBox="0 0 24 24"
						>
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="1.75"
								d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2M7 10l5 5m0 0l5-5m-5 5V3"
							/>
						</svg>
						{{ __("Download") }}
					</a>
					<button
						type="button"
						class="text-ink-400 hover:text-ink-900 p-1"
						:title="__('Close')"
						@click="closePreview"
					>
						✕
					</button>
				</div>
			</header>
			<div class="flex-1 min-h-0 overflow-auto bg-ink-50 flex items-center justify-center">
				<img
					v-if="isImage(preview)"
					:src="preview.file_url"
					:alt="preview.file_name"
					class="max-w-full max-h-[75vh] object-contain"
				/>
				<iframe
					v-else-if="isPdf(preview)"
					:src="preview.file_url"
					class="w-full h-[75vh] bg-white"
					:title="preview.file_name"
				></iframe>
			</div>
		</div>
	</div>
</template>
