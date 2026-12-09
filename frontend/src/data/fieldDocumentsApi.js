import { frappeRequest } from "frappe-ui-frappe-request";

import { parseFrappeError } from "@/utils/frappeError";
import { getFrappeHost } from "@/utils/session";

// BuildSuite Field's Documents screens (buildsuite_core.api.field_documents.*), read-only.
// A file: { name, file_name, file_url, file_size, is_private, is_image, creation, owner,
//   owner_name }

async function call(method, args) {
	try {
		return await frappeRequest({
			url: `buildsuite_core.api.field_documents.${method}`,
			method: "GET",
			params: args || {},
		});
	} catch (err) {
		throw new Error(parseFrappeError(err).summary || "Request failed.");
	}
}

// Paged lists: ({ start, page_length, search? }) -> { rows, has_more, total }.
const paged = ({ start = 0, page_length = 20, search = "" } = {}) => ({
	start,
	page_length,
	...(search ? { search } : {}),
});

// Counts over everything: { project, project_name, project_files, task_files, task_photos,
//   task_folders }
export const getFieldDocuments = (project) => call("get_documents", { project });
// rows: [file]; search by file name
export const listFieldProjectFiles = (project, args) =>
	call("list_project_files", { project, ...paged(args) });
// rows: [{ task, subject, work_package_name, files, photos }] (counts)
export const listFieldTaskFolders = (project, args) =>
	call("list_task_folders", { project, ...paged(args) });

// { task, subject, work_package_name, files, photos } (counts)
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
