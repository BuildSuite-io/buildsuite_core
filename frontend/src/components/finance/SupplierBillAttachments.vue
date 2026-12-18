<script setup>
// Supplier bill attachments: native Frappe File on the underlying Purchase Invoice, the same model
// the Desk uses (visible from both the SPA and the Desk sidebar), with drag-and-drop upload. The
// page owns the file list (it loads with the page); this section uploads and deletes, then asks the
// page to reload it ("reload"), and asks the page to preview an image or PDF ("preview").
import { computed, ref } from "vue";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import FrappeUserBadge from "@/components/FrappeUserBadge.vue";
import { useConfirm } from "@/composables/useConfirm";
import { usePermissions } from "@/composables/usePermissions";
import { createDataAdapter } from "@/data/adapters";
import { useDataStore } from "@/stores";
import { showToast } from "@/utils/appToast";
import { fmtDate } from "@/utils/format";
import { __ } from "@/utils/translate";
import { fileIcon, formatFileSize, isImage, isPdf } from "./billFiles";

const props = defineProps({
	// The Purchase Invoice name the files attach to.
	billId: { type: String, required: true },
	attachments: { type: Array, default: () => [] },
});
const emit = defineEmits(["reload", "preview"]);
const confirmDialog = useConfirm();
const { canEdit } = usePermissions();

const adapter = createDataAdapter(useDataStore());
const canAttach = computed(() => canEdit("supplierBill"));
const fileInput = ref(null);
const uploading = ref(0);
const dragOver = ref(false);

async function uploadFiles(files) {
	if (!files.length) return;
	uploading.value += files.length;
	for (const f of files) {
		try {
			await new FileUploadHandler().upload(f, {
				doctype: "Purchase Invoice",
				docname: props.billId,
				private: true,
			});
		} catch (err) {
			showToast(err.message || __("Failed to upload {0}", [f.name]), "error");
		} finally {
			uploading.value--;
		}
	}
	emit("reload");
}
async function onFilesPicked(e) {
	await uploadFiles(Array.from(e.target.files || []));
	if (e.target) e.target.value = "";
}
async function onDrop(e) {
	dragOver.value = false;
	if (!canAttach.value) return;
	await uploadFiles(Array.from(e.dataTransfer?.files || []));
}
async function onDeleteFile(row) {
	const ok = await confirmDialog({
		title: __("Delete attachment"),
		message: __('Delete "{0}"? This cannot be undone.', [row.file_name]),
		confirmLabel: __("Delete"),
		destructive: true,
	});
	if (!ok) return;
	try {
		await adapter.remove("File", row.name);
		emit("reload");
		showToast(__("Attachment deleted."));
	} catch (err) {
		showToast(err.message || __("Failed to delete attachment"), "error");
	}
}

// Click-to-preview: images and PDFs open in the page's in-app lightbox instead of a new tab;
// anything we can't render inline falls back to opening the file.
function openPreview(att) {
	if (!att?.file_url) return;
	if (isImage(att) || isPdf(att)) emit("preview", att);
	else window.open(att.file_url, "_blank", "noopener");
}
</script>

<template>
	<!-- Attachments — native Frappe File on the Purchase Invoice, with drag-and-drop -->
	<section class="bg-white border border-ink-200 rounded-lg overflow-hidden">
		<div
			class="bg-ink-50 px-4 py-2 border-b border-ink-200 flex items-center justify-between gap-3"
		>
			<h3 class="text-[11px] uppercase tracking-wider font-semibold text-ink-700">
				{{ __("Attachments")
				}}<span
					v-if="attachments.length"
					class="ms-1 text-ink-400 font-normal normal-case tracking-normal"
					>· {{ attachments.length }}</span
				>
			</h3>
			<button
				v-if="canAttach"
				type="button"
				class="text-xs text-brand-700 hover:underline disabled:opacity-60 flex items-center gap-1"
				:disabled="uploading > 0"
				@click="fileInput?.click()"
			>
				<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="1.75"
						d="M12 4v12m0-12l-4 4m4-4l4 4M4 17v1a2 2 0 002 2h12a2 2 0 002-2v-1"
					/>
				</svg>
				{{ uploading > 0 ? __("Uploading… ({0})", [uploading]) : __("Upload") }}
			</button>
		</div>
		<input ref="fileInput" type="file" multiple class="hidden" @change="onFilesPicked" />
		<div
			class="transition-colors"
			:class="dragOver && canAttach ? 'bg-brand-50/60 ring-2 ring-inset ring-brand-300' : ''"
			@dragover.prevent="dragOver = canAttach"
			@dragleave.prevent="dragOver = false"
			@drop.prevent="onDrop"
		>
			<ul v-if="attachments.length" class="divide-y divide-ink-100">
				<li
					v-for="att in attachments"
					:key="att.name"
					class="group flex items-center gap-3 px-4 py-2.5 hover:bg-ink-50/70"
				>
					<button
						type="button"
						class="flex-shrink-0 w-9 h-9 rounded-md bg-ink-50 border border-ink-200 overflow-hidden flex items-center justify-center text-base hover:ring-2 hover:ring-brand-200"
						:title="__('Preview {0}', [att.file_name])"
						@click="openPreview(att)"
					>
						<img
							v-if="isImage(att) && att.file_url"
							:src="att.file_url"
							:alt="att.file_name"
							class="w-full h-full object-cover"
							loading="lazy"
						/>
						<span v-else>{{ fileIcon(att) }}</span>
					</button>
					<div class="min-w-0 flex-1">
						<button
							v-if="att.file_url"
							type="button"
							class="text-sm font-medium text-ink-900 hover:text-brand-700 hover:underline truncate block max-w-full text-start"
							:title="att.file_name"
							@click="openPreview(att)"
						>
							{{ att.file_name }}
						</button>
						<span v-else class="text-sm font-medium text-ink-900 truncate block">{{
							att.file_name
						}}</span>
						<div
							class="text-[11px] text-ink-400 flex items-center gap-1.5 mt-0.5 flex-wrap"
						>
							<span class="tabular-nums">{{ formatFileSize(att.file_size) }}</span>
							<span aria-hidden="true">·</span>
							<span>{{ fmtDate(att.creation) }}</span>
							<span aria-hidden="true">·</span>
							<FrappeUserBadge :user-id="att.owner" size="xs" />
						</div>
					</div>
					<button
						v-if="canAttach"
						type="button"
						class="flex-shrink-0 text-ink-300 hover:text-danger-600 opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity"
						:title="__('Delete {0}', [att.file_name])"
						@click="onDeleteFile(att)"
					>
						✕
					</button>
				</li>
			</ul>
			<button
				v-else
				type="button"
				class="w-full px-4 py-8 flex flex-col items-center justify-center gap-1.5 text-center"
				:class="canAttach ? 'cursor-pointer hover:bg-ink-50/50' : 'cursor-default'"
				:disabled="!canAttach"
				@click="canAttach && fileInput?.click()"
			>
				<svg
					class="w-7 h-7 text-ink-300"
					fill="none"
					stroke="currentColor"
					viewBox="0 0 24 24"
				>
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="1.5"
						d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M9 13l3-3m0 0l3 3m-3-3v9"
					/>
				</svg>
				<div class="text-sm text-ink-500">
					{{ dragOver && canAttach ? __("Drop to attach") : __("No attachments yet.") }}
				</div>
				<div class="text-xs text-ink-400 italic">
					{{
						canAttach
							? __(
									"Drag files here or click to attach the supplier invoice, delivery notes, or approvals."
							  )
							: __(
									"The supplier invoice, delivery notes, and approvals appear here."
							  )
					}}
				</div>
			</button>
		</div>
	</section>
</template>
