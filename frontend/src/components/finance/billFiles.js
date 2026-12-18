// File helpers for the supplier bill's attachments and their preview: the icon for a file's
// extension, whether it previews inline (image / PDF), and a human file size.
const IMAGE_EXTS = ["jpg", "jpeg", "png", "gif", "webp", "svg", "bmp", "avif"];
function extOf(att) {
	const url = typeof att === "string" ? att : att?.file_url || att?.file_name;
	return (url || "").split(".").pop().toLowerCase().split("?")[0];
}
export function fileIcon(att) {
	const ext = extOf(att);
	if (IMAGE_EXTS.includes(ext)) return "🖼️";
	if (ext === "pdf") return "📕";
	if (["dwg", "dxf"].includes(ext)) return "📐";
	if (["doc", "docx"].includes(ext)) return "📝";
	if (["xls", "xlsx", "csv"].includes(ext)) return "📊";
	if (["zip", "rar", "7z"].includes(ext)) return "🗜️";
	return "📄";
}
export function isImage(att) {
	return IMAGE_EXTS.includes(extOf(att));
}
export function isPdf(att) {
	return extOf(att) === "pdf";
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
