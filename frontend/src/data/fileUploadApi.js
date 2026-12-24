// Upload a file through Frappe's upload_file endpoint and resolve to its file_url. Private by
// default, so a photo is only served to a signed-in user.
import { serverErrorMessage } from "@/utils/frappeError";

export async function uploadFile(file, { isPrivate = true, folder = "Home" } = {}) {
	const fd = new FormData();
	fd.append("file", file, file.name);
	fd.append("is_private", isPrivate ? "1" : "0");
	fd.append("folder", folder);
	// No Content-Type header: the browser sets the multipart boundary itself.
	const res = await fetch("/api/method/upload_file", {
		method: "POST",
		credentials: "include",
		headers: { "X-Frappe-CSRF-Token": window.csrf_token || "" },
		body: fd,
	});
	if (!res.ok) {
		let msg = "Upload failed.";
		try {
			const j = await res.json();
			msg = serverErrorMessage(j._server_messages) || msg;
		} catch {
			/* keep the default message */
		}
		throw new Error(msg);
	}
	const data = await res.json();
	return data?.message?.file_url || "";
}
