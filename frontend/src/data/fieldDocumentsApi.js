import { frappeRequest } from "frappe-ui-frappe-request";
import FileUploadHandler from "frappe-ui-file-upload-handler";

import { parseFrappeError } from "@/utils/frappeError";
import { isCsrfError, refreshCsrfToken } from "@/utils/frappeRequest";
import { getFrappeHost } from "@/utils/session";
import { __ } from "@/utils/translate";

// BuildSuite Field's Documents screens (buildsuite_core.api.field_documents.*). Adding a file is
// Frappe's own upload (upload_file), as the full app's task files add one.
// A file: { name, file_name, file_url, file_size, is_private, is_image, creation, owner,
//   owner_name, can_remove }

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_documents.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Paged lists: ({ start, page_length, search? }) -> { rows, has_more, total }.
const paged = ({ start = 0, page_length = 20, search = "" } = {}) => ({
	start,
	page_length,
	...(search ? { search } : {}),
});

// Counts over everything: { project, project_name, project_files, task_files, task_photos,
//   task_folders, can_upload } (can_upload: the person may write the Project and create a File)
export const getFieldDocuments = (project) => call("get_documents", { project });
// rows: [file]; search by file name
export const listFieldProjectFiles = (project, args) =>
	call("list_project_files", { project, ...paged(args) });
// rows: [{ task, subject, work_package_name, files, photos }] (counts)
export const listFieldTaskFolders = (project, args) =>
	call("list_task_folders", { project, ...paged(args) });

// { task, subject, work_package_name, files, photos, can_upload } (counts; can_upload: the person
//   may write the Task)
export const getFieldTaskDocuments = (project, task) =>
	call("get_task_documents", { project, task });
// rows: [file]
export const listFieldTaskFiles = (project, task, args) =>
	call("list_task_files", { project, task, ...paged(args) });
// rows: [file + { entry_date, progress, caption }]
export const listFieldTaskPhotos = (project, task, args) =>
	call("list_task_photos", { project, task, ...paged(args) });

// file + { attached_to_doctype, task, task_subject }
export const getFieldDocument = (project, file) => call("get_document", { project, file });

// Remove a saved file (a project document, a progress photo, an expense receipt): for the person
// who added it or who may change its record, while that record is not submitted. Each listed
// file says whether the person may (can_remove).
export async function removeFieldFile(file) {
	try {
		return await frappeRequest({
			url: "buildsuite_core.api.field_documents.remove_file",
			method: "POST",
			params: { file },
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || __("Request failed."));
	}
}

// Add one file to a Project or a Task: a private File attached to it, through Frappe's upload_file
// (which checks write permission on that record). onProgress(fraction 0..1) while it uploads.
// A stale token (the session changed under the tab) is refreshed and the upload retried once.
export async function uploadFieldDocument(file, doctype, docname, onProgress) {
	const upload = () => {
		const handler = new FileUploadHandler();
		if (onProgress)
			handler.on("progress", (p) => onProgress(p.total ? p.uploaded / p.total : 0));
		return handler.upload(file, {
			doctype,
			docname,
			private: true,
			upload_endpoint: `${getFrappeHost()}/api/method/upload_file`,
		});
	};
	try {
		try {
			return await upload();
		} catch (err) {
			if (isCsrfError(err) && (await refreshCsrfToken())) return await upload();
			throw err;
		}
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || err?.message || __("Upload failed."));
	}
}

// ---- display helpers shared by the Documents screens ----

const IMAGE_EXTS = ["jpg", "jpeg", "png", "gif", "webp", "svg", "bmp", "avif", "heic"];

function extOf(f) {
	return (f?.file_url || f?.file_name || "").split("?")[0].split(".").pop().toLowerCase();
}

// The same icons as the full app's task files (TaskAttachments.vue).
export function fileIcon(f) {
	const ext = extOf(f);
	if (IMAGE_EXTS.includes(ext)) return "🖼️";
	if (ext === "pdf") return "📕";
	if (["dwg", "dxf"].includes(ext)) return "📐";
	if (["doc", "docx"].includes(ext)) return "📝";
	if (["xls", "xlsx", "csv"].includes(ext)) return "📊";
	if (["zip", "rar", "7z"].includes(ext)) return "🗜️";
	return "📄";
}

export function isPdf(f) {
	return extOf(f) === "pdf";
}

export function formatFileSize(bytes) {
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

// A File's url is site-relative (/files/... or /private/files/...); in dev the site is elsewhere.
export function fileHref(url) {
	if (!url) return "";
	return url.startsWith("/") ? `${getFrappeHost()}${url}` : url;
}

export function initialsOf(name) {
	const parts = String(name || "")
		.trim()
		.split(/\s+/)
		.filter(Boolean);
	return (
		(parts[0]?.[0] || "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")
	).toUpperCase();
}
