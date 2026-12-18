<script setup>
// The bill's attachments (Frappe Files on the bill): upload, open and delete. The list and the upload /
// delete calls live in useBillAttachments, started by the page.
import { ref } from "vue";
import FrappeUserBadge from "@/components/FrappeUserBadge.vue";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";

defineProps({
	attachments: { type: Array, required: true },
	uploading: { type: Number, required: true },
	// Upload and delete need write on the bill (as on the Supplier Bill page); reading is for all.
	canAttach: { type: Boolean, required: true },
});
const emit = defineEmits(["files-picked", "delete-file"]);
const onFilesPicked = (e) => emit("files-picked", e);
const onDeleteFile = (row) => emit("delete-file", row);
const fileInput = ref(null);

function fileIcon(url) {
	const ext = (url || "").split(".").pop().toLowerCase().split("?")[0];
	if (["jpg", "jpeg", "png", "gif", "webp", "svg"].includes(ext)) return "🖼️";
	if (ext === "pdf") return "📕";
	if (["dwg", "dxf"].includes(ext)) return "📐";
	if (["doc", "docx"].includes(ext)) return "📝";
	if (["xls", "xlsx", "csv"].includes(ext)) return "📊";
	if (["zip", "rar", "7z"].includes(ext)) return "🗜️";
	return "📄";
}
function formatFileSize(bytes) {
	if (!bytes) return "0 B";
	const units = ["B", "KB", "MB", "GB"];
	let i = 0;
	let n = bytes;
	while (n >= 1024 && i < units.length - 1) {
		n /= 1024;
		i++;
	}
	return (i === 0 ? n : n.toFixed(n < 10 ? 1 : 0)) + " " + units[i];
}
</script>

<template>
	<!-- Attachments -->
	<section class="mt-6">
		<input ref="fileInput" type="file" multiple class="hidden" @change="onFilesPicked" />
		<div class="flex items-center justify-between mb-2 gap-3">
			<h3 class="text-xs uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Attachments") }}
				<span v-if="attachments.length" class="text-ink-400 font-normal"
					>({{ attachments.length }})</span
				>
			</h3>
			<button
				v-if="canAttach"
				type="button"
				class="desk-save-btn !text-xs"
				:disabled="uploading > 0"
				@click="fileInput?.click()"
			>
				{{ uploading > 0 ? __("Uploading… ({0})", [uploading]) : __("+ Upload") }}
			</button>
		</div>
		<div
			v-if="attachments.length"
			class="bg-white border border-ink-200 rounded-lg overflow-hidden"
		>
			<table class="w-full text-xs">
				<thead class="bg-ink-50 text-ink-500 uppercase tracking-wider text-[10px]">
					<tr>
						<th class="w-8"></th>
						<th class="text-start px-3 py-1.5">{{ __("File") }}</th>
						<th class="text-end px-3 py-1.5">{{ __("Size") }}</th>
						<th class="text-start px-3 py-1.5">{{ __("Uploaded") }}</th>
						<th class="text-start px-3 py-1.5">{{ __("By") }}</th>
						<th class="w-8"></th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="att in attachments"
						:key="att.name"
						class="border-t border-ink-100 hover:bg-brand-50/40"
					>
						<td class="px-2 py-2 text-base text-center">
							{{ fileIcon(att.file_url || att.file_name) }}
						</td>
						<td class="px-3 py-2">
							<a
								v-if="att.file_url"
								:href="att.file_url"
								target="_blank"
								rel="noopener"
								class="text-brand-700 hover:underline truncate block max-w-xs"
								:title="att.file_name"
								>{{ att.file_name }}</a
							>
							<span v-else class="text-ink-700">{{ att.file_name }}</span>
						</td>
						<td class="px-3 py-2 text-end text-ink-600 tabular-nums">
							{{ formatFileSize(att.file_size) }}
						</td>
						<td class="px-3 py-2 text-ink-600">{{ fmtDate(att.creation) }}</td>
						<td class="px-3 py-2">
							<FrappeUserBadge :user-id="att.owner" size="xs" />
						</td>
						<td class="px-1 py-2 text-center">
							<button
								v-if="canAttach"
								type="button"
								class="text-xs px-1.5 py-0.5 border border-ink-200 bg-white hover:bg-danger-50 text-danger-700"
								style="border-radius: 4px"
								:title="__('Delete {0}', [att.file_name])"
								@click="onDeleteFile(att)"
							>
								✕
							</button>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<div v-else class="py-6 text-center border border-dashed border-ink-200 rounded-lg">
			<div class="text-sm text-ink-500 mb-1">{{ __("No attachments yet.") }}</div>
			<div class="text-xs text-ink-400 italic">
				{{ __("Invoices, measurement sheets, and site photos go here.") }}
			</div>
		</div>
	</section>
</template>
