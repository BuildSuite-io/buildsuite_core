// A Subcontractor Bill's attachments (real Frappe Files on the bill): the list, upload and delete.
// Called from the page's setup so the File list loads at the same moment it always has.
import { computed, ref } from "vue";
import FileUploadHandler from "frappe-ui-file-upload-handler";
import { useDocTypeList } from "@/composables/useDocTypeList";
import { createDataAdapter } from "@/data/adapters";
import { useDataStore } from "@/stores";
import { showToast } from "@/utils/appToast";
import { __ } from "@/utils/translate";

export function useBillAttachments(id, confirmDialog) {
	const adapter = createDataAdapter(useDataStore());
	const filesRes = useDocTypeList("File", {
		fields: ["name", "file_name", "file_url", "file_size", "creation", "owner"],
		filters: [
			["attached_to_doctype", "=", "Subcontractor Bill"],
			["attached_to_name", "=", id],
		],
		orderBy: "creation desc",
		pageLength: 0,
		cache: `buildsuite-bill-files-${id}`,
	});
	const attachments = computed(() => filesRes.data || []);
	const uploading = ref(0);
	async function onFilesPicked(e) {
		const files = Array.from(e.target.files || []);
		if (!files.length) return;
		uploading.value += files.length;
		for (const f of files) {
			try {
				await new FileUploadHandler().upload(f, {
					doctype: "Subcontractor Bill",
					docname: id,
					private: false,
				});
			} catch (err) {
				showToast(__("Failed to upload {0}", [f.name]), "error");
			} finally {
				uploading.value--;
			}
		}
		if (e.target) e.target.value = "";
		filesRes.reload?.();
	}
	async function onDeleteFile(row) {
		const ok = await confirmDialog({
			title: __("Delete attachment"),
			message: __('Delete "{0}"?', [row.file_name]),
			confirmLabel: __("Delete"),
			destructive: true,
		});
		if (!ok) return;
		try {
			await adapter.remove("File", row.name);
			filesRes.reload?.();
		} catch (err) {
			showToast(err.message || __("Failed to delete attachment"), "error");
		}
	}
	return { attachments, uploading, onFilesPicked, onDeleteFile };
}
